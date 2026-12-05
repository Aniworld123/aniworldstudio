"""Test phần AI (chỉ Fosta) — giả lập Fosta, không gọi mạng."""
import httpx
import pytest
import app as app_module
from vn_voice.ai_providers import AIProviderClient, _parse_json_lenient, fosta_base_url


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


def test_models_endpoint_lists_fosta_models(client, user_headers, fake_fosta):
    res = client.get("/api/ai/models", headers=user_headers)
    assert res.status_code == 200
    assert res.json()["models"] == ["gpt-6.2-sol", "claude-sonnet-5"]
    assert res.json()["default"] in res.json()["models"]


def test_generate_uses_selected_model(client, user_headers, fake_fosta):
    res = client.post("/api/ai/generate", json={"model": "claude-sonnet-5", "prompt": "Chào", "mode": "script_writer"}, headers=user_headers)
    assert res.status_code == 200
    assert res.json() == {"result": "Xin chào từ claude-sonnet-5", "model": "claude-sonnet-5"}
    assert fake_fosta[-1].headers["authorization"] == "Bearer test-key"


def test_client_cannot_redirect_key_to_other_url(client, user_headers, fake_fosta):
    client.post(
        "/api/ai/generate",
        json={"model": "gpt-6.2-sol", "prompt": "x", "api_url": "https://evil.example/v1", "api_key": "x"},
        headers=user_headers,
    )
    assert all(r.url.host != "evil.example" for r in fake_fosta)


def test_offline_model_skips_fosta(client, user_headers, fake_fosta):
    res = client.post("/api/ai/generate", json={"model": "offline", "prompt": "Chào", "mode": "script_writer"}, headers=user_headers)
    assert res.status_code == 200
    assert res.json()["model"] == "offline"
    assert fake_fosta == []


def test_generate_falls_back_with_error_when_no_key(client, user_headers, monkeypatch):
    monkeypatch.delenv("FOSTA_API_KEY", raising=False)
    monkeypatch.setattr(app_module, "ai_client", AIProviderClient(api_key=""))
    res = client.post("/api/ai/generate", json={"model": "gpt-6.2-sol", "prompt": "Chào"}, headers=user_headers)
    assert res.status_code == 200
    assert res.json()["fallback"] is True
    assert "FOSTA_API_KEY" in res.json()["error"]


def test_ai_status_hides_key(client, user_headers, monkeypatch):
    monkeypatch.setattr(app_module, "ai_client", AIProviderClient(api_key="secret-key"))
    data = client.get("/api/ai/status", headers=user_headers).json()
    assert data["fosta_configured"] is True
    assert "secret-key" not in str(data)
