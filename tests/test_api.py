from fastapi.testclient import TestClient
import uuid
from app import app

client = TestClient(app)


def auth_headers():
    username = "api_test_" + uuid.uuid4().hex[:12]
    password = "long-enough-password-123"
    registered = client.post("/api/auth/register", json={"username": username, "password": password})
    assert registered.status_code == 200
    logged_in = client.post("/api/auth/login", json={"username": username, "password": password})
    assert logged_in.status_code == 200
    return {"Authorization": "Bearer " + logged_in.json()["access_token"]}


def test_system_info():
    res = client.get("/api/system", headers=auth_headers())
    assert res.status_code == 200
    assert "voices_count" in res.json()


def test_list_voices():
    res = client.get("/api/voices", headers=auth_headers())
    assert res.status_code == 200
    data = res.json()
    assert "bac_nu" in data
    assert "nam_nu" in data


def test_dictionary_crud():
    headers = auth_headers()
    res = client.post("/api/dictionary", json={"word": "TEST_API", "pronunciation": "Tét Ây Pi Ai"}, headers=headers)
    assert res.status_code == 200
    assert "TEST_API" in res.json()

    res_del = client.delete("/api/dictionary/TEST_API", headers=headers)
    assert res_del.status_code == 200
    assert "TEST_API" not in res_del.json()


def test_projects_sqlite():
    res = client.post(
        "/api/projects",
        json={"project_id": "test_proj_" + uuid.uuid4().hex[:8], "name": "Dự án Test", "payload": {"text": "Xin chào"}},
        headers=auth_headers(),
    )
    assert res.status_code == 200
    assert res.json()["id"].startswith("test_proj_")
    assert len(res.json()["versions"]) >= 1


def test_tts_validation_error():
    res = client.post("/api/tts", json={"text": "   "}, headers=auth_headers())
    assert res.status_code == 400


def test_tts_length_limit():
    res = client.post("/api/tts", json={"text": "a" * 10001}, headers=auth_headers())
    assert res.status_code == 400


def test_upload_invalid_extension():
    res = client.post(
        "/api/audio/edit",
        files={"audio_file": ("bad.exe", b"1234", "application/octet-stream")},
        headers=auth_headers(),
    )
    assert res.status_code == 400


def test_render_queue_job_not_found():
    res = client.get("/api/jobs/nonexistent_id", headers=auth_headers())
    assert res.status_code == 404


def test_history_endpoint():
    res = client.get("/api/history", headers=auth_headers())
    assert res.status_code == 200
    assert isinstance(res.json(), list)


