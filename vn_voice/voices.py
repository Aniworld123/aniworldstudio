from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class RegionalVoice:
    id: str
    name: str
    region: str          # "bac" | "trung" | "nam" | "en"
    gender: str          # "female" | "male"
    edge_voice: str      # Underlying neural voice
    default_rate: str    # e.g. "+0%", "-5%", "+4%"
    default_pitch: str   # e.g. "+0Hz", "-8Hz", "+6Hz"
    description: str


VOICE_PROFILES: Dict[str, RegionalVoice] = {
    # Miền Bắc (Hà Nội)
    "bac_nu": RegionalVoice(
        id="bac_nu",
        name="Hoài My (Miền Bắc - Nữ chuẩn)",
        region="bac",
        gender="female",
        edge_voice="vi-VN-HoaiMyNeural",
        default_rate="+0%",
        default_pitch="+0Hz",
        description="Giọng nữ Hà Nội chuẩn, ấm áp, truyền cảm, nhấn nhá tự nhiên.",
    ),
    "bac_nu_truyen": RegionalVoice(
        id="bac_nu_truyen",
        name="Mai Phương (Miền Bắc - Nữ kể chuyện)",
        region="bac",
        gender="female",
        edge_voice="vi-VN-HoaiMyNeural",
        default_rate="-7%",
        default_pitch="-3Hz",
        description="Giọng nữ Hà Nội dịu dàng, chậm rãi, chuyên đọc truyện & podcast.",
    ),
    "bac_nam": RegionalVoice(
        id="bac_nam",
        name="Nam Minh (Miền Bắc - Nam trầm ấm)",
        region="bac",
        gender="male",
        edge_voice="vi-VN-NamMinhNeural",
        default_rate="-2%",
        default_pitch="-4Hz",
        description="Giọng nam Hà Nội trầm ấm, rõ ràng, phù hợp đọc tin tức và kể chuyện.",
    ),
    "bac_nam_tin": RegionalVoice(
        id="bac_nam_tin",
        name="Quang Huy (Miền Bắc - Nam tin tức)",
        region="bac",
        gender="male",
        edge_voice="vi-VN-NamMinhNeural",
        default_rate="+4%",
        default_pitch="+2Hz",
        description="Giọng nam Hà Nội dứt khoát, rành mạch, chuẩn phát thanh viên.",
    ),
    # Miền Trung (Huế / Đà Nẵng) - tinh chỉnh cao độ & nhịp điệu đặc trưng
    "trung_nu": RegionalVoice(
        id="trung_nu",
        name="Thanh Thảo (Miền Trung - Nữ)",
        region="trung",
        gender="female",
        edge_voice="vi-VN-HoaiMyNeural",
        default_rate="-6%",
        default_pitch="-6Hz",
        description="Giọng nữ nhẹ nhàng, chậm rãi, mang âm sắc trầm lắng miền Trung.",
    ),
    "trung_nam": RegionalVoice(
        id="trung_nam",
        name="Quốc Bảo (Miền Trung - Nam)",
        region="trung",
        gender="male",
        edge_voice="vi-VN-NamMinhNeural",
        default_rate="-5%",
        default_pitch="-8Hz",
        description="Giọng nam mộc mạc, điềm đạm, nhịp đọc vừa phải.",
    ),
    # Miền Nam (TP.HCM) - tinh chỉnh nhịp điệu phóng khoáng, tươi sáng
    "nam_nu": RegionalVoice(
        id="nam_nu",
        name="Ngọc Lan (Miền Nam - Nữ Sài Gòn)",
        region="nam",
        gender="female",
        edge_voice="vi-VN-HoaiMyNeural",
        default_rate="+4%",
        default_pitch="+6Hz",
        description="Giọng nữ Sài Gòn tươi sáng, thân thiện, nhịp điệu linh hoạt.",
    ),
    "nam_nu_review": RegionalVoice(
        id="nam_nu_review",
        name="Thảo Vy (Miền Nam - Nữ Review/TVC)",
        region="nam",
        gender="female",
        edge_voice="vi-VN-HoaiMyNeural",
        default_rate="+8%",
        default_pitch="+9Hz",
        description="Giọng nữ trẻ trung, năng lượng cao, chuyên review sản phẩm & TikTok.",
    ),
    "nam_nam": RegionalVoice(
        id="nam_nam",
        name="Minh Tuấn (Miền Nam - Nam Sài Gòn)",
        region="nam",
        gender="male",
        edge_voice="vi-VN-NamMinhNeural",
        default_rate="+3%",
        default_pitch="+4Hz",
        description="Giọng nam miền Nam cởi mở, tự nhiên, gần gũi.",
    ),
    "nam_nam_ke": RegionalVoice(
        id="nam_nam_ke",
        name="Hoàng Phúc (Miền Tây - Nam kể chuyện)",
        region="nam",
        gender="male",
        edge_voice="vi-VN-NamMinhNeural",
        default_rate="-6%",
        default_pitch="-2Hz",
        description="Giọng nam miền Tây trầm lắng, mộc mạc, truyền cảm.",
    ),
    # Tiếng Anh (Song ngữ Anh - Việt)
    "en_us_nu": RegionalVoice(
        id="en_us_nu",
        name="Jenny (English US - Female)",
        region="en",
        gender="female",
        edge_voice="en-US-JennyNeural",
        default_rate="+0%",
        default_pitch="+0Hz",
        description="Giọng nữ tiếng Anh Mỹ tự nhiên, phát âm chuẩn.",
    ),
    "en_us_nam": RegionalVoice(
        id="en_us_nam",
        name="Guy (English US - Male)",
        region="en",
        gender="male",
        edge_voice="en-US-GuyNeural",
        default_rate="+0%",
        default_pitch="+0Hz",
        description="Giọng nam tiếng Anh Mỹ truyền cảm, rõ ràng.",
    ),
    "en_gb_nu": RegionalVoice(
        id="en_gb_nu",
        name="Sonia (English UK - Female)",
        region="en",
        gender="female",
        edge_voice="en-GB-SoniaNeural",
        default_rate="+0%",
        default_pitch="+0Hz",
        description="Giọng nữ tiếng Anh Anh (British) thanh lịch.",
    ),
    "en_gb_nam": RegionalVoice(
        id="en_gb_nam",
        name="Ryan (English UK - Male)",
        region="en",
        gender="male",
        edge_voice="en-GB-RyanNeural",
        default_rate="+0%",
        default_pitch="+0Hz",
        description="Giọng nam tiếng Anh Anh (British) trang trọng.",
    ),
}


def get_voice_profile(voice_id: str) -> RegionalVoice:
    if voice_id not in VOICE_PROFILES:
        available = ", ".join(VOICE_PROFILES.keys())
        raise ValueError(f"Không tìm thấy giọng '{voice_id}'. Các giọng hỗ trợ: {available}")
    return VOICE_PROFILES[voice_id]
