# Asterisk Prepaid Billing s Tiered LPM tarifikací

* **Předmět:** VoIP I (Katedra telekomunikační techniky, FEI VŠB-TU Ostrava)
* **Autoři:** `STE0614` (`darren.stecak.st@vsb.cz`), `KUN0183` (`jan.kunstar.st@vsb.cz`)
* **Repozitář:** https://github.com/simipoop/asterisk-prepaid-billing

## Architektura řešení
1. **Signalizace a média (`asterisk/`):** `chan_pjsip` (UDP/5060, `direct_media = no`), normalizace čísel (`+` / `00`), časový limit hovoru pomocí `Dial(..., L(MAX_MS:10000:5000))` a bezpečný odečet přes `CHANNEL(hangup_handler_push)`.
2. **Rating a účtovací logika (`agi-bin/`):** Python 3 AGI skripty `prepaid_check.py` (autorizace + *Longest Prefix Match*) a `prepaid_deduct.py` (atomický odečet podle `billsec` se zámkem `SELECT ... FOR UPDATE`).
3. **Databáze (`sql/schema.sql`):** MariaDB (`accounts`, `tariff_rates`, `cdr`) s pevnou desetinnou přesností `DECIMAL(10,4)` napojená přes `cdr_adaptive_odbc`.
4. **Webový dohled a důkazy (`web/`, `systemd/`, `scripts/`, `evidence/`):** Flask aplikace pod Gunicornem a `systemd` + skript `capture_evidence.sh` pro synchronizovaný sběr `tcpdump` PCAP a CDR exportu.

## Rychlé nasazení na Ubuntu Server 24.04 LTS
```bash
git clone [https://github.com/simipoop/asterisk-prepaid-billing.git](https://github.com/simipoop/asterisk-prepaid-billing.git)
cd asterisk-prepaid-billing
sudo bash deploy.sh
```

## Testovací účty
| Klapka | Heslo | Výchozí kredit | Ověřovaný scénář |
| :--- | :--- | :--- | :--- |
| `1001` | `Heslo1001Strong!` | `50.0000 CZK` | Standardní volání a příjem hovorů |
| `1002` | `Heslo1002Strong!` | `1.2000 CZK` | **Cutoff test:** volání na `420777123456` — varovný tón ve 14. s, automatické `BYE` ve 24. s |
| `1003` | `Heslo1003Strong!` | `0.0000 CZK` | Zamítnutí hovoru před sestavením (`NO_CREDIT`) |