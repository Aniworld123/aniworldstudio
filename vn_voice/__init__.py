"""
VN Regional Voice - Giọng đọc tiếng Việt tự nhiên theo vùng miền & song ngữ Anh-Việt.
"""

from .voices import RegionalVoice, VOICE_PROFILES, get_voice_profile
from .prosody import ProsodyStyle, build_ssml_segments
from .synthesizer import VietVoiceSynthesizer

__all__ = [
    "RegionalVoice",
    "VOICE_PROFILES",
    "get_voice_profile",
    "ProsodyStyle",
    "build_ssml_segments",
    "VietVoiceSynthesizer",
]
