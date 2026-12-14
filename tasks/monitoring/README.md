# Monitoring: Prometheus-Exporter + Grafana-Dashboard

**Problem:** Watchdog, Healthcheck und MQTT-Heartbeat decken den
Einzelgeräte-Betrieb ab — für die Flotte braucht es einen zentralen,
historischen Blick: Wie alt ist der letzte Heartbeat je Gerät, war die
App über die Zeit stabil, ist der Exporter selbst noch da?

**Lösung:** Schlanker Prometheus-Exporter, der die Heartbeat-Datei der
App liest (kein Eingriff in die App nötig) und als Metriken exponiert:

| Metrik | Typ | Bedeutung |
|---|---|---|
| `edge_heartbeat_present` | Gauge | 1 = Heartbeat-Datei existiert |
| `edge_heartbeat_age_seconds` | Gauge | Alter der Datei (−1 wenn fehlend) |
| `edge_exporter_uptime_seconds` | Gauge | Laufzeit des Exporters |
| `edge_build_info` | Info | Komponente + Version |

Das Grafana-Dashboard (`grafana-dashboard.json`, UID `edge-dummy-overview`)
zeigt Heartbeat-Alter und -Vorhandensein als Stat-Panels plus den
Age-Verlauf über die Zeit. Prometheus scraped den Exporter standardmässig
alle 15 s über das Root-Image (Port 8000 im Container).

![Grafana-Dashboard: Heartbeat Age, Present und Exporter Uptime](screenshot.png)

*Screenshot: lokaler Stack (Dummy-App → Exporter → Prometheus → Grafana),
Dashboard frisch provisioniert, Daten der ersten Minuten.*

## Dateien

| Datei | Inhalt |
|---|---|
| `exporter.py` | Prometheus-Exporter (prometheus_client, `/metrics`) |
| `grafana-dashboard.json` | Importierbares Dashboard (Datasource-UID `prometheus`) |
| `screenshot.png` | Echter Screenshot aus lokalem Grafana (s. o.) |
| `requirements.txt` | `prometheus_client==0.22.1` |
| `tests/test_exporter_dashboard.py` | Metrik-Logik, HTTP-Endpunkt, Dashboard-Struktur |

## Starten

```bash
pip install -r requirements.txt
HEARTBEAT_FILE=/app/data/heartbeat python3 exporter.py --port 8000
curl localhost:8000/metrics | grep edge_
```

Prometheus-Scrape (Auszug):

```yaml
scrape_configs:
  - job_name: edge-dummy
    static_configs:
      - targets: ['<geraet>:8000']
```

## Test

```bash
python3 -m unittest discover -s tests -v   # Logik + HTTP + Dashboard-Struktur
```

## Grenzen (Limitations)

- Screenshot und Daten stammen aus einem lokalen Demo-Stack
  (Dummy-App mit 1-s-Tick) — kein historischer Datensatz, kein Alerting.
- Der Exporter kennt nur die Heartbeat-Datei: keine Latenzen/Fehlerquoten
  der echten Inferenz, keine Geräte-Metriken (CPU/Temperatur auf dem Jetson
  wären über node_exporter zu ergänzen).
- Kein TLS/Auth auf dem Exporter-Endpunkt — nur im vertrauten Netz betreiben.

---
🇬🇧 *Prometheus exporter for the heartbeat file plus a Grafana dashboard
(imported JSON and a real screenshot from a local Prometheus/Grafana
stack). No alerting yet; device metrics would come from node_exporter.*
