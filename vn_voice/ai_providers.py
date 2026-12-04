import json
import os
from typing import Dict, List, Optional
import httpx

FOSTA_DEFAULT_BASE_URL = "https://codex.fosta.app/v1"
FOSTA_DEFAULT_MODEL = "gpt-6.2-sol"


def fosta_base_url(api_url: Optional[str] = None) -> str:
    """Chuẩn hoá base URL của Fosta. Chấp nhận cả base (…/v1) lẫn URL đầy đủ (…/v1/chat/completions)."""
    url = (api_url or os.getenv("FOSTA_BASE_URL") or os.getenv("FOSTA_API_URL") or FOSTA_DEFAULT_BASE_URL).strip()
    url = url.rstrip("/")
    for suffix in ("/chat/completions", "/models"):
        if url.endswith(suffix):
            url = url[: -len(suffix)]
    return url


def _parse_json_lenient(text: str) -> dict:
    """Một số model trên Fosta trả JSON kèm đuôi 'data: [DONE]' — chỉ lấy object JSON đầu tiên."""
    text = text.strip()
    if text.startswith("data:"):
        text = text[5:].lstrip()
    obj, _ = json.JSONDecoder().raw_decode(text)
    return obj


def _raise_with_detail(res: httpx.Response) -> None:
    if res.status_code >= 400:
        raise ValueError(f"HTTP {res.status_code}: {res.text[:300]}")


class AIProviderClient:
    """
    Kết nối API đa nền tảng: Google Gemini, Anthropic Claude, OpenAI GPT, Fosta.
    Dùng cho Script Writer, AI Voice Director, Multi-Voice Dialogue.
    """

    def __init__(self, keys: Optional[Dict[str, str]] = None):
        self.keys = keys or {
            "google": os.getenv("GOOGLE_API_KEY", ""),
            "claude": os.getenv("ANTHROPIC_API_KEY", ""),
            "gpt": os.getenv("OPENAI_API_KEY", ""),
            "fosta": os.getenv("FOSTA_API_KEY", ""),
        }

    async def generate(
        self,
        provider: str,
        prompt: str,
        system_prompt: str = "Bạn là chuyên gia biên kịch và đạo diễn giọng đọc (AI Voice Director) tiếng Việt & Anh.",
        api_key: Optional[str] = None,
        api_url: Optional[str] = None,
        model: Optional[str] = None,
    ) -> str:
        key = (api_key or self.keys.get(provider, "")).strip()
        if not key:
            raise ValueError(f"Chưa cấu hình API Key cho '{provider}'. Vui lòng nhập key trong mục Cài đặt API.")

        timeout = 120.0 if provider == "fosta" else 45.0
        async with httpx.AsyncClient(timeout=timeout) as client:
            if provider == "google":
                url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={key}"
                payload = {
                    "contents": [{"parts": [{"text": f"{system_prompt}\n\n{prompt}"}]}]
                }
                res = await client.post(url, json=payload)
                res.raise_for_status()
                data = res.json()
                return data["candidates"][0]["content"]["parts"][0]["text"]

            elif provider == "claude":
                url = "https://api.anthropic.com/v1/messages"
                headers = {
                    "x-api-key": key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                }
                payload = {
                    "model": "claude-3-5-sonnet-20241022",
                    "max_tokens": 1500,
                    "system": system_prompt,
                    "messages": [{"role": "user", "content": prompt}],
                }
                res = await client.post(url, headers=headers, json=payload)
                res.raise_for_status()
                data = res.json()
                return data["content"][0]["text"]

            elif provider == "gpt":
                url = "https://api.openai.com/v1/chat/completions"
                headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
                payload = {
                    "model": "gpt-4o-mini",
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt},
                    ],
                }
                res = await client.post(url, headers=headers, json=payload)
                res.raise_for_status()
                data = res.json()
                return data["choices"][0]["message"]["content"]

            elif provider == "fosta":
                # Fosta: endpoint tương thích OpenAI (base URL + /chat/completions)
                url = f"{fosta_base_url(api_url)}/chat/completions"
                headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
                payload = {
                    "model": (model or os.getenv("FOSTA_MODEL") or FOSTA_DEFAULT_MODEL).strip(),
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt},
                    ],
                    "stream": False,
                }
                res = await client.post(url, headers=headers, json=payload)
                _raise_with_detail(res)
                data = _parse_json_lenient(res.text)
                return data["choices"][0]["message"]["content"]

            else:
                raise ValueError(f"Provider không hỗ trợ: {provider}")

    async def list_fosta_models(self, api_key: Optional[str] = None, api_url: Optional[str] = None) -> List[str]:
        key = (api_key or self.keys.get("fosta", "")).strip()
        if not key:
            raise ValueError("Chưa cấu hình API Key cho 'fosta'.")
        async with httpx.AsyncClient(timeout=20.0) as client:
            res = await client.get(f"{fosta_base_url(api_url)}/models", headers={"Authorization": f"Bearer {key}"})
            _raise_with_detail(res)
            data = _parse_json_lenient(res.text)
            return [m["id"] for m in data.get("data", [])]
