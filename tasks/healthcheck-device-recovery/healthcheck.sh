#!/usr/bin/env bash
# Healthcheck fuer Docker HEALTHCHECK, systemd oder manuelle Pruefung.
#
# Geprueft wird nur, was konfiguriert ist:
#   HEARTBEAT_FILE gesetzt   -> Datei existiert und ist frisch
#                               (Alter <= HEARTBEAT_MAX_AGE_S, Default 30)
#   REQUIRE_DEVICE=1         -> DEVICE (Default /dev/video0) existiert
#
# Exit 0 = gesund, Exit 1 = ungesund (mit Grund auf stderr).
set -euo pipefail

HEARTBEAT_FILE="${HEARTBEAT_FILE:-}"
MAX_AGE_S="${HEARTBEAT_MAX_AGE_S:-30}"
DEVICE="${DEVICE:-/dev/video0}"
REQUIRE_DEVICE="${REQUIRE_DEVICE:-0}"

fail() {
    echo "UNHEALTHY: $*" >&2
    exit 1
}

if [[ -n "${HEARTBEAT_FILE}" ]]; then
    [[ -f "${HEARTBEAT_FILE}" ]] || fail "Heartbeat-Datei fehlt: ${HEARTBEAT_FILE}"
    age_s=$(( $(date +%s) - $(stat -c %Y "${HEARTBEAT_FILE}") ))
    (( age_s <= MAX_AGE_S )) || fail "Heartbeat veraltet (${age_s}s > ${MAX_AGE_S}s)"
fi

if [[ "${REQUIRE_DEVICE}" == "1" ]]; then
    [[ -e "${DEVICE}" ]] || fail "Gerät fehlt: ${DEVICE}"
fi

echo "OK (heartbeat-age=${age_s:-n/a}s, device=${DEVICE})"
