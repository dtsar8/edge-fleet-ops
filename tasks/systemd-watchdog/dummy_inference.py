#!/usr/bin/env python3
"""Dummy-Inferenz-App mit systemd-Watchdog (sd_notify).

Zweck: Nachweis des Musters "Type=notify + WatchdogSec", ohne echte
Modell-Laufzeit. Die App sendet READY=1 nach der Initialisierung und
periodisch WATCHDOG=1 an den Socket aus $NOTIFY_SOCKET.

Ohne systemd (kein NOTIFY_SOCKET) läuft sie als normales Konsolenprogramm
weiter und loggt nur — so ist sie lokal und in CI testbar.

Test-Haken: --hang-after N friert nach N Ticks ein (kein Ping mehr),
simuliert einen Hänger für den Kill-Test.
"""

import argparse
import os
import signal
import socket
import sys
import threading
import time

# stop_event: sauberes Beenden gewuenscht (SIGTERM/SIGINT). Der Signal-
# Handler setzt nur dieses Flag; die Hauptschleife reagiert darauf.
stop_event = threading.Event()
# Fehler-Zähler für sd_notify: Ausfälle sichtbar machen, statt jeden zu loggen.
_notify_failures = [0]


def log(msg: str) -> None:
    print(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {msg}", flush=True)


def sd_notify(msg: str) -> bool:
    """Nachricht an systemd senden (sd_notify-Protokoll, Datagramm).

    systemd uebergibt die Adresse des Benachrichtigungs-Sockets über die
    Umgebungsvariable NOTIFY_SOCKET. Ist sie nicht gesetzt, läuft die App
    ohne Supervisor weiter (lokale Entwicklung/CI) — deshalb kein Fehler,
    nur ein Rueckgabewert False.
    """
    addr = os.environ.get("NOTIFY_SOCKET")
    if not addr:
        return False
    if addr.startswith("@"):  # abstrakter Socket (Linux, kein Dateieintrag)
        addr = "\0" + addr[1:]
    try:
        # Datagramm statt verbundenem Socket: je Nachricht ein sendto,
        # kein Handshake nötig — so macht es auch libsystemd sd_notify().
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            sock.sendto(msg.encode(), addr)
        return True
    except OSError as exc:
        # Notify-Ausfall darf die App nicht killen, aber auch nicht unsichtbar
        # bleiben: ersten Fehler und dann jeden 10. loggen (kein Log-Spam).
        _notify_failures[0] += 1
        if _notify_failures[0] == 1 or _notify_failures[0] % 10 == 0:
            log(f"sd_notify fehlgeschlagen ({_notify_failures[0]}x): {exc}")
        return False


def touch_heartbeat() -> None:
    """Heartbeat-Datei fortschreiben, wenn HEARTBEAT_FILE gesetzt ist.

    Externe Healthchecks (Docker HEALTHCHECK, Monitoring) prüfen damit
    die Frische der Datei, statt den Prozess selbst zu kennen. Ohne
    die Variable passiert nichts (lokaler Lauf ohne Supervisor).
    """
    path = os.environ.get("HEARTBEAT_FILE")
    if not path:
        return
    try:
        fd = os.open(path, os.O_CREAT | os.O_WRONLY | os.O_APPEND)
        os.close(fd)
        os.utime(path, None)
    except OSError as exc:
        log(f"Heartbeat-Schreiben fehlgeschlagen: {exc}")


def watchdog_interval() -> float:
    """Ping-Intervall = halbes WatchdogSec (von systemd gesetzt).

    Bei Type=notify setzt systemd die Variable WATCHDOG_USEC automatisch
    (WatchdogSec in Mikrosekunden). Ping im halben Intervall lassen
    Toleranz für Jitter/Lastspitzen, statt erst an der Deadline zu pingen.
    """
    usec = os.environ.get("WATCHDOG_USEC")
    if usec:
        try:
            return max(int(usec) / 1_000_000 / 2, 0.2)
        except ValueError:
            pass
    return 2.0


def wait_tick(seconds: float) -> None:
    """Interruptibel warten: in 0.1s-Schritten auf stop_event pruefen.

    So reagiert SIGTERM sofort, statt erst das volle Intervall abzuwarten.
    Der Watchdog-Ping selbst wird NICHT hier gesendet, sondern in der
    Hauptschleife nach jedem erfolgreichen Tick — haengt die Inferenz,
    bleibt der Ping aus und systemd startet den Dienst neu.
    """
    deadline = time.monotonic() + seconds
    while not stop_event.is_set():
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        stop_event.wait(min(remaining, 0.1))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interval", type=float, default=1.0,
                        help="Simulierte Inferenzdauer pro Tick (s)")
    parser.add_argument("--hang-after", type=int, default=-1,
                        help="Nach N Ticks aufhaengen (Kill-Test), -1 = nie")
    args = parser.parse_args()

    def _signal_handler(signum, _frame):
        # Im Signal-Handler NUR das Flag setzen: kein print()/Log (nicht
        # async-signal-sicher) und keine Logik darin. Die Hauptschleife
        # bemerkt das Flag und beendet kontrolliert.
        stop_event.set()

    signal.signal(signal.SIGTERM, _signal_handler)
    signal.signal(signal.SIGINT, _signal_handler)

    # READY=1: Initialisierung fertig. Bei Type=notify wartet systemd bis
    # hierher (sonst Timeout) und betrachtet den Dienst erst dann als aktiv.
    sd_notify("READY=1")
    log(f"dummy-inference gestartet (pid={os.getpid()}, "
        f"watchdog-ping alle {watchdog_interval():.1f}s)")

    # Ping-Zeitpunkt in der Hauptschleife fuehren (s. wait_tick-Docstring).
    # Voraussetzung: --interval muss deutlich unter WatchdogSec liegen,
    # sonst kommt der Ping auch im gesunden Betrieb zu spaet.
    ping_interval = watchdog_interval()
    last_ping = time.monotonic()
    tick = 0
    while not stop_event.is_set():
        tick += 1
        log(f"inference tick={tick}")  # hier läge die echte Inferenz
        touch_heartbeat()
        # Test-Haken: ab jetzt hängt die App sichtbar (kein Ping mehr),
        # obwohl der Prozess lebt — exakt der Fall für den Watchdog.
        if args.hang_after >= 0 and tick > args.hang_after:
            log("SIMULIERTER HÄNGER: keine Pings mehr (Kill-Test)")
            while not stop_event.is_set():
                stop_event.wait(0.5)
            break
        # Ping erst NACH erfolgreichem Tick und nur wenn fällig.
        now = time.monotonic()
        if now - last_ping >= ping_interval:
            sd_notify("WATCHDOG=1")
            last_ping = now
        wait_tick(args.interval)

    # STOPPING=1 informiert systemd über das kontrollierte Beenden,
    # bevor der Prozess mit Code 0 aussteigt.
    sd_notify("STOPPING=1")
    log("dummy-inference beendet")
    return 0


if __name__ == "__main__":
    sys.exit(main())
