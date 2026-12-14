#!/usr/bin/env python3
"""Prometheus-Exporter fuer die Dummy-Inferenz-App.

Liest die Heartbeat-Datei der App (HEARTBEAT_FILE, vom Watchdog-/Healthcheck-
Baustein bekannt) und stellt sie als Metriken bereit:

  edge_heartbeat_present        1 wenn die Datei existiert, sonst 0
  edge_heartbeat_age_seconds    Alter der Datei (-1 wenn fehlend)
  edge_exporter_uptime_seconds  Laufzeit dieses Exporters
  edge_build_info               Komponente + Version (Info-Metrik)

Die App selbst bleibt unveraendert: der Exporter ist ein reiner Leser
der Heartbeat-Datei und braucht keine Kenntnis der Inferenz im Inneren.
"""

import argparse
import os
import signal
import sys
import threading
import time

from prometheus_client import Gauge, Info, start_http_server

HEARTBEAT_PRESENT = Gauge(
    "edge_heartbeat_present",
    "1 wenn die Heartbeat-Datei existiert, sonst 0",
)
HEARTBEAT_AGE = Gauge(
    "edge_heartbeat_age_seconds",
    "Alter der Heartbeat-Datei in Sekunden (-1 wenn fehlend)",
)
EXPORTER_UPTIME = Gauge(
    "edge_exporter_uptime_seconds",
    "Laufzeit des Exporters in Sekunden",
)
BUILD_INFO = Info("edge_build", "Build-/Komponenten-Information")
BUILD_INFO.info({"component": "dummy-inference", "version": "0.1.0"})

stop_event = threading.Event()


def heartbeat_metrics(path: str, now: float | None = None) -> tuple[int, float]:
    """(present, age_s) aus dem Dateizustand lesen — reine Logik, testbar."""
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return 0, -1.0
    return 1, max((now if now is not None else time.time()) - mtime, 0.0)


def update_loop(heartbeat_file: str, interval: float, started: float) -> None:
    while not stop_event.is_set():
        present, age = heartbeat_metrics(heartbeat_file)
        HEARTBEAT_PRESENT.set(present)
        HEARTBEAT_AGE.set(age)
        EXPORTER_UPTIME.set(time.monotonic() - started)
        stop_event.wait(interval)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--addr", default=os.environ.get("EXPORTER_ADDR", "0.0.0.0"),
                        help="Bind-Adresse (Default 0.0.0.0, Env EXPORTER_ADDR)")
    parser.add_argument("--port", type=int,
                        default=int(os.environ.get("EXPORTER_PORT", "8000")),
                        help="Port (Default 8000, Env EXPORTER_PORT)")
    parser.add_argument("--heartbeat-file",
                        default=os.environ.get("HEARTBEAT_FILE", "heartbeat"),
                        help="Pfad zur Heartbeat-Datei (Env HEARTBEAT_FILE)")
    parser.add_argument("--interval", type=float, default=5.0,
                        help="Aktualisierungsintervall in Sekunden (Default 5)")
    args = parser.parse_args()

    # Wie in den anderen Bausteinen: Handler setzt nur das Flag.
    def _handler(signum, _frame):
        stop_event.set()

    signal.signal(signal.SIGTERM, _handler)
    signal.signal(signal.SIGINT, _handler)

    started = time.monotonic()
    # prometheus_client >= 0.21: Rueckgabe ist (httpd, thread)
    httpd, _thread = start_http_server(args.port, addr=args.addr)
    print(f"exporter laeuft auf {args.addr}:{args.port} "
          f"(heartbeat={args.heartbeat_file})", flush=True)
    try:
        update_loop(args.heartbeat_file, args.interval, started)
    finally:
        httpd.shutdown()
    print("exporter beendet", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
