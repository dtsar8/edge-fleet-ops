# Healthcheck + Geräte-Recovery

**Problem:** Eine Inferenz-App auf dem Edge-Gerät muss nicht nur überwacht
werden (Watchdog), sie muss auch als „gesund/ungesund" auswertbar sein — für
Docker HEALTHCHECK, Monitoring und den Betrieb. Und wenn das Kamera-Gerät
(`/dev/video*`) nach einem Reset fehlt, soll der Dienst sich selbst
wiederherstellen, statt bis zum nächsten manuellen Eingriff blind zu laufen.

**Lösung:** Zwei kleine, generische Skripte plus ein Heartbeat in der App:

- `healthcheck.sh` — prüft konfigurierbar: frische Heartbeat-Datei
  (`HEARTBEAT_FILE`, Alter ≤ `HEARTBEAT_MAX_AGE_S`) und optional vorhandenes
  Gerät (`REQUIRE_DEVICE=1`). Exit 0/1 mit Grund auf stderr.
- `device-recovery.sh` — wenn das Gerät fehlt, führt es ein vom Operator
  hinterlegtes Reset-Skript aus (`RESET_SCRIPT`, eine Datei, kein Shell-String),
  prüft danach erneut und wiederholt bis `MAX_ATTEMPTS`.
- Die Dummy-Inferenz-App schreibt bei gesetztem `HEARTBEAT_FILE` pro Tick
  eine Heartbeat-Datei fort — hängt die Inferenz, wird sie stale und der
  Healthcheck schlägt fehl. Gleiches Prinzip wie beim Watchdog-Ping.

## Dateien

| Datei | Inhalt |
|---|---|
| `healthcheck.sh` | Gesundheitsprüfung (Docker HEALTHCHECK / manuell) |
| `device-recovery.sh` | Geräte-Recovery über operator-seitiges Reset-Skript |
| `tests/health_device.bats` | bats-Tests mit Mock-Gerät und Mock-Reset |

## Verwendung

```bash
# Manuell / im Container
HEARTBEAT_FILE=/app/heartbeat bash healthcheck.sh

# Mit Kamera-Gerät (Host/Jetson, Gerät durchgereicht)
REQUIRE_DEVICE=1 DEVICE=/dev/video0 HEARTBEAT_FILE=/app/heartbeat bash healthcheck.sh

# Recovery (z. B. per systemd-Timer oder Watchdog-Nebenaktion)
DEVICE=/dev/video0 RESET_SCRIPT=/opt/edge-dummy/reset-camera.sh bash device-recovery.sh
```

Das Reset-Skript ist bewusst eine eigene Datei, die der Operator pflegt
(z. B. USB-Reset des Kamera-Geräts) — die Recovery führt sie nur aus,
interpretiert aber keine Shell-Kommandos aus der Umgebung.

In Docker wird der Healthcheck als `HEALTHCHECK`-CMD eingebaut (Docker-Baustein).

## Test

```bash
bats tests/health_device.bats          # 6 Tests mit Mock-Gerät
shellcheck healthcheck.sh device-recovery.sh
python3 -m unittest discover -s ../systemd-watchdog/tests   # inkl. Heartbeat-Test
```

## Grenzen (Limitations)

- Getestet mit Mock-Gerät/Mock-Reset auf x86. Der echte Test mit Kamera am
  Jetson (Gerät abziehen → Recovery → Bild wieder da) steht aus.
- Die Recovery kennt das konkrete Gerät nicht — Reset-Logik (USB/V4L2) gehört
  in das operator-seitige `RESET_SCRIPT`.
- Kein eigenes Monitoring/Alarmieren: der Healthcheck liefert nur den Status.

---
🇬🇧 *Healthcheck (heartbeat freshness + optional device presence) and generic
device recovery via an operator-provided reset script. Mock-tested; real
camera test on device still pending.*
