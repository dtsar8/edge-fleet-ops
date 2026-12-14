#!/usr/bin/env bats
# Statische Pruefung der Unit-Datei (DoD-relevante Direktiven).

SERVICE_FILE="${BATS_TEST_DIRNAME}/../edge-dummy.service"

@test "service uses Type=notify" {
    grep -qx "Type=notify" "$SERVICE_FILE"
}

@test "service has WatchdogSec below 10s restart budget" {
    grep -qE "^WatchdogSec=[1-9]s$" "$SERVICE_FILE"
}

@test "service restarts on failure" {
    grep -qx "Restart=on-failure" "$SERVICE_FILE"
    grep -qE "^RestartSec=[0-9]+s?$" "$SERVICE_FILE"
}

@test "service runs as dedicated user, not root" {
    grep -qE "^User=[a-z_][a-z0-9_-]*$" "$SERVICE_FILE"
    ! grep -qx "User=root" "$SERVICE_FILE"
}
