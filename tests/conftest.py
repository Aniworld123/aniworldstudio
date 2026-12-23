"""Cấu hình chung cho test: dùng thư mục dữ liệu tạm. Phải đặt biến môi trường TRƯỚC khi import app."""
import os
import sys
import tempfile
import uuid

os.environ["STUDIO_DATA_DIR"] = tempfile.mkdtemp(prefix="aniworld_test_")
os.environ["APP_SESSION_SECRET"] = "test-session-secret-with-enough-entropy"
os.environ.pop("VERCEL", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import app as app_module  # noqa: E402

PASSWORD = "long-enough-password-123"


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    app_module.rate_limiter.reset()
    yield


@pytest.fixture
def api():
    return TestClient(app_module.app)


@pytest.fixture
def new_user(api):
    """Tạo tài khoản mới; trả về (username, headers)."""
    def make(role="user"):
        name = "u_" + uuid.uuid4().hex[:12]
        creds = {"username": name, "password": PASSWORD}
        assert api.post("/api/auth/register", json=creds).status_code == 200
        if role == "admin":
            with app_module._db_connect() as conn:
                conn.execute("UPDATE users SET role = 'admin' WHERE username = ?", (name,))
        token = api.post("/api/auth/login", json=creds).json()["access_token"]
        return name, {"Authorization": "Bearer " + token}
    return make
