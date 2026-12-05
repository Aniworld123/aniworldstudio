"""Test bảo mật: đăng nhập, quyền admin, quota AI, migrate schema, rate limit."""
import hashlib
import sqlite3

import httpx
import pytest

import app as app_module
from conftest import ADMIN, login, register
from vn_voice import db
from vn_voice.ai_providers import AIProviderClient
from vn_voice.auth import TokenSigner, hash_password, verify_password


# ---------- Mật khẩu & token ----------

def test_password_hash_is_salted_and_verifies():
    h1, h2 = hash_password("mat-khau-1"), hash_password("mat-khau-1")
    assert h1 != h2 and h1.startswith("pbkdf2_sha256$")
    assert verify_password("mat-khau-1", h1) == (True, False)
    assert verify_password("sai", h1)[0] is False


def test_legacy_sha256_hash_is_accepted_and_flagged_for_rehash():
    legacy = hashlib.sha256(b"cu-123456").hexdigest()
    assert verify_password("cu-123456", legacy) == (True, True)


def test_token_rejects_tampering_and_expiry():
    signer = TokenSigner(b"k" * 32)
    tok = signer.make("alice")
    assert signer.parse(tok) == "alice"
    assert signer.parse(tok[:-2] + "xx") is None
    assert TokenSigner(b"other" * 8).parse(tok) is None
    assert signer.parse(signer.make("alice", ttl=-1)) is None


# ---------- Backdoor & admin ----------

def test_old_hardcoded_admin_password_no_longer_works(client):
    for name in ("aniworld", "Anworld"):
        res = client.post("/api/auth/login", json={"username": name, "password": "21021993"})
        assert res.status_code == 401


def test_first_registered_user_is_not_admin(client):
    res = client.post("/api/auth/register", json={"username": "first_person", "password": "password-1"})
    assert res.json()["role"] == "user"


def test_admin_comes_from_env(client):
    res = client.post("/api/auth/login", json={"username": ADMIN[0], "password": ADMIN[1]})
    assert res.json()["role"] == "admin"


def test_admin_routes_require_admin(client, user_headers, admin_headers):
    assert client.get("/api/admin/users").status_code == 401
    assert client.get("/api/admin/users", headers=user_headers).status_code == 403
    assert client.post("/api/admin/user/toggle-lock?username=x", headers=user_headers).status_code == 403
    assert client.get("/api/admin/users", headers=admin_headers).status_code == 200


def test_protected_routes_reject_anonymous(client):
    for method, path in [("get", "/api/history"), ("get", "/api/dictionary"), ("get", "/api/projects"),
                         ("post", "/api/chat"), ("post", "/api/tts"), ("get", "/api/auth/me")]:
        res = getattr(client, method)(path, **({"json": {}} if method == "post" else {}))
        assert res.status_code == 401, path


def test_role_in_client_storage_is_not_trusted(client, user_headers):
    # Token chỉ mang username; quyền luôn đọc từ database.
    assert client.get("/api/auth/me", headers=user_headers).json()["role"] == "user"


def test_locked_user_is_blocked_immediately(client, admin_headers):
    headers = register(client, "to_be_locked")
    assert client.post("/api/admin/user/toggle-lock?username=to_be_locked", headers=admin_headers).status_code == 200
    assert client.get("/api/history", headers=headers).status_code == 403
    res = client.post("/api/auth/login", json={"username": "to_be_locked", "password": "user-pass-123"})
    assert res.status_code == 403


def test_admin_cannot_lock_self(client, admin_headers):
    res = client.post(f"/api/admin/user/toggle-lock?username={ADMIN[0]}", headers=admin_headers)
    assert res.status_code == 400


def test_register_rejects_html_username_and_short_password(client):
    assert client.post("/api/auth/register", json={"username": "<img src=x onerror=alert(1)>", "password": "password-1"}).status_code == 400
    assert client.post("/api/auth/register", json={"username": "short_pw", "password": "123"}).status_code == 400


def test_forged_token_rejected(client):
    forged = TokenSigner(b"attacker-key" * 3).make(ADMIN[0])
    assert client.get("/api/admin/users", headers={"X-Auth-Token": forged}).status_code == 401


# ---------- Schema (lỗi đăng nhập 500 trên database mới) ----------

def test_init_db_migrates_old_users_table(tmp_path):
    path = str(tmp_path / "old.db")
    with sqlite3.connect(path) as conn:  # schema cũ do /register tạo ra: thiếu is_locked, ai_quota
        conn.execute("CREATE TABLE users (username TEXT PRIMARY KEY, password_hash TEXT NOT NULL, role TEXT DEFAULT 'user', ai_usage INTEGER DEFAULT 0, created_at TEXT NOT NULL)")
        conn.execute("INSERT INTO users VALUES ('old', 'h', 'user', 0, 'x')")
        conn.execute("CREATE TABLE render_history (id INTEGER PRIMARY KEY AUTOINCREMENT, filename TEXT NOT NULL, voice_id TEXT NOT NULL, text_preview TEXT NOT NULL, created_at TEXT NOT NULL)")
    db.init_db(path)
    with db.connect(path) as conn:
        row = conn.execute("SELECT is_locked, ai_quota FROM users WHERE username = 'old'").fetchone()
        assert (row["is_locked"], row["ai_quota"]) == (0, 50)
        conn.execute("SELECT username FROM render_history").fetchall()


def test_register_then_login_works(client):
    register(client, "fresh_user")
    login(client, "fresh_user", "user-pass-123")


def test_legacy_user_is_rehashed_on_login(client):
    legacy = hashlib.sha256(b"legacy-pass-1").hexdigest()
    with db.connect(app_module.DB_PATH) as conn:
        conn.execute("INSERT INTO users (username, password_hash, role, created_at) VALUES ('legacy_u', ?, 'user', 'x')", (legacy,))
    login(client, "legacy_u", "legacy-pass-1")
    with db.connect(app_module.DB_PATH) as conn:
        stored = conn.execute("SELECT password_hash FROM users WHERE username = 'legacy_u'").fetchone()[0]
    assert stored.startswith("pbkdf2_sha256$")


# ---------- Quota AI ----------

@pytest.fixture
def fosta_ok(monkeypatch):
    real = httpx.AsyncClient

    def patched(*a, **kw):
        kw["transport"] = httpx.MockTransport(lambda r: httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}]}))
        return real(*a, **kw)

    monkeypatch.setattr(httpx, "AsyncClient", patched)
    monkeypatch.setattr(app_module, "ai_client", AIProviderClient(api_key="k"))


def test_ai_quota_counts_and_blocks(client, admin_headers, fosta_ok):
    headers = register(client, "quota_user")
    client.post("/api/admin/user/quota", json={"username": "quota_user", "ai_quota": 2}, headers=admin_headers)
    for _ in range(2):
        res = client.post("/api/chat", json={"message": "hi"}, headers=headers)
        assert res.json()["source"] == "fosta"
    res = client.post("/api/chat", json={"message": "hi"}, headers=headers)
    assert res.status_code == 429
    # Offline AI không tốn quota
    assert client.post("/api/chat", json={"message": "hi", "model": "offline"}, headers=headers).status_code == 200
    # Admin reset lượt dùng
    client.post("/api/admin/user/quota", json={"username": "quota_user", "reset_usage": True}, headers=admin_headers)
    assert client.post("/api/chat", json={"message": "hi"}, headers=headers).status_code == 200


def test_chat_uses_shared_ai_client_and_reports_fallback(client, user_headers, monkeypatch):
    monkeypatch.setattr(app_module, "ai_client", AIProviderClient(api_key=""))
    monkeypatch.delenv("FOSTA_API_KEY", raising=False)
    data = client.post("/api/chat", json={"message": "hi"}, headers=user_headers).json()
    assert data["source"] == "offline" and data["fallback"] is True
    assert "FOSTA_API_KEY" in data["error"]


# ---------- Rate limit ----------

def test_login_is_rate_limited(client):
    codes = [client.post("/api/auth/login", json={"username": "nobody", "password": "x"}).status_code for _ in range(12)]
    assert codes[:10] == [401] * 10
    assert 429 in codes[10:]
