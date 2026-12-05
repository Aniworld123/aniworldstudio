def test_system_info(client):
    res = client.get("/api/system")
    assert res.status_code == 200
    assert "voices_count" in res.json()


def test_list_voices(client):
    res = client.get("/api/voices")
    assert res.status_code == 200
    data = res.json()
    assert "bac_nu" in data
    assert "nam_nu" in data


def test_dictionary_crud(client, user_headers):
    res = client.post("/api/dictionary", json={"word": "TEST_API", "pronunciation": "Tét Ây Pi Ai"}, headers=user_headers)
    assert res.status_code == 200
    assert "TEST_API" in res.json()

    res_del = client.delete("/api/dictionary/TEST_API", headers=user_headers)
    assert res_del.status_code == 200
    assert "TEST_API" not in res_del.json()


def test_projects_sqlite(client, user_headers):
    res = client.post(
        "/api/projects",
        json={"project_id": "test_proj", "name": "Dự án Test", "payload": {"text": "Xin chào"}},
        headers=user_headers,
    )
    assert res.status_code == 200
    assert res.json()["id"] == "test_proj"
    assert len(res.json()["versions"]) >= 1


def test_projects_are_private_per_user(client, user_headers):
    from conftest import register
    other = register(client, "project_thief")
    client.post("/api/projects", json={"project_id": "mine", "name": "A", "payload": {}}, headers=user_headers)
    assert client.get("/api/projects", headers=other).json() == []
    res = client.post("/api/projects", json={"project_id": "mine", "name": "B", "payload": {}}, headers=other)
    assert res.status_code == 403


def test_tts_validation_error(client, user_headers):
    res = client.post("/api/tts", json={"text": "   "}, headers=user_headers)
    assert res.status_code == 400


def test_tts_length_limit(client, user_headers):
    res = client.post("/api/tts", json={"text": "a" * 10001}, headers=user_headers)
    assert res.status_code == 400


def test_tts_rejects_unknown_voice_and_style(client, user_headers):
    assert client.post("/api/tts", json={"text": "x", "voice_id": "khong_co"}, headers=user_headers).status_code == 400
    assert client.post("/api/tts", json={"text": "x", "style": "khong_co"}, headers=user_headers).status_code == 400


def test_dialogue_and_batch_reject_bad_style(client, user_headers):
    res = client.post("/api/dialogue", json={"lines": [{"speaker_voice": "bac_nu", "text": "a"}], "style": "sai"}, headers=user_headers)
    assert res.status_code == 400
    res = client.post("/api/batch", json={"items": ["a"], "style": "sai"}, headers=user_headers)
    assert res.status_code == 400


def test_upload_invalid_extension(client, user_headers):
    res = client.post(
        "/api/audio/edit",
        files={"audio_file": ("bad.exe", b"1234", "application/octet-stream")},
        headers=user_headers,
    )
    assert res.status_code == 400


def test_render_queue_job_not_found(client, user_headers):
    res = client.get("/api/jobs/nonexistent_id", headers=user_headers)
    assert res.status_code == 200
    assert "error" in res.json()


def test_history_endpoint(client, user_headers):
    res = client.get("/api/history", headers=user_headers)
    assert res.status_code == 200
    assert isinstance(res.json(), list)
