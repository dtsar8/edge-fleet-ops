#!/usr/bin/env bats
# Fleet-Simulation: 3 Nodes als lokale Verzeichnisse (connection=local).
# Dieselben Playbooks laufen per SSH auf echten Geräten (inventory.example.ini).

DEPLOY="${BATS_TEST_DIRNAME}/../deploy.yml"
ROLLBACK="${BATS_TEST_DIRNAME}/../rollback.yml"
REAL_APP="${BATS_TEST_DIRNAME}/../../systemd-watchdog/dummy_inference.py"

setup() {
    command -v ansible-playbook >/dev/null || skip "ansible-playbook nicht installiert"
    TMP="$(mktemp -d)"
    mkdir -p "${TMP}/release-good" "${TMP}/release-bad"
    cp "${REAL_APP}" "${TMP}/release-good/dummy_inference.py"
    printf 'raise RuntimeError("kaputtes Release")\n' > "${TMP}/release-bad/dummy_inference.py"

    {
        echo "[edge_nodes]"
        for n in 1 2 3; do
            mkdir -p "${TMP}/node${n}/slots/a" "${TMP}/node${n}/slots/b"
            cp "${REAL_APP}" "${TMP}/node${n}/slots/a/dummy_inference.py"
            ln -s slots/a "${TMP}/node${n}/current"
            echo "node${n} ansible_connection=local node_root=${TMP}/node${n}"
        done
    } > "${TMP}/inventory.ini"
}

teardown() {
    # Demo-Apps der Nodes beenden, bevor das Temp-Verzeichnis verschwindet.
    for pidfile in "${TMP:-}"/node*/app.pid; do
        [[ -f "$pidfile" ]] || continue
        kill "$(cat "$pidfile")" 2>/dev/null || true
    done
    if [[ -n "${TMP:-}" && "${TMP}" == /tmp/* && -d "${TMP}" ]]; then
        rm -rf "${TMP}"
    fi
}

run_playbook() {
    local playbook="$1" release="$2"
    mkdir -p "${TMP}/ansible-tmp"
    run env ANSIBLE_RETRY_FILES_ENABLED=0 ANSIBLE_LOCAL_TEMP="${TMP}/ansible-tmp" ANSIBLE_REMOTE_TMP="${TMP}/ansible-tmp" ansible-playbook \
        -i "${TMP}/inventory.ini" "${playbook}" \
        -e "release_src=${release}" -e health_timeout=3
}

slot_of() {
    basename "$(readlink "${TMP}/node$1/current")"
}

@test "good deploy rolls out to all 3 nodes (slot b + heartbeat)" {
    run_playbook "${DEPLOY}" "${TMP}/release-good"
    [[ $status -eq 0 ]]
    for n in 1 2 3; do
        [[ "$(slot_of $n)" == "b" ]]
        [[ -f "${TMP}/node${n}/heartbeat" ]]
    done
}

@test "bad deploy rolls every node back to the previous slot" {
    run_playbook "${DEPLOY}" "${TMP}/release-good"
    [[ $status -eq 0 ]]
    run_playbook "${DEPLOY}" "${TMP}/release-bad"
    [[ $status -ne 0 ]]
    for n in 1 2 3; do
        [[ "$(slot_of $n)" == "b" ]]
    done
}

@test "manual rollback playbook switches all nodes back to slot a" {
    run_playbook "${DEPLOY}" "${TMP}/release-good"
    [[ $status -eq 0 ]]
    run_playbook "${ROLLBACK}" ""
    [[ $status -eq 0 ]]
    for n in 1 2 3; do
        [[ "$(slot_of $n)" == "a" ]]
        [[ "$(cat "${TMP}/node${n}/.previous")" == "b" ]]
    done
}
