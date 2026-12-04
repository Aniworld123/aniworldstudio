import asyncio
import os
import re
from typing import Optional

import edge_tts

from .prosody import ProsodyStyle, STYLE_PRESETS, build_ssml_segments
from .voices import get_voice_profile


def _adjust_percent(base: str, offset: int) -> str:
    val = int(re.sub(r"[^-\d]", "", base) or "0") + offset
    return f"{val:+d}%"


def _adjust_hz(base: str, offset: int) -> str:
    val = int(re.sub(r"[^-\d]", "", base) or "0") + offset
    return f"{val:+d}Hz"


AGE_PRESETS = {
    "child": {"rate_offset": 5, "pitch_offset": 14},
    "teen": {"rate_offset": 4, "pitch_offset": 8},
    "adult": {"rate_offset": 0, "pitch_offset": 0},
    "middle_aged": {"rate_offset": -3, "pitch_offset": -5},
    "elder": {"rate_offset": -10, "pitch_offset": -10},
}


class VietVoiceSynthesizer:
    """
    Bộ tổng hợp giọng nói tiếng Việt theo vùng miền & song ngữ Anh-Việt.
    Hỗ trợ nhấn nhá tự nhiên, chuyển đổi ngôn ngữ mượt mà.
    """

    def __init__(
        self,
        voice_id: str = "bac_nu",
        en_voice_id: str = "en_us_nu",
        style: ProsodyStyle = ProsodyStyle.NATURAL,
    ):
        self.vi_profile = get_voice_profile(voice_id)
        self.en_profile = get_voice_profile(en_voice_id)
        self.style = style

    async def synthesize_async(
        self,
        text: str,
        output_path: str,
        rate_offset: int = 0,
        pitch_offset: int = 0,
        age_group: str = "adult",
    ) -> str:
        """Tổng hợp giọng nói bất đồng bộ và lưu ra file audio (.mp3)."""
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        segments = build_ssml_segments(text, self.style)
        preset = STYLE_PRESETS.get(self.style, STYLE_PRESETS[ProsodyStyle.NATURAL])
        age_preset = AGE_PRESETS.get(age_group, AGE_PRESETS["adult"])

        total_rate_offset = preset["rate_offset"] + age_preset["rate_offset"] + rate_offset
        total_pitch_offset = preset["pitch_offset"] + age_preset["pitch_offset"] + pitch_offset

        audio_chunks = bytearray()

        for lang, seg_text in segments:
            profile = self.vi_profile if lang == "vi" else self.en_profile
            rate = _adjust_percent(profile.default_rate, total_rate_offset)
            pitch = _adjust_hz(profile.default_pitch, total_pitch_offset)

            try:
                communicate = edge_tts.Communicate(
                    text=seg_text,
                    voice=profile.edge_voice,
                    rate=rate,
                    pitch=pitch,
                )
                async for chunk in communicate.stream():
                    if chunk["type"] == "audio":
                        audio_chunks.extend(chunk["data"])
            except Exception:
                # Offline fallback: dùng pyttsx3 / hệ điều hành khi mất mạng
                import pyttsx3
                engine = pyttsx3.init()
                tmp_wav = output_path + ".offline.wav"
                engine.save_to_file(seg_text, tmp_wav)
                engine.runAndWait()
                if os.path.exists(tmp_wav):
                    with open(tmp_wav, "rb") as f:
                        audio_chunks.extend(f.read())
                    os.remove(tmp_wav)

        with open(output_path, "wb") as f:
            f.write(audio_chunks)

        return output_path

    def synthesize(
        self,
        text: str,
        output_path: str,
        rate_offset: int = 0,
        pitch_offset: int = 0,
    ) -> str:
        """Phiên bản đồng bộ tiện lợi cho script thông thường."""
        return asyncio.run(
            self.synthesize_async(
                text=text,
                output_path=output_path,
                rate_offset=rate_offset,
                pitch_offset=pitch_offset,
            )
        )
