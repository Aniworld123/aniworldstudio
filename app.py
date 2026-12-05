import os
import uuid
import base64
import hashlib
import hmac
import json
import secrets
import sqlite3
import time
from typing import Dict, List, Optional

from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile, Depends, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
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
from vn_voice.usage import QuotaExceeded, consume_usage, set_user_plan, usage_snapshot

app = FastAPI(title="VN Regional Voice Studio Pro", version="2.2.0")


@app.get("/health")
def health():
    return {"status": "ok", "service": "aniworld-studio-api"}

_PUBLIC_AUTH_PATHS = {"/api/auth/register", "/api/auth/login", "/api/auth/bootstrap-admin"}


@app.middleware("http")
async def require_auth_for_api(request: Request, call_next):
    if request.url.path.startswith("/api/") and request.url.path not in _PUBLIC_AUTH_PATHS and request.method != "OPTIONS":
        try:
            request.state.user = _current_user(request.headers.get("authorization"))
        except HTTPException as exc:
            return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail}, headers=exc.headers)
    return await call_next(request)

# Authentication uses signed, short-lived bearer tokens. Passwords use scrypt;
# legacy SHA-256 hashes are upgraded on the next successful login.
_SESSION_SECRET = os.getenv("APP_SESSION_SECRET", "")
if not _SESSION_SECRET and os.getenv("VERCEL"):
    raise RuntimeError("APP_SESSION_SECRET must be configured in production.")
if not _SESSION_SECRET:
    # Local development only. Configure a persistent random secret before deployment.
    _SESSION_SECRET = secrets.token_urlsafe(48)
_SESSION_TTL_SECONDS = int(os.getenv("APP_SESSION_TTL_SECONDS", "43200"))
_MIN_PASSWORD_LENGTH = 12


def _db_connect():
    conn = sqlite3.connect(os.path.join(STUDIO_DATA_DIR, "studio.db"))
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_user_schema(conn):
    conn.execute(
        "CREATE TABLE IF NOT EXISTS users (username TEXT PRIMARY KEY, password_hash TEXT NOT NULL, "
        "role TEXT DEFAULT 'user', ai_usage INTEGER DEFAULT 0, is_locked INTEGER DEFAULT 0, "
        "ai_quota INTEGER DEFAULT 50, plan TEXT NOT NULL DEFAULT 'free', created_at TEXT NOT NULL)"
    )
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
    if "is_locked" not in columns:
        conn.execute("ALTER TABLE users ADD COLUMN is_locked INTEGER NOT NULL DEFAULT 0")
    if "ai_quota" not in columns:
        conn.execute("ALTER TABLE users ADD COLUMN ai_quota INTEGER NOT NULL DEFAULT 50")
    if "token_version" not in columns:
        conn.execute("ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 0")
    if "plan" not in columns:
        conn.execute("ALTER TABLE users ADD COLUMN plan TEXT NOT NULL DEFAULT 'free'")


def _hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
    return "scrypt$" + base64.urlsafe_b64encode(salt).decode() + "$" + base64.urlsafe_b64encode(digest).decode()


def _verify_password(password: str, stored: str):
    if stored.startswith("scrypt$"):
        try:
            _, salt_text, digest_text = stored.split("$", 2)
            salt = base64.urlsafe_b64decode(salt_text.encode())
            expected = base64.urlsafe_b64decode(digest_text.encode())
            actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
            return hmac.compare_digest(actual, expected), False
        except (ValueError, TypeError):
            return False, False
    # One-time compatibility path for accounts created with the old SHA-256 scheme.
    legacy = hashlib.sha256(password.encode("utf-8")).hexdigest()
    return hmac.compare_digest(legacy, stored), True


def _issue_session(username: str, token_version: int = 0) -> str:
    now = int(time.time())
    payload = {"sub": username, "ver": token_version, "iat": now, "exp": now + _SESSION_TTL_SECONDS}
    body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).rstrip(b"=")
    signature = hmac.new(_SESSION_SECRET.encode(), body, hashlib.sha256).digest()
    return body.decode() + "." + base64.urlsafe_b64encode(signature).decode().rstrip("=")


def _current_user(authorization: Optional[str] = Header(default=None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Vui lòng đăng nhập.", headers={"WWW-Authenticate": "Bearer"})
    try:
        body_text, signature_text = authorization[7:].split(".", 1)
        body = body_text.encode()
        signature = base64.urlsafe_b64decode(signature_text + "=" * (-len(signature_text) % 4))
        expected = hmac.new(_SESSION_SECRET.encode(), body, hashlib.sha256).digest()
        if not hmac.compare_digest(signature, expected):
            raise ValueError("invalid signature")
        payload = json.loads(base64.urlsafe_b64decode(body_text + "=" * (-len(body_text) % 4)))
        if int(payload["exp"]) < int(time.time()):
            raise ValueError("expired")
        username = payload["sub"]
    except Exception:
        raise HTTPException(status_code=401, detail="Phiên đăng nhập không hợp lệ hoặc đã hết hạn.")
    with _db_connect() as conn:
        _ensure_tenant_schema(conn)
        row = conn.execute(
            "SELECT username, role, COALESCE(plan, 'free') AS plan, COALESCE(is_locked, 0) AS is_locked, COALESCE(token_version, 0) AS token_version FROM users WHERE username = ?",
            (username,),
        ).fetchone()
    if not row or row["is_locked"] or int(payload.get("ver", -1)) != int(row["token_version"]):
        raise HTTPException(status_code=401, detail="Tài khoản không tồn tại hoặc đã bị khóa.")
    return {"username": row["username"], "role": row["role"]}


def _require_admin(user=Depends(_current_user)):
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Bạn không có quyền quản trị.")
    return user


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

project_mgr = ProjectManager(os.path.join(STUDIO_DATA_DIR, "studio.db"))
ai_client = AIProviderClient()
offline_ai = OfflineVoiceAI()
render_queue = RenderQueue(os.path.join(STUDIO_DATA_DIR, "studio.db"))
clone_engine = VoiceCloningEngine(os.path.join(STUDIO_DATA_DIR, "voice_clones"))


def _ensure_tenant_schema(conn):
    _ensure_user_schema(conn)
    conn.execute("""CREATE TABLE IF NOT EXISTS studio_assets (
        filename TEXT PRIMARY KEY, owner_id TEXT NOT NULL, media_type TEXT NOT NULL,
        created_at TEXT NOT NULL
    )""")
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(render_history)")}
    if columns and "owner_id" not in columns:
        conn.execute("ALTER TABLE render_history ADD COLUMN owner_id TEXT")
    conn.commit()


def _consume_quota(user, resource: str, units: int = 1):
    try:
        return consume_usage(os.path.join(STUDIO_DATA_DIR, "studio.db"), user["username"], resource, units)
    except QuotaExceeded as exc:
        raise HTTPException(status_code=429, detail=exc.payload)


def _user_storage_dir(user):
    # Hash the account identifier so it can never become a filesystem path component.
    account_key = hashlib.sha256(user["username"].encode("utf-8")).hexdigest()
    path = os.path.join(STUDIO_DATA_DIR, "users", account_key)
    os.makedirs(path, exist_ok=True)
    return path


def _user_pron_dict(user):
    path = os.path.join(_user_storage_dir(user), "pronunciation_dict.json")
    return PronunciationDictionary(path)


def _register_asset(path, user, media_type):
    filename = os.path.basename(path)
    with _db_connect() as conn:
        _ensure_tenant_schema(conn)
        conn.execute(
            "INSERT OR REPLACE INTO studio_assets (filename, owner_id, media_type, created_at) VALUES (?, ?, ?, ?)",
            (filename, user["username"], media_type, time.strftime("%Y-%m-%d %H:%M:%S")),
        )
    return filename


def _owned_asset_path(filename, user):
    safe_name = os.path.basename(filename)
    with _db_connect() as conn:
        _ensure_tenant_schema(conn)
        row = conn.execute(
            "SELECT media_type FROM studio_assets WHERE filename = ? AND owner_id = ?",
            (safe_name, user["username"]),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Không tìm thấy tệp hoặc bạn không có quyền truy cập.")
    path = os.path.join(OUTPUT_DIR, safe_name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="Tệp đã hết hạn hoặc bị xóa.")
    media_types = {"audio": "audio/mpeg", "video": "video/mp4"}
    return path, media_types.get(row["media_type"], "application/octet-stream")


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
def system_info(user=Depends(_current_user)):
    return {"ffmpeg": has_ffmpeg(), "voices_count": len(VOICE_PROFILES)}


@app.get("/api/voices")
def list_voices(user=Depends(_current_user)):
    return {k: v.__dict__ for k, v in VOICE_PROFILES.items()}


@app.post("/api/tts")
async def create_tts(req: TTSRequest, user=Depends(_current_user)):
    if not req.text.strip():
        raise HTTPException(status_code=400, detail="Văn bản không được để trống.")
    if len(req.text) > 10000:
        raise HTTPException(status_code=400, detail="Văn bản vượt quá giới hạn 10.000 ký tự.")
    try:
        style = ProsodyStyle(req.style)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Phong cách không hợp lệ: {req.style}")

    _consume_quota(user, "tts_characters", len(req.text))
    processed_text = _user_pron_dict(user).apply(req.text)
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
            "CREATE TABLE IF NOT EXISTS render_history (id INTEGER PRIMARY KEY AUTOINCREMENT, filename TEXT NOT NULL, voice_id TEXT NOT NULL, text_preview TEXT NOT NULL, created_at TEXT NOT NULL, owner_id TEXT)"
        )
        columns = {row[1] for row in conn.execute("PRAGMA table_info(render_history)")}
        if "owner_id" not in columns:
            conn.execute("ALTER TABLE render_history ADD COLUMN owner_id TEXT")
        conn.execute(
            "INSERT INTO render_history (filename, voice_id, text_preview, created_at, owner_id) VALUES (?, ?, ?, ?, ?)",
            (os.path.basename(final_path), req.voice_id, req.text[:60], time.strftime("%Y-%m-%d %H:%M:%S"), user["username"]),
        )
    _register_asset(final_path, user, "audio")
    return FileResponse(final_path, media_type=media_type, filename=f"voice_output.{req.export_format}")


@app.post("/api/production/auto")
async def auto_produce(req: AIRequest, user=Depends(_current_user)):
    """V3.0 AI Production: Tự động tạo kịch bản + Voiceover + Phụ đề SRT trong 1 bước."""
    _consume_quota(user, "ai_requests", 1)
    _consume_quota(user, "render_jobs", 1)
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

    _consume_quota(user, "tts_characters", len(script))
    out_mp3 = os.path.join(OUTPUT_DIR, f"prod_{uuid.uuid4().hex[:8]}.mp3")
    synth = VietVoiceSynthesizer(voice_id="bac_nu", style=ProsodyStyle.PODCAST)
    await synth.synthesize_async(_user_pron_dict(user).apply(script), out_mp3)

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

    _register_asset(out_mp3, user, "audio")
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
    u = req.username.strip()
    if len(u) < 3 or len(u) > 64 or not u.replace("_", "").replace("-", "").isalnum():
        raise HTTPException(status_code=400, detail="Tên đăng nhập 3-64 ký tự, chỉ gồm chữ, số, _ hoặc -.")
    if len(req.password) < _MIN_PASSWORD_LENGTH:
        raise HTTPException(status_code=400, detail=f"Mật khẩu phải có ít nhất {_MIN_PASSWORD_LENGTH} ký tự.")
    with _db_connect() as conn:
        _ensure_user_schema(conn)
        if conn.execute("SELECT 1 FROM users WHERE username = ?", (u,)).fetchone():
            raise HTTPException(status_code=400, detail="Tài khoản đã tồn tại.")
        conn.execute(
            "INSERT INTO users (username, password_hash, role, ai_usage, created_at) VALUES (?, ?, 'user', 0, ?)",
            (u, _hash_password(req.password), time.strftime("%Y-%m-%d %H:%M:%S")),
        )
    return {"status": "ok", "username": u, "role": "user", "plan": "free"}


@app.post("/api/auth/bootstrap-admin")
def auth_bootstrap_admin(req: AuthRequest, x_bootstrap_token: Optional[str] = Header(default=None)):
    configured = os.getenv("ADMIN_BOOTSTRAP_TOKEN", "")
    if not configured:
        raise HTTPException(status_code=404, detail="Chức năng khởi tạo Admin chưa được cấu hình.")
    if not x_bootstrap_token or not hmac.compare_digest(x_bootstrap_token, configured):
        raise HTTPException(status_code=403, detail="Bootstrap token không hợp lệ.")
    u = req.username.strip()
    if len(u) < 3 or len(u) > 64 or not u.replace("_", "").replace("-", "").isalnum() or len(req.password) < _MIN_PASSWORD_LENGTH:
        raise HTTPException(status_code=400, detail=f"Tên đăng nhập 3-64 ký tự, chỉ gồm chữ, số, _ hoặc -; mật khẩu tối thiểu {_MIN_PASSWORD_LENGTH} ký tự.")
    with _db_connect() as conn:
        _ensure_user_schema(conn)
        if conn.execute("SELECT 1 FROM users WHERE role = 'admin'").fetchone():
            raise HTTPException(status_code=409, detail="Admin đã được khởi tạo.")
        if conn.execute("SELECT 1 FROM users WHERE username = ?", (u,)).fetchone():
            raise HTTPException(status_code=409, detail="Tài khoản đã tồn tại.")
        conn.execute(
            "INSERT INTO users (username, password_hash, role, ai_usage, created_at) VALUES (?, ?, 'admin', 0, ?)",
            (u, _hash_password(req.password), time.strftime("%Y-%m-%d %H:%M:%S")),
        )
    return {"status": "ok", "username": u, "role": "admin"}


@app.post("/api/auth/login")
def auth_login(req: AuthRequest):
    u = req.username.strip()
    with _db_connect() as conn:
        _ensure_user_schema(conn)
        row = conn.execute(
            "SELECT password_hash, role, COALESCE(plan, 'free') AS plan, COALESCE(is_locked, 0) AS is_locked, COALESCE(token_version, 0) AS token_version FROM users WHERE username = ?",
            (u,),
        ).fetchone()
        if not row or row["is_locked"]:
            raise HTTPException(status_code=401, detail="Sai tên đăng nhập hoặc mật khẩu.")
        valid, legacy = _verify_password(req.password, row["password_hash"])
        if not valid:
            raise HTTPException(status_code=401, detail="Sai tên đăng nhập hoặc mật khẩu.")
        if legacy:
            conn.execute("UPDATE users SET password_hash = ? WHERE username = ?", (_hash_password(req.password), u))
        role = row["role"]
    token = _issue_session(u, int(row["token_version"]))
    return {"status": "ok", "username": u, "role": role, "plan": row["plan"] or "free", "access_token": token, "token_type": "bearer", "expires_in": _SESSION_TTL_SECONDS}


@app.get("/api/auth/me")
def auth_me(user=Depends(_current_user)):
    return user

@app.post("/api/auth/logout")
def auth_logout(user=Depends(_current_user)):
    with _db_connect() as conn:
        _ensure_user_schema(conn)
        conn.execute("UPDATE users SET token_version = COALESCE(token_version, 0) + 1 WHERE username = ?", (user["username"],))
    return {"status": "ok"}


@app.get("/api/admin/users")
@app.post("/api/admin/users")
def admin_list_users(user=Depends(_require_admin)):
    with _db_connect() as conn:
        _ensure_user_schema(conn)
        rows = conn.execute(
            "SELECT username, role, COALESCE(plan, 'free') AS plan, ai_usage, COALESCE(is_locked, 0) AS is_locked, "
            "COALESCE(ai_quota, 50) AS ai_quota, created_at FROM users ORDER BY created_at ASC"
        ).fetchall()
        return [dict(r) for r in rows]


class PlanUpdateRequest(BaseModel):
    plan: str


@app.post("/api/admin/users/{username}/plan")
def admin_update_user_plan(username: str, req: PlanUpdateRequest, user=Depends(_require_admin)):
    if req.plan not in ("free", "pro"):
        raise HTTPException(status_code=400, detail="Gói tài khoản chỉ hỗ trợ free hoặc pro.")
    with _db_connect() as conn:
        _ensure_user_schema(conn)
    if not set_user_plan(os.path.join(STUDIO_DATA_DIR, "studio.db"), username, req.plan):
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản hoặc không thể đổi gói Admin.")
    return {"status": "ok", "username": username, "plan": req.plan}


@app.get("/api/account/usage")
def account_usage(user=Depends(_current_user)):
    with _db_connect() as conn:
        _ensure_tenant_schema(conn)
    return usage_snapshot(os.path.join(STUDIO_DATA_DIR, "studio.db"), user["username"], user.get("role", "user"))


@app.post("/api/admin/user/toggle-lock")
def admin_toggle_lock(username: str, user=Depends(_require_admin)):
    import sqlite3
    db_path = os.path.join(STUDIO_DATA_DIR, "studio.db")
    with sqlite3.connect(db_path) as conn:
        conn.execute("UPDATE users SET is_locked = CASE WHEN COALESCE(is_locked, 0) = 0 THEN 1 ELSE 0 END, token_version = COALESCE(token_version, 0) + 1 WHERE username = ?", (username,))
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
async def compose_music(req: MusicRequest, user=Depends(_current_user)):
    if not req.lyrics.strip():
        raise HTTPException(status_code=400, detail="Vui lòng nhập lời bài hát.")
    _consume_quota(user, "ai_requests", 1)
    _consume_quota(user, "tts_characters", len(req.lyrics))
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
        await synth.synthesize_async(_user_pron_dict(user).apply(req.lyrics), out_mp3)
        if os.path.exists(out_mp3):
            with open(out_mp3, "rb") as f:
                b64_audio = base64.b64encode(f.read()).decode("ascii")
            audio_data_url = f"data:audio/mpeg;base64,{b64_audio}"
    except Exception as e:
        arrangement += f"\n\n(Lưu ý âm thanh: {e})"

    _register_asset(out_mp3, user, "audio")
    return {
        "arrangement": arrangement,
        "audio_file": os.path.basename(out_mp3),
        "audio_data_url": audio_data_url,
    }


@app.post("/api/chat")
async def ai_chat(req: ChatRequest, user=Depends(_current_user)):
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="Tin nhắn không được để trống.")
    _consume_quota(user, "ai_requests", 1)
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
async def test_ai_connection(req: AIRequest, user=Depends(_current_user)):
    _consume_quota(user, "ai_requests", 1)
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
async def ai_models(refresh: bool = False, user=Depends(_current_user)):
    """Danh sách model lấy trực tiếp từ Fosta để người dùng chọn."""
    try:
        models = await ai_client.list_models(refresh=refresh)
        default = ai_client.default_model()
        return {"models": models, "default": default if default in models else (models[0] if models else default)}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Không lấy được danh sách model Fosta: {_err(e)}")


@app.get("/api/history")
def get_render_history(user=Depends(_current_user)):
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
        columns = {row[1] for row in conn.execute("PRAGMA table_info(render_history)")}
        if "owner_id" not in columns:
            conn.execute("ALTER TABLE render_history ADD COLUMN owner_id TEXT")
        rows = conn.execute("SELECT * FROM render_history WHERE owner_id = ? ORDER BY id DESC LIMIT 30", (user["username"],)).fetchall()
        return [dict(r) for r in rows]


@app.get("/api/assets/{filename}")
def download_owned_asset(filename: str, user=Depends(_current_user)):
    path, media_type = _owned_asset_path(filename, user)
    return FileResponse(path, media_type=media_type, filename=os.path.basename(path))


@app.get("/api/history/file/{filename}")
def download_history_file(filename: str, user=Depends(_current_user)):
    path, media_type = _owned_asset_path(filename, user)
    return FileResponse(path, filename=os.path.basename(path))


@app.post("/api/ai/generate")
async def ai_generate(req: AIRequest, user=Depends(_current_user)):
    _consume_quota(user, "ai_requests", 1)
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
def get_dictionary(user=Depends(_current_user)):
    return _user_pron_dict(user).entries


@app.post("/api/dictionary")
def add_dictionary(entry: DictEntry, user=Depends(_current_user)):
    dictionary = _user_pron_dict(user)
    dictionary.add_or_update(entry.word, entry.pronunciation)
    return dictionary.entries


@app.delete("/api/dictionary/{word}")
def delete_dictionary(word: str, user=Depends(_current_user)):
    dictionary = _user_pron_dict(user)
    dictionary.delete(word)
    return dictionary.entries


@app.get("/api/projects")
def list_projects(user=Depends(_current_user)):
    return project_mgr.list_projects(user["username"])


@app.post("/api/projects")
def save_project(req: ProjectSaveRequest, user=Depends(_current_user)):
    try:
        return project_mgr.save_version(req.project_id, req.name, req.payload, user["username"])
    except PermissionError:
        raise HTTPException(status_code=404, detail="Không tìm thấy dự án hoặc bạn không có quyền truy cập.")


@app.get("/api/ai/status")
def ai_status(user=Depends(_current_user)):
    """Cho biết Fosta đã được cấu hình chưa (không trả key ra ngoài)."""
    return {"fosta_configured": bool(os.getenv("FOSTA_API_KEY") or ai_client.api_key), "default_model": ai_client.default_model()}


@app.get("/api/jobs/{job_id}")
def get_job_status(job_id: str, user=Depends(_current_user)):
    job = render_queue.get_job(job_id, user["username"])
    if job is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tác vụ hoặc bạn không có quyền truy cập.")
    return job


@app.post("/api/dialogue")
async def create_dialogue(req: DialogueRequest, user=Depends(_current_user)):
    if not req.lines:
        raise HTTPException(status_code=400, detail="Danh sách thoại trống.")
    _consume_quota(user, "tts_characters", sum(len(line.text) for line in req.lines))
    _consume_quota(user, "render_jobs", 1)
    temp_parts = []
    for line in req.lines:
        tmp_path = os.path.join(OUTPUT_DIR, f"{uuid.uuid4().hex}.mp3")
        synth = VietVoiceSynthesizer(
            voice_id=line.speaker_voice,
            en_voice_id=req.en_voice_id,
            style=ProsodyStyle(req.style),
        )
        await synth.synthesize_async(_user_pron_dict(user).apply(line.text), tmp_path)
        temp_parts.append(tmp_path)

    out_path = os.path.join(OUTPUT_DIR, f"dialogue_{uuid.uuid4().hex}.mp3")
    concat_audio_ffmpeg(temp_parts, out_path)
    for p in temp_parts:
        if os.path.exists(p):
            os.remove(p)
    _register_asset(out_path, user, "audio")
    return FileResponse(out_path, media_type="audio/mpeg", filename="dialogue.mp3")


@app.post("/api/batch")
async def batch_generate(req: BatchRequest, user=Depends(_current_user)):
    items_to_render = [item for item in req.items if item.strip()]
    if not items_to_render:
        raise HTTPException(status_code=400, detail="Danh sách văn bản trống.")
    _consume_quota(user, "tts_characters", sum(len(item) for item in items_to_render))
    _consume_quota(user, "render_jobs", len(items_to_render))

    async def _run(job_id: str):
        outputs = []
        items = [t for t in req.items if t.strip()]
        total = max(len(items), 1)
        synth = VietVoiceSynthesizer(voice_id=req.voice_id, style=ProsodyStyle(req.style))
        for idx, text in enumerate(items):
            fname = f"batch_{idx+1}_{uuid.uuid4().hex[:6]}.mp3"
            out_path = os.path.join(OUTPUT_DIR, fname)
            await synth.synthesize_async(_user_pron_dict(user).apply(text), out_path)
            _register_asset(out_path, user, "audio")
            outputs.append({"index": idx + 1, "file": fname})
            render_queue.update_progress(job_id, int(((idx + 1) / total) * 95))
        return {"count": len(outputs), "files": outputs}

    job_id = render_queue.enqueue("batch_tts", _run, owner_id=user["username"])
    return {"job_id": job_id, "status": "queued"}


@app.post("/api/audio/edit")
async def audio_edit(
    audio_file: UploadFile = File(...),
    volume_db: float = Form(0.0),
    fade_in: float = Form(0.0),
    fade_out: float = Form(0.0),
    export_format: str = Form("mp3"),
    user=Depends(_current_user),
):
    _consume_quota(user, "render_jobs", 1)
    in_path = await _save_validated_upload(audio_file, ALLOWED_AUDIO_EXTS, MAX_AUDIO_BYTES, "edit")
    ext = "wav" if export_format == "wav" else "mp3"
    out_path = os.path.join(OUTPUT_DIR, f"edited_{uuid.uuid4().hex}.{ext}")
    convert_audio_format(in_path, out_path, volume_db=volume_db, fade_in=fade_in, fade_out=fade_out)
    media_type = "audio/wav" if ext == "wav" else "audio/mpeg"
    _register_asset(out_path, user, "audio")
    return FileResponse(out_path, media_type=media_type, filename=f"edited_audio.{ext}")


@app.post("/api/voice-clone")
async def upload_voice_clone(
    name: str = Form(...),
    sample_file: UploadFile = File(...),
    user=Depends(_current_user),
):
    import shutil
    in_path = await _save_validated_upload(sample_file, ALLOWED_AUDIO_EXTS, MAX_AUDIO_BYTES, f"clone_{name}")
    user_clone_dir = os.path.join(_user_storage_dir(user), "voice_clones")
    os.makedirs(user_clone_dir, exist_ok=True)
    dest_path = os.path.join(user_clone_dir, os.path.basename(in_path))
    shutil.move(in_path, dest_path)
    return await VoiceCloningEngine(user_clone_dir).create_clone(name=name, sample_path=dest_path)


@app.get("/api/voice-clone")
def list_voice_clones(user=Depends(_current_user)):
    user_clone_dir = os.path.join(_user_storage_dir(user), "voice_clones")
    return VoiceCloningEngine(user_clone_dir).list_clones()


@app.post("/api/audio/mix")
async def audio_mix(
    voice_file: UploadFile = File(...),
    bgm_file: UploadFile = File(...),
    bgm_volume: float = Form(0.2),
    ducking: bool = Form(True),
    preset: str = Form("podcast"),
    user=Depends(_current_user),
):
    _consume_quota(user, "render_jobs", 1)
    v_path = await _save_validated_upload(voice_file, ALLOWED_AUDIO_EXTS, MAX_AUDIO_BYTES, "mix_v")
    b_path = await _save_validated_upload(bgm_file, ALLOWED_AUDIO_EXTS, MAX_AUDIO_BYTES, "mix_b")
    out_path = os.path.join(OUTPUT_DIR, f"mixed_{uuid.uuid4().hex}.mp3")
    eff_vol = bgm_volume * (1.2 if preset == "tvc" else 1.0)
    mix_voice_with_bgm(v_path, b_path, out_path, bgm_volume=eff_vol, ducking=ducking)
    _register_asset(out_path, user, "audio")
    return FileResponse(out_path, media_type="audio/mpeg", filename="mixed_output.mp3")


@app.post("/api/video/sync")
async def video_sync(
    video_file: UploadFile = File(...),
    audio_file: UploadFile = File(...),
    user=Depends(_current_user),
):
    _consume_quota(user, "render_jobs", 1)
    vid_path = await _save_validated_upload(video_file, ALLOWED_VIDEO_EXTS, MAX_VIDEO_BYTES, "vs_vid")
    aud_path = await _save_validated_upload(audio_file, ALLOWED_AUDIO_EXTS, MAX_AUDIO_BYTES, "vs_aud")
    out_path = os.path.join(OUTPUT_DIR, f"synced_{uuid.uuid4().hex}.mp4")
    sync_audio_to_video(vid_path, aud_path, out_path)
    _register_asset(out_path, user, "video")
    return FileResponse(out_path, media_type="video/mp4", filename="synced_video.mp4")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
