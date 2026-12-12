"""Authenticated local HTTP bridge for NEXORA's offline Test Lab Preview.

The bridge accepts validated NXB snapshots and routes every turn through the
production PreviewSessionManager/BotEngine. It has no Rubika API adapter and
never publishes or activates a bot.
"""

from __future__ import annotations

import asyncio
import hmac
import ipaddress
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlsplit

from src.engine.nxb_package import HEADER, MAX_PACKAGE_BYTES, NxbPackageError
from src.engine.test_lab import PreviewSession, PreviewSessionManager, PreviewTurn


MAX_NXB_BYTES = HEADER.size + MAX_PACKAGE_BYTES
MAX_JSON_BYTES = 16 * 1024
MAX_TURN_WAIT_SECONDS = 40.0


class PreviewBridgeError(RuntimeError):
    """A safe, client-visible bridge request error."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


class _AsyncLoopThread:
    """One persistent asyncio loop shared by all HTTP worker threads."""

    def __init__(self) -> None:
        self._ready = threading.Event()
        self._closed = False
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread = threading.Thread(
            target=self._run,
            name="NEXORA-TestLab-AsyncLoop",
            daemon=True,
        )
        self._thread.start()
        if not self._ready.wait(timeout=5.0) or self._loop is None:
            raise RuntimeError("The Test Lab async loop could not be started.")

    def _run(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        self._ready.set()
        loop.run_forever()

        pending = asyncio.all_tasks(loop)
        for task in pending:
            task.cancel()
        if pending:
            loop.run_until_complete(
                asyncio.gather(*pending, return_exceptions=True)
            )
        loop.close()

    def submit(self, coroutine, timeout: float = MAX_TURN_WAIT_SECONDS):
        if self._closed or self._loop is None:
            raise RuntimeError("The Test Lab async loop is closed.")
        future = asyncio.run_coroutine_threadsafe(coroutine, self._loop)
        try:
            return future.result(timeout=timeout)
        except TimeoutError:
            future.cancel()
            raise

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        loop = self._loop
        if loop is not None:
            loop.call_soon_threadsafe(loop.stop)
        self._thread.join(timeout=5.0)


def _event_payload(event) -> dict[str, Any]:
    return {
        "event_id": event.event_id,
        "direction": event.direction,
        "kind": event.kind,
        "text": event.text,
        "rows": [list(row) for row in event.rows],
        "button_ids": [list(row) for row in event.button_ids],
        "metadata": dict(event.metadata),
    }


def _turn_payload(
    session_id: str, turn: PreviewTurn,
    variables: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    result = turn.result
    return {
        "session_id": session_id,
        "variables": variables or {},
        "input_event": _event_payload(turn.input_event),
        "output_events": [
            _event_payload(event) for event in turn.output_events
        ],
        "result": {
            "status": result.status,
            "steps": result.steps,
            "error_code": result.error_code,
            "failed_node_id": result.failed_node_id,
            "execution_id": result.execution_id,
            "trace": [
                {
                    "step_index": step.step_index,
                    "node_id": step.node_id,
                    "node_kind": step.node_kind,
                    "status": step.status,
                    "duration_ms": round(step.duration_ms, 3),
                    "error_code": step.error_code,
                }
                for step in result.trace
            ],
        },
    }


class PreviewBridgeServer:
    """Token-authenticated local/LAN bridge for isolated preview sessions."""

    def __init__(
        self,
        *,
        token: str,
        host: str = "127.0.0.1",
        port: int = 8765,
        allow_lan: bool = False,
        session_manager: PreviewSessionManager | None = None,
    ) -> None:
        if (not isinstance(token, str) or len(token) < 32
                or not token.isascii() or "\n" in token or "\r" in token):
            raise ValueError("The Test Lab bearer token must be at least 32 ASCII characters.")
        if not isinstance(port, int) or isinstance(port, bool) or not 0 <= port <= 65535:
            raise ValueError("The Test Lab port must be between 0 and 65535.")
        if not isinstance(host, str) or not host.strip():
            raise ValueError("A bind host is required.")

        normalized_host = host.strip()
        if normalized_host.lower() == "localhost":
            normalized_host = "127.0.0.1"
        try:
            parsed_host = ipaddress.ip_address(normalized_host)
        except ValueError:
            raise ValueError("Use a loopback or private IPv4 address for the Test Lab bind.") from None

        if parsed_host.version != 4:
            raise ValueError("The Test Lab bridge currently supports IPv4 bind addresses only.")
        is_loopback = parsed_host.is_loopback
        if parsed_host.is_unspecified:
            raise ValueError("Binding to all network interfaces is not permitted.")
        is_lan_address = parsed_host.is_private or parsed_host.is_link_local
        if not is_lan_address:
            raise ValueError("Only loopback or a specific private/link-local IPv4 address can be used.")
        if not is_loopback and not allow_lan:
            raise ValueError("Non-loopback binding requires explicit --allow-lan permission.")

        self.token = token
        self.host = normalized_host
        self.session_manager = session_manager or PreviewSessionManager()
        self._session_lock = threading.RLock()
        self._async_loop = _AsyncLoopThread()
        self._started = False
        self._closed = False
        self._serve_thread: threading.Thread | None = None

        bridge = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            server_version = "NEXORA-TestLab/1"
            sys_version = ""

            def setup(self) -> None:
                super().setup()
                self.connection.settimeout(30.0)

            def log_message(self, _format: str, *_args) -> None:
                # Do not log request content, bearer tokens or session messages.
                return

            def _respond(self, status: int, payload: dict[str, Any]) -> None:
                body = json.dumps(
                    payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False
                ).encode("utf-8")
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

            def _authorize(self) -> bool:
                supplied = self.headers.get("Authorization", "")
                prefix = "Bearer "
                candidate = supplied[len(prefix):] if supplied.startswith(prefix) else ""
                return bool(candidate) and hmac.compare_digest(candidate, bridge.token)

            def _read_body(self, limit: int) -> bytes:
                raw_length = self.headers.get("Content-Length")
                if raw_length is None:
                    raise PreviewBridgeError(
                        411, "content_length_required",
                        "Content-Length header is required.",
                    )
                try:
                    length = int(raw_length)
                except (TypeError, ValueError):
                    raise PreviewBridgeError(
                        400, "invalid_content_length",
                        "Content-Length header is invalid.",
                    ) from None
                if length < 0:
                    raise PreviewBridgeError(
                        400, "invalid_content_length",
                        "Content-Length header is invalid.",
                    )
                if length > limit:
                    raise PreviewBridgeError(
                        413, "payload_too_large",
                        "The request body exceeds the allowed size.",
                    )
                body = self.rfile.read(length)
                if len(body) != length:
                    raise PreviewBridgeError(
                        400, "incomplete_body",
                        "The request body ended unexpectedly.",
                    )
                return body

            def _read_json(self) -> dict[str, Any]:
                content_type = self.headers.get("Content-Type", "")
                if content_type.split(";", 1)[0].strip().lower() != "application/json":
                    raise PreviewBridgeError(
                        415, "unsupported_media_type",
                        "Content-Type must be application/json.",
                    )
                body = self._read_body(MAX_JSON_BYTES)
                try:
                    value = json.loads(body.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    raise PreviewBridgeError(
                        400, "invalid_json", "The request body is not valid UTF-8 JSON."
                    ) from None
                if not isinstance(value, dict):
                    raise PreviewBridgeError(
                        400, "invalid_json_shape", "The JSON body must be an object."
                    )
                return value

            def _session(self, session_id: str) -> PreviewSession:
                with bridge._session_lock:
                    try:
                        return bridge.session_manager.get(session_id)
                    except KeyError:
                        raise PreviewBridgeError(
                            404, "session_not_found", "Preview session was not found."
                        ) from None

            def do_GET(self) -> None:
                if not self._authorize():
                    self._error(401, "unauthorized", "A valid Bearer token is required.")
                    return
                path = urlsplit(self.path).path
                if path == "/v1/health":
                    self._respond(200, {
                        "ok": True,
                        "service": "nexora-test-lab",
                        "api_version": 1,
                        "mode": "offline-preview",
                    })
                    return
                parts = path.strip("/").split("/")
                if len(parts) == 4 and parts[:2] == ["v1", "sessions"] and parts[3] == "state":
                    try:
                        session = self._session(parts[2])

                        async def snapshot():
                            return session.variable_snapshot()

                        values = bridge._async_loop.submit(snapshot())
                        self._respond(200, {
                            "session_id": session.session_id,
                            "variables": values,
                        })
                    except PreviewBridgeError as exc:
                        self._error(exc.status, exc.code, exc.message)
                    except Exception:
                        self._error(500, "preview_error", "Preview state could not be read.")
                    return
                self._error(404, "not_found", "The requested endpoint was not found.")

            def do_POST(self) -> None:
                if not self._authorize():
                    self._error(401, "unauthorized", "A valid Bearer token is required.")
                    return
                path = urlsplit(self.path).path

                if path == "/v1/sessions":
                    try:
                        content_type = self.headers.get("Content-Type", "")
                        if content_type.split(";", 1)[0].strip().lower() not in {
                            "application/octet-stream",
                            "application/vnd.nexora.nxb",
                        }:
                            raise PreviewBridgeError(
                                415, "unsupported_media_type",
                                "Send an NXB package as application/octet-stream.",
                            )
                        package = self._read_body(MAX_NXB_BYTES)
                        with bridge._session_lock:
                            session = bridge.session_manager.create_from_nxb(package)
                        self._respond(201, {
                            "session_id": session.session_id,
                            "version": session.definition.version,
                            "mode": "offline-preview",
                        })
                    except PreviewBridgeError as exc:
                        self._error(exc.status, exc.code, exc.message)
                    except (NxbPackageError, ValueError) as exc:
                        self._error(400, "invalid_nxb_package", str(exc))
                    except Exception:
                        self._error(500, "preview_create_failed", "Preview session could not be created.")
                    return

                parts = path.strip("/").split("/")
                if len(parts) != 4 or parts[:2] != ["v1", "sessions"]:
                    self._error(404, "not_found", "The requested endpoint was not found.")
                    return
                session_id, action = parts[2], parts[3]

                try:
                    session = self._session(session_id)
                    if action == "messages":
                        payload = self._read_json()
                        if set(payload).difference({"text", "button_id"}):
                            raise PreviewBridgeError(
                                400, "unsupported_fields",
                                "Only text and button_id are accepted.",
                            )
                        text = payload.get("text", "")
                        button_id = payload.get("button_id")
                        if not isinstance(text, str):
                            raise PreviewBridgeError(
                                400, "invalid_text", "The text field must be a string."
                            )
                        if button_id is not None and not isinstance(button_id, str):
                            raise PreviewBridgeError(
                                400, "invalid_button_id", "The button_id field must be text or null."
                            )
                        turn = bridge._async_loop.submit(
                            session.submit_message(text, button_id=button_id)
                        )
                        self._respond(200, _turn_payload(session_id, turn, session.variable_snapshot()))
                        return

                    if action == "reset":
                        if self.headers.get("Content-Length", "0") not in {"0", ""}:
                            raise PreviewBridgeError(
                                400, "unexpected_body", "Reset does not accept a request body."
                            )
                        bridge._async_loop.submit(session.reset())
                        self._respond(200, {"session_id": session_id, "reset": True})
                        return

                    self._error(404, "not_found", "The requested endpoint was not found.")
                except PreviewBridgeError as exc:
                    self._error(exc.status, exc.code, exc.message)
                except KeyError:
                    self._error(404, "session_not_found", "Preview session was not found.")
                except ValueError as exc:
                    self._error(400, "invalid_preview_input", str(exc))
                except TimeoutError:
                    self._error(504, "preview_timeout", "The preview turn exceeded its time limit.")
                except Exception:
                    self._error(500, "preview_execution_failed", "The preview turn could not be completed.")

            def do_DELETE(self) -> None:
                if not self._authorize():
                    self._error(401, "unauthorized", "A valid Bearer token is required.")
                    return
                parts = urlsplit(self.path).path.strip("/").split("/")
                if len(parts) != 3 or parts[:2] != ["v1", "sessions"]:
                    self._error(404, "not_found", "The requested endpoint was not found.")
                    return
                session_id = parts[2]
                with bridge._session_lock:
                    try:
                        bridge.session_manager.get(session_id)
                    except KeyError:
                        self._error(404, "session_not_found", "Preview session was not found.")
                        return
                    bridge.session_manager.close(session_id)
                self._respond(200, {"session_id": session_id, "closed": True})

        try:
            self._httpd = ThreadingHTTPServer((self.host, port), Handler)
        except Exception:
            self._async_loop.close()
            raise
        self._httpd.daemon_threads = True
        self.host, self.port = self._httpd.server_address[:2]

    @property
    def address(self) -> tuple[str, int]:
        return self.host, self.port

    def start(self) -> None:
        if self._closed:
            raise RuntimeError("The Test Lab bridge is closed.")
        if self._started:
            return
        self._started = True
        self._serve_thread = threading.Thread(
            target=self._httpd.serve_forever,
            name="NEXORA-TestLab-HTTP",
            daemon=True,
        )
        self._serve_thread.start()

    def wait(self) -> None:
        """Block the calling thread until the HTTP service is stopped."""
        if not self._started:
            self.start()
        if self._serve_thread is not None:
            self._serve_thread.join()

    def close(self) -> None:
        if self._closed:
            return
        if self._started:
            self._httpd.shutdown()
            if self._serve_thread is not None:
                self._serve_thread.join(timeout=5.0)
            self._started = False
        self._httpd.server_close()
        self._async_loop.close()
        self._closed = True

    def __enter__(self) -> "PreviewBridgeServer":
        self.start()
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()
