#!/usr/bin/env python3
"""Provider layer + agent runner tests (stdlib, no network, no real keys).

Run: python3 -m unittest tests.test_providers -v
"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
import agent_runner  # noqa: E402
import llm_provider  # noqa: E402

KEYS = ("OPENROUTER_API_KEY", "GEMINI_API_KEY", "GROQ_API_KEY",
        "OMEGA_PROVIDER")


def clean_env(**extra):
    env = {k: v for k, v in os.environ.items() if k not in KEYS}
    env.update(extra)
    return mock.patch.dict(os.environ, env, clear=True)


class ProviderTest(unittest.TestCase):
    def test_demo_without_key_is_labelled(self):
        with clean_env():
            prov = llm_provider.get_provider("auto")
            self.assertEqual(prov.name, "demo")
            out = prov.chat([{"role": "user", "content": "hello"}])
            self.assertIn("DEMO", out)
            st = llm_provider.status()
            self.assertEqual(st["mode"], "demo")
            self.assertIsNone(st["active"])

    def test_live_without_key_refuses_honestly(self):
        with clean_env():
            with self.assertRaises(llm_provider.ProviderError):
                llm_provider.get_provider("live")

    def test_selection_order_and_forced_provider(self):
        with clean_env(GROQ_API_KEY="g", GEMINI_API_KEY="m"):
            self.assertEqual(llm_provider.select_name(), "gemini")
        with clean_env(GROQ_API_KEY="g", GEMINI_API_KEY="m",
                       OMEGA_PROVIDER="groq"):
            self.assertEqual(llm_provider.select_name(), "groq")
        with clean_env(OPENROUTER_API_KEY="o", GEMINI_API_KEY="m"):
            self.assertEqual(llm_provider.select_name(), "openrouter")

    def test_status_never_leaks_key(self):
        with clean_env(OPENROUTER_API_KEY="sk-secret-value"):
            st = llm_provider.status()
            self.assertNotIn("sk-secret-value", str(st))
            self.assertTrue(st["providers"]["openrouter"]["configured"])

    def test_http_provider_with_fake_transport(self):
        seen = {}

        def transport(url, headers, payload, timeout):
            seen.update(url=url, headers=headers, payload=payload)
            return {"choices": [{"message": {"content": "live answer"}}]}

        with clean_env(GROQ_API_KEY="test-key"):
            prov = llm_provider.HttpProvider("groq", transport=transport)
            out = prov.chat([{"role": "user", "content": "hi"}])
        self.assertEqual(out, "live answer")
        self.assertIn("api.groq.com", seen["url"])
        self.assertEqual(seen["headers"]["Authorization"], "Bearer test-key")
        self.assertEqual(seen["payload"]["model"], prov.model)

    def test_http_provider_bad_payload(self):
        with clean_env(GEMINI_API_KEY="k"):
            prov = llm_provider.HttpProvider(
                "gemini", transport=lambda *a: {"nope": 1})
            with self.assertRaises(llm_provider.ProviderError):
                prov.chat([{"role": "user", "content": "hi"}])


class AgentRunnerTest(unittest.TestCase):
    def test_demo_run_routes_and_labels(self):
        with clean_env():
            result = agent_runner.run_agent("اكتب سيناريو فيديو قصير",
                                            mode="demo")
        self.assertTrue(result["executed"])
        self.assertEqual(result["mode"], "demo")
        self.assertEqual(result["agent"], "content")
        self.assertIn("DEMO", result["output"])

    def test_live_run_with_fake_provider(self):
        class Fake:
            name, model = "groq", "fake-model"

            def chat(self, messages, timeout=60):
                assert "Research Agent" in messages[0]["content"]
                return "findings with evidence"

        result = agent_runner.run_agent("research free tools",
                                        provider=Fake())
        self.assertEqual(result["mode"], "live")
        self.assertEqual(result["output"], "findings with evidence")
        self.assertEqual(result["permission_ceiling"], "GREEN")

    def test_unknown_agent_and_empty_task(self):
        with self.assertRaises(ValueError):
            agent_runner.run_agent("x", agent_id="nope", mode="demo")
        with self.assertRaises(ValueError):
            agent_runner.run_agent("  ", mode="demo")


if __name__ == "__main__":
    unittest.main()
