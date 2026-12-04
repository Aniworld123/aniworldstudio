import re
from enum import Enum
from typing import List, Tuple


class ProsodyStyle(str, Enum):
    NATURAL = "natural"          # Tự nhiên, đời thường
    CORPORATE = "corporate"      # Giọng doanh nghiệp, giới thiệu công ty
    COMMERCIAL = "commercial"    # TVC, quảng cáo, bán hàng
    EVENT = "event"              # MC, khai mạc, gala dinner, sự kiện
    DOCUMENTARY = "documentary"  # Thuyết minh phim tài liệu
    NEWS = "news"                # Bản tin, truyền thông
    PODCAST = "podcast"          # Hội thoại, kể chuyện
    STORYTELLING = "storytelling"  # Kể chuyện, nhấn nhá sâu
    CHEERFUL = "cheerful"        # Vui tươi, năng lượng
    CALM = "calm"                # Nhẹ nhàng, thư giãn


STYLE_PRESETS = {
    ProsodyStyle.NATURAL: {"rate_offset": 0, "pitch_offset": 0},
    ProsodyStyle.CORPORATE: {"rate_offset": -2, "pitch_offset": -2},
    ProsodyStyle.COMMERCIAL: {"rate_offset": 6, "pitch_offset": 6},
    ProsodyStyle.EVENT: {"rate_offset": 2, "pitch_offset": 5},
    ProsodyStyle.DOCUMENTARY: {"rate_offset": -8, "pitch_offset": -6},
    ProsodyStyle.NEWS: {"rate_offset": 3, "pitch_offset": 2},
    ProsodyStyle.PODCAST: {"rate_offset": -4, "pitch_offset": -1},
    ProsodyStyle.STORYTELLING: {"rate_offset": -6, "pitch_offset": -2},
    ProsodyStyle.CHEERFUL: {"rate_offset": 6, "pitch_offset": 8},
    ProsodyStyle.CALM: {"rate_offset": -10, "pitch_offset": -5},
}


# Các ký tự có dấu tiếng Việt để nhận diện đoạn văn bản tiếng Việt vs tiếng Anh
_VIET_CHARS_RE = re.compile(
    r"[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ"
    r"ÀÁẠẢÃÂẦẤẬẨẪĂẰẮẶẲẴÈÉEQẺẼÊỀẾỆỂỄÌÍỊỈĨÒÓỌỎÕÔỒỐỘỔỖƠỜỚỢỞỠÙÚỤỦŨƯỪỨỰỬỮỲÝỴỶỸĐ]"
)


def is_vietnamese_segment(text: str) -> bool:
    """Kiểm tra xem một đoạn ngắn có phải tiếng Việt hay tiếng Anh."""
    if _VIET_CHARS_RE.search(text):
        return True
    # Nếu không có dấu tiếng Việt, kiểm tra một số từ phổ biến không dấu
    words = set(re.findall(r"[a-zA-Z]+", text.lower()))
    common_en = {"the", "is", "are", "and", "or", "to", "in", "of", "for", "with", "this", "that", "hello", "ai", "tech"}
    if words & common_en:
        return False
    return False


def split_bilingual_segments(text: str) -> List[Tuple[str, str]]:
    """
    Tách văn bản song ngữ Anh-Việt thành các đoạn (lang, text).
    Hỗ trợ đánh dấu thủ công bằng [en]...[/en] hoặc tự động nhận diện theo câu/cụm.
    """
    # Ưu tiên tag [en]...[/en] nếu người dùng chủ động đánh dấu
    pattern = re.compile(r"\[en\](.*?)\[/en\]", re.IGNORECASE | re.DOTALL)
    segments: List[Tuple[str, str]] = []
    last_idx = 0

    for match in pattern.finditer(text):
        before = text[last_idx : match.start()].strip()
        if before:
            segments.append(("vi", before))
        en_text = match.group(1).strip()
        if en_text:
            segments.append(("en", en_text))
        last_idx = match.end()

    tail = text[last_idx:].strip()
    if tail:
        # Tách theo câu để nhận diện tự động câu tiếng Anh xen kẽ
        sentences = re.split(r"(?<=[.!?])\s+", tail)
        for sent in sentences:
            sent = sent.strip()
            if not sent:
                continue
            lang = "vi" if is_vietnamese_segment(sent) else "en"
            segments.append((lang, sent))

    return segments


def normalize_emphasis_text(text: str) -> str:
    """
    Chuyển đổi ký hiệu nhấn nhá (*từ* hoặc **từ**) và thẻ ngắt nghỉ ([pause:500ms], [nghỉ:1s])
    thành khoảng nghỉ tự nhiên để giọng đọc có nhịp nhấn rõ ràng hơn.
    """
    text = re.sub(r"\[(?:pause|nghỉ)\s*:\s*[^\]]+\]", " ... ", text, flags=re.IGNORECASE)
    text = re.sub(r"\*\*(.+?)\*\*", r"... \1 ...", text)
    text = re.sub(r"\*(.+?)\*", r", \1,", text)
    text = re.sub(r"\s+([,.!?])", r"\1", text)
    return text.strip()


def build_ssml_segments(text: str, style: ProsodyStyle = ProsodyStyle.NATURAL) -> List[Tuple[str, str]]:
    """
    Chuẩn hóa văn bản, xử lý nhấn nhá và tách đoạn song ngữ Anh-Việt.
    Trả về danh sách [(lang, cleaned_text), ...].
    """
    cleaned = normalize_emphasis_text(text)
    return split_bilingual_segments(cleaned)
