from __future__ import annotations

import base64
import getpass
import hashlib
import secrets


ITERATIONS = 600_000


def encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def main() -> None:
    password = getpass.getpass("GitHub Pages 存取密碼（至少 12 個字元）: ")
    if len(password) < 12:
        raise SystemExit("密碼至少需要 12 個字元。")
    confirmation = getpass.getpass("再次輸入密碼: ")
    if password != confirmation:
        raise SystemExit("兩次輸入的密碼不一致。")

    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    print(f"pbkdf2_sha256${ITERATIONS}${encode(salt)}${encode(derived)}")


if __name__ == "__main__":
    main()
