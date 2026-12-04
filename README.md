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
- **Fosta AI**: **Script Writer** and **AI Voice Director** run on [Fosta](https://codex.fosta.app) (OpenAI-compatible API). The model list (GPT / Claude models) is fetched live from Fosta and selectable in the UI; an **Offline AI** option works without network.
- **Multi-Voice Dialogue**: Combine multiple regional/English speakers with FFmpeg concatenation.
- **Voice Cloning**: Upload and store voice samples locally.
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

## Fosta AI Configuration

The API key is read only on the server, from environment variables. It is never sent from or stored in the browser.

| Variable | Required | Default | Description |
|---|---|---|---|
| `FOSTA_API_KEY` | yes | – | Fosta API key |
| `FOSTA_BASE_URL` | no | `https://codex.fosta.app/v1` | Fosta base URL |
| `FOSTA_MODEL` | no | `gpt-6.2-sol` | Default model when none is selected |
| `APP_PASSWORD` | no | – | If set, the whole app requires HTTP Basic login (user `APP_USER`, default `admin`) |

Windows (PowerShell):
```powershell
$env:FOSTA_API_KEY = "sk-..."
python -m uvicorn app:app --port 8000
```

AI endpoints:
- `GET /api/ai/models` – models available on Fosta (cached 5 minutes, `?refresh=true` to reload)
- `POST /api/ai/generate` – `{ "model": "<fosta model | offline>", "prompt": "...", "mode": "script_writer | voice_director | dialogue" }`. If Fosta fails, it falls back to Offline AI and returns `fallback: true` with the error.
- `POST /api/ai/test` – quick connectivity check
- `GET /api/ai/status` – whether Fosta is configured (never returns the key)

## Tests
```bash
pip install pytest
python -m pytest -q
```
