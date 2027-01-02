#!/usr/bin/env python3
"""Free-model provider layer for OMEGA AI (stdlib only, $0 by design).

Providers (all OpenAI-compatible chat-completions endpoints):
  - OpenRouter  OPENROUTER_API_KEY  default model: a `:free` model
  - Gemini      GEMINI_API_KEY      (Google AI Studio free tier)
  - Groq        GROQ_API_KEY        (free tier)

Keys come ONLY from environment variables — never hardcoded, never logged,
never returned by status(). Model names are overridable via
OMEGA_MODEL_OPENROUTER / OMEGA_MODEL_GEMINI / OMEGA_MODEL_GROQ because free
catalogues change; defaults below are free-tier models at build time.

No key anywhere -> DemoProvider: a deterministic local stand-in that makes
the whole agent pipeline runnable and testable at $0. Demo output is always
labelled demo; it never pretends to be a real model answer.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

PROVIDERS = {
    "openrouter": {
        "env_key": "OPENROUTER_API_KEY",
        "env_model": "OMEGA_MODEL_OPENROUTER",
        "default_model": "deepseek/deepseek-r1:free",
        "base_url": "https://openrouter.ai/api/v1",
        "free_note": "OpenRouter models ending in :free cost $0 (rate-limited).",
    },
    "gemini": {
        "env_key": "GEMINI_API_KEY",
        "env_model": "OMEGA_MODEL_GEMINI",
        "default_model": "gemini-2.5-flash",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "free_note": "Google AI Studio free tier (quota-limited, no card).",
    },
    "groq": {
        "env_key": "GROQ_API_KEY",
        "env_model": "OMEGA_MODEL_GROQ",
        "default_model": "llama-3.3-70b-versatile",
        "base_url": "https://api.groq.com/openai/v1",
        "free_note": "Groq free tier (rate-limited, no card).",
    },
}
# Selection order when several keys exist; OMEGA_PROVIDER overrides.
DEFAULT_ORDER = ("openrouter", "gemini", "groq")


class ProviderError(RuntimeError):
    pass


def _key(name: str) -> str:
    return (os.environ.get(PROVIDERS[name]["env_key"]) or "").strip()


def model_for(name: str) -> str:
    return (os.environ.get(PROVIDERS[name]["env_model"]) or "").strip() \
        or PROVIDERS[name]["default_model"]


def status() -> dict:
    """Provider readiness for the dashboard. Never includes key material."""
    out = {}
    for name, cfg in PROVIDERS.items():
        out[name] = {
            "configured": bool(_key(name)),
            "env_key": cfg["env_key"],
            "model": model_for(name),
            "free_note": cfg["free_note"],
        }
    active = select_name()
    return {"providers": out, "active": active,
            "mode": "live" if active else "demo",
            "demo_available": True}


def select_name() -> str | None:
    forced = (os.environ.get("OMEGA_PROVIDER") or "").strip().lower()
    if forced in PROVIDERS and _key(forced):
        return forced
    for name in DEFAULT_ORDER:
        if _key(name):
            return name
    return None


class DemoProvider:
    """Deterministic $0 stand-in. Output is clearly labelled DEMO."""
    name = "demo"
    model = "demo-local"

    def chat(self, messages: list[dict], timeout: int = 30) -> str:
        user = next((m["content"] for m in reversed(messages)
                     if m.get("role") == "user"), "")
        system = next((m["content"] for m in messages
                       if m.get("role") == "system"), "")
        role = system.split(".")[0].strip() if system else "OMEGA agent"
        return (
            "[DEMO — no API key configured; this is a local stand-in, "
            "not a real model answer]\n"
            f"Role: {role}\n"
            f"Task received: {user[:300]}\n"
            "Plan: 1) clarify goal 2) gather sources 3) execute smallest "
            "verifiable step 4) report with evidence.\n"
            "Add a free OPENROUTER_API_KEY / GEMINI_API_KEY / GROQ_API_KEY "
            "to the environment to run this agent live at $0."
        )


class HttpProvider:
    """OpenAI-compatible chat completions via urllib (stdlib only)."""

    def __init__(self, name: str, transport=None):
        if name not in PROVIDERS:
            raise ProviderError(f"unknown provider: {name}")
        self.name = name
        self.model = model_for(name)
        self._cfg = PROVIDERS[name]
        self._transport = transport  # injectable for tests

    def chat(self, messages: list[dict], timeout: int = 60) -> str:
        key = _key(self.name)
        if not key:
            raise ProviderError(
                f"{self._cfg['env_key']} is not set; provider {self.name} "
                "cannot run live. Demo mode remains available.")
        payload = {"model": self.model, "messages": messages}
        headers = {"Content-Type": "application/json",
                   "Authorization": f"Bearer {key}"}
        if self.name == "openrouter":
            headers["X-Title"] = "OMEGA AI"
        url = self._cfg["base_url"] + "/chat/completions"
        if self._transport is not None:
            data = self._transport(url, headers, payload, timeout)
        else:
            req = urllib.request.Request(
                url, data=json.dumps(payload).encode("utf-8"),
                headers=headers, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", "replace")[:300]
                raise ProviderError(
                    f"{self.name} HTTP {e.code}: {detail}") from e
            except Exception as e:  # noqa: BLE001
                raise ProviderError(f"{self.name} request failed: {e}") from e
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as e:
            raise ProviderError(
                f"{self.name} returned an unexpected payload shape") from e


def get_provider(mode: str = "auto"):
    """mode: auto (live if a key exists, else demo) | live | demo."""
    mode = (mode or "auto").lower()
    if mode == "demo":
        return DemoProvider()
    name = select_name()
    if name:
        return HttpProvider(name)
    if mode == "live":
        raise ProviderError(
            "No free-provider key configured. Set one of "
            "OPENROUTER_API_KEY / GEMINI_API_KEY / GROQ_API_KEY in the "
            "environment, or run with mode=demo.")
    return DemoProvider()
