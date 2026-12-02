import csv
import io
import math
from decimal import Decimal, InvalidOperation
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, Response
import mysql.connector

app = Flask(__name__)
app.secret_key = "voip1-vsb-tuo-billing-secret-key"

DB_CONFIG = {
    "host": "127.0.0.1",
    "user": "asterisk_user",
    "password": "DbHeslo2026!",
    "database": "asterisk_billing",
}


def get_db():
    return mysql.connector.connect(**DB_CONFIG)


def normalize_number(raw_number: str) -> str:
    num = raw_number.strip().replace(" ", "").replace("-", "")
    if num.startswith("+"):
        num = num[1:]
    elif num.startswith("00"):
        num = num[2:]
    return num


@app.route("/")
def index():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM accounts ORDER BY accountcode ASC")
    accounts = cursor.fetchall()
    cursor.execute("SELECT * FROM tariff_rates ORDER BY LENGTH(prefix) ASC, prefix ASC")
    tariffs = cursor.fetchall()
    cursor.execute("SELECT * FROM cdr ORDER BY calldate DESC, id DESC LIMIT 30")
    cdrs = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template("index.html", accounts=accounts, tariffs=tariffs, cdrs=cdrs)


@app.route("/topup", methods=["POST"])
def topup():
    accountcode = request.form.get("accountcode", "").strip()
    action = request.form.get("action", "add")
    raw_amount = request.form.get("amount", "0").strip().replace(",", ".")

    conn = get_db()
    cursor = conn.cursor()
    try:
        if action == "reset_cutoff":
            cursor.execute(
                "UPDATE accounts SET balance = 1.2000 WHERE accountcode = %s",
                (accountcode,),
            )
            conn.commit()
            flash(f"Účet {accountcode} byl nastaven na 1.2000 CZK (připraveno na cutoff test).", "info")
        else:
            amount = Decimal(raw_amount)
            if amount <= Decimal("0") or amount > Decimal("10000"):
                flash("Zadejte kladnou částku v rozsahu 0.01 až 10000 CZK.", "danger")
                return redirect(url_for("index"))

            cursor.execute(
                "UPDATE accounts SET balance = balance + %s WHERE accountcode = %s",
                (str(amount), accountcode),
            )
            conn.commit()
            flash(f"Účtu {accountcode} byl připsán kredit +{amount:.2f} CZK.", "success")
    except InvalidOperation:
        flash("Neplatný formát částky.", "danger")
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("index"))


@app.route("/api/live-data")
def api_live_data():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT accountcode, owner_name, balance, currency, active, updated_at FROM accounts ORDER BY accountcode ASC")
    accounts = []
    for row in cursor.fetchall():
        accounts.append({
            "accountcode": row["accountcode"],
            "owner_name": row["owner_name"],
            "balance": f"{Decimal(str(row['balance'])):.4f}",
            "currency": row["currency"],
            "active": row["active"],
            "updated_at": row["updated_at"].strftime("%Y-%m-%d %H:%M:%S") if row["updated_at"] else "",
        })

    cursor.execute("""
        SELECT id, calldate, src, dst, disposition, duration, billsec,
               applied_prefix, rate_per_min, call_cost, balance_after, userfield
        FROM cdr
        ORDER BY calldate DESC, id DESC
        LIMIT 30
    """)
    cdrs = []
    for row in cursor.fetchall():
        cdrs.append({
            "id": row["id"],
            "calldate": row["calldate"].strftime("%Y-%m-%d %H:%M:%S") if row["calldate"] else "",
            "src": row["src"],
            "dst": row["dst"],
            "disposition": row["disposition"],
            "duration": row["duration"],
            "billsec": row["billsec"],
            "applied_prefix": row["applied_prefix"] or "-",
            "rate_per_min": f"{Decimal(str(row['rate_per_min'])):.4f}" if row["rate_per_min"] is not None else "-",
            "call_cost": f"{Decimal(str(row['call_cost'])):.4f}" if row["call_cost"] is not None else "0.0000",
            "balance_after": f"{Decimal(str(row['balance_after'])):.4f}" if row["balance_after"] is not None else "-",
            "userfield": row["userfield"] or "",
        })

    cursor.close()
    conn.close()
    return jsonify({"accounts": accounts, "cdrs": cdrs})


@app.route("/api/lpm-lookup")
def api_lpm_lookup():
    raw_number = request.args.get("number", "")
    accountcode = request.args.get("accountcode", "1002")
    norm = normalize_number(raw_number)

    if not norm.isdigit():
        return jsonify({"error": "Zadejte platné telefonní číslo (např. +420777123456)."}), 400

    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    cursor.execute(
        """
        SELECT prefix, destination_name, rate_per_min, connection_fee, initial_sec, increment_sec
        FROM tariff_rates
        WHERE %s LIKE CONCAT(prefix, '%%')
        ORDER BY LENGTH(prefix) DESC
        LIMIT 1
        """,
        (norm,),
    )
    tariff = cursor.fetchone()

    cursor.execute("SELECT balance FROM accounts WHERE accountcode = %s", (accountcode,))
    account = cursor.fetchone()

    cursor.close()
    conn.close()

    if not tariff:
        return jsonify({"error": f"Pro číslo {norm} nebyl nalezen žádný odpovídající prefix."}), 404

    rate = Decimal(str(tariff["rate_per_min"]))
    conn_fee = Decimal(str(tariff["connection_fee"]))
    init_sec = int(tariff["initial_sec"])
    inc_sec = int(tariff["increment_sec"])
    balance = Decimal(str(account["balance"])) if account else Decimal("0")

    if rate == Decimal("0") and conn_fee == Decimal("0"):
        max_sec = 3600
    else:
        first_block = conn_fee + (Decimal(init_sec) / Decimal(60)) * rate
        if balance < first_block:
            max_sec = 0
        else:
            rem = balance - first_block
            cost_inc = (Decimal(inc_sec) / Decimal(60)) * rate
            max_sec = init_sec + int(math.floor(rem / cost_inc)) * inc_sec

    return jsonify({
        "normalized_number": norm,
        "prefix": tariff["prefix"],
        "destination_name": tariff["destination_name"],
        "rate_per_min": f"{rate:.4f}",
        "connection_fee": f"{conn_fee:.4f}",
        "billing_step": f"{init_sec}+{inc_sec}",
        "accountcode": accountcode,
        "account_balance": f"{balance:.4f}",
        "max_allowed_seconds": max_sec,
    })


@app.route("/export/cdr.csv")
def export_cdr_csv():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT id, calldate, src, dst, disposition, duration, billsec,
               accountcode, applied_prefix, rate_per_min, call_cost, balance_after, userfield, uniqueid
        FROM cdr
        ORDER BY calldate DESC, id DESC
    """)
    rows = cursor.fetchall()
    cursor.close()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow([
        "id", "calldate", "src", "dst", "disposition", "duration", "billsec",
        "accountcode", "applied_prefix", "rate_per_min", "call_cost", "balance_after", "userfield", "uniqueid"
    ])
    for r in rows:
        writer.writerow([
            r["id"], r["calldate"], r["src"], r["dst"], r["disposition"],
            r["duration"], r["billsec"], r["accountcode"], r["applied_prefix"],
            r["rate_per_min"], r["call_cost"], r["balance_after"], r["userfield"], r["uniqueid"]
        ])

    return Response(
        output.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=asterisk_cdr_export.csv"},
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)