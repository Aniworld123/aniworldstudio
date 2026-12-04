from vn_voice import ProsodyStyle, VietVoiceSynthesizer

if __name__ == "__main__":
    sample_text = (
        "Chào mừng bạn đến với **VN Regional Voice**. "
        "Hệ thống hỗ trợ đọc *song ngữ Anh Việt* cực kỳ mượt mà. "
        "[en]Welcome to the next generation of Vietnamese text to speech.[/en] "
        "Bạn có thể chọn giọng miền Bắc, miền Trung hoặc miền Nam tùy theo nhu cầu."
    )

    for region_voice in ["bac_nu", "trung_nu", "nam_nu"]:
        synth = VietVoiceSynthesizer(
            voice_id=region_voice,
            en_voice_id="en_us_nu",
            style=ProsodyStyle.STORYTELLING,
        )
        out_file = f"demo_{region_voice}.mp3"
        synth.synthesize(sample_text, out_file)
        print(f"Đã xuất: {out_file}")
