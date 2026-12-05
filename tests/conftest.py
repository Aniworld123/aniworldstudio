"""Cấu hình chung cho test: dùng thư mục dữ liệu tạm và một admin dựng từ biến môi trường.

Phải đặt biến môi trường TRƯỚC khi import app, vì app đọc chúng lúc khởi động.
"""
import os
import sys
import tempfile

_DATA_DIR = tempfile.mkdtemp(prefix="aniworld_test_")
os.environ["STUDIO_DATA_DIR"] = _DATA_DIR
os.environ["ADMIN_USERNAME"] = "test_admin"
os.environ["ADMIN_PASSWORD"] = "admin-pass-123"
os.environ["SECRET_KEY"] = "test-secret-key"
os.environ.pop("VERCEL", None)
os.environ.pop("APP_PASSWORD", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import app as app_module  # noqa: E402

ADMIN = ("test_admin", "admin-pass-123")


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    app_module.rate_limiter.reset()
    yield


@pytest.fixture
def client():
    return TestClient(app_module.app)


def login(client, username, password):
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return {"X-Auth-Token": res.json()["token"]}


def register(client, username, password="user-pass-123"):
    res = client.post("/api/auth/register", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return {"X-Auth-Token": res.json()["token"]}


@pytest.fixture
def admin_headers(client):
    return login(client, *ADMIN)


_counter = {"n": 0}


@pytest.fixture
def user_headers(client):
    _counter["n"] += 1
    return register(client, f"user_{_counter['n']}")
