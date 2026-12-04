import re
from typing import Dict


class OfflineVoiceAI:
    """
    AI Offline nội bộ chuyên hỗ trợ Voice (Script Writer, Voice Director, Auto-Prosody)
    hoạt động 100% không cần kết nối Internet.
    """

    def generate_script(self, prompt: str) -> str:
        topic = prompt.strip() or "giới thiệu sản phẩm mới"
        return (
            f"Xin chào quý vị và các bạn! Hôm nay, chúng ta sẽ cùng khám phá về **{topic}**.\n\n"
            f"Với những giá trị *vượt trội* và sự đầu tư *chỉn chu* trong từng chi tiết, "
            f"{topic} hứa hẹn sẽ mang lại trải nghiệm hoàn toàn mới mẻ cho bạn.\n\n"
            f"Hãy cùng chúng tôi bắt đầu hành trình này *ngay hôm nay*!"
        )

    def direct_voice(self, text: str) -> str:
        words = len(text.split())
        has_en = bool(re.search(r"\[en\]|[a-zA-Z]{4,}", text))
        exclamations = text.count("!")

        if exclamations >= 2:
            preset = "Commercial / Event (Năng lượng cao, nhấn mạnh)"
            rate, pitch = "+5%", "+6Hz"
        elif words > 60:
            preset = "Documentary / Podcast (Chậm rãi, truyền cảm)"
            rate, pitch = "-6%", "-4Hz"
        else:
            preset = "Corporate / Natural (Rõ ràng, chuyên nghiệp)"
            rate, pitch = "+0%", "+0Hz"

        lang_note = "Song ngữ Anh - Việt (nên bật chế độ Bilingual)" if has_en else "Chỉ Tiếng Việt"

        return (
            f"[Offline AI Voice Director]\n"
            f"- Độ dài văn bản: {words} từ\n"
            f"- Ngôn ngữ: {lang_note}\n"
            f"- Preset đề xuất: {preset}\n"
            f"- Tốc độ khuyến nghị: {rate} | Cao độ: {pitch}\n"
            f"- Gợi ý nhấn nhá: Dùng *từ khóa* ở các tính từ mạnh và nghỉ nhẹ sau dấu phẩy."
        )

    def generate_dialogue(self, prompt: str) -> str:
        topic = prompt.strip() or "dự án mới"
        return (
            f"bac_nu | Chào anh, hôm nay chúng ta sẽ trao đổi về *{topic}* nhé!\n"
            f"nam_nam | Nhất trí! Mình đã chuẩn bị sẵn các thông tin *quan trọng nhất* rồi."
        )

    def process(self, mode: str, prompt: str) -> str:
        if mode == "voice_director":
            return self.direct_voice(prompt)
        elif mode == "dialogue":
            return self.generate_dialogue(prompt)
        return self.generate_script(prompt)
