from __future__ import annotations

import os
import re
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
PLACEHOLDER = "__PAGES_PASSWORD_HASH__"
HASH_PATTERN = re.compile(r"pbkdf2_sha256\$[0-9]{6,}\$[A-Za-z0-9_-]+\$[A-Za-z0-9_-]+\Z")


def main() -> None:
    password_hash = os.environ.get("PAGES_PASSWORD_HASH", "").strip()
    if not HASH_PATTERN.fullmatch(password_hash):
        raise SystemExit("Set the PAGES_PASSWORD_HASH GitHub Actions secret to a generated hash.")

    html = (ROOT / "index.html").read_text(encoding="utf-8")
    if html.count(PLACEHOLDER) != 1:
        raise SystemExit("Expected exactly one password hash placeholder in index.html.")

    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)
    (DIST / "index.html").write_text(html.replace(PLACEHOLDER, password_hash), encoding="utf-8")
    shutil.copytree(ROOT / "app" / "static", DIST / "app" / "static")


if __name__ == "__main__":
    main()
