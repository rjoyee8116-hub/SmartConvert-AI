from fastapi.testclient import TestClient

from backend.app.main import app


def test_health_is_public():
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_dashboard_is_public_during_initial_setup():
    client = TestClient(app)
    response = client.get("/")
    assert response.status_code == 200
    assert "SmartConvert AI" in response.text
    assert "Choose files" in response.text


def test_unsupported_upload_extension_is_rejected():
    client = TestClient(app)
    response = client.post(
        "/api/convert",
        files=[("files", ("notes.txt", b"not a supported file", "text/plain"))],
        data={"output_format": "xlsx"},
    )
    assert response.status_code == 415
