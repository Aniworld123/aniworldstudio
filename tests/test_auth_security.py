import hashlib
import sqlite3

import pytest
from fastapi.testclient import TestClient

import app as studio


@pytest.fixture
def client(tmp_path, monkeypatch):
    data_dir = tmp_path / "studio-data"
    data_dir.mkdir()
    monkeypatch.setattr(studio, "STUDIO_DATA_DIR", str(data_dir))
    monkeypatch.setenv("APP_SESSION_SECRET", "test-only-session-secret-that-is-long-enough")
    monkeypatch.delenv("ADMIN_BOOTSTRAP_TOKEN", raising=False)
    return TestClient(studio.app)


def register(client, username="regular_user", password="a-very-long-password"):
    return client.post("/api/auth/register", json={"username": username, "password": password})


def test_registration_never_grants_admin(client):
    response = register(client)
    assert response.status_code == 200
    assert response.json()["role"] == "user"
    assert client.get("/api/admin/users").status_code == 401


def test_password_policy_rejects_short_password(client):
    response = register(client, password="short")
    assert response.status_code == 400


def test_login_issues_token_and_auth_me_reads_current_role(client):
    assert register(client).status_code == 200
    response = client.post("/api/auth/login", json={"username": "regular_user", "password": "a-very-long-password"})
    assert response.status_code == 200
    data = response.json()
    assert data["token_type"] == "bearer"
    assert data["access_token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {data['access_token']}"})
    assert me.status_code == 200
    assert me.json() == {"username": "regular_user", "role": "user"}


def test_admin_routes_require_admin_role(client):
    assert register(client).status_code == 200
    login = client.post("/api/auth/login", json={"username": "regular_user", "password": "a-very-long-password"}).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    assert client.get("/api/admin/users", headers=headers).status_code == 403
    assert client.post("/api/admin/user/toggle-lock?username=regular_user", headers=headers).status_code == 403


def test_bootstrap_admin_requires_token_and_is_one_time(client, monkeypatch):
    monkeypatch.setenv("ADMIN_BOOTSTRAP_TOKEN", "one-time-bootstrap-secret")
    payload = {"username": "first_admin", "password": "another-very-long-password"}
    denied = client.post("/api/auth/bootstrap-admin", json=payload)
    assert denied.status_code == 403
    created = client.post(
        "/api/auth/bootstrap-admin",
        json=payload,
        headers={"X-Bootstrap-Token": "one-time-bootstrap-secret"},
    )
    assert created.status_code == 200
    repeated = client.post(
        "/api/auth/bootstrap-admin",
        json={"username": "second_admin", "password": "another-very-long-password"},
        headers={"X-Bootstrap-Token": "one-time-bootstrap-secret"},
    )
    assert repeated.status_code == 409


def test_legacy_sha256_hash_is_upgraded_on_successful_login(client):
    password = "legacy-password-that-is-long"
    with sqlite3.connect(f"{studio.STUDIO_DATA_DIR}/studio.db") as conn:
        conn.execute(
            "CREATE TABLE users (username TEXT PRIMARY KEY, password_hash TEXT NOT NULL, role TEXT DEFAULT 'user', ai_usage INTEGER DEFAULT 0, created_at TEXT NOT NULL)"
        )
        conn.execute(
            "INSERT INTO users (username, password_hash, role, created_at) VALUES (?, ?, 'user', '2026-01-01')",
            ("legacy_user", hashlib.sha256(password.encode()).hexdigest()),
        )
    response = client.post("/api/auth/login", json={"username": "legacy_user", "password": password})
    assert response.status_code == 200
    with sqlite3.connect(f"{studio.STUDIO_DATA_DIR}/studio.db") as conn:
        stored = conn.execute("SELECT password_hash FROM users WHERE username='legacy_user'").fetchone()[0]
    assert stored.startswith("scrypt$")
