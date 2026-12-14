#!/usr/bin/env python3
"""MQTT-Heartbeat und Status-Telemetrie fuer ein Edge-Geraet.

Topics (Basis: devices/<geraet>/):
  status     retained, QoS 1: online/offline (letzter bekannter Zustand)
  heartbeat  nicht retained, QoS 0: periodische Lebenszeichen als JSON

Verhalten:
  - Last-Will: Stirbt der Prozess unkontrolliert (Kill, Stromausfall),
    publiziert der Broker automatisch den retained Status "offline".
  - Sauberes Beenden (SIGTERM/SIGINT): "offline" wird selbst publiziert.
  - --once: ein Check-in (Status + ein Heartbeat), dann sauber trennen.
    Der Status bleibt retained "online" stehen (letzter Check-in-Zeitpunkt
    steht im Payload) — fuer Geraete, die per Timer statt als Daemon laufen.

Protokoll: MQTT 3.1.1 (breit unterstuetzt, kleine Broker wie Mosquitto).
"""

import argparse
import json
import os
import signal
import sys
import threading
import time
from datetime import datetime, timezone

import paho.mqtt.client as mqtt

stop_event = threading.Event()
connected_event = threading.Event()


def log(msg: str) -> None:
    print(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {msg}", flush=True)


def topics(device_id: str) -> tuple[str, str]:
    return (f"devices/{device_id}/status", f"devices/{device_id}/heartbeat")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def status_payload(device_id: str, state: str) -> str:
    return json.dumps(
        {"device": device_id, "state": state, "ts": now_iso()},
        sort_keys=True,
    )


def heartbeat_payload(device_id: str, seq: int, uptime_s: float) -> str:
    return json.dumps(
        {
            "device": device_id,
            "seq": seq,
            "ts": now_iso(),
            "uptime_s": int(uptime_s),
        },
        sort_keys=True,
    )


def build_client(device_id: str, use_tls: bool, announce: bool = True) -> "mqtt.Client":
    # announce=False (--once): Status wird vom Aufrufer explizit mit
    # Delivery-Bestaetigung gesendet statt im Connect-Callback.
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"edge-{device_id}",
        protocol=mqtt.MQTTv311,
    )
    status_topic, _ = topics(device_id)
    # Last-Will VOR connect setzen: nur so kennt der Broker ihn im Crash-Fall.
    client.will_set(
        status_topic,
        status_payload(device_id, "offline"),
        qos=1,
        retain=True,
    )
    if use_tls:
        client.tls_set()  # System-CAs, Hostname-Pruefung aktiv

    def on_connect(c, _userdata, _flags, reason_code, _props):
        if reason_code == 0:
            connected_event.set()
            if announce:
                # Retained Online-Status: neue Subscriber sehen sofort den Zustand.
                c.publish(status_topic, status_payload(device_id, "online"),
                          qos=1, retain=True)
        else:
            log(f"Connect abgelehnt (reason={reason_code})")

    # VERSION2-Signatur: (client, userdata, disconnect_flags, reason_code, properties)
    def on_disconnect(_c, _userdata, _disconnect_flags, reason_code, _props):
        connected_event.clear()
        if reason_code != 0 and not stop_event.is_set():
            log(f"Verbindung verloren (reason={reason_code}), Reconnect folgt")

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    return client


def publish_heartbeat(client: "mqtt.Client", device_id: str, seq: int,
                      started: float) -> "mqtt.MQTTMessageInfo":
    _, hb_topic = topics(device_id)
    info = client.publish(
        hb_topic,
        heartbeat_payload(device_id, seq, time.monotonic() - started),
        qos=0,
        retain=False,
    )
    log(f"heartbeat seq={seq} gesendet")
    return info


def publish_status(client: "mqtt.Client", device_id: str, state: str) -> "mqtt.MQTTMessageInfo":
    status_topic, _ = topics(device_id)
    return client.publish(status_topic, status_payload(device_id, state),
                          qos=1, retain=True)


def publish_offline(client: "mqtt.Client", device_id: str) -> None:
    publish_status(client, device_id, "offline").wait_for_publish(timeout=5)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--broker", default=os.environ.get("MQTT_BROKER", "localhost"),
                        help="Broker-Hostname (Default: localhost, Env MQTT_BROKER)")
    parser.add_argument("--port", type=int, default=None,
                        help="Broker-Port (Default: 1883, mit --tls 8883; Env MQTT_PORT)")
    parser.add_argument("--device-id", default=os.environ.get("DEVICE_ID", "edge-01"),
                        help="Gerätekennung für Topics (Default: edge-01, Env DEVICE_ID)")
    parser.add_argument("--interval", type=float, default=10.0,
                        help="Heartbeat-Intervall in Sekunden (Default: 10)")
    parser.add_argument("--once", action="store_true",
                        help="Ein Check-in publizieren und sauber trennen")
    parser.add_argument("--tls", action="store_true",
                        help="TLS zum Broker (System-CAs)")
    args = parser.parse_args()

    port = args.port or int(os.environ.get("MQTT_PORT", 8883 if args.tls else 1883))

    # Signal-Handler setzt nur das Flag (async-signal-sicher, wie im Watchdog-Baustein).
    def _handler(signum, _frame):
        stop_event.set()

    signal.signal(signal.SIGTERM, _handler)
    signal.signal(signal.SIGINT, _handler)

    client = build_client(args.device_id, args.tls, announce=not args.once)
    started = time.monotonic()

    if args.once:
        try:
            client.connect(args.broker, port, keepalive=30)
        except OSError as exc:
            log(f"Connect fehlgeschlagen: {exc}")
            return 1
        client.loop_start()
        if not connected_event.wait(timeout=10):
            log("Kein CONNECT-ACK vom Broker (Timeout)")
            client.loop_stop()
            return 1
        # Status + Heartbeat mit Delivery-Bestaetigung senden, bevor wir
        # trennen — sonst kann disconnect() QoS-Nachrichten im Flug verlieren.
        info_status = publish_status(client, args.device_id, "online")
        info_status.wait_for_publish(timeout=5)
        info_beat = publish_heartbeat(client, args.device_id, seq=1, started=started)
        info_beat.wait_for_publish(timeout=5)
        # Sauber trennen: Last-Will wird verworfen, retained Status bleibt.
        client.disconnect()
        client.loop_stop()
        log("Check-in gesendet (once)")
        return 0

    # Lange Laufzeit: Hintergrund-Thread (Netzwerk) + Hauptloop (Publizieren).
    # Wichtig: erst connect(), dann loop_start() — startet der Loop-Thread
    # vor dem Connect, sieht er keinen Socket und die Verbindung kommt nie.
    loop_started = False
    seq = 0
    try:
        while not stop_event.is_set():
            if not connected_event.is_set():
                try:
                    if loop_started:
                        client.reconnect()
                    else:
                        client.connect(args.broker, port, keepalive=30)
                        client.loop_start()
                        loop_started = True
                    connected_event.wait(timeout=5)
                except (OSError, ValueError) as exc:
                    log(f"Connect fehlgeschlagen ({exc}), Retry in {args.interval:.0f}s")
            if connected_event.is_set():
                seq += 1
                publish_heartbeat(client, args.device_id, seq, started)
            stop_event.wait(args.interval)
    finally:
        if connected_event.is_set():
            publish_offline(client, args.device_id)
            client.disconnect()
        if loop_started:
            client.loop_stop()
    log("MQTT-Publisher beendet")
    return 0


if __name__ == "__main__":
    sys.exit(main())
