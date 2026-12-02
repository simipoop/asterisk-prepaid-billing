#!/usr/bin/env python3
import sys
import math
from decimal import Decimal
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


def set_var(name, value):
    agi_cmd(f'SET VARIABLE {name} "{value}"')


def main():
    read_agi_env()
    if len(sys.argv) < 3:
        set_var("AUTH_STATUS", "ERROR")
        return

    accountcode = sys.argv[1]
    destination = sys.argv[2]

    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            "SELECT balance, active FROM accounts WHERE accountcode = %s",
            (accountcode,),
        )
        account = cursor.fetchone()
        if not account or account["active"] != 1:
            set_var("AUTH_STATUS", "INVALID_ACCOUNT")
            return

        balance = Decimal(str(account["balance"]))

        cursor.execute(
            """
            SELECT prefix, destination_name, rate_per_min, connection_fee,
                   initial_sec, increment_sec
            FROM tariff_rates
            WHERE %s LIKE CONCAT(prefix, '%%')
            ORDER BY LENGTH(prefix) DESC
            LIMIT 1
            """,
            (destination,),
        )
        tariff = cursor.fetchone()
        if not tariff:
            set_var("AUTH_STATUS", "NO_TARIFF")
            return

        rate_per_min = Decimal(str(tariff["rate_per_min"]))
        conn_fee = Decimal(str(tariff["connection_fee"]))
        initial_sec = int(tariff["initial_sec"])
        increment_sec = int(tariff["increment_sec"])

        set_var("APPLIED_PREFIX", tariff["prefix"])
        set_var("RATE_PER_MIN", f"{rate_per_min:.4f}")
        set_var("CONN_FEE", f"{conn_fee:.4f}")
        set_var("INITIAL_SEC", str(initial_sec))
        set_var("INCREMENT_SEC", str(increment_sec))

        if rate_per_min == Decimal("0") and conn_fee == Decimal("0"):
            set_var("AUTH_STATUS", "OK")
            set_var("MAX_MS", "3600000")
            return

        first_block_cost = conn_fee + (
            Decimal(initial_sec) / Decimal(60)
        ) * rate_per_min
        if balance < first_block_cost:
            set_var("AUTH_STATUS", "NO_CREDIT")
            return

        remaining_after_initial = balance - first_block_cost
        cost_per_increment = (
            Decimal(increment_sec) / Decimal(60)
        ) * rate_per_min
        extra_increments = int(
            math.floor(remaining_after_initial / cost_per_increment)
        )
        max_seconds = initial_sec + (extra_increments * increment_sec)

        set_var("AUTH_STATUS", "OK")
        set_var("MAX_MS", str(max_seconds * 1000))

    except Exception as exc:
        agi_cmd(f'VERBOSE "prepaid_check.py chyba: {exc}" 1')
        set_var("AUTH_STATUS", "ERROR")
    finally:
        if "conn" in locals() and conn.is_connected():
            cursor.close()
            conn.close()


if __name__ == "__main__":
    main()