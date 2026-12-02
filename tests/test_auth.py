from fastapi.testclient import TestClient

from backend.app.main import app


def test_health_is_public():
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_private_home_redirects_to_login(monkeypatch):
    monkeypatch.setenv("SMARTCONVERT_USERNAME", "owner")
    monkeypatch.setenv("SMARTCONVERT_PASSWORD", "test-password")
    client = TestClient(app)
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login"


def test_login_page_is_available(monkeypatch):
    monkeypatch.setenv("SMARTCONVERT_USERNAME", "owner")
    monkeypatch.setenv("SMARTCONVERT_PASSWORD", "test-password")
    client = TestClient(app)
    response = client.get("/login")
    assert response.status_code == 200
    assert "SmartConvert AI" in response.text
