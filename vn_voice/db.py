"""Schema SQLite dùng chung cho toàn app — tạo và nâng cấp bảng ở MỘT chỗ duy nhất.

Trước đây mỗi route tự `CREATE TABLE IF NOT EXISTS` với các cột khác nhau, nên database
tạo bởi /register thiếu cột `is_locked` và /login bị lỗi 500. Giờ mọi bảng được tạo
khi khởi động, và cột thiếu ở database cũ được bổ sung tự động.
"""
import os
import sqlite3
from typing import Dict, List, Tuple

# bảng -> danh sách (tên cột, định nghĩa). Cột đầu tiên mang khoá chính.
TABLES: Dict[str, List[Tuple[str, str]]] = {
    "users": [
        ("username", "TEXT PRIMARY KEY"),
        ("password_hash", "TEXT NOT NULL"),
        ("role", "TEXT NOT NULL DEFAULT 'user'"),
        ("ai_usage", "INTEGER NOT NULL DEFAULT 0"),
        ("is_locked", "INTEGER NOT NULL DEFAULT 0"),
        ("ai_quota", "INTEGER NOT NULL DEFAULT 50"),
        ("created_at", "TEXT NOT NULL DEFAULT ''"),
    ],
    "render_history": [
        ("id", "INTEGER PRIMARY KEY AUTOINCREMENT"),
        ("filename", "TEXT NOT NULL"),
        ("voice_id", "TEXT NOT NULL"),
        ("text_preview", "TEXT NOT NULL"),
        ("created_at", "TEXT NOT NULL"),
        ("username", "TEXT NOT NULL DEFAULT ''"),
    ],
}


def connect(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def _add_column_def(definition: str) -> str:
    """ALTER TABLE ADD COLUMN không cho PRIMARY KEY/AUTOINCREMENT; NOT NULL thì cần DEFAULT."""
    d = definition.replace("PRIMARY KEY", "").replace("AUTOINCREMENT", "")
    if "NOT NULL" in d and "DEFAULT" not in d:
        d = d.replace("NOT NULL", "")
    return d.strip()


def init_db(db_path: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    with connect(db_path) as conn:
        for table, cols in TABLES.items():
            col_sql = ", ".join(f"{name} {definition}" for name, definition in cols)
            conn.execute(f"CREATE TABLE IF NOT EXISTS {table} ({col_sql})")
            existing = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
            for name, definition in cols:
                if name not in existing:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {_add_column_def(definition)}")
