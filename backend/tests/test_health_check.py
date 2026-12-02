from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_check():
    res = client.get("/api/health-check")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"
