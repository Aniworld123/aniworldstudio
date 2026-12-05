"""Xác thực: băm mật khẩu, token đăng nhập có chữ ký, giới hạn tần suất gọi API.

Chỉ dùng thư viện chuẩn của Python, không thêm dependency.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Optional, Tuple

PBKDF2_ITERATIONS = 200_000
TOKEN_TTL_SECONDS = 7 * 24 * 3600


# ---------- Mật khẩu ----------

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> Tuple[bool, bool]:
    """Trả về (đúng mật khẩu?, cần băm lại?).

    Hỗ trợ hash SHA-256 không salt của phiên bản cũ: đăng nhập đúng thì báo cần băm lại,
    để app nâng cấp hash của người dùng cũ lên PBKDF2 mà họ không phải làm gì.
    """
    if stored.startswith("pbkdf2_sha256$"):
        try:
            _, iters, salt_hex, digest_hex = stored.split("$")
            digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iters))
        except ValueError:
            return False, False
        ok = hmac.compare_digest(digest.hex(), digest_hex)
        return ok, ok and int(iters) < PBKDF2_ITERATIONS
    legacy = hashlib.sha256(password.encode("utf-8")).hexdigest()
    ok = hmac.compare_digest(legacy, stored)
    return ok, ok


# ---------- Token ----------

def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


class TokenSigner:
    """Token dạng `payload.chữ_ký` (HMAC-SHA256). Chỉ chứa username và hạn dùng;
    quyền và trạng thái khoá luôn được đọc lại từ database ở mỗi request."""

    def __init__(self, secret: bytes):
        self.secret = secret

    def _sign(self, body: str) -> str:
        return _b64(hmac.new(self.secret, body.encode("ascii"), hashlib.sha256).digest())

    def make(self, username: str, ttl: int = TOKEN_TTL_SECONDS) -> str:
        body = _b64(json.dumps({"u": username, "exp": int(time.time()) + ttl}).encode("utf-8"))
        return f"{body}.{self._sign(body)}"

    def parse(self, token: str) -> Optional[str]:
        try:
            body, sig = token.split(".", 1)
        except ValueError:
            return None
        if not hmac.compare_digest(sig, self._sign(body)):
            return None
        try:
            data = json.loads(_unb64(body))
        except (ValueError, json.JSONDecodeError):
            return None
        if not isinstance(data, dict) or data.get("exp", 0) < time.time():
            return None
        return data.get("u")


def load_secret(data_dir: str) -> Tuple[bytes, bool]:
    """Khoá ký token: ưu tiên biến môi trường SECRET_KEY.

    Không có SECRET_KEY: chạy local thì tạo khoá ngẫu nhiên và lưu vào thư mục dữ liệu;
    trên Vercel thì chỉ tạo khoá tạm (token mất hiệu lực khi instance khởi động lại).
    Trả về (khoá, có bền vững hay không).
    """
    env = os.getenv("SECRET_KEY", "").strip()
    if env:
        return env.encode("utf-8"), True
    if os.getenv("VERCEL"):
        return secrets.token_bytes(32), False
    path = os.path.join(data_dir, ".secret_key")
    if os.path.exists(path):
        with open(path, "rb") as f:
            key = f.read()
        if len(key) >= 32:
            return key, True
    key = secrets.token_bytes(32)
    os.makedirs(data_dir, exist_ok=True)
    with open(path, "wb") as f:
        f.write(key)
    return key, True


# ---------- Giới hạn tần suất ----------

class RateLimiter:
    """Cửa sổ trượt trong bộ nhớ. Trên serverless mỗi instance đếm riêng,
    nên đây là lớp chặn cơ bản chứ không phải giới hạn tuyệt đối."""

    def __init__(self):
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window: float) -> bool:
        """Ghi nhận một lần gọi; trả về False nếu đã vượt giới hạn."""
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > window:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
