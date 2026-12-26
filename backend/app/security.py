from __future__ import annotations

import hashlib
import hmac
import secrets

_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 64


def normalize_username(username: str) -> str:
    """Нормализует логин пользователя: удаляет пробелы по краям и приводит к нижнему регистру."""
    return username.strip().lower()


def hash_password(password: str) -> str:
    """Хеширует пароль в открытом виде с использованием scrypt и случайной соли."""
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    return f"scrypt${salt.hex()}${derived.hex()}"


def verify_password(password: str, password_hash: str) -> bool:
    """Проверяет пароль в открытом виде по сохранённому scrypt-хешу за константное время."""
    try:
        scheme, salt_hex, expected_hex = password_hash.split("$", 2)
    except ValueError:
        return False
    if scheme != "scrypt":
        return False
    try:
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(expected_hex)
    except ValueError:
        return False
    if len(salt) != 16 or len(expected) != _SCRYPT_DKLEN:
        return False
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    return hmac.compare_digest(derived, expected)


def generate_session_token() -> str:
    """Генерирует криптостойкий непрозрачный токен для cookie сессии."""
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    """Хеширует сырой токен cookie сессии алгоритмом SHA-256 для хранения в БД."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
