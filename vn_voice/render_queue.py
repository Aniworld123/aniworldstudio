import asyncio
import json
import os
import sqlite3
import time
import uuid
from typing import Any, Callable, Coroutine, Dict


class RenderQueue:
    """Hàng đợi render nền lưu trữ SQLite, giới hạn đồng thời & cập nhật tiến độ thực tế."""

    def __init__(self, db_path: str = os.path.join("studio_data", "studio.db"), max_concurrent: int = 2):
        self.db_path = db_path
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self.semaphore = asyncio.Semaphore(max_concurrent)
        # Giữ tham chiếu tới task nền, nếu không asyncio có thể thu gom rác giữa chừng.
        self._tasks: set = set()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS render_jobs (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    progress INTEGER NOT NULL,
                    result TEXT,
                    error TEXT,
                    updated_at TEXT NOT NULL,
                    owner_id TEXT
                )
                """
            )
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(render_jobs)")}
            if "owner_id" not in columns:
                conn.execute("ALTER TABLE render_jobs ADD COLUMN owner_id TEXT")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_render_jobs_owner ON render_jobs(owner_id, updated_at)")

    def create_job(self, name: str, owner_id: str = None) -> str:
        job_id = uuid.uuid4().hex[:10]
        now = time.strftime("%Y-%m-%d %H:%M:%S")
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO render_jobs (id, name, status, progress, updated_at, owner_id) VALUES (?, ?, 'pending', 0, ?, ?)",
                (job_id, name, now, owner_id),
            )
        return job_id

    def update_progress(self, job_id: str, progress: int, status: str = "running"):
        now = time.strftime("%Y-%m-%d %H:%M:%S")
        with self._connect() as conn:
            conn.execute(
                "UPDATE render_jobs SET progress = ?, status = ?, updated_at = ? WHERE id = ?",
                (progress, status, now, job_id),
            )

    async def run_job(self, job_id: str, coro_fn: Callable[[str], Coroutine[Any, Any, Any]]):
        async with self.semaphore:
            self.update_progress(job_id, 5, "running")
            try:
                result = await coro_fn(job_id)
                now = time.strftime("%Y-%m-%d %H:%M:%S")
                with self._connect() as conn:
                    conn.execute(
                        "UPDATE render_jobs SET status = 'completed', progress = 100, result = ?, updated_at = ? WHERE id = ?",
                        (json.dumps(result, ensure_ascii=False), now, job_id),
                    )
            except Exception as e:
                now = time.strftime("%Y-%m-%d %H:%M:%S")
                with self._connect() as conn:
                    conn.execute(
                        "UPDATE render_jobs SET status = 'failed', error = ?, updated_at = ? WHERE id = ?",
                        (str(e), now, job_id),
                    )

    def enqueue(self, name: str, coro_fn: Callable[[str], Coroutine[Any, Any, Any]], owner_id: str = None) -> str:
        job_id = self.create_job(name, owner_id)
        task = asyncio.create_task(self.run_job(job_id, coro_fn))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return job_id

    async def run_now(self, name: str, coro_fn: Callable[[str], Coroutine[Any, Any, Any]], owner_id: str = None) -> str:
        """Chạy job ngay trong request (dùng cho serverless, nơi không có tác vụ nền)."""
        job_id = self.create_job(name, owner_id)
        await self.run_job(job_id, coro_fn)
        return job_id

    def get_job(self, job_id: str, owner_id: str = None) -> Dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM render_jobs WHERE id = ? AND owner_id = ?",
                (job_id, owner_id),
            ).fetchone()
            if not row:
                return None
            d = dict(row)
            if d.get("result"):
                d["result"] = json.loads(d["result"])
            return d
