#!/usr/bin/env bats
# A/B-Deploy-Tests mit Demo-Layout im Temp-Verzeichnis (kein systemd nötig).

DEPLOY="${BATS_TEST_DIRNAME}/../deploy.sh"
REAL_APP="${BATS_TEST_DIRNAME}/../../systemd-watchdog/dummy_inference.py"

setup() {
    TMP="$(mktemp -d)"
    ROOT="${TMP}/root"
    mkdir -p "${ROOT}/slots/a" "${ROOT}/slots/b" "${TMP}/release-good" "${TMP}/release-bad"
    # Slot A: laufendes gutes Release
    cp "${REAL_APP}" "${ROOT}/slots/a/dummy_inference.py"
    ln -s slots/a "${ROOT}/current"
    # Neues gutes Release / kaputtes Release (App crasht sofort)
    cp "${REAL_APP}" "${TMP}/release-good/dummy_inference.py"
    printf 'raise RuntimeError("kaputtes Release")\n' > "${TMP}/release-bad/dummy_inference.py"
}

teardown() {
    if [[ -n "${TMP:-}" && "${TMP}" == /tmp/* && -d "${TMP}" ]]; then
        rm -rf "${TMP}"
    fi
}

run_deploy() {
    run env APP_ROOT="${ROOT}" HEALTH_TIMEOUT_S=5 bash "${DEPLOY}" "$1"
}

current_slot() {
    basename "$(readlink "${ROOT}/current")"
}

@test "good deploy switches symlink to inactive slot and records previous" {
    run_deploy "${TMP}/release-good"
    [[ $status -eq 0 ]]
    [[ "$(current_slot)" == "b" ]]
    [[ "$(cat "${ROOT}/.previous")" == "a" ]]
}

@test "bad deploy rolls back to the previously running slot" {
    run_deploy "${TMP}/release-good"
    [[ $status -eq 0 ]]
    run_deploy "${TMP}/release-bad"
    [[ $status -eq 3 ]]
    [[ "$(current_slot)" == "b" ]]
}

@test "release without app aborts before switching" {
    mkdir -p "${TMP}/empty"
    run_deploy "${TMP}/empty"
    [[ $status -eq 2 ]]
    [[ "$(current_slot)" == "a" ]]
}

@test "failing restart hook rolls back to previous slot" {
    run env APP_ROOT="${ROOT}" HEALTH_TIMEOUT_S=5 RESTART_SCRIPT=/bin/false \
        bash "${DEPLOY}" "${TMP}/release-good"
    [[ $status -eq 3 ]]
    [[ "$(current_slot)" == "a" ]]
}

@test "dry-run does not switch the symlink" {
    run env APP_ROOT="${ROOT}" DRY_RUN=1 bash "${DEPLOY}" "${TMP}/release-good"
    [[ $status -eq 0 ]]
    [[ "$(current_slot)" == "a" ]]
}

@test "bad first deploy without previous slot removes current link" {
    rm "${ROOT}/current"
    run_deploy "${TMP}/release-bad"
    [[ $status -eq 3 ]]
    [[ ! -L "${ROOT}/current" ]]
}
