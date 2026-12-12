"""Per-user Windows DPAPI credential vault. Tokens are never stored in SQLite."""

from __future__ import annotations

import ctypes
import os
import sys
from ctypes import wintypes
from pathlib import Path


class CredentialVaultError(RuntimeError):
    """Raised when credentials cannot be safely protected or retrieved."""


class UnsupportedCredentialPlatform(CredentialVaultError):
    pass


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def _require_windows() -> None:
    if sys.platform != "win32":
        raise UnsupportedCredentialPlatform(
            "The current credential vault uses Windows DPAPI and is available only on Windows."
        )


def _to_blob(data: bytes):
    buffer = ctypes.create_string_buffer(data, len(data))
    blob = _DATA_BLOB(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte)))
    return blob, buffer


def _protect(data: bytes) -> bytes:
    _require_windows()
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    source, source_buffer = _to_blob(data)
    target = _DATA_BLOB()
    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB), wintypes.LPCWSTR, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_DATA_BLOB),
    ]
    crypt32.CryptProtectData.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    if not crypt32.CryptProtectData(
        ctypes.byref(source), "Rubika Bot Builder credential", None, None, None, 0x1,
        ctypes.byref(target),
    ):
        raise CredentialVaultError("Windows could not encrypt the bot credential.")
    try:
        return ctypes.string_at(target.pbData, target.cbData)
    finally:
        kernel32.LocalFree(target.pbData)


def _unprotect(data: bytes) -> bytes:
    _require_windows()
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    source, source_buffer = _to_blob(data)
    target = _DATA_BLOB()
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB), ctypes.POINTER(wintypes.LPWSTR), ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_DATA_BLOB),
    ]
    crypt32.CryptUnprotectData.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    if not crypt32.CryptUnprotectData(
        ctypes.byref(source), None, None, None, None, 0x1, ctypes.byref(target)
    ):
        raise CredentialVaultError("Windows could not decrypt the bot credential for this user.")
    try:
        return ctypes.string_at(target.pbData, target.cbData)
    finally:
        kernel32.LocalFree(target.pbData)


class WindowsDPAPIVault:
    """Encrypt credentials for the current Windows user and store opaque blobs."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory

    def _path(self, credential_id: str) -> Path:
        if not credential_id or any(ch not in "0123456789abcdef-" for ch in credential_id.lower()):
            raise ValueError("Invalid credential identifier.")
        return self.directory / f"{credential_id}.dpapi"

    def save(self, credential_id: str, secret: str) -> None:
        if not secret or "\n" in secret or "\r" in secret:
            raise ValueError("Credential must be a non-empty single-line value.")
        encrypted = _protect(secret.encode("utf-8"))
        self.directory.mkdir(parents=True, exist_ok=True)
        destination = self._path(credential_id)
        temporary = destination.with_suffix(".tmp")
        try:
            with temporary.open("wb") as handle:
                handle.write(encrypted)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, destination)
        finally:
            if temporary.exists():
                temporary.unlink()

    def load(self, credential_id: str) -> str:
        path = self._path(credential_id)
        try:
            encrypted = path.read_bytes()
        except FileNotFoundError:
            raise CredentialVaultError("Credential file is missing.") from None
        try:
            return _unprotect(encrypted).decode("utf-8")
        except UnicodeDecodeError:
            raise CredentialVaultError("Decrypted credential has an invalid encoding.") from None

    def delete(self, credential_id: str) -> None:
        path = self._path(credential_id)
        try:
            path.unlink()
        except FileNotFoundError:
            pass
