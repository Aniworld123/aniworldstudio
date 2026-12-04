# VN Regional Voice Studio Pro

A cross-platform **Windows & macOS** desktop and web studio for natural, expressive **Vietnamese regional Text-to-Speech (Northern, Central, Southern)** and **English–Vietnamese bilingual** voice production.

## Key Features

### Voice Studio
- **Regional Vietnamese Voices**:
  - **Northern (Hanoi)**: `bac_nu` (Hoài My - Female), `bac_nam` (Nam Minh - Male)
  - **Central (Hue / Da Nang)**: `trung_nu` (Thanh Thảo - Female), `trung_nam` (Quốc Bảo - Male)
  - **Southern (Ho Chi Minh City)**: `nam_nu` (Ngọc Lan - Female), `nam_nam` (Minh Tuấn - Male)
- **Language Modes**: Vietnamese-only, English-only (`en_us_nu`, `en_us_nam`), or seamless **English–Vietnamese Bilingual** code-switching (automatic detection or `[en]...[/en]` tags).
- **Age Group Selection**: `child`, `teen`, `adult`, `middle_aged`, `elder`.
- **Professional Presets**:
  - **Corporate** (company intros, business)
  - **Commercial** (TVC, ads, sales)
  - **Event** (MC, opening ceremony, gala dinner)
  - **Documentary** (documentary narration)
  - **News** (broadcasts, media)
  - **Podcast** (conversations, storytelling)
- **Prosody & Audio Controls**: Speed, pitch/intonation, volume (dB), emphasis markers (`*word*`, `**word**`), and basic **Audio Editor** (Fade In/Out, MP3/WAV export).
- **Pronunciation Dictionary**: Custom word/acronym pronunciation mapping.

### AI Voice Production
- **Multi-Provider AI Integration**: Connect **Google Gemini**, **Anthropic Claude**, **OpenAI GPT**, and **Fosta AI** for **Script Writer** and **AI Voice Director**.
- **Multi-Voice Dialogue**: Combine multiple regional/English speakers with FFmpeg concatenation.
- **Voice Cloning**: Upload voice samples (local storage + ElevenLabs API support).
- **Audio Mixing & Video Sync**: Mix voiceover with background music (BGM) and sync audio onto MP4 videos.
- **Background Render Queue & SQLite Projects**: Track batch rendering jobs and manage project versions in SQLite.

## Installation & Usage

### Desktop App (Windows & macOS)
Download the pre-built executables from [GitHub Releases](https://github.com/Aniworld123/viet-regional-voice/releases) (`VN_Voice_Studio.exe` for Windows, `VN_Voice_Studio-macOS.zip` for macOS).

### Run from Source
```bash
git clone https://github.com/Aniworld123/viet-regional-voice.git
cd viet-regional-voice
pip install -r requirements.txt
python desktop.py
```

### Run Web Server Only
```bash
python app.py
```
Open `http://localhost:8000` in your browser.
