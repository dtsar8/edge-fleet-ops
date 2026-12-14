#!/usr/bin/env bats
# Tests mit Mock-Gerät und Mock-Reset-Skript — keine echte Hardware nötig.

HEALTHCHECK="${BATS_TEST_DIRNAME}/../healthcheck.sh"
RECOVERY="${BATS_TEST_DIRNAME}/../device-recovery.sh"

setup() {
    TMP="$(mktemp -d)"
}

teardown() {
    # Nur das eben erzeugte Temp-Verzeichnis unter /tmp löschen.
    if [[ -n "${TMP:-}" && "${TMP}" == /tmp/* && -d "${TMP}" ]]; then
        rm -rf "${TMP}"
    fi
}

make_reset_mock() {
    # Mock-Reset: legt die (fehlende) Geräte-Datei wieder an.
    cat > "${TMP}/reset.sh" <<EOF
#!/usr/bin/env bash
touch "${TMP}/video0"
EOF
    chmod +x "${TMP}/reset.sh"
}

@test "healthcheck passes with fresh heartbeat" {
    touch "${TMP}/heartbeat"
    run env HEARTBEAT_FILE="${TMP}/heartbeat" bash "${HEALTHCHECK}"
    [[ $status -eq 0 ]]
    [[ $output == *"OK"* ]]
}

@test "healthcheck fails with stale heartbeat" {
    touch -d '2 minutes ago' "${TMP}/heartbeat"
    run env HEARTBEAT_FILE="${TMP}/heartbeat" HEARTBEAT_MAX_AGE_S=30 bash "${HEALTHCHECK}"
    [[ $status -eq 1 ]]
    [[ $output == *"UNHEALTHY"* ]]
}

@test "healthcheck fails on missing device only when required" {
    run env DEVICE="${TMP}/video0" REQUIRE_DEVICE=1 bash "${HEALTHCHECK}"
    [[ $status -eq 1 ]]
    run env DEVICE="${TMP}/video0" REQUIRE_DEVICE=0 bash "${HEALTHCHECK}"
    [[ $status -eq 0 ]]
}

@test "recovery recreates missing device via reset script" {
    make_reset_mock
    run env DEVICE="${TMP}/video0" RESET_SCRIPT="${TMP}/reset.sh" \
        RETRY_DELAY_S=0 bash "${RECOVERY}"
    [[ $status -eq 0 ]]
    [[ -e "${TMP}/video0" ]]
}

@test "recovery fails without reset script when device is missing" {
    run env DEVICE="${TMP}/video0" bash "${RECOVERY}"
    [[ $status -eq 1 ]]
}

@test "recovery is a no-op when device exists" {
    touch "${TMP}/video0"
    cat > "${TMP}/reset.sh" <<EOF
#!/usr/bin/env bash
touch "${TMP}/reset-was-called"
EOF
    chmod +x "${TMP}/reset.sh"
    run env DEVICE="${TMP}/video0" RESET_SCRIPT="${TMP}/reset.sh" bash "${RECOVERY}"
    [[ $status -eq 0 ]]
    [[ ! -e "${TMP}/reset-was-called" ]]
}
