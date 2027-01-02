#!/usr/bin/env python3
"""Optional n8n + Desktop Commander integrations (stdlib only, $0).

Both are OFF until Yahya configures them on his machine — status() says so
honestly and never leaks a secret:

- n8n: OMEGA sends events to an n8n Webhook node (self-hosted free n8n).
  Env: OMEGA_N8N_WEBHOOK_URL, optional OMEGA_N8N_TOKEN (sent as
  X-Omega-Token header). Events only — OMEGA never triggers sends/publishes
  in n8n without the existing YELLOW/RED human gates.
- Desktop Commander: MCP server on Windows/macOS. OMEGA talks JSON-RPC
  over HTTP to OMEGA_DC_MCP_URL when set. Read-only tools (fs.read inside
  approved folders) are GREEN; exec/open-app/write stay RED and this
  module refuses them outright — approval happens in the dashboard gates,
  not here. Until a Windows machine exists this is contract + mock-tested
  client, NOT a claimed live connection.

Transports are injectable so tests run fully offline with fakes.
"""
from __future__ import annotations

import json
import os
import urllib.request

N8N_URL_ENV = "OMEGA_N8N_WEBHOOK_URL"
N8N_TOKEN_ENV = "OMEGA_N8N_TOKEN"
DC_URL_ENV = "OMEGA_DC_MCP_URL"

# Desktop Commander tools OMEGA may call without extra approval (GREEN).
DC_GREEN_TOOLS = ("fs.read", "fs.list", "get_config")
# Everything else (exec, fs.write, open-app, delete...) is RED: refused here.
DC_RED_TOOLS = ("exec", "fs.write", "fs.delete", "open-app", "browser")


class IntegrationError(RuntimeError):
    pass


def _http_post(url: str, payload: dict, headers: dict, timeout: float = 10):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
        return resp.status, resp.read().decode("utf-8", "replace")


def status(env: dict | None = None) -> dict:
    env = os.environ if env is None else env
    return {
        "n8n": {
            "configured": bool(env.get(N8N_URL_ENV)),
            "env": N8N_URL_ENV,
            "note": "self-hosted free n8n webhook; events only, human gates unchanged",
        },
        "desktop_commander": {
            "configured": bool(env.get(DC_URL_ENV)),
            "env": DC_URL_ENV,
            "green_tools": list(DC_GREEN_TOOLS),
            "red_tools_refused": list(DC_RED_TOOLS),
            "note": "MCP on Windows/macOS; not live until Yahya's machine runs it",
        },
    }


def n8n_send_event(event: str, data: dict, env: dict | None = None,
                   transport=None) -> dict:
    """POST one event to the configured n8n webhook. Honest 503-style
    error (IntegrationError) when unconfigured — never fakes delivery."""
    env = os.environ if env is None else env
    url = env.get(N8N_URL_ENV, "")
    if not url:
        raise IntegrationError(
            f"n8n not configured: set {N8N_URL_ENV} to your self-hosted "
            "n8n webhook URL (see integrations/INTEGRATIONS.md)")
    headers = {}
    if env.get(N8N_TOKEN_ENV):
        headers["X-Omega-Token"] = env[N8N_TOKEN_ENV]
    payload = {"source": "omega-ai", "event": event, "data": data}
    post = transport or _http_post
    code, body = post(url, payload, headers)
    if code >= 300:
        raise IntegrationError(f"n8n webhook answered HTTP {code}: {body[:200]}")
    return {"delivered": True, "http_code": code, "event": event}


def dc_call_tool(tool: str, arguments: dict, env: dict | None = None,
                 transport=None) -> dict:
    """Call one GREEN Desktop Commander MCP tool (JSON-RPC tools/call).

    RED tools are refused before any network traffic. Unconfigured =
    honest IntegrationError, never a faked result.
    """
    if tool in DC_RED_TOOLS or tool not in DC_GREEN_TOOLS:
        raise IntegrationError(
            f"tool {tool!r} is RED/unknown — refused; explicit human "
            "approval through the dashboard gates is required")
    env = os.environ if env is None else env
    url = env.get(DC_URL_ENV, "")
    if not url:
        raise IntegrationError(
            f"Desktop Commander not configured: set {DC_URL_ENV} on the "
            "Windows machine (see integrations/INTEGRATIONS.md)")
    payload = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
               "params": {"name": tool, "arguments": arguments or {}}}
    post = transport or _http_post
    code, body = post(url, payload, {})
    if code >= 300:
        raise IntegrationError(f"Desktop Commander answered HTTP {code}")
    try:
        parsed = json.loads(body)
    except Exception as e:  # noqa: BLE001
        raise IntegrationError(f"Desktop Commander bad JSON: {e}") from e
    if "error" in parsed:
        raise IntegrationError(f"Desktop Commander error: {parsed['error']}")
    return {"tool": tool, "result": parsed.get("result")}
