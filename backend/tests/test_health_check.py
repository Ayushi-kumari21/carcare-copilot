from fastapi.testclient import TestClient

from app.main import app


def test_health_check():
    with TestClient(app) as client:   # "with" runs the startup code (creates tables)
        res = client.get("/api/health-check")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
