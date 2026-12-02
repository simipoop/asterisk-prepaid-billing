#!/usr/bin/env python3
import sys
import math
from decimal import Decimal, ROUND_HALF_UP
import mysql.connector

DB_CONFIG = {
    "host": "127.0.0.1",
    "user": "asterisk_user",
    "password": "DbHeslo2026!",
    "database": "asterisk_billing",
}


def read_agi_env():
    env = {}
    while True:
        line = sys.stdin.readline().strip()
        if not line:
            break
        if ":" in line:
            k, v = line.split(":", 1)
            env[k.strip()] = v.strip()
    return env


def agi_cmd(cmd):
    sys.stdout.write(f"{cmd}\n")
    sys.stdout.flush()
    return sys.stdin.readline().strip()


def get_var(name):
    resp = agi_cmd(f"GET VARIABLE {name}")
    if "(" in resp and ")" in resp:
        return resp.split("(", 1)[1].rsplit(")", 1)[0]
    return ""


def set_cdr(field, value):
    agi_cmd(f'SET VARIABLE CDR({field}) "{value}"')


def calculate_billed_seconds(billsec, initial_sec, increment_sec):
    if billsec <= 0:
        return 0
    if billsec <= initial_sec:
        return initial_sec
    extra = billsec - initial_sec
    blocks = math.ceil(extra / increment_sec)
    return initial_sec + (blocks * increment_sec)


def main():
    read_agi_env()
    if len(sys.argv) < 6:
        return

    accountcode = sys.argv[1]
    destination = sys.argv[2]
    billsec = int(sys.argv[3] or 0)
    disposition = sys.argv[4]
    uniqueid = sys.argv[5]

    applied_prefix = get_var("APPLIED_PREFIX")
    rate_per_min = Decimal(get_var("RATE_PER_MIN") or "0.0000")
    conn_fee = Decimal(get_var("CONN_FEE") or "0.0000")
    initial_sec = int(get_var("INITIAL_SEC") or 1)
    increment_sec = int(get_var("INCREMENT_SEC") or 1)

    set_cdr("applied_prefix", applied_prefix)
    set_cdr("rate_per_min", f"{rate_per_min:.4f}")

    if disposition != "ANSWERED" or billsec <= 0:
        call_cost = Decimal("0.0000")
    else:
        billed_sec = calculate_billed_seconds(
            billsec, initial_sec, increment_sec
        )
        raw_cost = conn_fee + (
            Decimal(billed_sec) / Decimal(60)
        ) * rate_per_min
        call_cost = raw_cost.quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )

    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        conn.start_transaction()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            "SELECT balance FROM accounts WHERE accountcode = %s FOR UPDATE",
            (accountcode,),
        )
        row = cursor.fetchone()
        if not row:
            conn.rollback()
            return

        current_balance = Decimal(str(row["balance"]))
        new_balance = max(Decimal("0.0000"), current_balance - call_cost)
        new_balance = new_balance.quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )

        if call_cost > Decimal("0.0000"):
            cursor.execute(
                "UPDATE accounts SET balance = %s WHERE accountcode = %s",
                (str(new_balance), accountcode),
            )

        conn.commit()

        set_cdr("call_cost", f"{call_cost:.4f}")
        set_cdr("balance_after", f"{new_balance:.4f}")
        set_cdr(
            "userfield",
            f"prefix={applied_prefix};step={initial_sec}+{increment_sec};cost={call_cost:.4f}",
        )
        agi_cmd(
            f'VERBOSE "Billing OK [{uniqueid}]: cost={call_cost:.4f}, balance={new_balance:.4f}" 1'
        )

    except Exception as exc:
        if "conn" in locals():
            conn.rollback()
        agi_cmd(f'VERBOSE "prepaid_deduct.py chyba: {exc}" 1')
    finally:
        if "conn" in locals() and conn.is_connected():
            cursor.close()
            conn.close()


if __name__ == "__main__":
    main()