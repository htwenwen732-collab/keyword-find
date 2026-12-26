from fastapi.testclient import TestClient

from app.main import app


def test_health() -> None:
    with TestClient(app) as client:
        assert client.get("/api/health").json() == {"status": "ok"}


def test_search_rejects_unknown_source() -> None:
    with TestClient(app) as client:
        response = client.get("/api/search?q=vibe&sources=unknown")
        assert response.status_code == 422

