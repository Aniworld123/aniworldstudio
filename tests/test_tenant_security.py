import os

import pytest
from fastapi.testclient import TestClient

import app as studio
from vn_voice.projects import ProjectManager
from vn_voice.render_queue import RenderQueue


@pytest.fixture
def tenant_client(tmp_path, monkeypatch):
    data_dir = tmp_path / "tenant-data"
    data_dir.mkdir()
    monkeypatch.setattr(studio, "STUDIO_DATA_DIR", str(data_dir))
    monkeypatch.setattr(studio, "OUTPUT_DIR", str(data_dir / "generated_audio"))
    monkeypatch.setattr(studio, "UPLOAD_DIR", str(data_dir / "uploads"))
    os.makedirs(studio.OUTPUT_DIR, exist_ok=True)
    os.makedirs(studio.UPLOAD_DIR, exist_ok=True)
    db_path = str(data_dir / "studio.db")
    monkeypatch.setattr(studio, "project_mgr", ProjectManager(db_path))
    monkeypatch.setattr(studio, "render_queue", RenderQueue(db_path))
    monkeypatch.setenv("APP_SESSION_SECRET", "tenant-tests-secret-with-enough-entropy")
    client = TestClient(studio.app)
    for username in ("alice", "bob"):
        response = client.post(
            "/api/auth/register",
            json={"username": username, "password": "long-enough-password-123"},
        )
        assert response.status_code == 200
    tokens = {}
    for username in ("alice", "bob"):
        response = client.post(
            "/api/auth/login",
            json={"username": username, "password": "long-enough-password-123"},
        )
        assert response.status_code == 200
        tokens[username] = response.json()["access_token"]
    return client, tokens, data_dir


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_every_application_api_requires_bearer_auth(tenant_client):
    client, _, _ = tenant_client
    checks = [
        ("GET", "/api/system"),
        ("GET", "/api/voices"),
        ("GET", "/api/history"),
        ("GET", "/api/dictionary"),
        ("GET", "/api/projects"),
        ("GET", "/api/ai/status"),
        ("GET", "/api/jobs/not-a-real-job"),
        ("GET", "/api/voice-clone"),
        ("POST", "/api/chat"),
        ("POST", "/api/production/auto"),
    ]
    for method, path in checks:
        response = client.request(method, path)
        assert response.status_code == 401, (method, path, response.text)


def test_projects_are_isolated_and_cross_account_write_is_denied(tenant_client):
    client, tokens, _ = tenant_client
    payload = {"project_id": "private-project-1", "name": "Alice project", "payload": {"script": "private"}}
    created = client.post("/api/projects", json=payload, headers=auth(tokens["alice"]))
    assert created.status_code == 200
    bob_list = client.get("/api/projects", headers=auth(tokens["bob"]))
    assert bob_list.status_code == 200
    assert bob_list.json() == []
    cross_write = client.post(
        "/api/projects",
        json={**payload, "name": "Bob overwrite", "payload": {"script": "stolen"}},
        headers=auth(tokens["bob"]),
    )
    assert cross_write.status_code == 404


def test_dictionary_is_per_account(tenant_client):
    client, tokens, _ = tenant_client
    created = client.post(
        "/api/dictionary",
        json={"word": "ANI_PRIVATE", "pronunciation": "Alice only"},
        headers=auth(tokens["alice"]),
    )
    assert created.status_code == 200
    alice = client.get("/api/dictionary", headers=auth(tokens["alice"])).json()
    bob = client.get("/api/dictionary", headers=auth(tokens["bob"])).json()
    assert alice["ANI_PRIVATE"] == "Alice only"
    assert "ANI_PRIVATE" not in bob


def test_render_jobs_are_owner_scoped(tenant_client):
    client, tokens, _ = tenant_client
    job_id = studio.render_queue.create_job("alice-job", owner_id="alice")
    alice = client.get(f"/api/jobs/{job_id}", headers=auth(tokens["alice"]))
    bob = client.get(f"/api/jobs/{job_id}", headers=auth(tokens["bob"]))
    assert alice.status_code == 200
    assert alice.json()["owner_id"] == "alice"
    assert bob.status_code == 404


def test_generated_assets_cannot_be_downloaded_by_another_account(tenant_client):
    client, tokens, data_dir = tenant_client
    asset_path = data_dir / "generated_audio" / "alice-private.mp3"
    asset_path.write_bytes(b"fake audio bytes")
    studio._register_asset(str(asset_path), {"username": "alice"}, "audio")
    alice = client.get("/api/assets/alice-private.mp3", headers=auth(tokens["alice"]))
    bob = client.get("/api/assets/alice-private.mp3", headers=auth(tokens["bob"]))
    assert alice.status_code == 200
    assert alice.content == b"fake audio bytes"
    assert bob.status_code == 404


def test_render_history_is_filtered_by_owner(tenant_client):
    client, tokens, data_dir = tenant_client
    import sqlite3
    with sqlite3.connect(str(data_dir / "studio.db")) as conn:
        conn.execute(
            "CREATE TABLE render_history (id INTEGER PRIMARY KEY AUTOINCREMENT, filename TEXT NOT NULL, voice_id TEXT NOT NULL, text_preview TEXT NOT NULL, created_at TEXT NOT NULL, owner_id TEXT)"
        )
        conn.executemany(
            "INSERT INTO render_history (filename, voice_id, text_preview, created_at, owner_id) VALUES (?, ?, ?, ?, ?)",
            [
                ("alice.mp3", "bac_nu", "Alice", "2026-01-01", "alice"),
                ("bob.mp3", "nam_nu", "Bob", "2026-01-01", "bob"),
            ],
        )
    alice = client.get("/api/history", headers=auth(tokens["alice"])).json()
    bob = client.get("/api/history", headers=auth(tokens["bob"])).json()
    assert [row["filename"] for row in alice] == ["alice.mp3"]
    assert [row["filename"] for row in bob] == ["bob.mp3"]


def test_logout_revokes_existing_token(tenant_client):
    client, tokens, _ = tenant_client
    logged_out = client.post("/api/auth/logout", headers=auth(tokens["alice"]))
    assert logged_out.status_code == 200
    rejected = client.get("/api/auth/me", headers=auth(tokens["alice"]))
    assert rejected.status_code == 401
    bob_still_works = client.get("/api/auth/me", headers=auth(tokens["bob"]))
    assert bob_still_works.status_code == 200


def test_all_registered_api_routes_are_behind_auth_middleware(tenant_client):
    client, _, _ = tenant_client
    public = {
        "/api/auth/register",
        "/api/auth/login",
        "/api/auth/bootstrap-admin",
    }
    checked = set()
    for route in studio.app.routes:
        path = getattr(route, "path", "")
        if not path.startswith("/api/") or path in public:
            continue
        for method in getattr(route, "methods", set()) - {"HEAD", "OPTIONS"}:
            test_path = path
            for parameter in ("filename", "job_id", "word"):
                test_path = test_path.replace("{" + parameter + "}", "tenant-test")
            checked.add((method, test_path))
    assert checked
    for method, path in checked:
        response = client.request(method, path)
        assert response.status_code == 401, (method, path, response.status_code, response.text)
