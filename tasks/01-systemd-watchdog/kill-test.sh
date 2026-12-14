#!/usr/bin/env bash
# Kill-Test (DoD Aufgabe 01): Prozess einfrieren -> WatchdogSec laeuft ab ->
# systemd startet den Dienst neu. Erwartung: Neustart < 10 s.
#
# Voraussetzung: edge-dummy.service installiert und aktiv (siehe README).
# Aufruf: ./kill-test.sh [unit-name]   (Default: edge-dummy)
set -euo pipefail

UNIT="${1:-edge-dummy}"
BUDGET_S="${WATCHDOG_BUDGET_S:-10}"

# MainPID von systemd erfragen (nicht annehmen): nach einem Neustart
# traegt der Dienst eine neue PID, genau die vergleichen wir unten.
main_pid() {
    systemctl show "$UNIT" -p MainPID --value
}

if [[ "$(systemctl is-active "$UNIT")" != "active" ]]; then
    echo "FEHLER: $UNIT ist nicht aktiv" >&2
    exit 1
fi

OLD_PID="$(main_pid)"
START_S="$(date +%s)"
echo "Friere PID $OLD_PID ein (SIGSTOP) ..."
# SIGSTOP statt SIGKILL: der Prozess lebt noch, kann aber kein WATCHDOG=1
# mehr senden — exakt der Fehlerfall, den der Watchdog erkennen muss.
sudo kill -STOP "$OLD_PID"

# Bis zu 30 s auf eine neue PID warten (WatchdogSec 5 s + RestartSec 1 s).
NEW_PID="$OLD_PID"
for _ in $(seq 1 30); do
    sleep 1
    if [[ "$(systemctl is-active "$UNIT" || true)" == "active" ]]; then
        NEW_PID="$(main_pid)"
        [[ "$NEW_PID" != "$OLD_PID" && "$NEW_PID" != "0" ]] && break
    fi
done

ELAPSED_S=$(( $(date +%s) - START_S ))
echo "alt PID=$OLD_PID neu PID=$NEW_PID nach ${ELAPSED_S}s"

if [[ "$NEW_PID" == "$OLD_PID" || "$NEW_PID" == "0" ]]; then
    echo "FEHLER: kein Neustart innerhalb von 30s" >&2
    # Eingefrorenen Prozess wieder laufen lassen, statt einen gestoppten
    # Dienst zurueckzulassen.
    sudo kill -CONT "$OLD_PID" 2>/dev/null || true
    exit 1
fi

echo "--- Journal (letzte 30 Zeilen) ---"
journalctl -u "$UNIT" -n 30 --no-pager || true

if (( ELAPSED_S >= BUDGET_S )); then
    echo "FEHLER: Neustart ${ELAPSED_S}s >= Budget ${BUDGET_S}s" >&2
    exit 1
fi
echo "OK: Neustart in ${ELAPSED_S}s < ${BUDGET_S}s (WatchdogSec=5s + RestartSec=1s)"
