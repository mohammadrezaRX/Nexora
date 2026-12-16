"""Versioned, extensible command envelope for Nexora's private bot controls."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

_PROTOCOL = re.compile(
    r"^\[\[\[NX\|(?P<version>[1-9][0-9]*)\|"
    r"(?P<namespace>[A-Z][A-Z0-9_]*)\|(?P<action>[A-Z][A-Z0-9_]*)\|"
    r"(?P<payload>[A-Za-z0-9_-]{1,256})\]\]\]$"
)
MAX_COMMAND_CHARS = 512
CURRENT_VERSION = 1


@dataclass(frozen=True, slots=True)
class AdminCommand:
    version: int
    namespace: str
    action: str
    payload: str


def parse_admin_command(message: str) -> AdminCommand | None:
    """Parse only a complete Nexora envelope; ordinary chat text is untouched."""
    if not isinstance(message, str) or not message or len(message) > MAX_COMMAND_CHARS:
        return None
    match = _PROTOCOL.fullmatch(message.strip())
    if match is None:
        return None
    try:
        version = int(match.group("version"))
    except ValueError:
        return None
    if version != CURRENT_VERSION:
        return None
    return AdminCommand(
        version=version,
        namespace=match.group("namespace"),
        action=match.group("action"),
        payload=match.group("payload"),
    )


def format_admin_command(namespace: str, action: str, payload: str, *, version: int = CURRENT_VERSION) -> str:
    """Build a canonical command envelope for tests and future admin modules."""
    if not re.fullmatch(r"[A-Z][A-Z0-9_]*", namespace or ""):
        raise ValueError("Invalid command namespace.")
    if not re.fullmatch(r"[A-Z][A-Z0-9_]*", action or ""):
        raise ValueError("Invalid command action.")
    if not isinstance(payload, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", payload):
        raise ValueError("Invalid command payload.")
    if type(version) is not int or version < 1:
        raise ValueError("Invalid command version.")
    return f"[[[NX|{version}|{namespace}|{action}|{payload}]]]"


class AdminCommandRegistry:
    """Small registry that lets future modules add namespaced actions without changing the parser."""

    def __init__(self) -> None:
        self._handlers: dict[tuple[int, str, str], Callable] = {}
        self._authorization: dict[tuple[int, str, str], str] = {}

    def register(
        self, namespace: str, action: str, handler: Callable, *,
        version: int = CURRENT_VERSION, authorization: str = "owner",
    ) -> None:
        if not isinstance(namespace, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]*", namespace):
            raise ValueError("Invalid command namespace.")
        if not isinstance(action, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]*", action):
            raise ValueError("Invalid command action.")
        if type(version) is not int or version < 1:
            raise ValueError("Invalid command version.")
        if authorization not in {"owner", "target"}:
            raise ValueError("Invalid command authorization policy.")
        key = (version, namespace, action)
        if key in self._handlers:
            raise ValueError(f"Admin command already registered: {key}")
        if not callable(handler):
            raise TypeError("Admin command handler must be callable.")
        self._handlers[key] = handler
        self._authorization[key] = authorization

    def resolve(self, command: AdminCommand):
        return self._handlers.get((command.version, command.namespace, command.action))

    def authorization_for(self, command: AdminCommand) -> str | None:
        return self._authorization.get((command.version, command.namespace, command.action))
