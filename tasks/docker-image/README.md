# Docker-Image fuer die Dummy-Inferenz-App

**Problem:** Die bisherigen Bausteine (systemd-Watchdog, Healthcheck) laufen
direkt auf dem Host. Für Edge-Ausrollung braucht dieselbe App ein
reproduzierbares Image: gleicher Inhalt auf jedem Gerät, nicht identisch
eingerichtete Hosts.

**Lösung:** Ein schlankes Dockerfile (Basis per Build-Arg parametriert):

- Default `python:3.12-slim` (x86, CI/lokal); Jetson/L4T per
  `--build-arg BASE_IMAGE=nvcr.io/nvidia/l4t-base:<R...> ` (arm64).
- Die App ist reine Python-Stdlib — keine apt-/pip-Installation nötig,
  daher klein und schnell gebaut.
- Dedizierter System-User `app` (kein Root), `HEALTHCHECK` per
  `healthcheck.sh` auf die Heartbeat-Datei (`HEARTBEAT_FILE=/app/data/heartbeat`).
- Build-Kontext ist das Repo-Root, damit die Dateien der anderen Bausteine
  per `COPY` einbezogen werden können:
  `docker build -f tasks/docker-image/Dockerfile .`

## Starten

```bash
docker build -f tasks/docker-image/Dockerfile -t edge-dummy:test .
docker run --rm edge-dummy:test                    # Logs, Ctrl+C beendet
docker run -d --name edge-dummy edge-dummy:test    # mit Healthcheck-Status
docker inspect --format '{{.State.Health.Status}}' edge-dummy   # -> healthy
docker logs edge-dummy
docker rm -f edge-dummy
```

Mit Kamera am Gerät (Jetson): Gerät durchreichen und Healthcheck um den
Geräte-Check ergänzen — `REQUIRE_DEVICE=1` per `--env` und z. B.
`-v /dev/video0:/dev/video0:ro` (auf L4T ggf. Gruppenerweiterung nötig).

## Test

- `hadolint` (CI): `hadolint/hadolint:v2.12.0-debian` gegen das Dockerfile.
- CI baut das Image, startet es detached und wartet, bis
  `State.Health.Status == healthy` ist (danach Logs + Cleanup).
- Lokal in dieser Umgebung lief kein Docker-Daemon — der Build-Beweis
  kommt aus CI; der L4T/arm64-Build ist nicht getestet.

## Grenzen (Limitations)

- Nur die Dummy-App (Stdlib), kein Modell/keine GPU-Abhängigkeiten —
  echte Inferenz-Images brauchen L4T-Basis mit CUDA/TensorRT und
  Gerätezugriff darüber hinaus.
- Ein-Architektur-Builds (x86 in CI, arm64 auf dem Jetson per Build-Arg),
  kein Multi-Arch-Manifest.
- Kein Image-Scanning in CI (z. B. Trivy) — bewusst offen als Erweiterung.

---
🇬🇧 *Container packaging for the dummy inference app: parameterized base
image (x86 slim default, L4T via build-arg), non-root user, Docker
HEALTHCHECK on the heartbeat file. Build proven in CI; arm64/L4T untested.*
