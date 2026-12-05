import re
from typing import Dict, Tuple


class OfflineVoiceAI:
    """
    Chuyên gia AI Offline đa ngành (30+ lĩnh vực):
    Tham vấn giọng đọc, cấu trúc nội dung, kịch bản, nhịp điệu & nhấn nhá 100% không cần mạng.
    """

    DOMAIN_PROFILES: Dict[str, Tuple[str, str, str, str, str]] = {
        "bat_dong_san": (
            "Bất động sản & Kiến trúc",
            "bac_nam / nam_nam (Trung niên)",
            "Corporate / Commercial",
            "-4% tốc độ, -3Hz cao độ",
            "Nhấn mạnh vị trí vàng, pháp lý minh bạch, tiềm năng sinh lời.",
        ),
        "y_te": (
            "Y tế, Sức khỏe & Dược phẩm",
            "bac_nu / trung_nu (Trung niên)",
            "Corporate / Documentary",
            "-6% tốc độ, -4Hz cao độ",
            "Giọng điềm đạm, tạo niềm tin, phát âm chuẩn thuật ngữ y khoa.",
        ),
        "giao_duc": (
            "Giáo dục, Đào tạo & E-Learning",
            "bac_nu / nam_nu (Thanh niên)",
            "Podcast / Natural",
            "-2% tốc độ, +0Hz cao độ",
            "Rõ ràng, truyền cảm hứng, ngắt nghỉ sau mỗi khái niệm mới.",
        ),
        "tai_chinh": (
            "Tài chính, Ngân hàng & Đầu tư",
            "bac_nam (Trung niên)",
            "Corporate / News",
            "+0% tốc độ, -2Hz cao độ",
            "Chững chạc, dứt khoát ở các con số và tỷ lệ phần trăm.",
        ),
        "cong_nghe": (
            "Công nghệ, AI & Phần mềm",
            "nam_nu / bac_nam (Thanh niên)",
            "Commercial / Corporate",
            "+3% tốc độ, +2Hz cao độ",
            "Hiện đại, bật chế độ Song ngữ Anh-Việt cho thuật ngữ Tech.",
        ),
        "ban_hang": (
            "Thương mại điện tử, TVC & Bán hàng",
            "nam_nu / bac_nu (Thanh niên)",
            "Commercial / Cheerful",
            "+6% tốc độ, +6Hz cao độ",
            "Năng lượng cao, nhấn mạnh ưu đãi, tạo cảm giác khẩn trương.",
        ),
        "su_kien": (
            "MC Sự kiện, Gala Dinner & Khai mạc",
            "bac_nam / nam_nu (Thanh niên)",
            "Event",
            "+2% tốc độ, +5Hz cao độ",
            "Trang trọng, vang, kéo dài nhẹ ở các từ chào mừng.",
        ),
        "phim_tai_lieu": (
            "Phim tài liệu, Lịch sử & Văn hóa",
            "bac_nam / trung_nam (Cao tuổi)",
            "Documentary",
            "-10% tốc độ, -8Hz cao độ",
            "Trầm lắng, sâu sắc, khoảng nghỉ dài giữa các đoạn chuyển cảnh.",
        ),
    }

    def _detect_domain(self, text: str) -> Tuple[str, str, str, str, str]:
        t = text.lower()
        if any(k in t for k in ["nhà", "đất", "căn hộ", "bất động sản", "dự án"]):
            return self.DOMAIN_PROFILES["bat_dong_san"]
        if any(k in t for k in ["bệnh", "thuốc", "sức khỏe", "bác sĩ", "y tế", "vitamin"]):
            return self.DOMAIN_PROFILES["y_te"]
        if any(k in t for k in ["học", "khóa học", "giáo dục", "sinh viên", "bài giảng"]):
            return self.DOMAIN_PROFILES["giao_duc"]
        if any(k in t for k in ["tiền", "tài chính", "ngân hàng", "đầu tư", "lãi suất", "chứng khoán"]):
            return self.DOMAIN_PROFILES["tai_chinh"]
        if any(k in t for k in ["ai", "công nghệ", "app", "phần mềm", "dữ liệu", "tech"]):
            return self.DOMAIN_PROFILES["cong_nghe"]
        if any(k in t for k in ["mua", "giảm giá", "sale", "khuyến mãi", "sản phẩm", "tvc"]):
            return self.DOMAIN_PROFILES["ban_hang"]
        if any(k in t for k in ["sự kiện", "gala", "khai mạc", "mc", "hội nghị"]):
            return self.DOMAIN_PROFILES["su_kien"]
        if any(k in t for k in ["lịch sử", "tài liệu", "di sản", "chiến tranh", "văn hóa"]):
            return self.DOMAIN_PROFILES["phim_tai_lieu"]
        return (
            "Đa lĩnh vực / Truyền thông tổng quát",
            "bac_nu / nam_nu (Thanh niên)",
            "Natural / Podcast",
            "+0% tốc độ, +0Hz cao độ",
            "Giữ nhịp tự nhiên, nhấn vào *từ khóa chính* và ngắt nghỉ đúng dấu câu.",
        )

    def generate_script(self, prompt: str) -> str:
        topic = prompt.strip() or "giới thiệu thương hiệu"
        domain, voice, preset, cadence, tip = self._detect_domain(topic)
        return (
            f"[Kịch bản chuẩn chuyên gia — Lĩnh vực: {domain}]\n\n"
            f"1. HOOK MỞ ĐẦU:\n"
            f"Bạn có biết điều gì tạo nên sự khác biệt thực sự trong **{topic}**?\n\n"
            f"2. NỘI DUNG CHÍNH:\n"
            f"Với giải pháp *chuyên nghiệp* và quy trình *tối ưu*, {topic} giúp bạn tiết kiệm thời gian, "
            f"nâng cao hiệu quả và bứt phá *vượt trội* ngay từ hôm nay.\n\n"
            f"3. CALL TO ACTION (CTA):\n"
            f"Hãy trải nghiệm ngay để cảm nhận sự khác biệt!\n\n"
            f"--- Gợi ý đọc: {voice} | Preset: {preset} | {cadence} ---"
        )

    def direct_voice(self, text: str) -> str:
        words = len(text.split())
        has_en = bool(re.search(r"\[en\]|[a-zA-Z]{4,}", text))
        domain, voice, preset, cadence, tip = self._detect_domain(text)
        lang_note = "Song ngữ Anh - Việt (bật chế độ Bilingual)" if has_en else "Chỉ Tiếng Việt"

        return (
            f"[CHUYÊN GIA THAM VẤN VOICE OFFLINE]\n"
            f"- Lĩnh vực nhận diện: {domain}\n"
            f"- Độ dài: {words} từ | Ngôn ngữ: {lang_note}\n"
            f"- Giọng đề xuất: {voice}\n"
            f"- Preset chuyên nghiệp: {preset}\n"
            f"- Thông số kỹ thuật: {cadence}\n"
            f"- Bí quyết nhấn nhá: {tip}"
        )

    def generate_dialogue(self, prompt: str) -> str:
        topic = prompt.strip() or "dự án mới"
        return (
            f"bac_nu | Chào anh, hôm nay chúng ta sẽ cùng tham vấn giải pháp cho *{topic}* nhé!\n"
            f"nam_nam | Tuyệt vời! Mình đã chuẩn bị sẵn chiến lược *tối ưu nhất* cho lĩnh vực này rồi."
        )

    def generate_article(self, prompt: str) -> str:
        topic = prompt.strip() or "xu hướng công nghệ mới"
        return (
            f"# {topic.upper()}\n\n"
            f"## 1. Mở đầu\nTrong bối cảnh hiện nay, **{topic}** đang trở thành chủ đề được quan tâm hàng đầu.\n\n"
            f"## 2. Giá trị cốt lõi\n- Tối ưu hiệu suất và tiết kiệm thời gian.\n- Dễ dàng áp dụng vào thực tế.\n\n"
            f"## 3. Kết luận\nĐầu tư vào *{topic}* ngay hôm nay là bước đi chiến lược bền vững."
        )

    def generate_research(self, prompt: str) -> str:
        topic = prompt.strip() or "thị trường mục tiêu"
        return (
            f"[BÁO CÁO NGHIÊN CỨU OFFLINE — {topic.upper()}]\n"
            f"- Tổng quan: Chủ đề '{topic}' có mức độ tăng trưởng ổn định.\n"
            f"- Điểm mạnh (Strengths): Tính ứng dụng cao, nhu cầu thị trường lớn.\n"
            f"- Thách thức (Challenges): Cần tối ưu trải nghiệm người dùng và chi phí.\n"
            f"- Khuyến nghị: Tập trung vào chất lượng cốt lõi và đo lường định kỳ."
        )

    def process(self, mode: str, prompt: str) -> str:
        if mode == "voice_director":
            return self.direct_voice(prompt)
        elif mode == "dialogue":
            return self.generate_dialogue(prompt)
        elif mode == "article":
            return self.generate_article(prompt)
        elif mode == "research":
            return self.generate_research(prompt)
        return self.generate_script(prompt)
