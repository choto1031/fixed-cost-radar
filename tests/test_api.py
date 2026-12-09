from fastapi.testclient import TestClient

from app import main


def test_auth_parse_and_user_isolation_without_network(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("DB_PATH", str(tmp_path / "api.db"))
    monkeypatch.delenv("FACTCHAT_API_KEY", raising=False)
    main.sessions.clear()
    main.init_db()
    client = TestClient(main.app)
    first = client.post("/api/auth/signup", json={"email": "a@example.com", "password": "password1"})
    second = client.post("/api/auth/signup", json={"email": "b@example.com", "password": "password2"})
    token_a, token_b = first.json()["token"], second.json()["token"]

    def fake_call(prompt: str, **kwargs) -> str:
        return '{"items": [{"service_name": "Netflix", "amount": 17000, "payment_day": 15, "cycle": "monthly"}]}'

    monkeypatch.setattr(main, "llm_call_provider", fake_call)
    headers_a = {"Authorization": f"Bearer {token_a}"}
    parsed = client.post("/api/parse", headers=headers_a, json={"text": "Netflix 17,000원 15일"})
    assert parsed.status_code == 200
    assert client.post("/api/expenses", headers=headers_a, json=parsed.json()["items"][0]).status_code == 200
    assert client.get("/api/dashboard", headers=headers_a).json()["expenses"]
    assert client.get("/api/dashboard", headers={"Authorization": f"Bearer {token_b}"}).json()["expenses"] == []


def test_health_does_not_expose_llm_key(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("DB_PATH", str(tmp_path / "health.db"))
    monkeypatch.setenv("FACTCHAT_API_KEY", "secret-value")
    main.init_db()
    response = TestClient(main.app).get("/health")
    assert response.json()["llm_key_configured"] is True
    assert "secret-value" not in response.text


def test_signup_login_parse_flow_uses_bearer_token_without_network(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("DB_PATH", str(tmp_path / "flow.db"))
    monkeypatch.setenv("FACTCHAT_API_KEY", "configured-for-test")
    main.sessions.clear()
    main.init_db()
    client = TestClient(main.app)

    signup = client.post("/api/auth/signup", json={"email": "flow@example.com", "password": "password1"})
    assert signup.status_code == 200
    login = client.post("/api/auth/login", json={"email": "flow@example.com", "password": "password1"})
    assert login.status_code == 200
    token = login.json()["token"]

    def fake_call(prompt: str, **kwargs) -> str:
        assert kwargs["api_key"] == "configured-for-test"
        return '{"items": [{"service_name": "Music", "amount": 9900, "payment_day": 3, "cycle": "monthly"}]}'

    monkeypatch.setattr(main, "llm_call_provider", fake_call)
    response = client.post(
        "/api/parse",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "Music 9,900원 3일"},
    )
    assert response.status_code == 200
    assert response.json()["items"][0]["service_name"] == "Music"


def test_registering_changed_price_replaces_existing_service_instead_of_duplicating(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("DB_PATH", str(tmp_path / "price-change.db"))
    monkeypatch.delenv("FACTCHAT_API_KEY", raising=False)
    main.sessions.clear()
    main.init_db()
    client = TestClient(main.app)
    signup = client.post("/api/auth/signup", json={"email": "price@example.com", "password": "password1"})
    headers = {"Authorization": f"Bearer {signup.json()['token']}"}

    first = {"service_name": "넷플릭스", "amount": 13500, "payment_day": 15, "cycle": "monthly"}
    changed = {"service_name": " Netflix ", "amount": 17000, "payment_day": 15, "cycle": "monthly"}
    assert client.post("/api/expenses", headers=headers, json=first).status_code == 200
    changed_response = client.post("/api/expenses", headers=headers, json=changed)

    assert changed_response.status_code == 200
    dashboard = client.get("/api/dashboard", headers=headers).json()
    assert len(dashboard["expenses"]) == 1
    assert dashboard["expenses"][0]["amount"] == 17000
    assert dashboard["month_total"] == 17000
