from __future__ import annotations

import base64
import getpass
import hashlib
import hmac
import json
import os
import secrets
import time
from dataclasses import dataclass

from dotenv import load_dotenv


load_dotenv()

SESSION_COOKIE_NAME = "kf_session"
DEFAULT_SESSION_TTL_SECONDS = 12 * 60 * 60
_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32
_TRUTHY = {"1", "true", "yes", "on"}
_FALSY = {"0", "false", "no", "off"}

_FALLBACK_SECRET = secrets.token_bytes(32).hex()


@dataclass(frozen=True, slots=True)
class AuthConfig:
    enabled: bool
    username: str
    password_hash: str
    session_secret: str
    ttl_seconds: int
    cookie_secure: bool | None

    @property
    def configured(self) -> bool:
        return bool(self.username and self.password_hash)


def load_auth_config() -> AuthConfig:
    raw_enabled = os.getenv("AUTH_ENABLED", "").strip().lower()
    username = os.getenv("AUTH_USERNAME", "").strip()
    password_hash = os.getenv("AUTH_PASSWORD_HASH", "").strip()
    session_secret = os.getenv("AUTH_SESSION_SECRET", "").strip() or _FALLBACK_SECRET

    raw_ttl = os.getenv("AUTH_SESSION_TTL_SECONDS", "").strip()
    try:
        ttl_seconds = int(raw_ttl) if raw_ttl else DEFAULT_SESSION_TTL_SECONDS
    except ValueError:
        ttl_seconds = DEFAULT_SESSION_TTL_SECONDS
    if ttl_seconds < 60:
        ttl_seconds = 60

    raw_secure = os.getenv("AUTH_COOKIE_SECURE", "").strip().lower()
    if raw_secure in _TRUTHY:
        cookie_secure: bool | None = True
    elif raw_secure in _FALSY:
        cookie_secure = False
    else:
        cookie_secure = None

    if raw_enabled in _TRUTHY:
        enabled = True
    elif raw_enabled in _FALSY:
        enabled = False
    else:
        enabled = bool(username or password_hash)

    return AuthConfig(
        enabled=enabled,
        username=username,
        password_hash=password_hash,
        session_secret=session_secret,
        ttl_seconds=ttl_seconds,
        cookie_secure=cookie_secure,
    )


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode((value + padding).encode("ascii"))


def hash_password(password: str, salt: bytes | None = None) -> str:
    if salt is None:
        salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    return f"scrypt${_b64encode(salt)}${_b64encode(digest)}"


def verify_password(password: str, encoded_hash: str) -> bool:
    parts = encoded_hash.split("$")
    if len(parts) != 3 or parts[0] != "scrypt":
        return False
    try:
        salt = _b64decode(parts[1])
        expected = _b64decode(parts[2])
    except Exception:
        return False
    if not salt or not expected:
        return False
    actual = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=len(expected),
    )
    return hmac.compare_digest(actual, expected)


def verify_credentials(username: str, password: str, config: AuthConfig) -> bool:
    if not config.configured:
        return False
    username_ok = hmac.compare_digest(
        username.encode("utf-8"),
        config.username.encode("utf-8"),
    )
    password_ok = verify_password(password, config.password_hash)
    return username_ok and password_ok


def create_session_token(username: str, secret: str, ttl_seconds: int) -> str:
    payload = {
        "u": username,
        "exp": int(time.time()) + ttl_seconds,
    }
    encoded_payload = _b64encode(
        json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    )
    signature = hmac.new(
        secret.encode("utf-8"),
        encoded_payload.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return f"{encoded_payload}.{_b64encode(signature)}"


def verify_session_token(token: str | None, config: AuthConfig) -> str | None:
    if not token or not config.configured:
        return None
    parts = token.split(".")
    if len(parts) != 2:
        return None
    encoded_payload, encoded_sig = parts
    expected_sig = _b64encode(
        hmac.new(
            config.session_secret.encode("utf-8"),
            encoded_payload.encode("ascii"),
            hashlib.sha256,
        ).digest()
    )
    if not hmac.compare_digest(encoded_sig, expected_sig):
        return None
    try:
        payload = json.loads(_b64decode(encoded_payload).decode("utf-8"))
    except Exception:
        return None
    if not isinstance(payload, dict):
        return None
    exp = payload.get("exp")
    user = payload.get("u")
    if isinstance(exp, bool) or not isinstance(exp, int) or exp <= int(time.time()):
        return None
    if not isinstance(user, str):
        return None
    if not hmac.compare_digest(user.encode("utf-8"), config.username.encode("utf-8")):
        return None
    return user


def main() -> None:
    password = getpass.getpass("輸入要設定的登入密碼（不會顯示在畫面上）: ")
    confirm = getpass.getpass("再次輸入密碼確認: ")
    if not password:
        raise SystemExit("密碼不可為空。")
    if password != confirm:
        raise SystemExit("兩次輸入的密碼不一致。")
    print("\n請將以下內容加入伺服器環境變數或本機 .env（切勿提交至 Git）：\n")
    print("AUTH_ENABLED=true")
    print("AUTH_USERNAME=你的帳號")
    print(f"AUTH_PASSWORD_HASH={hash_password(password)}")
    print(f"AUTH_SESSION_SECRET={secrets.token_urlsafe(32)}")


if __name__ == "__main__":
    main()
