"""Unit-/Integrationstests fuer mqtt_heartbeat.py.

Nutzt einen minimalen Fake-Broker (MQTT 3.1.1, nur fuer Tests):
CONNECT/CONNACK, PUBLISH (+PUBACK), PING, DISCONNECT und Last-Will.
Der echte Nachweis mit Mosquitto + mosquitto_sub laeuft in CI.
"""

import importlib.util
import json
import os
import socket
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "mqtt_heartbeat.py"
spec = importlib.util.spec_from_file_location("mqtt_heartbeat", APP)
ph = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ph)


def _read_string(data, offset):
    length = int.from_bytes(data[offset:offset + 2], "big")
    start = offset + 2
    return data[start:start + length].decode("utf-8", "replace"), start + length


class FakeBroker:
    """Winziger MQTT-3.1.1-Broker für genau einen Client (Tests)."""

    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(1)
        self.port = self.sock.getsockname()[1]
        self.messages = []  # (topic, payload, retain)
        self.will = None    # (topic, payload, retain)
        self.graceful = False
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self):
        try:
            conn, _ = self.sock.accept()
        except OSError:
            return
        with conn:
            f = conn.makefile("rb")
            while True:
                packet = self._read_packet(f)
                if packet is None:
                    break
                header, payload = packet
                ptype = header >> 4
                if ptype == 1:  # CONNECT
                    self._handle_connect(payload)
                    conn.sendall(b"\x20\x02\x00\x00")  # CONNACK ok
                elif ptype == 3:  # PUBLISH
                    qos = (header >> 1) & 0x3
                    retain = bool(header & 0x1)
                    topic, offset = _read_string(payload, 0)
                    if qos > 0:
                        pid = payload[offset:offset + 2]
                        offset += 2
                        if qos == 1:
                            conn.sendall(b"\x40\x02" + pid)  # PUBACK
                    self.messages.append(
                        (topic, payload[offset:].decode("utf-8", "replace"), retain))
                elif ptype == 8:  # SUBSCRIBE
                    pid = payload[:2]
                    conn.sendall(b"\x90\x03" + pid + b"\x00")  # SUBACK
                elif ptype == 12:  # PINGREQ
                    conn.sendall(b"\xd0\x00")
                elif ptype == 14:  # DISCONNECT
                    self.graceful = True
                    break
                # PUBACK u. a. werden ignoriert
        if not self.graceful and self.will:
            self.messages.append(self.will)

    def _handle_connect(self, payload):
        _proto, offset = _read_string(payload, 0)
        offset += 1  # Protokoll-Level
        flags = payload[offset]
        offset += 3  # Flags + Keepalive
        _client_id, offset = _read_string(payload, offset)
        if flags & 0x04:  # Will gesetzt
            will_retain = bool(flags & 0x20)
            will_topic, offset = _read_string(payload, offset)
            will_msg, _ = _read_string(payload, offset)
            self.will = (will_topic, will_msg, will_retain)

    @staticmethod
    def _read_packet(f):
        first = f.read(1)
        if not first:
            return None
        length = 0
        multiplier = 1
        while True:
            byte = f.read(1)
            if not byte:
                return None
            length += (byte[0] & 127) * multiplier
            if not (byte[0] & 128):
                break
            multiplier *= 128
        payload = b""
        while len(payload) < length:
            chunk = f.read(length - len(payload))
            if not chunk:
                return None
            payload += chunk
        return first[0], payload

    def wait_for(self, predicate, timeout=10):
        deadline = time.time() + timeout
        while time.time() < deadline:
            for msg in self.messages:
                if predicate(msg):
                    return msg
            time.sleep(0.05)
        return None

    def stop(self):
        try:
            self.sock.close()
        except OSError:
            pass
        self.thread.join(timeout=3)


def run_publisher(args):
    return subprocess.Popen(
        [sys.executable, str(APP), "--broker", "127.0.0.1", *args],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )


class TestPayloads(unittest.TestCase):
    def test_topics_and_payload_shapes(self):
        status_topic, hb_topic = ph.topics("dev-7")
        self.assertEqual(status_topic, "devices/dev-7/status")
        self.assertEqual(hb_topic, "devices/dev-7/heartbeat")
        status = json.loads(ph.status_payload("dev-7", "online"))
        self.assertEqual(status["device"], "dev-7")
        self.assertEqual(status["state"], "online")
        self.assertIn("ts", status)
        beat = json.loads(ph.heartbeat_payload("dev-7", seq=3, uptime_s=42.9))
        self.assertEqual(beat["seq"], 3)
        self.assertEqual(beat["uptime_s"], 42)

    def test_disconnect_callback_signature(self):
        """paho VERSION2: on_disconnect mit 5 Argumenten muss laufen und loeschen."""
        client = ph.build_client("dev-7", use_tls=False)
        ph.connected_event.set()
        client.on_disconnect(client, None, {}, 0, None)  # darf nicht werfen
        self.assertFalse(ph.connected_event.is_set())


class TestAgainstFakeBroker(unittest.TestCase):
    def setUp(self):
        self.broker = FakeBroker()
        self.proc = None

    def tearDown(self):
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait(timeout=5)
        self.broker.stop()

    def test_once_publishes_retained_status_and_heartbeat(self):
        result = subprocess.run(
            [sys.executable, str(APP), "--broker", "127.0.0.1",
             "--port", str(self.broker.port), "--device-id", "test-01", "--once"],
            capture_output=True, text=True, timeout=20,
        )
        self.assertEqual(result.returncode, 0, result.stdout)
        status = self.broker.wait_for(
            lambda m: m[0] == "devices/test-01/status" and '"online"' in m[1])
        self.assertIsNotNone(status)
        self.assertTrue(status[2], "Status muss retained sein")
        beat = self.broker.wait_for(
            lambda m: m[0] == "devices/test-01/heartbeat" and '"seq": 1' in m[1])
        self.assertIsNotNone(beat)

    def test_sigterm_publishes_offline_retained(self):
        self.proc = run_publisher(
            ["--port", str(self.broker.port), "--device-id", "test-02",
             "--interval", "1"])
        beat = self.broker.wait_for(
            lambda m: m[0] == "devices/test-02/heartbeat")
        self.assertIsNotNone(beat, f"kein Heartbeat: {self.broker.messages}")
        self.proc.terminate()
        self.assertEqual(self.proc.wait(timeout=10), 0)
        offline = self.broker.wait_for(
            lambda m: m[0] == "devices/test-02/status" and '"offline"' in m[1])
        self.assertIsNotNone(offline)
        self.assertTrue(offline[2])

    def test_last_will_on_kill(self):
        self.proc = run_publisher(
            ["--port", str(self.broker.port), "--device-id", "test-03",
             "--interval", "1"])
        beat = self.broker.wait_for(
            lambda m: m[0] == "devices/test-03/heartbeat")
        self.assertIsNotNone(beat, f"kein Heartbeat: {self.broker.messages}")
        self.proc.kill()  # SIGKILL: kein sauberes Disconnect moeglich
        self.proc.wait(timeout=10)
        will = self.broker.wait_for(
            lambda m: m[0] == "devices/test-03/status" and '"offline"' in m[1])
        self.assertIsNotNone(will, f"kein Last-Will: {self.broker.messages}")
        self.assertTrue(will[2], "Last-Will muss retained sein")


if __name__ == "__main__":
    unittest.main()
