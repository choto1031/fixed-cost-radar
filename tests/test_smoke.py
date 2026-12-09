from fastapi.testclient import TestClient

from app.main import app


def test_health_endpoint(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("DB_PATH", str(tmp_path / "health.db"))
    monkeypatch.delenv("FACTCHAT_API_KEY", raising=False)
    client = TestClient(app)

    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] is True
    assert body["llm_key_configured"] is False
    assert "git_sha" in body

    monkeypatch.setenv("FACTCHAT_API_KEY", "test-only-key")
    configured_response = client.get("/health")

    assert configured_response.status_code == 200
    assert configured_response.json()["llm_key_configured"] is True
    assert "test-only-key" not in configured_response.text

