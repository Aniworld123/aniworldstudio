import json
import os
import re
from typing import Dict

DICT_PATH = os.path.join("studio_data", "pronunciation_dict.json")


class PronunciationDictionary:
    """Từ điển phát âm tùy chỉnh (ví dụ: AI -> Ây Ai, KPI -> Kây Pi Ai)."""

    def __init__(self, path: str = DICT_PATH):
        self.path = path
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self.entries: Dict[str, str] = self._load()

    def _load(self) -> Dict[str, str]:
        if os.path.exists(self.path):
            with open(self.path, "r", encoding="utf-8") as f:
                return json.load(f)
        default = {"KPI": "Kây Pi Ai", "CEO": "Xi I Ô", "UI/UX": "Iu Ai Iu Ích"}
        self._save(default)
        return default

    def _save(self, data: Dict[str, str]):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def add_or_update(self, word: str, pronunciation: str):
        self.entries[word.strip()] = pronunciation.strip()
        self._save(self.entries)

    def delete(self, word: str):
        if word in self.entries:
            del self.entries[word]
            self._save(self.entries)

    def apply(self, text: str) -> str:
        result = text
        for word, pron in sorted(self.entries.items(), key=lambda x: -len(x[0])):
            pattern = re.compile(rf"\b{re.escape(word)}\b")
            result = pattern.sub(pron, result)
        return result
