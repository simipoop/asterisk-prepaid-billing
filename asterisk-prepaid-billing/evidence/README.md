# Důkazový balíček (Wireshark PCAP + CDR export)

Do tohoto adresáře se ukládají zachycené důkazy ze živého testovacího provozu na ústředně Asterisk:

* `sip_rtp_capture.pcap` — zachycená SIP signalizace a RTP provoz (`tcpdump` na rozhraní `any`, port `5060` a rozsah `10000–20000`) dokazující odeslání zprávy `SIP BYE` ústřednou přesně ve **24. sekundě** hovoru při vyčerpání kreditu (`1.2000 CZK` při sazbě `2.9000 CZK/min`).
* `cdr_records.csv` / `cdr_records_table.txt` — databázový výpis z tabulky `cdr` (`cdr_adaptive_odbc`) dokládající shodu `billsec = 24`, `call_cost = 1.1600 CZK` a `balance_after = 0.0400 CZK`.
* `sip_flow_summary.txt` — časový přehled SIP zpráv (`INVITE`, `200 OK`, `ACK`, `BYE`).

## Jak zachytit nové důkazy na serveru
```bash
sudo /opt/asterisk-billing-web/capture_evidence.sh
cp -f /opt/asterisk-billing-web/static/evidence/latest/* evidence/