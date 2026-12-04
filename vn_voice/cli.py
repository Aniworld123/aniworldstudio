import argparse
from .prosody import ProsodyStyle
from .synthesizer import VietVoiceSynthesizer
from .voices import VOICE_PROFILES


def main():
    parser = argparse.ArgumentParser(
        description="VN Regional Voice - Tạo giọng đọc tiếng Việt vùng miền & song ngữ Anh-Việt"
    )
    parser.add_argument("--text", "-t", required=True, help="Nội dung văn bản cần đọc")
    parser.add_argument(
        "--voice",
        "-v",
        default="bac_nu",
        choices=list(VOICE_PROFILES.keys()),
        help="Giọng đọc tiếng Việt theo vùng miền",
    )
    parser.add_argument(
        "--en-voice",
        default="en_us_nu",
        choices=["en_us_nu", "en_us_nam"],
        help="Giọng đọc tiếng Anh khi có từ/câu tiếng Anh xen kẽ",
    )
    parser.add_argument(
        "--style",
        "-s",
        default="natural",
        choices=[s.value for s in ProsodyStyle],
        help="Phong cách nhấn nhá",
    )
    parser.add_argument("--rate", type=int, default=0, help="Điều chỉnh tốc độ (%%)")
    parser.add_argument("--pitch", type=int, default=0, help="Điều chỉnh cao độ (Hz)")
    parser.add_argument("--out", "-o", default="output.mp3", help="Đường dẫn file audio đầu ra")

    args = parser.parse_args()

    synth = VietVoiceSynthesizer(
        voice_id=args.voice,
        en_voice_id=args.en_voice,
        style=ProsodyStyle(args.style),
    )
    out = synth.synthesize(
        text=args.text,
        output_path=args.out,
        rate_offset=args.rate,
        pitch_offset=args.pitch,
    )
    print(f"Đã tạo file giọng đọc thành công: {out}")


if __name__ == "__main__":
    main()
