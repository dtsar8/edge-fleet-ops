# MQTT-Heartbeat und Telemetrie

**Problem:** Ein einzelnes Gerät im Feld ist nur betreibbar, wenn man seinen
Zustand auch ohne Vor-Ort-Zugriff kennt: lebt der Prozess, wann war der
letzte Lebensnachweis, ist er heute überhaupt noch online?

**Lösung:** Kleiner MQTT-Publisher (paho-mqtt, MQTT 3.1.1) pro Gerät:

| Topic | Retained | QoS | Inhalt |
|---|---|---|---|
| `devices/<geraet>/status` | ja | 1 | `online`/`offline` mit Zeitstempel |
| `devices/<geraet>/heartbeat` | nein | 0 | JSON mit Sequenznummer und Uptime |

- **Last-Will:** Stirbt der Publisher unkontrolliert (Kill, Stromausfall),
  publiziert der Broker selbst den retained Offline-Status.
- **Sauberes Beenden** (SIGTERM/SIGINT): `offline` wird aktiv publiziert.
- **Reconnect** mit Backoff über das normale Intervall; `--once` für
  Check-ins per Timer statt als Daemon.
- TLS optional per `--tls` (System-CAs, Port 8883).

## Dateien

| Datei | Inhalt |
|---|---|
| `mqtt_heartbeat.py` | Publisher (Daemon- und `--once`-Modus) |
| `requirements.txt` | `paho-mqtt==2.1.0` (gepinnt) |
| `tests/test_mqtt_heartbeat.py` | Tests gegen Fake-Broker (MQTT 3.1.1) |

## Starten

```bash
pip install -r requirements.txt
python3 mqtt_heartbeat.py --broker localhost --device-id edge-01 --interval 10
# Einmal-Check-in:
python3 mqtt_heartbeat.py --once --broker localhost --device-id edge-01
# Zustand von aussen lesen:
mosquitto_sub -h localhost -t 'devices/edge-01/status' -C 1 -W 5     # retained
mosquitto_sub -h localhost -t 'devices/edge-01/heartbeat' -C 1 -W 15 # live
```

Im Docker-Image (Docker-Baustein) liegt der Publisher unter
`/app/mqtt_heartbeat.py` — als eigener Container im selben Netz wie der
Broker sinnvoll, z. B.:

```yaml
# docker-compose-Beispiel (Auszug)
services:
  broker:
    image: eclipse-mosquitto:2
    ports: ["1883:1883"]
  publisher:
    build:
      context: ../..          # Repo-Root (relativ zu dieser Datei)
      dockerfile: tasks/docker-image/Dockerfile
    command: ["python3", "/app/mqtt_heartbeat.py", "--broker", "broker", "--device-id", "edge-01"]
```

Konfiguration auch per Env: `MQTT_BROKER`, `MQTT_PORT`, `DEVICE_ID`.

## Test

```bash
python3 -m unittest discover -s tests -v
```

Die Tests nutzen einen minimalen Fake-Broker (CONNECT/PUBLISH/Last-Will)
und prüfen: retained Online-Status + Heartbeat bei `--once`, retained
Offline nach SIGTERM, Last-Will nach SIGKILL. CI fährt zusätzlich gegen
einen echten Mosquitto-Broker und liest mit `mosquitto_sub` den retained
Status und einen Live-Heartbeat.

## Grenzen (Limitations)

- Getestet gegen Fake-Broker (lokal) und echten Mosquitto (CI);
  der Test auf einem echten Feldgerät mit Netzunterbrechungen steht aus.
- TLS nur Basis (System-CAs, kein Client-Zertifikat / keine Auth am Broker).
- Heartbeat ist QoS 0 (Verlust eines Pakets egal, nächstes folgt) —
  für Alarmierung wäre ein Last-Will-/Retained-Monitoring im Backend nötig.

---
🇬🇧 *MQTT heartbeat and telemetry: retained online/offline status with
last-will, periodic JSON heartbeat per device. Tested against a fake
broker locally and real Mosquitto in CI; on-device network-loss test and
client certificates still pending.*
