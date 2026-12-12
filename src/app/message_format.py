"""Small plain-text presentation system for consistent Persian chat screens."""

from __future__ import annotations

import unicodedata


def clean_text(value: str) -> str:
    """Normalize user-facing text while preserving line breaks and Persian characters."""
    value = unicodedata.normalize("NFC", str(value))
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    return "".join(
        char for char in value
        if char in "\n\t" or ord(char) >= 32 and ord(char) != 127
    ).strip()


def screen(title: str, body: str, *, icon: str = "🤖", footer: str | None = None) -> str:
    title = clean_text(title)
    body = clean_text(body)
    lines = [f"{icon}  {title}", "━━━━━━━━━━━━━━━━━━━━"]
    if body:
        lines.extend(body.splitlines())
    if footer:
        lines.extend(("", clean_text(footer)))
    return "\n".join(lines)


def success(title: str, body: str = "") -> str:
    return screen(title, body, icon="✅")


def warning(title: str, body: str = "") -> str:
    return screen(title, body, icon="⚠️")


def error(title: str, body: str = "") -> str:
    return screen(title, body, icon="⛔")


def info(title: str, body: str = "") -> str:
    return screen(title, body, icon="ℹ️")
