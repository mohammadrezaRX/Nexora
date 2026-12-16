"""Authenticated local management API for live Nexora bot configuration.

This service is deliberately separate from the offline Test Lab Preview bridge.
It exposes only database-backed management operations and never executes bot
messages or exposes Rubika credentials.
"""
from __future__ import annotations

import hmac
import ipaddress
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from src.storage.access_control import AccessControlError, SQLiteAccessControlStore
from src.storage.capability_store import SQLiteCapabilityStore
from src.storage.database import initialize_database, managed_connection, transaction

MAX_JSON_BYTES = 16 * 1024


class ManagementBridgeError(RuntimeError):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


class ManagementBridgeServer:
    """Bearer-authenticated local/LAN API for per-bot management data."""

    def __init__(
        self, *, token: str, database_path: str | Path,
        host: str = "127.0.0.1", port: int = 8766, allow_lan: bool = False,
    ) -> None:
        if (not isinstance(token, str) or len(token) < 32 or not token.isascii()
                or "\n" in token or "\r" in token):
            raise ValueError("The management bearer token must be at least 32 ASCII characters.")
        if not isinstance(port, int) or isinstance(port, bool) or not 0 <= port <= 65535:
            raise ValueError("The management port must be between 0 and 65535.")
        if not isinstance(host, str) or not host.strip():
            raise ValueError("A bind host is required.")
        normalized = "127.0.0.1" if host.strip().lower() == "localhost" else host.strip()
        try:
            address = ipaddress.ip_address(normalized)
        except ValueError:
            raise ValueError("Use a loopback or private IPv4 bind address.") from None
        if address.version != 4 or address.is_unspecified:
            raise ValueError("Only a specific loopback/private IPv4 address is allowed.")
        if not (address.is_loopback or address.is_private or address.is_link_local):
            raise ValueError("Public network binding is not permitted.")
        if not address.is_loopback and not allow_lan:
            raise ValueError("LAN binding requires explicit --allow-lan.")

        self.token = token
        self.database_path = Path(database_path)
        initialize_database(self.database_path)
        self.access = SQLiteAccessControlStore(self.database_path)
        self.capabilities = SQLiteCapabilityStore(self.database_path)
        self.host, self.port = normalized, port
        self._started = False
        self._closed = False
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            server_version = "NEXORA-Management/1"
            sys_version = ""

            def log_message(self, _format, *_args) -> None:
                return

            def _respond(self, status: int, payload: dict[str, Any]) -> None:
                body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"),
                                   allow_nan=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(body)
                self.close_connection = True

            def _error(self, status: int, code: str, message: str) -> None:
                self._respond(status, {"error": code, "message": message})

            def _authorized(self) -> bool:
                supplied = self.headers.get("Authorization", "")
                candidate = supplied[7:] if supplied.startswith("Bearer ") else ""
                return bool(candidate) and hmac.compare_digest(candidate, bridge.token)

            def _json(self) -> dict[str, Any]:
                if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                    raise ManagementBridgeError(415, "unsupported_media_type", "Content-Type must be application/json.")
                raw = self.headers.get("Content-Length")
                try:
                    size = int(raw) if raw is not None else -1
                except ValueError:
                    size = -1
                if size < 0:
                    raise ManagementBridgeError(411, "content_length_required", "A valid Content-Length is required.")
                if size > MAX_JSON_BYTES:
                    raise ManagementBridgeError(413, "payload_too_large", "Request body is too large.")
                data = self.rfile.read(size)
                if len(data) != size:
                    raise ManagementBridgeError(400, "incomplete_body", "Request body is incomplete.")
                try:
                    value = json.loads(data.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    raise ManagementBridgeError(400, "invalid_json", "Request body is not valid UTF-8 JSON.") from None
                if not isinstance(value, dict):
                    raise ManagementBridgeError(400, "invalid_json_shape", "JSON body must be an object.")
                return value

            def _bot(self, bot_id: str) -> dict[str, Any]:
                bot_id = unquote(bot_id)
                with managed_connection(bridge.database_path) as connection:
                    row = connection.execute(
                        "SELECT bot_id, owner_user_id, display_name, platform_bot_id, status, active_version "
                        "FROM bots WHERE bot_id=? AND status!='deleted'", (bot_id,)
                    ).fetchone()
                if row is None:
                    raise ManagementBridgeError(404, "bot_not_found", "Bot was not found.")
                return dict(row)

            def _snapshot(self, bot_id: str) -> dict[str, Any]:
                bot = self._bot(bot_id)
                return {
                    "bot": bot,
                    "capabilities": bridge.capabilities.list_for_bot(bot_id, include_inactive=True),
                    "accounts": bridge.access.list_accounts(bot_id),
                    "permissions": bridge.access.list_permissions(bot_id),
                    "roles": bridge.access.list_roles(bot_id),
                }

            def _dispatch(self, method: str) -> None:
                if not self._authorized():
                    self._error(401, "unauthorized", "A valid Bearer token is required.")
                    return
                path = urlsplit(self.path).path
                try:
                    if method == "GET" and path == "/v1/health":
                        self._respond(200, {"ok": True, "service": "nexora-management", "api_version": 1})
                        return
                    if method == "GET" and path == "/v1/bots":
                        with managed_connection(bridge.database_path) as connection:
                            rows = connection.execute(
                                "SELECT bot_id, owner_user_id, display_name, platform_bot_id, status, active_version "
                                "FROM bots WHERE status!='deleted' ORDER BY created_at DESC"
                            ).fetchall()
                        self._respond(200, {"bots": [dict(row) for row in rows]})
                        return
                    parts = [unquote(item) for item in path.strip("/").split("/")]
                    if len(parts) < 3 or parts[:2] != ["v1", "bots"]:
                        raise ManagementBridgeError(404, "not_found", "Endpoint was not found.")
                    bot_id = parts[2]
                    self._bot(bot_id)
                    if method == "GET" and len(parts) == 4 and parts[3] == "management":
                        self._respond(200, self._snapshot(bot_id))
                        return
                    if method == "POST" and len(parts) == 4 and parts[3] == "ownership":
                        data = self._json()
                        required = {"current_owner_user_id", "new_owner_user_id", "confirmation_bot_id"}
                        if set(data) != required:
                            raise ManagementBridgeError(
                                400, "invalid_fields",
                                "current_owner_user_id, new_owner_user_id and confirmation_bot_id are required."
                            )
                        values = (data["current_owner_user_id"], data["new_owner_user_id"],
                                  data["confirmation_bot_id"])
                        if any(not isinstance(value, str) or not value.strip() or len(value.strip()) > 128
                               for value in values):
                            raise ManagementBridgeError(400, "invalid_fields",
                                                        "Ownership identifiers must be non-empty text up to 128 characters.")
                        expected_owner, new_owner, confirmation = (value.strip() for value in values)
                        if confirmation != bot_id:
                            raise ManagementBridgeError(400, "confirmation_mismatch",
                                                        "The bot ID confirmation does not match.")
                        if expected_owner == new_owner:
                            raise ManagementBridgeError(400, "same_owner",
                                                        "The new owner must be different from the current owner.")
                        with transaction(bridge.database_path) as connection:
                            current = connection.execute(
                                "SELECT owner_user_id FROM bots WHERE bot_id=? AND status!='deleted'",
                                (bot_id,)
                            ).fetchone()
                            if current is None:
                                raise ManagementBridgeError(404, "bot_not_found", "Bot was not found.")
                            if current["owner_user_id"] != expected_owner:
                                raise ManagementBridgeError(409, "ownership_changed",
                                                            "The bot owner changed. Refresh and try again.")
                            recipient = connection.execute(
                                "SELECT account_status FROM users WHERE user_id=?", (new_owner,)
                            ).fetchone()
                            if recipient is None or recipient["account_status"] != "active":
                                raise ManagementBridgeError(404, "new_owner_unavailable",
                                                            "The new owner does not exist or is not active.")
                            owned_count = connection.execute(
                                "SELECT COUNT(*) FROM bots WHERE owner_user_id=? AND status!='deleted'",
                                (new_owner,)
                            ).fetchone()[0]
                            if owned_count >= 10:
                                raise ManagementBridgeError(409, "bot_limit_reached",
                                                            "The new owner already has the maximum of 10 bots.")
                            cursor = connection.execute(
                                "UPDATE bots SET owner_user_id=?, updated_at=CURRENT_TIMESTAMP "
                                "WHERE bot_id=? AND owner_user_id=? AND status!='deleted'",
                                (new_owner, bot_id, expected_owner)
                            )
                            if cursor.rowcount != 1:
                                raise ManagementBridgeError(409, "ownership_changed",
                                                            "The bot owner changed. Refresh and try again.")
                            connection.execute(
                                "INSERT INTO bot_ownership_transfers "
                                "(bot_id, previous_owner_user_id, new_owner_user_id) VALUES (?, ?, ?)",
                                (bot_id, expected_owner, new_owner)
                            )
                        self._respond(200, {
                            "transferred": True, "bot_id": bot_id,
                            "previous_owner_user_id": expected_owner, "owner_user_id": new_owner
                        })
                        return
                    if method == "POST" and len(parts) == 4 and parts[3] == "accounts":
                        data = self._json()
                        allowed = {"platform_user_id", "display_name"}
                        if set(data) - allowed or "platform_user_id" not in data:
                            raise ManagementBridgeError(400, "invalid_fields", "platform_user_id is required; only display_name is optional.")
                        result = bridge.access.add_account(bot_id, data["platform_user_id"], display_name=data.get("display_name"))
                        self._respond(201, {"account": result})
                        return
                    if len(parts) >= 5 and parts[3] == "accounts":
                        user_id = parts[4]
                        if method == "PATCH" and len(parts) == 5:
                            data = self._json()
                            if set(data) != {"is_active"} or type(data["is_active"]) is not bool:
                                raise ManagementBridgeError(400, "invalid_fields", "is_active boolean is required.")
                            if not bridge.access.set_account_active(bot_id, user_id, data["is_active"]):
                                raise ManagementBridgeError(404, "account_not_found", "Account was not found.")
                            self._respond(200, {"updated": True})
                            return
                        if method == "DELETE" and len(parts) == 5:
                            if not bridge.access.remove_account(bot_id, user_id):
                                raise ManagementBridgeError(404, "account_not_found", "Account was not found.")
                            self._respond(200, {"removed": True})
                            return
                        if method == "POST" and len(parts) == 6 and parts[5] in {"roles", "permissions"}:
                            data = self._json()
                            field = "role_key" if parts[5] == "roles" else "permission_key"
                            if set(data) != {field, "enabled"} or type(data["enabled"]) is not bool:
                                raise ManagementBridgeError(400, "invalid_fields", f"{field} and enabled boolean are required.")
                            action = (bridge.access.assign_role if parts[5] == "roles" else bridge.access.grant_permission) if data["enabled"] else (bridge.access.unassign_role if parts[5] == "roles" else bridge.access.revoke_permission)
                            changed = action(bot_id, user_id, data[field])
                            self._respond(200, {"changed": changed})
                            return
                    if method == "POST" and len(parts) == 4 and parts[3] == "permissions":
                        data = self._json()
                        if set(data) - {"permission_key", "title", "description"} or "permission_key" not in data:
                            raise ManagementBridgeError(400, "invalid_fields", "permission_key is required.")
                        self._respond(201, {"permission": bridge.access.define_permission(bot_id, data["permission_key"], title=data.get("title"), description=data.get("description"))})
                        return
                    if method == "DELETE" and len(parts) == 5 and parts[3] == "permissions":
                        if not bridge.access.remove_permission(bot_id, parts[4]):
                            raise ManagementBridgeError(404, "permission_not_found", "Permission was not found.")
                        self._respond(200, {"removed": True})
                        return
                    if method == "POST" and len(parts) == 4 and parts[3] == "roles":
                        data = self._json()
                        if set(data) - {"role_key", "title"} or "role_key" not in data:
                            raise ManagementBridgeError(400, "invalid_fields", "role_key is required.")
                        self._respond(201, {"role": bridge.access.create_role(bot_id, data["role_key"], title=data.get("title"))})
                        return
                    if method == "DELETE" and len(parts) == 5 and parts[3] == "roles":
                        if not bridge.access.delete_role(bot_id, parts[4]):
                            raise ManagementBridgeError(404, "role_not_found", "Role was not found.")
                        self._respond(200, {"removed": True})
                        return
                    if method == "POST" and len(parts) == 6 and parts[3] == "roles" and parts[5] == "permissions":
                        data = self._json()
                        if set(data) != {"permission_key", "enabled"} or type(data["enabled"]) is not bool:
                            raise ManagementBridgeError(400, "invalid_fields", "permission_key and enabled boolean are required.")
                        action = bridge.access.grant_permission_to_role if data["enabled"] else bridge.access.revoke_permission_from_role
                        changed = action(bot_id, parts[4], data["permission_key"])
                        self._respond(200, {"changed": changed})
                        return
                    raise ManagementBridgeError(404, "not_found", "Endpoint was not found.")
                except ManagementBridgeError as exc:
                    self._error(exc.status, exc.code, exc.message)
                except AccessControlError as exc:
                    self._error(400, "invalid_management_input", str(exc))
                except (TypeError, ValueError) as exc:
                    self._error(400, "invalid_management_input", str(exc))
                except Exception:
                    self._error(500, "management_error", "Management operation could not be completed.")

            def do_GET(self): self._dispatch("GET")
            def do_POST(self): self._dispatch("POST")
            def do_PATCH(self): self._dispatch("PATCH")
            def do_DELETE(self): self._dispatch("DELETE")

        self._httpd = ThreadingHTTPServer((self.host, self.port), Handler)
        self._httpd.daemon_threads = True
        self.host, self.port = self._httpd.server_address[:2]
        self._thread: threading.Thread | None = None

    @property
    def address(self) -> tuple[str, int]:
        return self.host, self.port

    def start(self) -> None:
        if self._closed:
            raise RuntimeError("The Management bridge is closed.")
        if self._started:
            return
        self._started = True
        self._thread = threading.Thread(target=self._httpd.serve_forever,
                                        name="NEXORA-Management-HTTP", daemon=True)
        self._thread.start()

    def wait(self) -> None:
        if not self._started:
            self.start()
        if self._thread is not None:
            self._thread.join()

    def close(self) -> None:
        if self._closed:
            return
        if self._started:
            self._httpd.shutdown()
            if self._thread is not None:
                self._thread.join(timeout=5)
        self._httpd.server_close()
        self._started = False
        self._closed = True

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
