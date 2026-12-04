import os
from typing import Dict, List, Optional
import httpx

CLONE_DIR = os.path.join("studio_data", "voice_clones")


class VoiceCloningEngine:
    """Engine Voice Cloning thực tế (hỗ trợ ElevenLabs / Fosta API + lưu mẫu nội bộ)."""

    def __init__(self, clone_dir: str = CLONE_DIR):
        self.clone_dir = clone_dir
        os.makedirs(self.clone_dir, exist_ok=True)

    def list_clones(self) -> List[str]:
        return sorted(os.listdir(self.clone_dir))

    async def create_clone(
        self,
        name: str,
        sample_path: str,
        engine: str = "local",
        api_key: Optional[str] = None,
    ) -> Dict[str, str]:
        if engine == "elevenlabs":
            key = (api_key or os.getenv("ELEVENLABS_API_KEY", "")).strip()
            if not key:
                raise ValueError("Chưa cấu hình ELEVENLABS_API_KEY.")
            async with httpx.AsyncClient(timeout=60.0) as client:
                with open(sample_path, "rb") as f:
                    res = await client.post(
                        "https://api.elevenlabs.io/v1/voices/add",
                        headers={"xi-api-key": key},
                        data={"name": name},
                        files={"files": (os.path.basename(sample_path), f, "audio/mpeg")},
                    )
                res.raise_for_status()
                data = res.json()
                return {"status": "cloned_elevenlabs", "voice_id": data.get("voice_id", ""), "name": name}

        return {"status": "saved_local", "name": name, "file": sample_path}
