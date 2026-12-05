"""Test phần AI (chỉ Fosta) — giả lập Fosta, không gọi mạng."""
import httpx
import pytest
import uuid
from fastapi.testclient import TestClient

import app as app_module
from vn_voice.ai_providers import AIProviderClient, _parse_json_lenient, fosta_base_url

client = TestClient(app_module.app)


@pytest.fixture
def bearer_headers():
    username = "fosta_test_" + uuid.uuid4().hex[:12]
    password = "long-enough-password-123"
    assert client.post("/api/auth/register", json={"username": username, "password": password}).status_code == 200
    login = client.post("/api/auth/login", json={"username": username, "password": password})
    assert login.status_code == 200
    return {"Authorization": "Bearer " + login.json()["access_token"]}


def test_fosta_base_url_normalizes():
    assert fosta_base_url("https://codex.fosta.app/v1/") == "https://codex.fosta.app/v1"
    assert fosta_base_url("https://codex.fosta.app/v1/chat/completions") == "https://codex.fosta.app/v1"
    assert fosta_base_url("https://codex.fosta.app/v1/models") == "https://codex.fosta.app/v1"


def test_parse_json_with_trailing_done():
    text = '{"choices":[{"message":{"content":"OK"}}]}data: [DONE]\n\n'
    assert _parse_json_lenient(text)["choices"][0]["message"]["content"] == "OK"


@pytest.fixture
def fake_fosta(monkeypatch):
    """Thay HTTP transport của httpx bằng Fosta giả; ghi lại các request."""
    seen = []

    def handler(request: httpx.Request):
        seen.append(request)
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "gpt-6.2-sol"}, {"id": "claude-sonnet-5"}]})
        body = request.read().decode()
        model = "claude-sonnet-5" if "claude-sonnet-5" in body else "gpt-6.2-sol"
        # mô phỏng đuôi 'data: [DONE]' mà Fosta trả với model Claude
        return httpx.Response(200, text='{"choices":[{"message":{"content":"Xin chào từ ' + model + '"}}]}data: [DONE]')

    real_client = httpx.AsyncClient

    def patched(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", patched)
    monkeypatch.setattr(app_module, "ai_client", AIProviderClient(api_key="test-key"))
    return seen


def test_models_endpoint_lists_fosta_models(fake_fosta, bearer_headers):
    res = client.get("/api/ai/models", headers=bearer_headers)
    assert res.status_code == 200
    assert res.json()["models"] == ["gpt-6.2-sol", "claude-sonnet-5"]
    assert res.json()["default"] in res.json()["models"]


def test_generate_uses_selected_model(fake_fosta, bearer_headers):
    res = client.post("/api/ai/generate", json={"model": "claude-sonnet-5", "prompt": "Chào", "mode": "script_writer"}, headers=bearer_headers)
    assert res.status_code == 200
    assert res.json() == {"result": "Xin chào từ claude-sonnet-5", "model": "claude-sonnet-5"}
    assert fake_fosta[-1].headers["authorization"] == "Bearer test-key"


def test_client_cannot_redirect_key_to_other_url(fake_fosta, bearer_headers):
    client.post(
        "/api/ai/generate",
        json={"model": "gpt-6.2-sol", "prompt": "x", "api_url": "https://evil.example/v1", "api_key": "x"},
        headers=bearer_headers,
    )
    assert all(r.url.host != "evil.example" for r in fake_fosta)


def test_offline_model_skips_fosta(fake_fosta, bearer_headers):
    res = client.post("/api/ai/generate", json={"model": "offline", "prompt": "Chào", "mode": "script_writer"}, headers=bearer_headers)
    assert res.status_code == 200
    assert res.json()["model"] == "offline"
    assert fake_fosta == []


def test_generate_falls_back_with_error_when_no_key(monkeypatch, bearer_headers):
    monkeypatch.delenv("FOSTA_API_KEY", raising=False)
    monkeypatch.setattr(app_module, "ai_client", AIProviderClient(api_key=""))
    res = client.post("/api/ai/generate", json={"model": "gpt-6.2-sol", "prompt": "Chào"}, headers=bearer_headers)
    assert res.status_code == 200
    assert res.json()["fallback"] is True
    assert "FOSTA_API_KEY" in res.json()["error"]


def test_ai_status_hides_key(monkeypatch, bearer_headers):
    monkeypatch.setattr(app_module, "ai_client", AIProviderClient(api_key="secret-key"))
    data = client.get("/api/ai/status", headers=bearer_headers).json()
    assert data["fosta_configured"] is True
    assert "secret-key" not in str(data)
