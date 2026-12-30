from fastapi.testclient import TestClient

from dashboard.app import app

web = TestClient(app)


def test_dashboard_runs_task():
    r = web.post("/api/run", json={"task": "task3"}, headers={"X-Dashboard": "1"})
    assert r.json()["passed"] and web.get("/api/traces").json()


def test_dashboard_rejects_bad_requests():
    assert web.post("/api/run", json={"task": "task1"}).status_code == 403
    assert web.post("/api/run", json={"task": "x"}, headers={"X-Dashboard": "1"}).status_code == 422
