# edge-fleet-ops

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![CI](https://github.com/dtsar8/edge-fleet-ops/actions/workflows/ci.yml/badge.svg)](https://github.com/dtsar8/edge-fleet-ops/actions/workflows/ci.yml)

**Status: im Aufbau** — jeder Baustein als Issue → Branch → PR → Review → Merge → Tag.

Betrieb von KI-Anwendungen auf Edge-Geräten (NVIDIA Jetson, x86 für CI) als Sammlung kleiner, testbarer Bausteine.
Generische, eigene Lösungen — kein Firmencode.
Der operative Teil ist Bash/systemd (Watchdog-, Healthcheck-, Deploy- und Rollout-Skripte); Python wird nur für die Dummy-Inferenz-App, den Prometheus-Exporter und Testhelfer (MQTT-Heartbeat) eingesetzt — deshalb zeigt GitHub „Python" als Hauptsprache.

## Bausteine

| # | Baustein | Definition of Done | Status |
|---|---|---|---|
| 01 | `systemd`-Service + Watchdog (`WatchdogSec`, `sd_notify`) für Dummy-Inferenz-App | Kill-Test: Neustart < 10 s, Log-Nachweis | umgesetzt (x86 lokal getestet, Gerät-Test offen) |
| 02 | Healthcheck + Kamera-/Device-Recovery (`/dev/video*` fehlt → Reset) | bats-Test mit Mock | umgesetzt (Mock-Test, Gerät-Test offen) |
| 03 | Docker-Image (L4T-Base / x86 für CI), non-root, Healthcheck | Health=healthy | umgesetzt (CI-Build; L4T/arm64 offen) |
| 04 | A/B-Update mit Auto-Rollback bei Healthcheck-Fehler | Demo: kaputtes Update → Rollback | umgesetzt (Demo-Modus, Gerät-Test offen) |
| 05 | MQTT-Heartbeat/Telemetrie (Mosquitto, retained Status) | `mosquitto_sub` zeigt Heartbeat | umgesetzt (CI-Mosquitto; Gerät/TLS offen) |
| 06 | Fleet-Rollout per Ansible (Simulation lokal, SSH-Inventar für Geräte) | Rollout + Rollback auf 3 Nodes | umgesetzt (lokale Simulation, Gerät offen) |
| 07 | Prometheus-Exporter + Grafana-Dashboard | Screenshot + Dashboard-JSON | umgesetzt (Screenshot aus lokalem Stack; Gerät offen) |
| 08 | CI: shellcheck, bats, hadolint auf GitHub Actions | Badge grün | CI eingerichtet (ab dem Watchdog-Baustein) |

Jeder Baustein liegt in `tasks/<name>/` mit eigenem README: Problem, Lösung, Test, Grenzen.

## Limitations
Der Watchdog-Baustein ist umgesetzt und lokal (x86/systemd) getestet; der Test auf echter Hardware (Jetson Orin) steht bei den übrigen Hardware-Bausteinen noch aus. CI läuft auf x86.

---
🇬🇧 *Edge AI operations as small, tested building blocks: watchdog, healthchecks, A/B updates with rollback, MQTT telemetry, fleet rollout, monitoring, CI. Work in progress.*
