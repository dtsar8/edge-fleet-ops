#!/usr/bin/env python3
"""Dummy-Inferenz-App mit systemd-Watchdog (sd_notify).

Zweck: Nachweis des Musters "Type=notify + WatchdogSec", ohne echte
Modell-Laufzeit. Die App sendet READY=1 nach der Initialisierung und
periodisch WATCHDOG=1 an den Socket aus $NOTIFY_SOCKET.

Ohne systemd (kein NOTIFY_SOCKET) laeuft sie als normales Konsolenprogramm
weiter und loggt nur — so ist sie lokal und in CI testbar.

Test-Haken: --hang-after N friert nach N Ticks ein (kein Ping mehr),
simuliert einen Haenger fuer den Kill-Test.
"""

import argparse
import os
import signal
import socket
import sys
import threading
import time

# Zwei globale Schalter, weil Haupt- und Watchdog-Thread kommunizieren muessen:
# - stop_event: sauberes Beenden gewuenscht (SIGTERM/SIGINT)
# - hang_event: simulierter Haenger (Kill-Test) — auch der Watchdog-Thread
#   stellt dann die Pings ein, genau wie bei einem echten Freeze des Prozesses.
stop_event = threading.Event()
hang_event = threading.Event()


def log(msg: str) -> None:
    print(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {msg}", flush=True)


def sd_notify(msg: str) -> bool:
    """Nachricht an systemd senden (sd_notify-Protokoll, Datagramm).

    systemd uebergibt die Adresse des Benachrichtigungs-Sockets ueber die
    Umgebungsvariable NOTIFY_SOCKET. Ist sie nicht gesetzt, laeuft die App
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
        # kein Handshake noetig — so macht es auch libsystemd sd_notify().
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            sock.sendto(msg.encode(), addr)
        return True
    except OSError as exc:
        # Notify-Ausfall darf die App nicht killen: nur loggen und weiter.
        log(f"sd_notify fehlgeschlagen: {exc}")
        return False


def watchdog_interval() -> float:
    """Ping-Intervall = halbes WatchdogSec (von systemd gesetzt).

    Bei Type=notify setzt systemd die Variable WATCHDOG_USEC automatisch
    (WatchdogSec in Mikrosekunden). Ping im halben Intervall lassen
    Toleranz fuer Jitter/Lastspitzen, statt erst an der Deadline zu pingen.
    """
    usec = os.environ.get("WATCHDOG_USEC")
    if usec:
        try:
            return max(int(usec) / 1_000_000 / 2, 0.2)
        except ValueError:
            pass
    return 2.0


def watchdog_thread() -> None:
    # Eigener Thread, damit der Ping unabhaengig vom Inferenz-Takt laeuft.
    # stop_event.wait() statt time.sleep(): beim Beenden wacht der Thread
    # sofort auf, statt das Intervall auszusitzen.
    interval = watchdog_interval()
    while not stop_event.is_set() and not hang_event.is_set():
        stop_event.wait(interval)
        if stop_event.is_set() or hang_event.is_set():
            break
        sd_notify("WATCHDOG=1")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interval", type=float, default=1.0,
                        help="Simulierte Inferenzdauer pro Tick (s)")
    parser.add_argument("--hang-after", type=int, default=-1,
                        help="Nach N Ticks aufhaengen (Kill-Test), -1 = nie")
    args = parser.parse_args()

    def _signal_handler(signum, _frame):
        # Im Signal-Handler nur das Flag setzen (keine Logik/IO darin) —
        # die Hauptschleife bemerkt es und beendet kontrolliert.
        log(f"Signal {signum} empfangen, beende sauber")
        stop_event.set()

    signal.signal(signal.SIGTERM, _signal_handler)
    signal.signal(signal.SIGINT, _signal_handler)

    # READY=1: Initialisierung fertig. Bei Type=notify wartet systemd bis
    # hierher (sonst Timeout) und betrachtet den Dienst erst dann als aktiv.
    sd_notify("READY=1")
    log(f"dummy-inference gestartet (pid={os.getpid()}, "
        f"watchdog-ping alle {watchdog_interval():.1f}s)")

    watchdog = threading.Thread(target=watchdog_thread, daemon=True)
    watchdog.start()

    tick = 0
    while not stop_event.is_set():
        tick += 1
        log(f"inference tick={tick}")  # hier laege die echte Inferenz
        # Test-Haken: ab jetzt haengt die App sichtbar (kein Ping mehr),
        # obwohl der Prozess lebt — exakt der Fall fuer den Watchdog.
        if args.hang_after >= 0 and tick > args.hang_after:
            log("SIMULIERTER HAENGER: keine Pings mehr (Kill-Test)")
            hang_event.set()
            while not stop_event.is_set():
                time.sleep(0.5)
            break
        # Interruptibles Warten statt sleep(): SIGTERM beendet sofort,
        # statt erst das ganze Trainings-/Inferenz-Intervall abzuwarten.
        stop_event.wait(args.interval)

    # STOPPING=1 informiert systemd ueber das kontrollierte Beenden,
    # bevor der Prozess mit Code 0 aussteigt.
    sd_notify("STOPPING=1")
    log("dummy-inference beendet")
    return 0


if __name__ == "__main__":
    sys.exit(main())
