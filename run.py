#!/usr/bin/env python3
"""OMEGA AI — one-command launcher.

  python3 run.py            # bridge + dashboard + scheduler tick
  python3 run.py --no-tick  # bridge only (schedules run via dashboard/API)

Stdlib only. Prints the dashboard URL, provider mode (demo until Yahya
adds ONE free key to the environment) and integration status. The tick
thread runs due schedules every 60s; demo schedules cost nothing.
"""
from __future__ import annotations

import argparse
import os
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "bridge"))
sys.path.insert(0, str(ROOT / "core"))


def tick_loop(db_path, stop: threading.Event) -> None:
    import scheduler
    while not stop.wait(60):
        try:
            ran = scheduler.run_due(db_path=db_path)
            for r in ran:
                print(f"[scheduler] {r['name']}: {r['result']}")
        except Exception as e:  # noqa: BLE001 — tick must never kill the app
            print(f"[scheduler] tick error: {type(e).__name__}: {e}")


def main() -> int:
    ap = argparse.ArgumentParser(description="OMEGA AI launcher")
    ap.add_argument("--no-tick", action="store_true",
                    help="do not run due schedules in the background")
    args = ap.parse_args()

    import omega_bridge as bridge
    import integrations
    import llm_provider

    bridge.ensure_db()
    prov = llm_provider.status()
    integ = integrations.status()
    print(f"OMEGA AI v{bridge.VERSION}")
    print(f"  dashboard : http://{bridge.HOST}:{bridge.PORT}/")
    print(f"  providers : mode={prov['mode']} active={prov['active'] or 'none (demo)'}")
    print(f"  n8n       : {'configured' if integ['n8n']['configured'] else 'off'}"
          f" | Desktop Commander: "
          f"{'configured' if integ['desktop_commander']['configured'] else 'off'}")

    stop = threading.Event()
    if not args.no_tick:
        threading.Thread(target=tick_loop, args=(bridge.DB_PATH, stop),
                         daemon=True, name="omega-scheduler").start()
        print("  scheduler : tick every 60s (demo schedules are free)")

    from http.server import ThreadingHTTPServer
    srv = ThreadingHTTPServer((bridge.HOST, bridge.PORT), bridge.Handler)
    print("Ctrl+C to stop")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        stop.set()
        print("\nstopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
