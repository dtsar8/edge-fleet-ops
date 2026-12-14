# syntax=docker/dockerfile:1
# Dummy-Inferenz-App als Container (x86 fuer CI/lokal).
# Jetson/L4T-Variante per Build-Arg, z. B.:
#   docker build -f tasks/docker-image/Dockerfile \
#     --build-arg BASE_IMAGE=nvcr.io/nvidia/l4t-base:r36.4.0 .   (arm64)
# Die App braucht nur Python-Stdlib, daher keine apt-/pip-Installationen.
# Base-Tag bewusst ohne Digest-Pin, damit Basis-Updates ankommen;
# fuer reproduzierbare Produktiv-Builds hier per Digest pinnen.
ARG BASE_IMAGE=python:3.12-slim
# hadolint ignore=DL3006
FROM ${BASE_IMAGE}

LABEL org.opencontainers.image.title="edge-dummy" \
      org.opencontainers.image.description="Dummy inference app with systemd-style watchdog and heartbeat healthcheck (edge-fleet-ops portfolio)"

WORKDIR /app

# Dedizierter System-User (kein Root) ZUERST anlegen — COPY --chown=app:app
# wuerde sonst auf einen noch nicht existierenden User/Gruppe zeigen.
RUN groupadd --system app \
    && useradd --system --no-create-home --shell /usr/sbin/nologin -g app app \
    && mkdir -p /app/data \
    && chown app:app /app/data

COPY --chown=app:app tasks/systemd-watchdog/dummy_inference.py /app/dummy_inference.py
COPY --chown=app:app tasks/healthcheck-device-recovery/healthcheck.sh /app/healthcheck.sh
COPY --chown=app:app tasks/mqtt-heartbeat/mqtt_heartbeat.py /app/mqtt_heartbeat.py
COPY --chown=app:app tasks/mqtt-heartbeat/requirements.txt /app/requirements.txt
COPY --chown=app:app tasks/monitoring/exporter.py /app/exporter.py
COPY --chown=app:app tasks/monitoring/requirements.txt /app/requirements-monitoring.txt

# Abhaengigkeiten (Versionen in den requirements-Dateien gepinnt) + Skript-Rechte.
RUN chmod +x /app/healthcheck.sh \
    && pip install --no-cache-dir -r /app/requirements.txt -r /app/requirements-monitoring.txt

USER app

ENV HEARTBEAT_FILE=/app/data/heartbeat \
    PYTHONUNBUFFERED=1

HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=3 \
    CMD ["/app/healthcheck.sh"]

ENTRYPOINT ["python3", "/app/dummy_inference.py"]
CMD ["--interval", "5"]
