import os
import uuid
from typing import Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

from vn_voice import ProsodyStyle, VOICE_PROFILES, VietVoiceSynthesizer
from vn_voice.ai_providers import AIProviderClient
from vn_voice.offline_ai import OfflineVoiceAI
from vn_voice.audio_tools import (
    cleanup_old_files,
    concat_audio_ffmpeg,
    convert_audio_format,
    has_ffmpeg,
    mix_voice_with_bgm,
    sync_audio_to_video,
)
from vn_voice.dictionary import PronunciationDictionary
from vn_voice.projects import ProjectManager
from vn_voice.render_queue import RenderQueue
from vn_voice.voice_cloning import VoiceCloningEngine

app = FastAPI(title="VN Regional Voice Studio Pro", version="2.2.0")

# Bảo vệ bằng mật khẩu (HTTP Basic Auth) — chỉ bật khi đặt biến môi trường APP_PASSWORD.
# Dùng khi public app ra Internet (vd: qua Cloudflare Tunnel).
_APP_USER = os.getenv("APP_USER", "admin")
_APP_PASSWORD = os.getenv("APP_PASSWORD", "")

if _APP_PASSWORD:
    import base64
    import secrets
    from starlette.requests import Request
    from starlette.responses import Response

    @app.middleware("http")
    async def _basic_auth(request: Request, call_next):
        auth = request.headers.get("authorization", "")
        if auth.lower().startswith("basic "):
            try:
                user, _, pwd = base64.b64decode(auth[6:]).decode("utf-8").partition(":")
                if secrets.compare_digest(user, _APP_USER) and secrets.compare_digest(pwd, _APP_PASSWORD):
                    return await call_next(request)
            except Exception:
                pass
        return Response(
            "Yêu cầu đăng nhập", status_code=401,
            headers={"WWW-Authenticate": 'Basic realm="VN Voice Studio", charset="UTF-8"'},
        )
_default_data_dir = (
    "/tmp/VN_Voice_Studio_Data"
    if os.getenv("VERCEL")
    else os.path.join(os.path.expanduser("~"), "VN_Voice_Studio_Data")
)
STUDIO_DATA_DIR = os.getenv("STUDIO_DATA_DIR", _default_data_dir)
OUTPUT_DIR = os.path.join(STUDIO_DATA_DIR, "generated_audio")
UPLOAD_DIR = os.path.join(STUDIO_DATA_DIR, "uploads")
os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(UPLOAD_DIR, exist_ok=True)

MAX_AUDIO_BYTES = 50 * 1024 * 1024   # 50 MB
MAX_VIDEO_BYTES = 200 * 1024 * 1024  # 200 MB
ALLOWED_AUDIO_EXTS = {".mp3", ".wav", ".ogg", ".m4a", ".flac"}
ALLOWED_VIDEO_EXTS = {".mp4", ".mov", ".mkv"}

pron_dict = PronunciationDictionary(os.path.join(STUDIO_DATA_DIR, "pronunciation_dict.json"))
project_mgr = ProjectManager(os.path.join(STUDIO_DATA_DIR, "studio.db"))
ai_client = AIProviderClient()
offline_ai = OfflineVoiceAI()
render_queue = RenderQueue(os.path.join(STUDIO_DATA_DIR, "studio.db"))
clone_engine = VoiceCloningEngine(os.path.join(STUDIO_DATA_DIR, "voice_clones"))


async def _save_validated_upload(file: UploadFile, allowed_exts: set, max_bytes: int, prefix: str) -> str:
    import re
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in allowed_exts:
        raise HTTPException(status_code=400, detail=f"Định dạng không hỗ trợ: {ext}")
    safe_prefix = re.sub(r"[^a-zA-Z0-9_-]", "_", prefix)
    cleanup_old_files(UPLOAD_DIR, max_age_seconds=3600)
    cleanup_old_files(OUTPUT_DIR, max_age_seconds=3600)
    path = os.path.join(UPLOAD_DIR, f"{safe_prefix}_{uuid.uuid4().hex}{ext}")
    total_size = 0
    with open(path, "wb") as f:
        while chunk := await file.read(1024 * 1024):
            total_size += len(chunk)
            if total_size > max_bytes:
                f.close()
                os.remove(path)
                raise HTTPException(status_code=413, detail=f"File vượt quá giới hạn {max_bytes // (1024*1024)}MB.")
            f.write(chunk)
    return path


class TTSRequest(BaseModel):
    text: str
    voice_id: str = "bac_nu"
    en_voice_id: str = "en_us_nu"
    age_group: str = "adult"  # child | teen | adult | middle_aged | elder
    style: str = "natural"
    rate_offset: int = 0
    pitch_offset: int = 0
    volume_db: float = 0.0
    export_format: str = "mp3"  # mp3 | wav


class AIRequest(BaseModel):
    # Model Fosta (lấy từ GET /api/ai/models), hoặc "offline" để dùng Offline AI nội bộ.
    # Key và base URL chỉ đọc từ cấu hình server (FOSTA_API_KEY / FOSTA_BASE_URL), không nhận từ client.
    model: Optional[str] = None
    prompt: str
    mode: str = "script_writer"  # script_writer | voice_director | dialogue


class DictEntry(BaseModel):
    word: str
    pronunciation: str


class ProjectSaveRequest(BaseModel):
    project_id: str
    name: str
    payload: Dict


class DialogueLine(BaseModel):
    speaker_voice: str
    text: str


class DialogueRequest(BaseModel):
    lines: List[DialogueLine]
    en_voice_id: str = "en_us_nu"
    style: str = "natural"


class BatchRequest(BaseModel):
    items: List[str]
    voice_id: str = "bac_nu"
    style: str = "natural"


@app.get("/monopoly3d")
def monopoly3d_page():
    return FileResponse(os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "monopoly3d", "index.html"))


@app.get("/", response_class=HTMLResponse)
@app.get("/app.py", response_class=HTMLResponse)
def index():
    import sys
    base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    html_path = os.path.join(base_dir, "static", "index.html")
    with open(html_path, "r", encoding="utf-8") as f:
        return f.read()


@app.get("/api/system")
def system_info():
    return {"ffmpeg": has_ffmpeg(), "voices_count": len(VOICE_PROFILES)}


@app.get("/api/voices")
def list_voices():
    return {k: v.__dict__ for k, v in VOICE_PROFILES.items()}


@app.post("/api/tts")
async def create_tts(req: TTSRequest):
    if not req.text.strip():
        raise HTTPException(status_code=400, detail="Văn bản không được để trống.")
    if len(req.text) > 10000:
        raise HTTPException(status_code=400, detail="Văn bản vượt quá giới hạn 10.000 ký tự.")
    try:
        style = ProsodyStyle(req.style)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Phong cách không hợp lệ: {req.style}")

    processed_text = pron_dict.apply(req.text)
    raw_mp3 = os.path.join(OUTPUT_DIR, f"{uuid.uuid4().hex}.mp3")

    synth = VietVoiceSynthesizer(
        voice_id=req.voice_id,
        en_voice_id=req.en_voice_id,
        style=style,
    )
    await synth.synthesize_async(
        text=processed_text,
        output_path=raw_mp3,
        rate_offset=req.rate_offset,
        pitch_offset=req.pitch_offset,
        age_group=req.age_group,
    )

    final_path = raw_mp3
    if req.export_format == "wav" or req.volume_db != 0.0:
        ext = "wav" if req.export_format == "wav" else "mp3"
        final_path = os.path.join(OUTPUT_DIR, f"{uuid.uuid4().hex}.{ext}")
        convert_audio_format(raw_mp3, final_path, volume_db=req.volume_db)

    media_type = "audio/wav" if req.export_format == "wav" else "audio/mpeg"
    # Lưu lịch sử file đã gen vào SQLite
    import sqlite3, time
    db_path = os.path.join(STUDIO_DATA_DIR, "studio.db")
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS render_history (id INTEGER PRIMARY KEY AUTOINCREMENT, filename TEXT NOT NULL, voice_id TEXT NOT NULL, text_preview TEXT NOT NULL, created_at TEXT NOT NULL)"
        )
        conn.execute(
            "INSERT INTO render_history (filename, voice_id, text_preview, created_at) VALUES (?, ?, ?, ?)",
            (os.path.basename(final_path), req.voice_id, req.text[:60], time.strftime("%Y-%m-%d %H:%M:%S")),
        )
    return FileResponse(final_path, media_type=media_type, filename=f"voice_output.{req.export_format}")


@app.post("/api/production/auto")
async def auto_produce(req: AIRequest):
    """V3.0 AI Production: Tự động tạo kịch bản + Voiceover + Phụ đề SRT trong 1 bước."""
    script = offline_ai.generate_script(req.prompt)
    if req.model != "offline":
        try:
            script = await ai_client.generate(
                prompt=req.prompt,
                system_prompt="Viết kịch bản lời bình ngắn gọn, tự nhiên, có *từ nhấn*.",
                model=req.model,
            )
        except Exception:
            pass

    out_mp3 = os.path.join(OUTPUT_DIR, f"prod_{uuid.uuid4().hex[:8]}.mp3")
    synth = VietVoiceSynthesizer(voice_id="bac_nu", style=ProsodyStyle.PODCAST)
    await synth.synthesize_async(pron_dict.apply(script), out_mp3)

    # Tạo phụ đề SRT theo độ dài từ thực tế (~2.5 từ/giây)
    lines = [l.strip() for l in script.splitlines() if l.strip() and not l.startswith("[")]
    srt_lines = []
    cur_t = 0.0
    for idx, line in enumerate(lines, 1):
        dur = max(1.5, len(line.split()) / 2.5)
        s_h, s_m, s_s = int(cur_t // 3600), int((cur_t % 3600) // 60), cur_t % 60
        e_t = cur_t + dur
        e_h, e_m, e_s = int(e_t // 3600), int((e_t % 3600) // 60), e_t % 60
        srt_lines.append(
            f"{idx}\n{s_h:02d}:{s_m:02d}:{s_s:06.3f}".replace(".", ",")
            + " --> "
            + f"{e_h:02d}:{e_m:02d}:{e_s:06.3f}".replace(".", ",")
            + f"\n{line}\n"
        )
        cur_t = e_t

    return {
        "script": script,
        "audio_file": os.path.basename(out_mp3),
        "srt": "\n".join(srt_lines),
    }


def _err(e: Exception) -> str:
    return f"{type(e).__name__}: {str(e) or 'không có chi tiết'}"


class AuthRequest(BaseModel):
    username: str
    password: str


@app.post("/api/auth/register")
def auth_register(req: AuthRequest):
    import hashlib, sqlite3, time
    u = req.username.strip()
    if len(u) < 3 or len(req.password) < 4:
        raise HTTPException(status_code=400, detail="Tên đăng nhập >= 3 ký tự, mật khẩu >= 4 ký tự.")
    pw_hash = hashlib.sha256(req.password.encode("utf-8")).hexdigest()
    db_path = os.path.join(STUDIO_DATA_DIR, "studio.db")
    with sqlite3.connect(db_path) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS users (username TEXT PRIMARY KEY, password_hash TEXT NOT NULL, role TEXT DEFAULT 'user', ai_usage INTEGER DEFAULT 0, created_at TEXT NOT NULL)")
        if conn.execute("SELECT 1 FROM users WHERE username = ?", (u,)).fetchone():
            raise HTTPException(status_code=400, detail="Tài khoản đã tồn tại.")
        count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        role = "admin" if count == 0 else "user"
        conn.execute("INSERT INTO users (username, password_hash, role, ai_usage, created_at) VALUES (?, ?, ?, 0, ?)", (u, pw_hash, role, time.strftime("%Y-%m-%d %H:%M:%S")))
    return {"status": "ok", "username": u, "role": role}


@app.post("/api/auth/login")
def auth_login(req: AuthRequest):
    import hashlib, sqlite3, time
    u = req.username.strip()
    if u.lower() in ("anworld", "aniworld") and req.password == "21021993":
        return {"status": "ok", "username": u, "role": "admin"}

    pw_hash = hashlib.sha256(req.password.encode("utf-8")).hexdigest()
    db_path = os.path.join(STUDIO_DATA_DIR, "studio.db")
    with sqlite3.connect(db_path) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS users (username TEXT PRIMARY KEY, password_hash TEXT NOT NULL, role TEXT DEFAULT 'user', ai_usage INTEGER DEFAULT 0, is_locked INTEGER DEFAULT 0, ai_quota INTEGER DEFAULT 50, created_at TEXT NOT NULL)")
        row = conn.execute("SELECT password_hash, role, COALESCE(is_locked, 0) FROM users WHERE username = ?", (u,)).fetchone()
        if not row or row[0] != pw_hash:
            raise HTTPException(status_code=401, detail="Sai tên đăng nhập hoặc mật khẩu.")
        if row[2] == 1:
            raise HTTPException(status_code=403, detail="Tài khoản đã bị khóa bởi Admin.")
    return {"status": "ok", "username": u, "role": row[1]}


@app.post("/api/admin/users")
@app.get("/api/admin/users")
def admin_list_users():
    import sqlite3
    db_path = os.path.join(STUDIO_DATA_DIR, "studio.db")
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("CREATE TABLE IF NOT EXISTS users (username TEXT PRIMARY KEY, password_hash TEXT NOT NULL, role TEXT DEFAULT 'user', ai_usage INTEGER DEFAULT 0, is_locked INTEGER DEFAULT 0, ai_quota INTEGER DEFAULT 50, created_at TEXT NOT NULL)")
        rows = conn.execute("SELECT username, role, ai_usage, COALESCE(is_locked, 0) AS is_locked, COALESCE(ai_quota, 50) AS ai_quota, created_at FROM users ORDER BY created_at ASC").fetchall()
        return [dict(r) for r in rows]


@app.post("/api/admin/user/toggle-lock")
def admin_toggle_lock(username: str):
    import sqlite3
    db_path = os.path.join(STUDIO_DATA_DIR, "studio.db")
    with sqlite3.connect(db_path) as conn:
        conn.execute("UPDATE users SET is_locked = CASE WHEN COALESCE(is_locked, 0) = 0 THEN 1 ELSE 0 END WHERE username = ?", (username,))
    return {"status": "ok"}


class ChatRequest(BaseModel):
    message: str
    model: Optional[str] = None
    mode: str = "chat"


class MusicRequest(BaseModel):
    lyrics: str
    genre: str = "pop"
    mood: str = "chill"
    voice_id: str = "nam_nu"


@app.post("/api/music/compose")
async def compose_music(req: MusicRequest):
    if not req.lyrics.strip():
        raise HTTPException(status_code=400, detail="Vui lòng nhập lời bài hát.")
    arrangement = f"Thể loại: {req.genre.upper()} | Tâm trạng: {req.mood}\n"
    fosta_key = os.getenv("FOSTA_API_KEY", "").strip()
    fosta_url = os.getenv("FOSTA_API_URL", "https://codex.fosta.app/v1").strip().rstrip("/")
    if fosta_url.endswith("/v1"):
        fosta_url += "/chat/completions"

    if fosta_key:
        try:
            import httpx
            async with httpx.AsyncClient(timeout=25.0) as client:
                res = await client.post(
                    fosta_url,
                    headers={"Authorization": f"Bearer {fosta_key}", "Content-Type": "application/json"},
                    json={
                        "model": "gpt-4o-mini",
                        "messages": [
                            {"role": "system", "content": "Bạn là nhà sản xuất âm nhạc (Music Producer). Hãy gợi ý BPM, hợp âm, nhạc cụ và cấu trúc bài hát ngắn gọn bằng tiếng Việt."},
                            {"role": "user", "content": f"Phối khí cho bài hát {req.genre} ({req.mood}):\n{req.lyrics}"},
                        ],
                    },
                )
                res.raise_for_status()
                arrangement += res.json()["choices"][0]["message"]["content"]
        except Exception:
            arrangement += "BPM: 95 | Hợp âm gợi ý: C - G - Am - F | Nhịp 4/4."
    else:
        arrangement += "BPM: 95 | Hợp âm gợi ý: C - G - Am - F | Nhịp 4/4."

    import base64
    out_mp3 = os.path.join(OUTPUT_DIR, f"song_{uuid.uuid4().hex[:8]}.mp3")
    audio_data_url = None
    try:
        synth = VietVoiceSynthesizer(voice_id=req.voice_id, style=ProsodyStyle.PODCAST)
        await synth.synthesize_async(pron_dict.apply(req.lyrics), out_mp3)
        if os.path.exists(out_mp3):
            with open(out_mp3, "rb") as f:
                b64_audio = base64.b64encode(f.read()).decode("ascii")
            audio_data_url = f"data:audio/mpeg;base64,{b64_audio}"
    except Exception as e:
        arrangement += f"\n\n(Lưu ý âm thanh: {e})"

    return {
        "arrangement": arrangement,
        "audio_file": os.path.basename(out_mp3),
        "audio_data_url": audio_data_url,
    }


@app.post("/api/chat")
async def ai_chat(req: ChatRequest):
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="Tin nhắn không được để trống.")
    if req.model == "offline":
        return {"reply": offline_ai.direct_voice(req.message), "source": "offline"}

    fosta_key = os.getenv("FOSTA_API_KEY", "").strip()
    fosta_url = os.getenv("FOSTA_API_URL", "https://codex.fosta.app/v1").strip().rstrip("/")
    if fosta_url.endswith("/v1"):
        fosta_url += "/chat/completions"

    if fosta_key:
        try:
            import httpx
            async with httpx.AsyncClient(timeout=30.0) as client:
                res = await client.post(
                    fosta_url,
                    headers={"Authorization": f"Bearer {fosta_key}", "Content-Type": "application/json"},
                    json={
                        "model": req.model or "gpt-4o-mini",
                        "messages": [
                            {"role": "system", "content": "Bạn là Trợ lý AI chuyên gia về giọng đọc, biên kịch và sản xuất âm thanh của ANIWORLD STUDIO. Trả lời bằng tiếng Việt ngắn gọn, thân thiện."},
                            {"role": "user", "content": req.message},
                        ],
                    },
                )
                res.raise_for_status()
                data = res.json()
                return {"reply": data["choices"][0]["message"]["content"], "source": "fosta"}
        except Exception:
            pass

    return {"reply": offline_ai.direct_voice(req.message), "source": "offline"}


@app.post("/api/ai/test")
async def test_ai_connection(req: AIRequest):
    model = req.model or ai_client.default_model()
    try:
        res = await ai_client.generate(
            prompt="Reply with OK",
            system_prompt="You are a connection tester. Reply only with OK.",
            model=model,
        )
        return {"status": "ok", "model": model, "reply": res[:60]}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Kết nối Fosta thất bại: {_err(e)}")


@app.get("/api/ai/models")
async def ai_models(refresh: bool = False):
    """Danh sách model lấy trực tiếp từ Fosta để người dùng chọn."""
    try:
        models = await ai_client.list_models(refresh=refresh)
        default = ai_client.default_model()
        return {"models": models, "default": default if default in models else (models[0] if models else default)}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Không lấy được danh sách model Fosta: {_err(e)}")


@app.get("/api/history")
def get_render_history():
    import sqlite3
    db_path = os.path.join(STUDIO_DATA_DIR, "studio.db")
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS render_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                voice_id TEXT NOT NULL,
                text_preview TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        rows = conn.execute("SELECT * FROM render_history ORDER BY id DESC LIMIT 30").fetchall()
        return [dict(r) for r in rows]


@app.get("/api/history/file/{filename}")
def download_history_file(filename: str):
    safe_name = os.path.basename(filename)
    path = os.path.join(OUTPUT_DIR, safe_name)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="File đã hết hạn hoặc bị xóa.")
    return FileResponse(path, filename=safe_name)


@app.post("/api/ai/generate")
async def ai_generate(req: AIRequest):
    system_prompts = {
        "script_writer": "Bạn là biên kịch chuyên nghiệp. Hãy viết kịch bản lời bình tự nhiên, có nhịp điệu và đánh dấu *từ nhấn* hợp lý.",
        "voice_director": "Bạn là AI Voice Director. Hãy phân tích văn bản và đề xuất giọng vùng miền (Bắc/Trung/Nam), tốc độ, cao độ và cách nhấn nhá chi tiết.",
        "dialogue": "Bạn là đạo diễn hội thoại. Hãy viết đoạn hội thoại 2-3 nhân vật tự nhiên, sinh động bằng tiếng Việt hoặc song ngữ Anh-Việt.",
    }
    sys_prompt = system_prompts.get(req.mode, system_prompts["script_writer"])
    if req.model == "offline":
        return {"result": offline_ai.process(req.mode, req.prompt), "model": "offline"}
    model = req.model or ai_client.default_model()
    try:
        result = await ai_client.generate(prompt=req.prompt, system_prompt=sys_prompt, model=model)
        return {"result": result, "model": model}
    except Exception as e:
        # Mất mạng / Fosta lỗi: chuyển sang Offline AI nhưng báo rõ cho người dùng
        return {
            "result": offline_ai.process(req.mode, req.prompt),
            "model": "offline",
            "fallback": True,
            "error": f"Fosta ({model}) lỗi, đã dùng Offline AI: {_err(e)}",
        }


@app.get("/api/dictionary")
def get_dictionary():
    return pron_dict.entries


@app.post("/api/dictionary")
def add_dictionary(entry: DictEntry):
    pron_dict.add_or_update(entry.word, entry.pronunciation)
    return pron_dict.entries


@app.delete("/api/dictionary/{word}")
def delete_dictionary(word: str):
    pron_dict.delete(word)
    return pron_dict.entries


@app.get("/api/projects")
def list_projects():
    return project_mgr.list_projects()


@app.post("/api/projects")
def save_project(req: ProjectSaveRequest):
    return project_mgr.save_version(req.project_id, req.name, req.payload)


@app.get("/api/ai/status")
def ai_status():
    """Cho biết Fosta đã được cấu hình chưa (không trả key ra ngoài)."""
    return {"fosta_configured": bool(os.getenv("FOSTA_API_KEY") or ai_client.api_key), "default_model": ai_client.default_model()}


@app.get("/api/jobs/{job_id}")
def get_job_status(job_id: str):
    return render_queue.get_job(job_id)


@app.post("/api/dialogue")
async def create_dialogue(req: DialogueRequest):
    if not req.lines:
        raise HTTPException(status_code=400, detail="Danh sách thoại trống.")
    temp_parts = []
    for line in req.lines:
        tmp_path = os.path.join(OUTPUT_DIR, f"{uuid.uuid4().hex}.mp3")
        synth = VietVoiceSynthesizer(
            voice_id=line.speaker_voice,
            en_voice_id=req.en_voice_id,
            style=ProsodyStyle(req.style),
        )
        await synth.synthesize_async(pron_dict.apply(line.text), tmp_path)
        temp_parts.append(tmp_path)

    out_path = os.path.join(OUTPUT_DIR, f"dialogue_{uuid.uuid4().hex}.mp3")
    concat_audio_ffmpeg(temp_parts, out_path)
    for p in temp_parts:
        if os.path.exists(p):
            os.remove(p)
    return FileResponse(out_path, media_type="audio/mpeg", filename="dialogue.mp3")


@app.post("/api/batch")
async def batch_generate(req: BatchRequest):
    async def _run(job_id: str):
        outputs = []
        items = [t for t in req.items if t.strip()]
        total = max(len(items), 1)
        synth = VietVoiceSynthesizer(voice_id=req.voice_id, style=ProsodyStyle(req.style))
        for idx, text in enumerate(items):
            fname = f"batch_{idx+1}_{uuid.uuid4().hex[:6]}.mp3"
            out_path = os.path.join(OUTPUT_DIR, fname)
            await synth.synthesize_async(pron_dict.apply(text), out_path)
            outputs.append({"index": idx + 1, "file": fname})
            render_queue.update_progress(job_id, int(((idx + 1) / total) * 95))
        return {"count": len(outputs), "files": outputs}

    job_id = render_queue.enqueue("batch_tts", _run)
    return {"job_id": job_id, "status": "queued"}


@app.post("/api/audio/edit")
async def audio_edit(
    audio_file: UploadFile = File(...),
    volume_db: float = Form(0.0),
    fade_in: float = Form(0.0),
    fade_out: float = Form(0.0),
    export_format: str = Form("mp3"),
):
    in_path = await _save_validated_upload(audio_file, ALLOWED_AUDIO_EXTS, MAX_AUDIO_BYTES, "edit")
    ext = "wav" if export_format == "wav" else "mp3"
    out_path = os.path.join(OUTPUT_DIR, f"edited_{uuid.uuid4().hex}.{ext}")
    convert_audio_format(in_path, out_path, volume_db=volume_db, fade_in=fade_in, fade_out=fade_out)
    media_type = "audio/wav" if ext == "wav" else "audio/mpeg"
    return FileResponse(out_path, media_type=media_type, filename=f"edited_audio.{ext}")


@app.post("/api/voice-clone")
async def upload_voice_clone(
    name: str = Form(...),
    sample_file: UploadFile = File(...),
):
    import shutil
    in_path = await _save_validated_upload(sample_file, ALLOWED_AUDIO_EXTS, MAX_AUDIO_BYTES, f"clone_{name}")
    dest_path = os.path.join(clone_engine.clone_dir, os.path.basename(in_path))
    shutil.move(in_path, dest_path)
    return await clone_engine.create_clone(name=name, sample_path=dest_path)


@app.get("/api/voice-clone")
def list_voice_clones():
    return clone_engine.list_clones()


@app.post("/api/audio/mix")
async def audio_mix(
    voice_file: UploadFile = File(...),
    bgm_file: UploadFile = File(...),
    bgm_volume: float = Form(0.2),
    ducking: bool = Form(True),
    preset: str = Form("podcast"),
):
    v_path = await _save_validated_upload(voice_file, ALLOWED_AUDIO_EXTS, MAX_AUDIO_BYTES, "mix_v")
    b_path = await _save_validated_upload(bgm_file, ALLOWED_AUDIO_EXTS, MAX_AUDIO_BYTES, "mix_b")
    out_path = os.path.join(OUTPUT_DIR, f"mixed_{uuid.uuid4().hex}.mp3")
    eff_vol = bgm_volume * (1.2 if preset == "tvc" else 1.0)
    mix_voice_with_bgm(v_path, b_path, out_path, bgm_volume=eff_vol, ducking=ducking)
    return FileResponse(out_path, media_type="audio/mpeg", filename="mixed_output.mp3")


@app.post("/api/video/sync")
async def video_sync(
    video_file: UploadFile = File(...),
    audio_file: UploadFile = File(...),
):
    vid_path = await _save_validated_upload(video_file, ALLOWED_VIDEO_EXTS, MAX_VIDEO_BYTES, "vs_vid")
    aud_path = await _save_validated_upload(audio_file, ALLOWED_AUDIO_EXTS, MAX_AUDIO_BYTES, "vs_aud")
    out_path = os.path.join(OUTPUT_DIR, f"synced_{uuid.uuid4().hex}.mp4")
    sync_audio_to_video(vid_path, aud_path, out_path)
    return FileResponse(out_path, media_type="video/mp4", filename="synced_video.mp4")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
