from fastapi.testclient import TestClient
from app import app

client = TestClient(app)


def test_system_info():
    res = client.get("/api/system")
    assert res.status_code == 200
    assert "voices_count" in res.json()


def test_list_voices():
    res = client.get("/api/voices")
    assert res.status_code == 200
    data = res.json()
    assert "bac_nu" in data
    assert "nam_nu" in data


def test_dictionary_crud():
    res = client.post("/api/dictionary", json={"word": "TEST_API", "pronunciation": "Tét Ây Pi Ai"})
    assert res.status_code == 200
    assert "TEST_API" in res.json()

    res_del = client.delete("/api/dictionary/TEST_API")
    assert res_del.status_code == 200
    assert "TEST_API" not in res_del.json()


def test_projects_sqlite():
    res = client.post(
        "/api/projects",
        json={"project_id": "test_proj", "name": "Dự án Test", "payload": {"text": "Xin chào"}},
    )
    assert res.status_code == 200
    assert res.json()["id"] == "test_proj"
    assert len(res.json()["versions"]) >= 1


def test_tts_validation_error():
    res = client.post("/api/tts", json={"text": "   "})
    assert res.status_code == 400


def test_tts_length_limit():
    res = client.post("/api/tts", json={"text": "a" * 10001})
    assert res.status_code == 400


def test_upload_invalid_extension():
    res = client.post(
        "/api/audio/edit",
        files={"audio_file": ("bad.exe", b"1234", "application/octet-stream")},
    )
    assert res.status_code == 400


def test_render_queue_job_not_found():
    res = client.get("/api/jobs/nonexistent_id")
    assert res.status_code == 200
    assert "error" in res.json()


def test_history_endpoint():
    res = client.get("/api/history")
    assert res.status_code == 200
    assert isinstance(res.json(), list)


