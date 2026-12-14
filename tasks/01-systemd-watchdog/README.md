# 01 — systemd-Service + Watchdog für Dummy-Inferenz-App

**Problem:** Läuft eine Inferenz-App auf dem Edge-Gerät ohne Aufsicht, hängt
sie sich unbemerkt auf — der Prozess wirkt „aktiv", liefert aber nichts mehr.
Der Supervisor muss das erkennen und den Dienst neu starten.

**Lösung:** Klassisches systemd-Muster `Type=notify` + `WatchdogSec`:

- Die App sendet nach der Initialisierung `READY=1` (sd_notify) und danach
  periodisch `WATCHDOG=1` — als halbes `WatchdogSec`, wie von systemd vorgegeben.
- Bleibt der Ping aus (Hang/Freeze), erklärt systemd den Dienst für tot
  (`Failed with result 'watchdog'`, SIGABRT) und startet ihn neu
  (`Restart=on-failure`, `RestartSec=1s`).
- Läuft die App ohne systemd (kein `NOTIFY_SOCKET`), arbeitet sie als
  normales Konsolenprogramm weiter und loggt nur — Grundlage für CI-Tests.

## Dateien

| Datei | Inhalt |
|---|---|
| `dummy_inference.py` | App (nur Stdlib): Ticks loggen, sd_notify, `--hang-after` für Tests |
| `edge-dummy.service` | Systemd-Unit: `Type=notify`, `WatchdogSec=5s`, eigener User |
| `kill-test.sh` | Kill-Test auf dem Zielgerät: SIGSTOP → Neustart messen → Journal |
| `tests/test_sdnotify.py` | Protokoll-Tests gegen simulierten NOTIFY_SOCKET |
| `tests/service_file.bats` | Statische Prüfungen der Unit-Datei |

## Start (lokal, ohne systemd)

```bash
python3 dummy_inference.py --interval 1
```

## Installation auf dem Zielgerät (z. B. Jetson)

```bash
sudo useradd --system --no-create-home --shell /usr/sbin/nologin edge-dummy
sudo install -d -o edge-dummy /opt/edge-dummy
sudo install -o edge-dummy dummy_inference.py /opt/edge-dummy/
sudo cp edge-dummy.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now edge-dummy
journalctl -u edge-dummy -f
```

## Test

Unit-Tests (Protokoll, simuliert — kein systemd nötig):

```bash
python3 -m unittest discover -s tests -v   # 5 unittest-Tests OK (+ 4 bats-Tests)
shellcheck kill-test.sh tests/service_file.bats
bats tests/service_file.bats
```

Kill-Test auf echtem systemd (x86, `--user`-Instanz, `<Datum>`): Prozess mit
`SIGSTOP` eingefroren → `Watchdog timeout (limit 5s)!` → SIGABRT →
Neustart mit neuer PID nach ~5 s gesamt (< 10 s, DoD erfüllt). Journal-Auszug
(anonymisiert, Platzhalter):

```
edge-dummy-test.service: Watchdog timeout (limit 5s)!
edge-dummy-test.service: Killing process <PID-alt> (python3) with signal SIGABRT.
edge-dummy-test.service: Failed with result 'watchdog'.
Scheduled restart job, restart counter is at 1.
Started edge-dummy-test.service
dummy-inference gestartet (pid=<PID-neu>, watchdog-ping alle 2.5s)
```

Auf dem Zielgerät: `./kill-test.sh` (misst Zeit bis neue PID, Budget 10 s).
Voraussetzung dort: passwortloses `sudo` (der Preflight im Skript prüft das,
bevor etwas eingefroren wird).

## Grenzen (Limitations)

- Dummy-App ohne echte Inferenz. Der Watchdog-Ping wird in der Hauptschleife
  **nach** jedem erfolgreichen Tick gesendet (kein separater Ping-Thread,
  der einen hängenden Inferenz-Aufruf maskieren würde). Konsequenz: Das
  Tick-Intervall muss deutlich unter `WatchdogSec` liegen.
- Getestet auf x86/systemd (User-Instanz). Der Test auf dem Jetson
  (System-Unit mit `User=edge-dummy`, `/opt`-Pfad) steht aus.
- Kein Hardware-Watchdog (`/dev/watchdog`) — systemd ist hier der Supervisor.

---
🇬🇧 *Systemd notify + watchdog service pattern for a dummy inference
app. Kill-test passed locally (restart ~5 s < 10 s budget); on-device Jetson
test still pending.*
