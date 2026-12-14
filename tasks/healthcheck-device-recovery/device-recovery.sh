#!/usr/bin/env bash
# Generische Device-Recovery: fehlt das Gerät (z. B. /dev/video* nach einem
# USB-Reset), wird ein operator-seitig bereitgestelltes Reset-Skript
# ausgeführt und geprüft, ob das Gerät danach wieder da ist.
#
# Konfiguration über Umgebung:
#   DEVICE          Pfad zum Gerät       (Default: /dev/video0)
#   RESET_SCRIPT    ausführbares Skript  (Pflicht, wenn Gerät fehlt)
#   MAX_ATTEMPTS    Versuche             (Default: 3)
#   RETRY_DELAY_S   Pause zwischen Versuchen (Default: 2)
#
# Bewusst KEIN eval/Shell-String für den Reset: ausgeführt wird nur die
# eine, vom Administrator hinterlegte Datei — kein Input aus der Umgebung
# wird als Code interpretiert.
#
# Exit 0 = Gerät vorhanden (oder wiederhergestellt), 1 = nicht wiederhergestellt.
set -euo pipefail

DEVICE="${DEVICE:-/dev/video0}"
RESET_SCRIPT="${RESET_SCRIPT:-}"
MAX_ATTEMPTS="${MAX_ATTEMPTS:-3}"
RETRY_DELAY_S="${RETRY_DELAY_S:-2}"

log() {
    echo "[$(date '+%Y-%m-%dT%H:%M:%S')] $*"
}

if [[ -e "${DEVICE}" ]]; then
    log "OK: ${DEVICE} vorhanden"
    exit 0
fi

if [[ -z "${RESET_SCRIPT}" ]]; then
    log "FEHLER: ${DEVICE} fehlt und kein RESET_SCRIPT konfiguriert" >&2
    exit 1
fi
if [[ ! -x "${RESET_SCRIPT}" ]]; then
    log "FEHLER: RESET_SCRIPT nicht ausführbar: ${RESET_SCRIPT}" >&2
    exit 1
fi

# Numerik-Guards: Builds aus Umgebung nie ungeprüft in Schleifen/arithmetik.
[[ "${MAX_ATTEMPTS}" =~ ^[0-9]+$ ]] || { log "FEHLER: MAX_ATTEMPTS ungültig" >&2; exit 1; }

attempt=1
while (( attempt <= MAX_ATTEMPTS )); do
    log "Versuch ${attempt}/${MAX_ATTEMPTS}: starte Reset (${RESET_SCRIPT})"
    if ! "${RESET_SCRIPT}"; then
        log "Warnung: Reset-Skript mit Fehler beendet (Versuch ${attempt})"
    fi
    if [[ -e "${DEVICE}" ]]; then
        log "OK: ${DEVICE} nach Versuch ${attempt} wieder vorhanden"
        exit 0
    fi
    if (( attempt < MAX_ATTEMPTS )); then
        sleep "${RETRY_DELAY_S}"
    fi
    attempt=$(( attempt + 1 ))
done

log "FEHLER: ${DEVICE} nach ${MAX_ATTEMPTS} Versuchen nicht wiederhergestellt" >&2
exit 1
