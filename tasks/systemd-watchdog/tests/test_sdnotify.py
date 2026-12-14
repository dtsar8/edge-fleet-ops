"""Tests für dummy_inference.py ohne echtes systemd.

NOTIFY_SOCKET wird durch einen eigenen Unix-Datagramm-Socket ersetzt,
der READY/WATCHDOG-Nachrichten entgegennimmt — exakt das Protokoll,
das systemd verwendet.
"""

import os
import select
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "dummy_inference.py"


class NotifyReceiver:
    """Minimaler Ersatz für systemd: nimmt sd_notify-Datagramme entgegen."""

    def __init__(self):
        self.dir = tempfile.mkdtemp(prefix="notify-test-")
        self.path = os.path.join(self.dir, "notify.sock")
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.sock.bind(self.path)
        self.sock.settimeout(0.25)
        self.messages = []

    def collect_until(self, needle, timeout):
        # Polling mit Timeout: Datagramme haben keine Verbindung/Warteschlange,
        # die App antwortet asynchron — wir sammeln, bis die Nachricht da ist.
        deadline = time.time() + timeout
        while time.time() < deadline:
            if needle in self.messages:
                return True
            try:
                data = self.sock.recv(4096)
                self.messages.append(data.decode().strip())
            except socket.timeout:
                continue
        return needle in self.messages

    def drain(self, seconds):
        """Alle Nachrichten der letzten `seconds` Sekunden einsammeln.

        Beobachtungsfenster nach dem simulierten Hänger: In dieser Zeit
        darf KEIN WATCHDOG=1 mehr kommen — genau das Fehlen löst später
        den systemd-Restart aus.
        """
        deadline = time.time() + seconds
        got = []
        while time.time() < deadline:
            try:
                got.append(self.sock.recv(4096).decode().strip())
            except socket.timeout:
                continue
        return got

    def close(self):
        self.sock.close()
        # Temp-Verzeichnis mit dem Socket entfernen (sonst /tmp-Leichen pro Lauf).
        shutil.rmtree(self.dir, ignore_errors=True)


def start_app(extra_args, env_extra):
    env = dict(os.environ)
    env.pop("NOTIFY_SOCKET", None)
    env.pop("WATCHDOG_USEC", None)
    env.update(env_extra)
    return subprocess.Popen(
        [sys.executable, str(APP), "--interval", "0.2", *extra_args],
        env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )


class TestSdNotify(unittest.TestCase):
    def setUp(self):
        self.recv = NotifyReceiver()
        self.proc = None

    def tearDown(self):
        # Prozess immer aufraeumen, sonst bleiben App-Instanzen in CI haengen.
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait(timeout=5)
        self.recv.close()

    def env(self):
        # WatchdogSec=2s simuliert -> WATCHDOG_USEC=2000000, Ping alle 1s.
        # NOTIFY_SOCKET zeigt auf unseren Receiver statt auf systemd.
        return {"NOTIFY_SOCKET": self.recv.path, "WATCHDOG_USEC": "2000000"}

    def test_ready_and_watchdog_pings(self):
        """App meldet READY und pingelt danach regelmaessig weiter."""
        self.proc = start_app([], self.env())
        self.assertTrue(self.recv.collect_until("READY=1", 5),
                        f"kein READY, Nachrichten: {self.recv.messages}")
        self.assertTrue(self.recv.collect_until("WATCHDOG=1", 5),
                        f"keine Pings, Nachrichten: {self.recv.messages}")

    def test_hang_stops_pings(self):
        """Nach dem Hänger (--hang-after 8) bleibt jeder Ping aus."""
        self.proc = start_app(["--hang-after", "8"], self.env())
        self.assertTrue(self.recv.collect_until("READY=1", 5))
        self.assertTrue(self.recv.collect_until("WATCHDOG=1", 5))
        # Nach dem Hänger darf kein Ping mehr kommen (genau das löst
        # den systemd-Watchdog-Restart aus). Fenster = 3 Ping-Intervalle
        # (Ping hier alle 1s) — laenger als jedes gesunde Intervall.
        late = self.recv.drain(3.0)
        self.assertNotIn("WATCHDOG=1", late,
                         f"Pings trotz Haengers: {late}")

    def test_runs_without_systemd(self):
        """Ohne NOTIFY_SOCKET: App läuft trotzdem und beendet sich auf SIGTERM mit 0."""
        self.proc = start_app([], {})
        # Auf die Start-Zeile warten statt fixer sleep-Zeit (flaky unter Last):
        # select meldet, sobald stdout lesbar ist.
        readable, _, _ = select.select([self.proc.stdout], [], [], 5)
        self.assertTrue(readable, "keine Start-Ausgabe innerhalb von 5s")
        first_line = self.proc.stdout.readline()
        self.assertIn("gestartet", first_line)
        self.proc.terminate()
        out, _ = self.proc.communicate(timeout=5)
        self.assertEqual(self.proc.returncode, 0)

    def test_sigterm_sends_stopping_and_exits_zero(self):
        """SIGTERM mit Socket: STOPPING=1 wird gemeldet, Exit-Code 0."""
        self.proc = start_app([], self.env())
        self.assertTrue(self.recv.collect_until("READY=1", 5))
        self.proc.terminate()
        self.assertTrue(self.recv.collect_until("STOPPING=1", 5),
                        f"kein STOPPING, Nachrichten: {self.recv.messages}")
        self.assertEqual(self.proc.wait(timeout=5), 0)

    def test_heartbeat_file_updated(self):
        """Mit HEARTBEAT_FILE wird die Datei ab dem ersten Tick fortgeschrieben."""
        heartbeat = os.path.join(self.recv.dir, "heartbeat")
        env = dict(self.env(), HEARTBEAT_FILE=heartbeat)
        self.proc = start_app([], env)
        self.assertTrue(self.recv.collect_until("READY=1", 5))
        deadline = time.time() + 5
        while time.time() < deadline and not os.path.exists(heartbeat):
            time.sleep(0.1)
        self.assertTrue(os.path.exists(heartbeat), "Heartbeat-Datei fehlt")

    def test_malformed_watchdog_usec_fallback(self):
        """WATCHDOG_USEC=abc darf nicht crashen: Fallback-Ping alle 2s."""
        env = {"NOTIFY_SOCKET": self.recv.path, "WATCHDOG_USEC": "abc"}
        self.proc = start_app([], env)
        self.assertTrue(self.recv.collect_until("READY=1", 5))
        self.assertTrue(self.recv.collect_until("WATCHDOG=1", 6),
                        f"keine Pings trotz Fallback: {self.recv.messages}")


if __name__ == "__main__":
    unittest.main()
