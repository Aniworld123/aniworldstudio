import os
from typing import Dict, List

CLONE_DIR = os.path.join("studio_data", "voice_clones")


class VoiceCloningEngine:
    """Lưu mẫu giọng Voice Clone nội bộ (không dùng API bên ngoài)."""

    def __init__(self, clone_dir: str = CLONE_DIR):
        self.clone_dir = clone_dir
        os.makedirs(self.clone_dir, exist_ok=True)

    def list_clones(self) -> List[str]:
        return sorted(os.listdir(self.clone_dir))

    async def create_clone(self, name: str, sample_path: str) -> Dict[str, str]:
        return {"status": "saved_local", "name": name, "file": sample_path}
