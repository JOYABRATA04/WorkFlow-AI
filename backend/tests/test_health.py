from fastapi.testclient import TestClient

from app.main import app
from app.routes import health

client = TestClient(app)


def mock_chroma(monkeypatch):
    monkeypatch.setattr(health, "check_vector_store", lambda: {
        "status": "connected", "collection": "company_knowledge", "document_count": 0,
    })


def test_health_returns_ready_stores(monkeypatch):
    mock_chroma(monkeypatch)
    monkeypatch.setattr(
        health, "check_database", lambda: {"status": "connected", "schema_version": "1.0"}
    )
    response = client.get("/api/v1/health", headers={"Origin": health.settings.frontend_url})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == health.settings.frontend_url
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["status"] == "healthy"
    assert response.json()["services"]["mysql"]["schema_version"] == "1.0"


def test_health_returns_degraded_without_exposing_error(monkeypatch):
    mock_chroma(monkeypatch)

    def unavailable():
        raise OSError("internal connection detail")

    monkeypatch.setattr(health, "check_database", unavailable)
    response = client.get("/api/v1/health")
    assert response.status_code == 503
    assert response.json()["status"] == "degraded"
    assert response.json()["services"]["mysql"] == {"status": "disconnected"}
    assert response.json()["services"]["chromadb"]["status"] == "connected"
    assert "internal connection detail" not in response.text
