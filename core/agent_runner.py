#!/usr/bin/env python3
"""Live agent execution for OMEGA AI on the free-provider layer.

Runs one registered agent (core/agent-registry.json) against a task through
llm_provider: live when a free key is configured, deterministic demo when
not. Permission ceilings from the registry are honoured in the prompt and
reported back; this runner never executes shell/file/publish actions itself
— it produces the agent's work product text for human review (YELLOW/RED
actions still need Yahya's approval through the existing gates).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import llm_provider

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / "core" / "agent-registry.json"


def load_agents() -> list[dict]:
    return json.loads(REGISTRY.read_text(encoding="utf-8")).get("agents", [])


def find_agent(agent_id: str) -> dict | None:
    return next((a for a in load_agents() if a.get("id") == agent_id), None)


# Deterministic keyword routing when the caller does not pick an agent.
_ROUTES = [
    ("engineer", ("code", "برمج", "تطبيق", "موقع", "script", "api", "bug")),
    ("content", ("فيديو", "video", "محتوى", "script writing", "سيناريو")),
    ("marketing", ("تسويق", "marketing", "إعلان", "campaign")),
    ("business", ("عمل", "business", "فرصة", "opportunity", "سعر", "pricing")),
    ("qa", ("اختبر", "test", "جودة", "qa", "review")),
    ("pm", ("خطة", "plan", "مهام", "tasks", "organize")),
    ("operator", ("افتح", "open app", "windows", "حاسوب")),
]


def route(task: str) -> str:
    low = task.lower()
    for agent_id, words in _ROUTES:
        if any(w in low for w in words):
            return agent_id
    return "research"


def run_agent(task: str, agent_id: str | None = None,
              mode: str = "auto", provider=None) -> dict:
    """Execute one agent turn. Returns a JSON-able result dict."""
    task = (task or "").strip()
    if not task:
        raise ValueError("task is required")
    agent_id = agent_id or route(task)
    agent = find_agent(agent_id)
    if agent is None:
        raise ValueError(f"unknown agent: {agent_id}")
    prov = provider if provider is not None else llm_provider.get_provider(mode)
    system = (
        f"You are the {agent['name']} of OMEGA AI. Role: {agent['role']} "
        f"Expected output: {agent['output']} "
        f"Permission ceiling: {agent['permission_ceiling']} — never claim to "
        "have published, paid, deleted, or sent anything; propose such "
        "actions for human approval instead. Answer in the user's language. "
        "Be concrete and evidence-based; never invent facts, prices, or URLs."
    )
    started = time.time()
    output = prov.chat([
        {"role": "system", "content": system},
        {"role": "user", "content": task},
    ])
    return {
        "agent": agent_id,
        "agent_name": agent["name"],
        "permission_ceiling": agent["permission_ceiling"],
        "provider": prov.name,
        "model": prov.model,
        "mode": "demo" if prov.name == "demo" else "live",
        "executed": True,
        "task": task,
        "output": output,
        "elapsed_s": round(time.time() - started, 2),
    }
