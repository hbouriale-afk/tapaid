"""API tests: the bracelet endpoint, login and the caregiver verdict, using a temporary database."""
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("TAPAID_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("DEVICE_KEYS", "tapaid-001:test-key")
    monkeypatch.setenv("DEMO_USER", "tester")
    monkeypatch.setenv("DEMO_PASSWORD", "test-password")
    monkeypatch.setenv("SECRET_KEY", "test-secret")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    from app.main import app
    return TestClient(app)


def test_receive_event_rejects_wrong_key(client):
    r = client.post("/v1/events", json={"device_id": "tapaid-001", "type": "fall"}, headers={"X-Device-Key": "nope"})
    assert r.status_code == 401


def test_fall_creates_incident_and_caregiver_can_approve(client):
    r = client.post("/v1/events", json={"device_id": "tapaid-001", "type": "fall", "bpm": 118, "activity": "still"},
                    headers={"X-Device-Key": "test-key"})
    assert r.status_code == 200
    assert client.get("/api/incidents").status_code == 401
    assert client.post("/login", json={"username": "tester", "password": "test-password"}).status_code == 200
    pending = client.get("/api/incidents").json()["pending"]
    assert pending[0]["label"] == "urgent"
    v = client.post(f"/api/incidents/{pending[0]['id']}/verdict", json={"verdict": "approved"}).json()
    assert v["verdict"] == "approved"
    k = client.get("/api/kpis").json()
    assert k["agent"]["value"] == 1.0 and k["technical"]["samples"] == 1


def test_mobile_app_can_use_bearer_token(client):
    token = client.post("/login", json={"username": "tester", "password": "test-password"}).json()["token"]
    client.cookies.clear()
    assert client.get("/api/incidents").status_code == 401
    r = client.get("/api/incidents", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200 and r.json() == {"pending": [], "done": []}


def test_eval_page_api_needs_login_to_run(client):
    assert client.get("/api/eval").status_code == 200
    assert client.post("/api/eval/run").status_code == 401
