# ANIWORLD STUDIO

All-in-One AI Creative & Entertainment Platform.

## Workspaces

1. **🎙️ Voice Studio** — Vietnamese regional voices (Bắc - Trung - Nam), bilingual EN-VI TTS, Voice Cloning, Audio Mixer, Multi-Voice Dialogue, and Offline AI fallback.
2. **🎵 Music Studio** — AI lyric & arrangement composition with BPM/chord beat preview and vocal synthesis.
3. **💬 AI Chat** — AI workspace with chat, image, writing, and research modes.
4. **🎮 Game 3D** — Three.js 3D gaming hub featuring Cờ Tỷ Phú 3D, Cờ Caro 3D, and Cờ Cá Ngựa 3D.
5. **🛡️ Admin Studio** — User management dashboard with AI quota tracking and account controls.

## Current application stack

- **Backend:** Python, FastAPI, SQLite (legacy persistence), FFmpeg / imageio-ffmpeg, edge-tts.
- **Frontend:** Vanilla HTML/CSS/JS, Three.js, Web Audio API.
- **Tests:** GitHub Actions + pytest.

## Cloudflare migration (in progress)

The branch `feature/vercel-durable-storage` is the isolated Cloudflare migration workspace.

- **Workers:** edge gateway / reverse proxy.
- **Containers:** FastAPI + Python + FFmpeg runtime.
- **R2:** planned durable storage for media and uploads.
- **PostgreSQL:** planned durable database for users, projects, assets, jobs, and quotas.
- **Queues:** planned durable background TTS/render jobs.

See [docs/CLOUDFLARE_MIGRATION.md](docs/CLOUDFLARE_MIGRATION.md) for phases, safeguards, and deployment requirements.

**Production warning:** the current FastAPI code still uses SQLite and local filesystem storage. The initial Container/Gateway files are infrastructure scaffolding only. Do not deploy this branch as the production app until PostgreSQL, R2, durable queue integration, and end-to-end migration tests are complete.

## Contact

- **Author:** Aniworld
- **Live production app:** https://aniworldstudio.vercel.app (existing deployment; unchanged during this branch migration)
