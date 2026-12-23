"""Test quota AI, giới hạn tần suất và kiểm tra đầu vào."""
import httpx
import pytest

import app as app_module
from vn_voice.ai_providers import AIProviderClient


@pytest.fixture
def fosta_ok(monkeypatch):
    real = httpx.AsyncClient

    def patched(*a, **kw):
        kw["transport"] = httpx.MockTransport(lambda r: httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}]}))
        return real(*a, **kw)

    monkeypatch.setattr(httpx, "AsyncClient", patched)
    monkeypatch.setattr(app_module, "ai_client", AIProviderClient(api_key="k"))


def test_ai_quota_counts_and_blocks(api, new_user, fosta_ok):
    _, admin = new_user("admin")
    name, headers = new_user()
    set_quota = lambda **kw: api.post("/api/admin/user/quota", json={"username": name, **kw}, headers=admin)
    assert set_quota(ai_quota=2).status_code == 200
    for _ in range(2):
        assert api.post("/api/chat", json={"message": "hi"}, headers=headers).json()["source"] == "fosta"
    assert api.post("/api/chat", json={"message": "hi"}, headers=headers).status_code == 429
    # Offline AI không tốn quota
    assert api.post("/api/chat", json={"message": "hi", "model": "offline"}, headers=headers).status_code == 200
    set_quota(reset_usage=True)
    assert api.post("/api/chat", json={"message": "hi"}, headers=headers).status_code == 200


def test_quota_route_requires_admin(api, new_user):
    name, headers = new_user()
    assert api.post("/api/admin/user/quota", json={"username": name, "ai_quota": 999}, headers=headers).status_code == 403


def test_admin_cannot_lock_self(api, new_user):
    name, admin = new_user("admin")
    assert api.post(f"/api/admin/user/toggle-lock?username={name}", headers=admin).status_code == 400
    assert api.post("/api/admin/user/toggle-lock?username=khong_co", headers=admin).status_code == 404


def test_old_hardcoded_admin_password_no_longer_works(api):
    for name in ("aniworld", "Anworld"):
        assert api.post("/api/auth/login", json={"username": name, "password": "21021993"}).status_code == 401


def test_chat_reports_fallback(api, new_user, monkeypatch):
    monkeypatch.delenv("FOSTA_API_KEY", raising=False)
    monkeypatch.setattr(app_module, "ai_client", AIProviderClient(api_key=""))
    data = api.post("/api/chat", json={"message": "hi"}, headers=new_user()[1]).json()
    assert data["source"] == "offline" and data["fallback"] is True
    assert "FOSTA_API_KEY" in data["error"]


def test_login_is_rate_limited(api):
    codes = [api.post("/api/auth/login", json={"username": "nobody", "password": "x"}).status_code for _ in range(12)]
    assert codes == [401] * 10 + [429] * 2


def test_rejects_unknown_voice_and_style(api, new_user):
    headers = new_user()[1]
    for path, body in [
        ("/api/tts", {"text": "x", "voice_id": "khong_co"}),
        ("/api/tts", {"text": "x", "style": "khong_co"}),
        ("/api/dialogue", {"lines": [{"speaker_voice": "bac_nu", "text": "a"}], "style": "sai"}),
        ("/api/batch", {"items": ["a"], "style": "sai"}),
    ]:
        assert api.post(path, json=body, headers=headers).status_code == 400, (path, body)


def test_batch_runs_inside_request_on_serverless(api, new_user, monkeypatch):
    async def fake(self, text, output_path, **kw):
        open(output_path, "wb").write(b"ID3")
        return output_path

    monkeypatch.setattr(app_module, "IS_SERVERLESS", True)
    monkeypatch.setattr(app_module.VietVoiceSynthesizer, "synthesize_async", fake)
    headers = new_user()[1]
    res = api.post("/api/batch", json={"items": ["a", "b"]}, headers=headers).json()
    assert res["status"] == "completed"
    files = api.get(f"/api/jobs/{res['job_id']}", headers=headers).json()["result"]["files"]
    assert [api.get("/api/history/file/" + f["file"], headers=headers).status_code for f in files] == [200, 200]
