# VN Regional Voice Studio

Hệ thống tổng hợp giọng nói (Text-to-Speech) tiếng Việt tự nhiên theo **vùng miền (Bắc - Trung - Nam)** và hỗ trợ **song ngữ Anh - Việt** mượt mà, có nhấn nhá như người thực.

## Tính năng nổi bật

- **Đa dạng vùng miền Việt Nam**:
  - **Miền Bắc (Hà Nội)**: `bac_nu` (Hoài My - Nữ), `bac_nam` (Nam Minh - Nam)
  - **Miền Trung (Huế / Đà Nẵng)**: `trung_nu` (Thanh Thảo - Nữ), `trung_nam` (Quốc Bảo - Nam)
  - **Miền Nam (TP.HCM)**: `nam_nu` (Ngọc Lan - Nữ), `nam_nam` (Minh Tuấn - Nam)
- **Song ngữ Anh - Việt (Bilingual Code-Switching)**:
  - Tự động nhận diện câu tiếng Anh xen kẽ hoặc đánh dấu trực tiếp bằng `[en]...[/en]` để phát âm chuẩn giọng bản ngữ (`en_us_nu`, `en_us_nam`).
- **Nhấn nhá tự nhiên như người thực**:
  - Hỗ trợ 5 phong cách đọc: `natural` (tự nhiên), `storytelling` (kể chuyện), `news` (tin tức), `cheerful` (vui tươi), `calm` (nhẹ nhàng).
  - Hỗ trợ đánh dấu nhấn mạnh trực tiếp trong văn bản bằng `*từ nhấn*` hoặc `**từ nhấn mạnh**`.
- **Giao diện Web UI + CLI + Python API**: Dễ dàng tích hợp hoặc chạy trực tiếp trên trình duyệt.

## Cài đặt

```bash
git clone https://github.com/Aniworld123/viet-regional-voice.git
cd viet-regional-voice
pip install -r requirements.txt
```

## Sử dụng nhanh

### 1. Chạy Web UI
```bash
python app.py
```
Mở trình duyệt tại `http://localhost:8000`.

### 2. Dùng dòng lệnh (CLI)
```bash
python -m vn_voice.cli \
  --text "Xin chào! Hôm nay chúng ta nói về [en]Machine Learning[/en] và *trí tuệ nhân tạo*." \
  --voice nam_nu \
  --style storytelling \
  --out output.mp3
```

### 3. Dùng trong Python
```python
from vn_voice import ProsodyStyle, VietVoiceSynthesizer

synth = VietVoiceSynthesizer(
    voice_id="bac_nu",
    en_voice_id="en_us_nu",
    style=ProsodyStyle.STORYTELLING,
)
synth.synthesize("Xin chào các bạn! [en]Hello everyone![/en]", "hello.mp3")
```
