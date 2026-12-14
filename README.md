# edge-fleet-ops

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![CI](https://github.com/dtsar8/edge-fleet-ops/actions/workflows/ci.yml/badge.svg)](https://github.com/dtsar8/edge-fleet-ops/actions/workflows/ci.yml)

**Status: im Aufbau** — jeder Baustein als Issue → Branch → PR → Review → Merge → Tag.

Betrieb von KI-Anwendungen auf Edge-Geräten (NVIDIA Jetson, x86 für CI) als Sammlung kleiner, testbarer Bausteine.
Generische, eigene Lösungen — kein Firmencode.

## Bausteine

| # | Baustein | Definition of Done | Status |
|---|---|---|---|
| 01 | `systemd`-Service + Watchdog (`WatchdogSec`, `sd_notify`) für Dummy-Inferenz-App | Kill-Test: Neustart < 10 s, Log-Nachweis | umgesetzt (x86 lokal getestet, Gerät-Test offen) |
| 02 | Healthcheck + Kamera-/Device-Recovery (`/dev/video*` fehlt → Reset) | bats-Test mit Mock | offen |
| 03 | Docker-Image (L4T-Base / x86 für CI), non-root, Healthcheck | Health=healthy | offen |
| 04 | A/B-Update mit Auto-Rollback bei Healthcheck-Fehler | Demo: kaputtes Update → Rollback | offen |
| 05 | MQTT-Heartbeat/Telemetrie (Mosquitto, retained Status) | `mosquitto_sub` zeigt Heartbeat | offen |
| 06 | Fleet-Rollout per Ansible (Simulation mit Containern) | Rollout + Rollback auf 3 Nodes | offen |
| 07 | Prometheus-Exporter + Grafana-Dashboard | Screenshot + Dashboard-JSON | offen |
| 08 | CI: shellcheck, bats auf GitHub Actions (hadolint ab Baustein 03/Dockerfile) | Badge grün | CI eingerichtet (ab Baustein 01) |

Jeder Baustein liegt in `tasks/NN-name/` mit eigenem README: Problem, Lösung, Test, Grenzen.

## Limitations
Baustein 01 ist umgesetzt und lokal (x86/systemd) getestet; der Test auf echter Hardware (Jetson Orin) steht bei allen Hardware-Bausteine noch aus. CI läuft auf x86.

---
🇬🇧 *Edge AI operations as small, tested tasks: watchdog, healthchecks, A/B updates with rollback, MQTT telemetry, fleet rollout, monitoring, CI. Work in progress.*
