#!/usr/bin/env python3
"""Recurring agent schedules for OMEGA AI (stdlib only).

Schedules live in the same SQLite memory DB (table `schedules`, created on
demand — additive, never touches existing tables). A schedule runs one
registered agent on a fixed task every N minutes, in demo or live mode.
`run_due` is clock- and runner-injectable so tests never wait or call a
real model. The bridge exposes CRUD + run-due; a background tick thread in
the launcher calls run_due periodically. Demo is the default mode: a
schedule never spends a free-tier quota unless Yahya set mode=live.
"""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "data" / "omega.db"
MIN_INTERVAL_MIN = 5
MAX_INTERVAL_MIN = 60 * 24 * 7
MODES = ("demo", "live")

SCHEMA = """
CREATE TABLE IF NOT EXISTS schedules (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  agent_id TEXT,
  task TEXT NOT NULL,
  mode TEXT NOT NULL DEFAULT 'demo',
  interval_min INTEGER NOT NULL,
  enabled INTEGER NOT NULL DEFAULT 1,
  last_run_at REAL,
  next_run_at REAL NOT NULL,
  last_result TEXT,
  created_at TEXT DEFAULT (datetime('now'))
);
"""


def _conn(db_path: str | Path | None) -> sqlite3.Connection:
    path = Path(db_path) if db_path else DEFAULT_DB
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def _row(r: sqlite3.Row) -> dict:
    d = dict(r)
    d["enabled"] = bool(d["enabled"])
    return d


def create_schedule(name: str, task: str, interval_min: int,
                    agent_id: str | None = None, mode: str = "demo",
                    db_path=None, now: float | None = None) -> dict:
    name, task = (name or "").strip(), (task or "").strip()
    if not name or not task:
        raise ValueError("name and task are required")
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    interval_min = int(interval_min)
    if not MIN_INTERVAL_MIN <= interval_min <= MAX_INTERVAL_MIN:
        raise ValueError(
            f"interval_min must be {MIN_INTERVAL_MIN}..{MAX_INTERVAL_MIN}")
    now = time.time() if now is None else now
    conn = _conn(db_path)
    cur = conn.execute(
        "INSERT INTO schedules (name, agent_id, task, mode, interval_min,"
        " next_run_at) VALUES (?, ?, ?, ?, ?, ?)",
        (name, agent_id or None, task, mode, interval_min,
         now + interval_min * 60))
    sid = cur.lastrowid
    conn.commit()
    row = conn.execute("SELECT * FROM schedules WHERE id = ?", (sid,)).fetchone()
    conn.close()
    return _row(row)


def list_schedules(db_path=None) -> list[dict]:
    conn = _conn(db_path)
    rows = conn.execute("SELECT * FROM schedules ORDER BY id").fetchall()
    conn.close()
    return [_row(r) for r in rows]


def set_enabled(schedule_id: int, enabled: bool, db_path=None) -> dict | None:
    conn = _conn(db_path)
    cur = conn.execute("UPDATE schedules SET enabled = ? WHERE id = ?",
                       (1 if enabled else 0, int(schedule_id)))
    conn.commit()
    if cur.rowcount == 0:
        conn.close()
        return None
    row = conn.execute("SELECT * FROM schedules WHERE id = ?",
                       (int(schedule_id),)).fetchone()
    conn.close()
    return _row(row)


def delete_schedule(schedule_id: int, db_path=None) -> bool:
    conn = _conn(db_path)
    cur = conn.execute("DELETE FROM schedules WHERE id = ?", (int(schedule_id),))
    conn.commit()
    conn.close()
    return cur.rowcount > 0


def due_schedules(db_path=None, now: float | None = None) -> list[dict]:
    now = time.time() if now is None else now
    conn = _conn(db_path)
    rows = conn.execute(
        "SELECT * FROM schedules WHERE enabled = 1 AND next_run_at <= ?"
        " ORDER BY next_run_at", (now,)).fetchall()
    conn.close()
    return [_row(r) for r in rows]


def run_due(db_path=None, now: float | None = None, runner=None) -> list[dict]:
    """Run every due schedule once; advance next_run_at by its interval.

    runner(task, agent_id, mode) -> dict; defaults to agent_runner.run_agent.
    A failing run is recorded in last_result and never blocks the others.
    Missed intervals collapse into one run (no catch-up storm).
    """
    now = time.time() if now is None else now
    if runner is None:
        import agent_runner
        runner = lambda task, agent_id, mode: agent_runner.run_agent(  # noqa: E731
            task, agent_id=agent_id, mode=mode)
    results = []
    for sched in due_schedules(db_path, now):
        try:
            out = runner(sched["task"], sched["agent_id"], sched["mode"])
            summary = f"ok agent={out.get('agent')} mode={out.get('mode')}"
            ok = True
        except Exception as e:  # noqa: BLE001 — record, never crash the tick
            summary = f"error {type(e).__name__}: {e}"[:300]
            ok = False
        conn = _conn(db_path)
        conn.execute(
            "UPDATE schedules SET last_run_at = ?, next_run_at = ?,"
            " last_result = ? WHERE id = ?",
            (now, now + sched["interval_min"] * 60, summary, sched["id"]))
        conn.commit()
        conn.close()
        results.append({"schedule_id": sched["id"], "name": sched["name"],
                        "ok": ok, "result": summary})
    return results
