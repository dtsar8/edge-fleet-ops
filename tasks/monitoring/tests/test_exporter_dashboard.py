"""Tests fuer exporter.py (Metrik-Logik + HTTP-Endpunkt) und das Dashboard-JSON."""

import importlib.util
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
APP = HERE / "exporter.py"
spec = importlib.util.spec_from_file_location("exporter", APP)
exp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(exp)


class TestHeartbeatMetrics(unittest.TestCase):
    def test_missing_file(self):
        present, age = exp.heartbeat_metrics("/nonexistent/heartbeat")
        self.assertEqual(present, 0)
        self.assertEqual(age, -1.0)

    def test_fresh_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "heartbeat")
            Path(path).touch()
            present, age = exp.heartbeat_metrics(path)
            self.assertEqual(present, 1)
            self.assertGreaterEqual(age, 0.0)
            self.assertLess(age, 5.0)

    def test_stale_file_age(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "heartbeat")
            Path(path).touch()
            old = time.time() - 120
            os.utime(path, (old, old))
            present, age = exp.heartbeat_metrics(path, now=old + 120)
            self.assertEqual(present, 1)
            self.assertAlmostEqual(age, 120.0, delta=1.0)


class TestDashboardJson(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dashboard = json.loads((HERE / "grafana-dashboard.json").read_text())

    def test_identity_and_panels(self):
        self.assertEqual(self.dashboard["uid"], "edge-dummy-overview")
        self.assertIn("Edge Dummy", self.dashboard["title"])
        panels = self.dashboard["panels"]
        self.assertGreaterEqual(len(panels), 3)
        titles = " ".join(p["title"] for p in panels)
        self.assertIn("Heartbeat Age", titles)

    def test_all_targets_query_edge_metrics(self):
        exprs = []
        for panel in self.dashboard["panels"]:
            for target in panel.get("targets", []):
                exprs.append(target.get("expr", ""))
        self.assertTrue(exprs)
        for expr in exprs:
            self.assertIn("edge_", expr)
        joined = " ".join(exprs)
        self.assertIn("edge_heartbeat_age_seconds", joined)
        self.assertIn("edge_heartbeat_present", joined)


class TestExporterHttp(unittest.TestCase):
    def test_metrics_endpoint_serves_heartbeat_state(self):
        # Freien Port finden (danach freigeben; kleine Race-Fenster fuer Tests ok)
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()

        with tempfile.TemporaryDirectory() as tmp:
            heartbeat = os.path.join(tmp, "heartbeat")
            Path(heartbeat).touch()
            proc = subprocess.Popen(
                [sys.executable, str(APP), "--addr", "127.0.0.1",
                 "--port", str(port), "--heartbeat-file", heartbeat,
                 "--interval", "1"],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            )
            try:
                body = ""
                deadline = time.time() + 15
                while time.time() < deadline:
                    try:
                        with urllib.request.urlopen(
                                f"http://127.0.0.1:{port}/metrics", timeout=2) as resp:
                            body = resp.read().decode()
                        break
                    except OSError:
                        time.sleep(0.25)
                self.assertIn("edge_heartbeat_present 1.0", body)
                self.assertIn("edge_heartbeat_age_seconds", body)
                self.assertIn("edge_build_info", body)
            finally:
                proc.send_signal(signal.SIGTERM)
                self.assertEqual(proc.wait(timeout=10), 0)


if __name__ == "__main__":
    unittest.main()
