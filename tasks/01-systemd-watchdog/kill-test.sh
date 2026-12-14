#!/usr/bin/env bash
# Kill-Test (DoD Aufgabe 01): Prozess einfrieren -> WatchdogSec laeuft ab ->
# systemd startet den Dienst neu. Erwartung: Neustart < 10 s.
#
# Voraussetzung: edge-dummy.service installiert und aktiv (siehe README).
# Passwordless sudo wird gebraucht (Signale an Prozess eines anderen Users),
# das prueft der Preflight unten — ohne sudo -n wuerde der Test sonst
# mitten im eingefrorenen Zustand scheitern.
# Aufruf: ./kill-test.sh [unit-name]   (Default: edge-dummy)
# Exit-Codes: 0 = OK, 1 = Preflight/Guard, 2 = nicht aktiv,
#             3 = kein Neustart im Zeitfenster, 4 = Budget ueberschritten
set -euo pipefail

UNIT="${1:-edge-dummy}"
BUDGET_S="${WATCHDOG_BUDGET_S:-10}"

# Guard gegen Options-Injection ueber das Argument (UNIT beginnt mit "-").
if [[ "$UNIT" == -* ]]; then
    echo "FEHLER: ungueltiger Unit-Name: $UNIT" >&2
    exit 1
fi
if ! sudo -n true 2>/dev/null; then
    echo "FEHLER: passwortloses sudo erforderlich (sudo -n true fehlgeschlagen)" >&2
    exit 1
fi

# Cleanup-Trap: was auch passiert (Ctrl+C, Fehler in der Poll-Schleife),
# ein per SIGSTOP eingefrorener Prozess wird immer wieder fortgesetzt.
OLD_PID=""
cleanup() {
    if [[ -n "${OLD_PID}" ]] && sudo -n kill -0 "${OLD_PID}" 2>/dev/null; then
        sudo -n kill -CONT "${OLD_PID}" 2>/dev/null || true
    fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# MainPID von systemd erfragen (nicht annehmen): nach einem Neustart
# traegt der Dienst eine neue PID, genau die vergleichen wir unten.
main_pid() {
    systemctl show "$UNIT" -p MainPID --value
}

if [[ "$(systemctl is-active "$UNIT")" != "active" ]]; then
    echo "FEHLER: $UNIT ist nicht aktiv" >&2
    exit 2
fi

OLD_PID="$(main_pid)"
START_S="$(date +%s)"
echo "Friere PID $OLD_PID ein (SIGSTOP) ..."
# SIGSTOP statt SIGKILL: der Prozess lebt noch, kann aber kein WATCHDOG=1
# mehr senden — exakt der Fehlerfall, den der Watchdog erkennen muss.
sudo kill -STOP "$OLD_PID"

# Polling-Fenster = Budget: kommt der Neustart nicht im Budget, ist das
# Ergebnis ohnehin ein Fail (Exit 3) — laenger zu warten aendert nichts.
NEW_PID="$OLD_PID"
for _ in $(seq 1 "${BUDGET_S}"); do
    sleep 1
    if [[ "$(systemctl is-active "$UNIT" || true)" == "active" ]]; then
        NEW_PID="$(main_pid)"
        [[ "$NEW_PID" != "$OLD_PID" && "$NEW_PID" != "0" ]] && break
    fi
done

# date +%s hat 1s-Granularitaet: ELAPSED_S ist die abgerundete Dauer.
# Fuer das strikte "< Budget" ist ">= Budget" damit korrekt
# (floor(t) >= 10 gdw. t >= 10) — Subsekunden-Praezision braucht es bei
# WatchdogSec=5s + RestartSec=1s (Erwartung ~6s) nicht.
ELAPSED_S=$(( $(date +%s) - START_S ))
echo "alt PID=$OLD_PID neu PID=$NEW_PID nach ${ELAPSED_S}s"

if [[ "$NEW_PID" == "$OLD_PID" || "$NEW_PID" == "0" ]]; then
    echo "FEHLER: kein Neustart innerhalb von ${BUDGET_S}s" >&2
    # Kein explizites SIGCONT noetig: der EXIT-Trap oben setzt den
    # eingefrorenen Prozess beim Beenden automatisch fort.
    exit 3
fi

echo "--- Journal (letzte 30 Zeilen) ---"
journalctl -u "$UNIT" -n 30 --no-pager || true

if (( ELAPSED_S >= BUDGET_S )); then
    echo "FEHLER: Neustart ${ELAPSED_S}s >= Budget ${BUDGET_S}s" >&2
    exit 4
fi
# Erfolg: Trap entschaerfen — der alte Prozess ist tot, ein neuer Dienst
# laeuft; cleanup darf ihn nicht mehr beruehren.
trap - EXIT INT TERM
echo "OK: Neustart in ${ELAPSED_S}s < ${BUDGET_S}s (WatchdogSec=5s + RestartSec=1s)"
