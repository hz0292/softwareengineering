"""密码哈希与校验。

演示系统不保存明文密码，使用 PBKDF2-HMAC-SHA256 加盐哈希。
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

_ITERATIONS = 120_000
_ALGORITHM = "pbkdf2_sha256"


def hash_password(password: str, *, salt: str | None = None) -> str:
    """返回 ``pbkdf2_sha256$iterations$salt$digest`` 格式的哈希。"""
    if not password:
        raise ValueError("密码不能为空")
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), _ITERATIONS
    ).hex()
    return f"{_ALGORITHM}${_ITERATIONS}${salt}${digest}"


def verify_password(password: str, encoded: str) -> bool:
    """校验密码，使用常量时间比较避免时序攻击。"""
    try:
        algorithm, iterations, salt, digest = encoded.split("$", 3)
        if algorithm != _ALGORITHM:
            return False
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), int(iterations)
        ).hex()
        return hmac.compare_digest(actual, digest)
    except (ValueError, TypeError):
        return False
