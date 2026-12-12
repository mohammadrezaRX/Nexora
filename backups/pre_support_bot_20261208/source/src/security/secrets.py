"""Local secret loading. Never log or return secret values in diagnostics."""


from pathlib import Path


class SecretConfigurationError(RuntimeError):
    pass


def load_central_bot_token(path: Path) -> str:
    if not path.is_file():
        raise SecretConfigurationError(f"Token file not found: {path.name}")

    token = path.read_text(encoding="utf-8").strip()
    if not token:
        raise SecretConfigurationError("Token file is empty.")
    if "\n" in token or "\r" in token:
        raise SecretConfigurationError("Token file must contain one token on a single line.")
    return token
