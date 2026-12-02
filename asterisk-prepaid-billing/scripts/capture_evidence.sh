#!/usr/bin/env bash
set -euo pipefail

DB_HOST="127.0.0.1"
DB_USER="asterisk_user"
DB_PASS="DbHeslo2026!"
DB_NAME="asterisk_billing"

NET_IF="any"
SIP_PORT="5060"
RTP_RANGE="10000-20000"

BASE_DIR="/opt/asterisk-billing-web/static/evidence"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
OUT_DIR="${BASE_DIR}/run_${TIMESTAMP}"
PCAP_FILE="${OUT_DIR}/sip_rtp_capture.pcap"
AUTO_DURATION="${1:-}"

if [[ $EUID -ne 0 ]]; then
  echo "[CHYBA] Spustte skript s opravnenim root (sudo)."
  exit 1
fi

mkdir -p "${OUT_DIR}"

mysql_query() {
  MYSQL_PWD="${DB_PASS}" mysql -h "${DB_HOST}" -u "${DB_USER}" "${DB_NAME}" "$@"
}

echo "[1/5] Ukladam pocatecni stav uctu..."
mysql_query -e "SELECT accountcode, owner_name, balance, currency, updated_at FROM accounts ORDER BY accountcode;" > "${OUT_DIR}/accounts_before.txt"
cat "${OUT_DIR}/accounts_before.txt"

START_DB_TIME="$(date '+%Y-%m-%d %H:%M:%S')"
echo "[2/5] Spoustim tcpdump (SIP ${SIP_PORT}, RTP ${RTP_RANGE})..."
tcpdump -i "${NET_IF}" -s 0 -U -w "${PCAP_FILE}" "port ${SIP_PORT} or portrange ${RTP_RANGE}" >/dev/null 2>&1 &
TCPDUMP_PID=$!

cleanup() {
  if kill -0 "${TCPDUMP_PID}" 2>/dev/null; then
    kill -INT "${TCPDUMP_PID}" 2>/dev/null || true
    wait "${TCPDUMP_PID}" 2>/dev/null || true
  fi
}
trap cleanup EXIT
sleep 1

if [[ -n "${AUTO_DURATION}" ]]; then
  echo "[3/5] Cekam ${AUTO_DURATION} s..."
  sleep "${AUTO_DURATION}"
else
  echo "[3/5] NYNI USKUTECNETE TESTOVACI HOVOR (napr. 1002 -> 420777123456)."
  read -r -p "      Po ukonceni hovoru stisknete [ENTER]..."
fi

sleep 2
echo "[4/5] Ukoncuji tcpdump a exportuji CDR..."
kill -INT "${TCPDUMP_PID}"
wait "${TCPDUMP_PID}" || true
trap - EXIT

mysql_query --batch --raw -e "
  SELECT id, calldate, src, dst, disposition, duration, billsec,
         accountcode, applied_prefix, rate_per_min, call_cost, balance_after, userfield, uniqueid
  FROM cdr WHERE calldate >= '${START_DB_TIME}' ORDER BY id ASC;
" | tr '\t' ';' > "${OUT_DIR}/cdr_records.csv"

mysql_query --table -e "
  SELECT id, calldate, src, dst, disposition, duration, billsec,
         applied_prefix, rate_per_min, call_cost, balance_after
  FROM cdr WHERE calldate >= '${START_DB_TIME}' ORDER BY id ASC;
" > "${OUT_DIR}/cdr_records_table.txt"

mysql_query -e "SELECT accountcode, owner_name, balance, currency, updated_at FROM accounts ORDER BY accountcode;" > "${OUT_DIR}/accounts_after.txt"

if command -v tshark >/dev/null 2>&1; then
  tshark -r "${PCAP_FILE}" -Y "sip" -T fields -e frame.number -e frame.time_relative -e ip.src -e ip.dst -e sip.Request-Line -e sip.Status-Line > "${OUT_DIR}/sip_flow_summary.txt" 2>/dev/null || true
fi

ARCHIVE_FILE="${BASE_DIR}/evidence_bundle_${TIMESTAMP}.tar.gz"
tar -czf "${ARCHIVE_FILE}" -C "${BASE_DIR}" "run_${TIMESTAMP}"
ln -sfn "${OUT_DIR}" "${BASE_DIR}/latest"
chown -R billingweb:billingweb "${BASE_DIR}"

echo "[5/5] Hotovo! Dukazy ulozeny do: ${OUT_DIR}"
cat "${OUT_DIR}/cdr_records_table.txt"