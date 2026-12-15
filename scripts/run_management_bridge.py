"""Run Nexora's live bot-management API (separate from Test Lab Preview)."""
from __future__ import annotations

import argparse
import os
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.engine.management_bridge import ManagementBridgeServer

DATABASE = ROOT / "data" / "botbuilder.sqlite3"


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the local Nexora Management API.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--database", type=Path, default=DATABASE)
    parser.add_argument("--allow-lan", action="store_true")
    args = parser.parse_args()
    token = os.environ.get("NEXORA_MANAGEMENT_TOKEN", "").strip()
    generated = not token
    if generated:
        token = secrets.token_urlsafe(36)
    try:
        server = ManagementBridgeServer(token=token, database_path=args.database,
                                        host=args.host, port=args.port, allow_lan=args.allow_lan)
    except (OSError, ValueError) as exc:
        print(f"Management API could not start: {exc}", file=sys.stderr)
        return 2
    server.start()
    host, port = server.address
    print("Nexora Management API is running.")
    print(f"Address: http://{host}:{port}")
    print("Database-backed bot/account/role/permission management; no Rubika credentials are exposed.")
    if generated:
        print("Temporary admin Bearer token (copy into Nexora app):")
        print(token)
        print("This token expires when this process stops.")
    else:
        print("Bearer token loaded from NEXORA_MANAGEMENT_TOKEN (not displayed).")
    if args.allow_lan:
        print("LAN enabled only on the selected private interface. Do not expose this port publicly.")
    else:
        print("Loopback-only binding.")
    try:
        server.wait()
    except KeyboardInterrupt:
        print("\nStopping Management API...")
    finally:
        server.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
