#!/usr/bin/env python3
"""Scheduler + integrations tests: temp DB, fake clock/runner/transport."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))

import integrations  # noqa: E402
import scheduler  # noqa: E402


class SchedulerTest(unittest.TestCase):
    def setUp(self):
        self.db = Path(tempfile.mkdtemp()) / "t.db"
        self.now = 1_000_000.0

    def test_create_validate_list(self):
        row = scheduler.create_schedule("مسح", "ابحث عن فرصة", 1440,
                                        db_path=self.db, now=self.now)
        self.assertEqual(row["mode"], "demo")
        self.assertTrue(row["enabled"])
        self.assertEqual(row["next_run_at"], self.now + 1440 * 60)
        self.assertEqual(len(scheduler.list_schedules(self.db)), 1)
        with self.assertRaises(ValueError):
            scheduler.create_schedule("", "x", 60, db_path=self.db)
        with self.assertRaises(ValueError):
            scheduler.create_schedule("x", "y", 1, db_path=self.db)
        with self.assertRaises(ValueError):
            scheduler.create_schedule("x", "y", 60, mode="turbo",
                                      db_path=self.db)

    def test_run_due_advances_and_records(self):
        scheduler.create_schedule("a", "task-a", 60, db_path=self.db,
                                  now=self.now)
        calls = []

        def runner(task, agent_id, mode):
            calls.append((task, agent_id, mode))
            return {"agent": "research", "mode": mode}

        # not due yet
        self.assertEqual(scheduler.run_due(self.db, self.now + 60, runner), [])
        due_at = self.now + 3600
        ran = scheduler.run_due(self.db, due_at, runner)
        self.assertEqual(len(ran), 1)
        self.assertTrue(ran[0]["ok"])
        self.assertEqual(calls, [("task-a", None, "demo")])
        row = scheduler.list_schedules(self.db)[0]
        self.assertEqual(row["last_run_at"], due_at)
        self.assertEqual(row["next_run_at"], due_at + 3600)
        self.assertIn("ok", row["last_result"])

    def test_failing_run_recorded_others_continue(self):
        scheduler.create_schedule("bad", "boom", 60, db_path=self.db,
                                  now=self.now)
        scheduler.create_schedule("good", "fine", 60, db_path=self.db,
                                  now=self.now)

        def runner(task, agent_id, mode):
            if task == "boom":
                raise RuntimeError("no key")
            return {"agent": "qa", "mode": mode}

        ran = scheduler.run_due(self.db, self.now + 3600, runner)
        self.assertEqual([r["ok"] for r in ran], [False, True])
        rows = scheduler.list_schedules(self.db)
        self.assertIn("error", rows[0]["last_result"])

    def test_toggle_and_delete(self):
        row = scheduler.create_schedule("a", "t", 60, db_path=self.db,
                                        now=self.now)
        off = scheduler.set_enabled(row["id"], False, db_path=self.db)
        self.assertFalse(off["enabled"])
        self.assertEqual(
            scheduler.run_due(self.db, self.now + 7200,
                              lambda *a: {"agent": "x", "mode": "demo"}), [])
        self.assertTrue(scheduler.delete_schedule(row["id"], db_path=self.db))
        self.assertFalse(scheduler.delete_schedule(9999, db_path=self.db))
        self.assertIsNone(scheduler.set_enabled(9999, True, db_path=self.db))


class IntegrationsTest(unittest.TestCase):
    def test_status_no_secrets(self):
        st = integrations.status({"OMEGA_N8N_WEBHOOK_URL": "https://x",
                                  "OMEGA_N8N_TOKEN": "sekrit"})
        self.assertTrue(st["n8n"]["configured"])
        self.assertFalse(st["desktop_commander"]["configured"])
        self.assertNotIn("sekrit", json.dumps(st))
        self.assertNotIn("https://x", json.dumps(st))

    def test_n8n_unconfigured_honest_error(self):
        with self.assertRaises(integrations.IntegrationError):
            integrations.n8n_send_event("ping", {}, env={})

    def test_n8n_send_with_fake_transport(self):
        seen = {}

        def fake(url, payload, headers):
            seen.update(url=url, payload=payload, headers=headers)
            return 200, "ok"

        out = integrations.n8n_send_event(
            "daily-scan", {"n": 1},
            env={"OMEGA_N8N_WEBHOOK_URL": "https://n8n.local/hook",
                 "OMEGA_N8N_TOKEN": "tok"},
            transport=fake)
        self.assertTrue(out["delivered"])
        self.assertEqual(seen["payload"]["event"], "daily-scan")
        self.assertEqual(seen["headers"]["X-Omega-Token"], "tok")

    def test_n8n_http_error_raises(self):
        with self.assertRaises(integrations.IntegrationError):
            integrations.n8n_send_event(
                "x", {}, env={"OMEGA_N8N_WEBHOOK_URL": "https://n/hook"},
                transport=lambda u, p, h: (500, "boom"))

    def test_dc_red_tools_refused_before_network(self):
        called = []
        for tool in ("exec", "fs.write", "fs.delete", "open-app", "nope"):
            with self.assertRaises(integrations.IntegrationError):
                integrations.dc_call_tool(
                    tool, {}, env={"OMEGA_DC_MCP_URL": "http://127.0.0.1:9"},
                    transport=lambda u, p, h: called.append(1) or (200, "{}"))
        self.assertEqual(called, [])

    def test_dc_green_tool_jsonrpc(self):
        seen = {}

        def fake(url, payload, headers):
            seen.update(payload)
            return 200, json.dumps({"jsonrpc": "2.0", "id": 1,
                                    "result": {"content": "hello"}})

        out = integrations.dc_call_tool(
            "fs.read", {"path": "a.txt"},
            env={"OMEGA_DC_MCP_URL": "http://127.0.0.1:1234/mcp"},
            transport=fake)
        self.assertEqual(out["result"]["content"], "hello")
        self.assertEqual(seen["method"], "tools/call")
        self.assertEqual(seen["params"]["name"], "fs.read")

    def test_dc_unconfigured_honest_error(self):
        with self.assertRaises(integrations.IntegrationError):
            integrations.dc_call_tool("fs.read", {}, env={})


if __name__ == "__main__":
    unittest.main()
