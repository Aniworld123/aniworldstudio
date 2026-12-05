# ANIWORLD STUDIO

All-in-One AI Creative & Entertainment Platform deployed at **[aniworldstudio.vercel.app](https://aniworldstudio.vercel.app)**.

## Workspaces

1. **🎙️ Voice Studio** — Vietnamese regional voices (Bắc - Trung - Nam), bilingual EN-VI TTS, Voice Cloning, Audio Mixer, Multi-Voice Dialogue, and Offline AI fallback.
2. **🎵 Music Studio** — AI lyric & arrangement composition with BPM/chord beat preview and vocal synthesis.
3. **💬 AI Chat** — Claude-style workspace with 4 modes (`Chat AI`, `Tạo ảnh`, `Viết bài`, `Nghiên cứu`), typewriter streaming, and quick copy.
4. **🎮 Game 3D** — Three.js 3D gaming hub featuring **Cờ Tỷ Phú 3D (Aniworld Edition)**, **Cờ Caro 3D** (Neon PBR + Smart AI), and **Cờ Cá Ngựa 3D** with Fullscreen support.
5. **🛡️ Admin Studio** — Dedicated user management dashboard with AI quota tracking and account lock/unlock controls.

## Tech Stack

- **Backend:** Python, FastAPI, SQLite, FFmpeg / `imageio-ffmpeg`, `edge-tts`
- **Frontend:** Vanilla HTML/CSS/JS, Three.js (`PCFSoftShadowMap`, `ACESFilmicToneMapping`), Web Audio API
- **Deployment:** Vercel Serverless + GitHub Actions

## Cấu hình (biến môi trường)

| Biến | Bắt buộc | Ý nghĩa |
|---|---|---|
| `SECRET_KEY` | **Có** trên Vercel | Khoá ký token đăng nhập (chuỗi ngẫu nhiên dài). Thiếu thì chạy local tự tạo và lưu vào thư mục dữ liệu; trên Vercel người dùng sẽ bị đăng xuất mỗi khi instance khởi động lại. |
| `ADMIN_USERNAME`, `ADMIN_PASSWORD` | Có, nếu cần Admin | Tài khoản Admin được tạo/cập nhật mỗi lần khởi động. Mật khẩu ≥ 8 ký tự. Người đăng ký đầu tiên **không** còn tự thành Admin. |
| `FOSTA_API_KEY`, `FOSTA_BASE_URL`, `FOSTA_MODEL` | Không | Kết nối AI online; thiếu thì dùng Offline AI. |
| `STUDIO_DATA_DIR` | Không | Thư mục chứa SQLite, audio, từ điển. |
| `APP_PASSWORD`, `APP_USER` | Không | Khoá thêm toàn bộ app bằng HTTP Basic Auth. |

Tạo `SECRET_KEY`:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

> ⚠️ Trên Vercel, database nằm ở `/tmp` và **bị xoá khi instance khởi động lại** (tài khoản đã đăng ký, dự án, lịch sử). Muốn lưu bền cần chuyển sang database online (Turso, Supabase/Postgres…).

## Chạy test

```bash
pip install -r requirements.txt pytest
pytest -q
```

## Contact

- **Author:** Aniworld (`ductin117@gmail.com`)
- **Live App:** https://aniworldstudio.vercel.app
