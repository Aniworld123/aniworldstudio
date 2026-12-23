import sqlite3

import pytest
from fastapi.testclient import TestClient

import app as studio


@pytest.fixture
def plan_client(tmp_path, monkeypatch):
    data_dir = tmp_path / "plan-data"
    data_dir.mkdir()
    monkeypatch.setattr(studio, "STUDIO_DATA_DIR", str(data_dir))
    monkeypatch.setattr(studio, "OUTPUT_DIR", str(data_dir / "generated_audio"))
    monkeypatch.setattr(studio, "UPLOAD_DIR", str(data_dir / "uploads"))
    studio.OUTPUT_DIR and __import__("os").makedirs(studio.OUTPUT_DIR, exist_ok=True)
    __import__("os").makedirs(studio.UPLOAD_DIR, exist_ok=True)
    monkeypatch.setenv("APP_SESSION_SECRET", "plan-tests-secret-with-enough-entropy")
    client = TestClient(studio.app)
    response = client.post(
        "/api/auth/register",
        json={"username": "freeuser", "password": "long-enough-password-123"},
    )
    assert response.status_code == 200
    login = client.post(
        "/api/auth/login",
        json={"username": "freeuser", "password": "long-enough-password-123"},
    )
    assert login.status_code == 200
    return client, login.json()["access_token"], data_dir


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_registration_starts_on_free_and_usage_is_exposed(plan_client):
    client, token, _ = plan_client
    response = client.get("/api/account/usage", headers=auth(token))
    assert response.status_code == 200
    data = response.json()
    assert data["plan"] == "free"
    assert data["limits"] == {
        "ai_requests": 30,
        "tts_characters": 30_000,
        "render_jobs": 10,
    }


def test_ai_endpoint_returns_429_when_free_quota_is_exhausted(plan_client):
    client, token, data_dir = plan_client
    studio.consume_usage(str(data_dir / "studio.db"), "freeuser", "ai_requests", 30)
    response = client.post(
        "/api/ai/generate",
        headers=auth(token),
        json={"model": "offline", "prompt": "Write a short script", "mode": "script_writer"},
    )
    assert response.status_code == 429
    assert response.json()["detail"]["code"] == "quota_exceeded"


def test_admin_can_assign_pro_plan(plan_client):
    client, _, data_dir = plan_client
    db_path = str(data_dir / "studio.db")
    with studio._db_connect() as conn:
        studio._ensure_user_schema(conn)
        conn.execute(
            "INSERT INTO users (username, password_hash, role, ai_usage, created_at) "
            "VALUES (?, ?, 'admin', 0, ?)",
            ("rootadmin", studio._hash_password("another-long-password-123"), "2026-12-01"),
        )
    admin_token = studio._issue_session("rootadmin", 0)
    response = client.post(
        "/api/admin/users/freeuser/plan",
        headers=auth(admin_token),
        json={"plan": "pro"},
    )
    assert response.status_code == 200
    assert response.json()["plan"] == "pro"
    usage = client.get("/api/account/usage", headers=auth(_login_token(client)))
    assert usage.status_code == 200
    assert usage.json()["plan"] == "pro"


def _login_token(client):
    response = client.post(
        "/api/auth/login",
        json={"username": "freeuser", "password": "long-enough-password-123"},
    )
    assert response.status_code == 200
    return response.json()["access_token"]
