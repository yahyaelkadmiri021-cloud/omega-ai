#!/usr/bin/env python3
"""Automated bridge tests (stdlib unittest, no network beyond localhost).

Run:  python3 -m unittest tests.test_bridge -v
Uses a temp SQLite DB via OMEGA_DB_PATH; never touches data/omega.db.
"""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_tmp = tempfile.TemporaryDirectory()
os.environ["OMEGA_DB_PATH"] = str(Path(_tmp.name) / "test.db")
sys.path.insert(0, str(ROOT / "bridge"))
import omega_bridge as bridge  # noqa: E402


def call(method, path, payload=None, headers=None):
    url = f"http://127.0.0.1:{call.port}{path}"
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json",
                                          **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())


class BridgeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bridge.ensure_db().close()
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), bridge.Handler)
        call.port = cls.srv.server_address[1]
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def test_status_version_and_agents(self):
        code, body = call("GET", "/status")
        self.assertEqual(code, 200)
        self.assertEqual(body["version"], bridge.VERSION)
        self.assertEqual(len(body["agents"]), 8)

    def test_memory_add_search_update_export(self):
        code, entry = call("POST", "/memory/add",
                           {"kind": "finding", "title": "اختبار ذاكرة",
                            "body": "محتوى قابل للبحث omega-test-token",
                            "source": "test_bridge"})
        self.assertEqual(code, 201)
        entry_id = entry["id"]

        code, found = call("GET", "/memory/search?q=omega-test-token")
        self.assertEqual(code, 200)
        self.assertEqual(found["count"], 1)

        code, updated = call("POST", "/memory/update",
                             {"id": entry_id, "body": "محتوى محدّث"})
        self.assertEqual(code, 200)
        self.assertEqual(updated["body"], "محتوى محدّث")

        code, export = call("GET", "/memory/export")
        self.assertEqual(code, 200)
        self.assertGreaterEqual(export["counts"]["memory_entries"], 1)
        self.assertIn("activity_log", export["tables"])

    def test_memory_validation_and_404(self):
        code, _ = call("POST", "/memory/add",
                       {"kind": "bogus", "title": "x", "body": "y"})
        self.assertEqual(code, 400)
        code, _ = call("GET", "/memory?id=999999")
        self.assertEqual(code, 404)
        code, _ = call("POST", "/memory/update", {"id": 999999, "body": "z"})
        self.assertEqual(code, 404)

    def test_tasks_and_activity_logged(self):
        code, tasks = call("GET", "/tasks")
        self.assertEqual(code, 200)
        self.assertIn("tasks", tasks)
        code, act = call("GET", "/activity")
        self.assertEqual(code, 200)
        actions = [r["action"] for r in act["activity"]]
        self.assertIn("memory-add", actions)

    def test_run_honest_without_supervisor_or_key(self):
        code, body = call("POST", "/run", {"task": "Research free tools"})
        # Either supervisor absent here (500 honest) or dry-run blocked (200).
        self.assertIn(code, (200, 500))
        if code == 200 and not body.get("llm_key_present"):
            self.assertFalse(body["executed"])
        code, _ = call("POST", "/run", {})
        self.assertEqual(code, 400)


    def test_providers_and_demo_run(self):
        code, body = call("GET", "/providers")
        self.assertEqual(code, 200)
        self.assertIn("openrouter", body["providers"])
        self.assertTrue(body["demo_available"])
        code, run = call("POST", "/run",
                         {"task": "اكتب سيناريو فيديو", "mode": "demo"})
        self.assertEqual(code, 200)
        self.assertTrue(run["executed"])
        self.assertEqual(run["mode"], "demo")
        self.assertIn("DEMO", run["output"])
        code, _ = call("POST", "/run",
                       {"task": "x", "mode": "demo", "agent": "nope"})
        self.assertEqual(code, 400)


if __name__ == "__main__":
    unittest.main()
