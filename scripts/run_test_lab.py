"""Start the local NEXORA Test Lab Preview bridge.

By default the service binds only to 127.0.0.1. Use --allow-lan explicitly
before binding to a LAN interface. Set NEXORA_TESTLAB_TOKEN to reuse a token;
otherwise a random, process-local token is generated and printed once.
"""

from __future__ import annotations

import argparse
import os
import secrets
import sys

from src.engine.test_lab_bridge import PreviewBridgeServer


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the local offline NEXORA Test Lab Preview service."
    )
    parser.add_argument("--host", default="127.0.0.1",
                        help="Bind address. Defaults to loopback only.")
    parser.add_argument("--port", type=int, default=8765,
                        help="TCP port (default: 8765).")
    parser.add_argument("--allow-lan", action="store_true",
                        help="Explicitly allow a non-loopback LAN bind address.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    token = os.environ.get("NEXORA_TESTLAB_TOKEN", "").strip()
    generated = not token
    if generated:
        token = secrets.token_urlsafe(32)

    try:
        server = PreviewBridgeServer(
            token=token,
            host=args.host,
            port=args.port,
            allow_lan=args.allow_lan,
        )
    except (OSError, ValueError) as exc:
        print(f"Test Lab could not start: {exc}", file=sys.stderr)
        return 2

    server.start()
    host, port = server.address
    if host in {"0.0.0.0", "::"}:
        display_host = "0.0.0.0 (all IPv4 interfaces)"
    else:
        display_host = host

    print("NEXORA Test Lab Preview is running.")
    print(f"Bind address: {display_host}:{port}")
    print("Mode: offline Preview — production BotEngine, isolated in-memory session.")
    print("No Rubika API, bot token, publish or activation operation is available.")
    if generated:
        print("Temporary Bearer token (copy it into the Android Test Lab connection settings):")
        print(token)
        print("This token is lost when the service stops.")
    else:
        print("Bearer token: loaded from NEXORA_TESTLAB_TOKEN (value not displayed).")
    if args.allow_lan:
        print("WARNING: LAN access is enabled. Use only a trusted private network.")
        print("The bridge uses HTTP; do not expose this port to the public Internet.")
    else:
        print("Network access is restricted to this device (loopback only).")
    print("Press Ctrl+C to stop the service.")

    try:
        server._httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping NEXORA Test Lab Preview...")
    finally:
        server.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
