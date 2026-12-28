from fastapi.testclient import TestClient

from app.auth import (
    SESSION_COOKIE_NAME,
    create_session_token,
    hash_password,
    load_auth_config,
    verify_password,
    verify_session_token,
)
from app.main import app


def _enable_auth(monkeypatch, username: str = "admin", password: str = "s3cr3t-pass!") -> None:
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("AUTH_USERNAME", username)
    monkeypatch.setenv("AUTH_PASSWORD_HASH", hash_password(password))
    monkeypatch.setenv("AUTH_SESSION_SECRET", "test-session-secret-key")
    monkeypatch.setenv("AUTH_COOKIE_SECURE", "false")


def test_password_hash_and_verify() -> None:
    encoded = hash_password("correct-horse-battery")
    assert encoded.startswith("scrypt$")
    assert "correct-horse-battery" not in encoded
    assert verify_password("correct-horse-battery", encoded)
    assert not verify_password("wrong-password", encoded)
    assert not verify_password("anything", "invalid-format")


def test_session_token_roundtrip_and_tamper_rejection(monkeypatch) -> None:
    _enable_auth(monkeypatch)
    config = load_auth_config()
    token = create_session_token("admin", config.session_secret, 300)
    assert verify_session_token(token, config) == "admin"
    assert verify_session_token(token + "x", config) is None
    expired = create_session_token("admin", config.session_secret, -10)
    assert verify_session_token(expired, config) is None


def test_auth_protects_routes_when_enabled(monkeypatch) -> None:
    _enable_auth(monkeypatch)
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/static/app.css").status_code == 200
        assert client.get("/login").status_code == 200

        index_response = client.get("/", follow_redirects=False)
        assert index_response.status_code == 303
        assert index_response.headers["location"] == "/login"

        assert client.get("/api/sources").status_code == 401
        assert client.get("/api/search?q=AI").status_code == 401


def test_login_flow_and_logout(monkeypatch) -> None:
    _enable_auth(monkeypatch, username="bruce", password="my-strong-password")
    with TestClient(app) as client:
        bad = client.post(
            "/login",
            data={"username": "bruce", "password": "wrong"},
            follow_redirects=False,
        )
        assert bad.status_code == 401
        assert "帳號或密碼錯誤" in bad.text
        assert SESSION_COOKIE_NAME not in client.cookies

        ok = client.post(
            "/login",
            data={"username": "bruce", "password": "my-strong-password"},
            follow_redirects=False,
        )
        assert ok.status_code == 303
        assert ok.headers["location"] == "/"
        assert "httponly" in ok.headers["set-cookie"].lower()
        assert SESSION_COOKIE_NAME in client.cookies

        assert client.get("/").status_code == 200
        assert client.get("/api/sources").status_code == 200

        logout = client.post("/logout", follow_redirects=False)
        assert logout.status_code == 303
        assert logout.headers["location"] == "/login"

        assert client.get("/api/sources").status_code == 401


def test_auth_fails_closed_when_enabled_without_credentials(monkeypatch) -> None:
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.delenv("AUTH_USERNAME", raising=False)
    monkeypatch.delenv("AUTH_PASSWORD_HASH", raising=False)
    with TestClient(app) as client:
        assert client.get("/", follow_redirects=False).status_code == 303
        assert client.get("/api/sources").status_code == 401
        login = client.post(
            "/login",
            data={"username": "admin", "password": "secret"},
            follow_redirects=False,
        )
        assert login.status_code == 503
