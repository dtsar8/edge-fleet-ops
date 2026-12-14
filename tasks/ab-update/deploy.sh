#!/usr/bin/env bash
# A/B-Update mit Auto-Rollback fuer die Dummy-Inferenz-App.
#
# Prinzip (klassisch vom Edge-Deployment):
#   APP_ROOT/
#     slots/a/        Release Slot A
#     slots/b/        Release Slot B
#     current -> slots/<aktiv>     (Symlink, atomar gewechselt)
#     .previous                    (voriger Slot, fuer Rollback)
#     heartbeat                    (Heartbeat der laufenden App)
#
# Ablauf: neues Release in den INAKTIVEN Slot kopieren, Symlink atomar
# umschalten (rename), App per Healthcheck pruefen. Schlaegt der Check
# fehl, wird der Symlink auf den vorherigen Slot zurueckgestellt.
#
# Aufruf: deploy.sh <release-verzeichnis>
# Umgebung:
#   APP_ROOT            Wurzel mit slots/ + current   (Pflicht)
#   RESTART_SCRIPT      optional: ausfuehrbares Skript, das den Dienst
#                       (z. B. systemd) nach einem Slot-Wechsel neu startet.
#                       Ohne RESTART_SCRIPT startet deploy.sh die App nur
#                       zum Healthcheck selbst (Demo-Modus) und beendet sie danach.
#   HEALTH_TIMEOUT_S    Wartezeit auf gesunden Healthcheck (Default: 10)
#   HEALTHCHECK_SCRIPT  Pfad zu healthcheck.sh (Default: s. u.)
#
# Exit-Codes: 0 = OK, 1 = Guard/Usage, 2 = ungueltiges Release,
#             3 = ungesund -> Rollback erfolgt
set -euo pipefail

RELEASE_SRC="${1:-}"
APP_ROOT="${APP_ROOT:-}"
HEALTH_TIMEOUT_S="${HEALTH_TIMEOUT_S:-10}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HEALTHCHECK_SCRIPT="${HEALTHCHECK_SCRIPT:-${SCRIPT_DIR}/../healthcheck-device-recovery/healthcheck.sh}"

log() {
    echo "[$(date '+%Y-%m-%dT%H:%M:%S')] $*"
}

TEST_PID=""
# shellcheck disable=SC2317,SC2329 # cleanup wird ausschliesslich per EXIT-Trap aufgerufen
cleanup() {
    # Demo-Modus: von uns gestartete App nie laufen lassen.
    if [[ -n "${TEST_PID}" ]] && kill -0 "${TEST_PID}" 2>/dev/null; then
        kill "${TEST_PID}" 2>/dev/null || true
        wait "${TEST_PID}" 2>/dev/null || true
    fi
}
trap cleanup EXIT

die() {
    echo "FEHLER: $*" >&2
    exit 1
}

# Atomares Umschalten des current-Symlinks auf einen Slot.
switch_link() {
    local slot="$1"
    local tmp_link="${APP_ROOT}/.current.tmp.$$"
    # Stale tmp-Link aus einem abgebrochenen Vorlauf entsorgen.
    rm -f "${tmp_link}"
    ln -s "slots/${slot}" "${tmp_link}"
    mv -Tf "${tmp_link}" "${APP_ROOT}/current"
}

# Auf den vorherigen Slot zurueckschalten (bzw. Link entfernen, wenn es
# keinen vorherigen Slot gab). Neustart-Hook ist hier Best-Effort.
rollback_to_previous() {
    if [[ -n "${previous_slot}" ]]; then
        switch_link "${previous_slot}"
        if ! run_restart_hook; then
            log "Warnung: Neustart im Rollback fehlgeschlagen — Dienst manuell prüfen (systemctl status)" >&2
        fi
        log "ROLLBACK: current -> slots/${previous_slot} wiederhergestellt" >&2
    else
        rm -f "${APP_ROOT}/current"
        log "ROLLBACK: kein vorheriger Slot — current entfernt" >&2
    fi
}

[[ -n "${RELEASE_SRC}" ]] || die "Usage: deploy.sh <release-verzeichnis>"
# APP_ROOT muss absolut und nicht "/" sein — wir loeschen darunter Slot-Ordner.
[[ "${APP_ROOT}" == /* && "${APP_ROOT}" != "/" && -d "${APP_ROOT}/slots" ]] \
    || die "APP_ROOT fehlt/ungueltig (absolut, mit slots/): ${APP_ROOT}"
[[ -f "${RELEASE_SRC}/dummy_inference.py" ]] || {
    echo "FEHLER: Release ohne dummy_inference.py: ${RELEASE_SRC}" >&2
    exit 2
}
[[ "${HEALTH_TIMEOUT_S}" =~ ^[0-9]+$ ]] || die "HEALTH_TIMEOUT_S muss Zahl sein"
# Restart-Hook VOR jeder Aenderung validieren: nach dem Umschalten ist
# ein fehlendes Skript sonst ein halber Deploy ohne Rollback.
if [[ -n "${RESTART_SCRIPT:-}" && ! -x "${RESTART_SCRIPT}" ]]; then
    die "RESTART_SCRIPT nicht ausführbar: ${RESTART_SCRIPT}"
fi

# Aktiven Slot aus dem Symlink lesen (leer = noch kein Release aktiv).
current_target=""
if [[ -L "${APP_ROOT}/current" ]]; then
    current_target="$(basename "$(readlink "${APP_ROOT}/current")")"
fi
case "${current_target}" in
    a) inactive="b" ;;
    b) inactive="a" ;;
    "") inactive="a" ;;
    *) die "Unbekannter aktiver Slot: ${current_target}" ;;
esac
previous_slot="${current_target}"

log "Deploy: ${RELEASE_SRC} -> Slot ${inactive} (aktiv: ${current_target:-keiner})"

if [[ "${DRY_RUN:-0}" == "1" ]]; then
    log "DRY_RUN: wuerde ${RELEASE_SRC} nach slots/${inactive} kopieren, current umschalten, Healthcheck (Timeout ${HEALTH_TIMEOUT_S}s) ausfuehren"
    exit 0
fi

# Explizite Slot-Whitelist vor dem Loeschen (Defense in Depth).
[[ "${inactive}" == "a" || "${inactive}" == "b" ]] || die "Interner Fehler: ungültiger Slot ${inactive}"
rm -rf "${APP_ROOT}/slots/${inactive}"
mkdir -p "${APP_ROOT}/slots/${inactive}"
cp -r "${RELEASE_SRC}/." "${APP_ROOT}/slots/${inactive}/"

switch_link "${inactive}"
log "Symlink current -> slots/${inactive} umgestellt"

run_restart_hook() {
    # Ausfuehrbarkeit wurde vor jeder Aenderung geprueft (s. o.);
    # ein Fehlschlag hier gibt nonzero zurueck, der Aufrufer rollt dann zurueck.
    if [[ -n "${RESTART_SCRIPT:-}" ]]; then
        log "Starte Dienst über RESTART_SCRIPT: ${RESTART_SCRIPT}"
        "${RESTART_SCRIPT}"
    fi
}

check_healthy() {
    local waited=0
    while (( waited < HEALTH_TIMEOUT_S )); do
        if [[ -n "${TEST_PID}" ]] && ! kill -0 "${TEST_PID}" 2>/dev/null; then
            log "App-Prozess beendet sich sofort (PID ${TEST_PID} tot)"
            return 1
        fi
        if HEARTBEAT_FILE="${APP_ROOT}/heartbeat" REQUIRE_DEVICE=0 \
            bash "${HEALTHCHECK_SCRIPT}" >/dev/null 2>&1; then
            return 0
        fi
        sleep 1
        waited=$(( waited + 1 ))
    done
    return 1
}

if ! run_restart_hook; then
    log "FEHLER: Neustart nach Umschalten fehlgeschlagen" >&2
    rollback_to_previous
    exit 3
fi

# Heartbeat ERST loeschen, wenn der alte Prozess durch den Neustart tot ist:
# ein noch laufender Alt-Prozess wuerde ihn sonst in der Restart-Luecke
# sofort wieder fortschreiben (Stale-Positiv). Im Demo-Modus schreibt die
# gerade gestartete App ihn ab dem ersten Tick neu.
rm -f "${APP_ROOT}/heartbeat"

if [[ -z "${RESTART_SCRIPT:-}" ]]; then
    # Demo-Modus: App selbst aus dem neuen Slot starten.
    HEARTBEAT_FILE="${APP_ROOT}/heartbeat" \
        python3 "${APP_ROOT}/current/dummy_inference.py" --interval 1 \
        >"${APP_ROOT}/app.log" 2>&1 &
    TEST_PID=$!
    log "Demo: App gestartet (PID ${TEST_PID}), prüfe Healthcheck..."
fi

if check_healthy; then
    if [[ -n "${previous_slot}" ]]; then
        printf '%s\n' "${previous_slot}" > "${APP_ROOT}/.previous"
    fi
    log "OK: Slot ${inactive} gesund (vorheriger Slot: ${previous_slot:-keiner})"
    exit 0
fi

# --- Rollback ---
log "FEHLER: Slot ${inactive} nicht gesund innerhalb von ${HEALTH_TIMEOUT_S}s" >&2
rollback_to_previous
exit 3
