from __future__ import annotations

from .config import FERNET_KEY


def generate_fernet_key() -> str:
    from cryptography.fernet import Fernet
    return Fernet.generate_key().decode("utf-8")


def _fernet():
    if not FERNET_KEY:
        raise RuntimeError(
            "Не задан FERNET_KEY в .env. Сгенерируй его командой: "
            "python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'"
        )
    from cryptography.fernet import Fernet
    return Fernet(FERNET_KEY.encode("utf-8"))


def encrypt_secret(value: str) -> str:
    value = value or ""
    return _fernet().encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt_secret(value: str | None) -> str:
    if not value:
        return ""
    return _fernet().decrypt(value.encode("utf-8")).decode("utf-8")
