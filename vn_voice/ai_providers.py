import os
from typing import Dict, Optional
import httpx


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
    ) -> str:
        key = (api_key or self.keys.get(provider, "")).strip()
        if not key:
            raise ValueError(f"Chưa cấu hình API Key cho '{provider}'. Vui lòng nhập key trong mục Cài đặt API.")

        async with httpx.AsyncClient(timeout=45.0) as client:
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
                # Fosta AI compatible endpoint
                url = os.getenv("FOSTA_API_URL", "https://api.fosta.ai/v1/chat/completions")
                headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
                payload = {
                    "model": "fosta-voice-director",
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt},
                    ],
                }
                res = await client.post(url, headers=headers, json=payload)
                res.raise_for_status()
                data = res.json()
                return data["choices"][0]["message"]["content"]

            else:
                raise ValueError(f"Provider không hỗ trợ: {provider}")
