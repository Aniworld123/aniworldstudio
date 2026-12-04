import json
import os
import time
from typing import List, Optional

import httpx

FOSTA_DEFAULT_BASE_URL = "https://codex.fosta.app/v1"
FOSTA_DEFAULT_MODEL = "gpt-6.2-sol"
_MODELS_CACHE_SECONDS = 300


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
    Kết nối AI qua Fosta (API tương thích OpenAI).
    Dùng cho Script Writer, AI Voice Director, Multi-Voice Dialogue.
    Cấu hình qua biến môi trường: FOSTA_API_KEY, FOSTA_BASE_URL, FOSTA_MODEL.
    """

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key if api_key is not None else os.getenv("FOSTA_API_KEY", "")
        self._models_cache: List[str] = []
        self._models_cache_at = 0.0

    def _key(self, api_key: Optional[str] = None) -> str:
        key = (api_key or self.api_key or os.getenv("FOSTA_API_KEY", "")).strip()
        if not key:
            raise ValueError("Chưa cấu hình FOSTA_API_KEY.")
        return key

    @staticmethod
    def default_model() -> str:
        return (os.getenv("FOSTA_MODEL") or FOSTA_DEFAULT_MODEL).strip()

    async def generate(
        self,
        prompt: str,
        system_prompt: str = "Bạn là chuyên gia biên kịch và đạo diễn giọng đọc (AI Voice Director) tiếng Việt & Anh.",
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        api_url: Optional[str] = None,
    ) -> str:
        key = self._key(api_key)
        payload = {
            "model": (model or self.default_model()).strip(),
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
        }
        async with httpx.AsyncClient(timeout=120.0) as client:
            res = await client.post(
                f"{fosta_base_url(api_url)}/chat/completions",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json=payload,
            )
            _raise_with_detail(res)
            data = _parse_json_lenient(res.text)
            return data["choices"][0]["message"]["content"]

    async def list_models(self, api_key: Optional[str] = None, api_url: Optional[str] = None, refresh: bool = False) -> List[str]:
        """Lấy danh sách model từ Fosta (/models), có cache 5 phút."""
        if not refresh and self._models_cache and time.time() - self._models_cache_at < _MODELS_CACHE_SECONDS:
            return self._models_cache
        key = self._key(api_key)
        async with httpx.AsyncClient(timeout=20.0) as client:
            res = await client.get(f"{fosta_base_url(api_url)}/models", headers={"Authorization": f"Bearer {key}"})
            _raise_with_detail(res)
            data = _parse_json_lenient(res.text)
        self._models_cache = [m["id"] for m in data.get("data", [])]
        self._models_cache_at = time.time()
        return self._models_cache
