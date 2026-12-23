import json
import os
import sqlite3
import time
from typing import Any, Dict, List, Optional

DB_PATH = os.path.join("studio_data", "studio.db")


class ProjectManager:
    """SQLite project storage with strict per-account ownership boundaries."""

    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    owner_id TEXT
                )
            """)
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(projects)")}
            if "owner_id" not in columns:
                conn.execute("ALTER TABLE projects ADD COLUMN owner_id TEXT")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS project_versions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT NOT NULL, version TEXT NOT NULL,
                    saved_at TEXT NOT NULL, payload TEXT NOT NULL,
                    FOREIGN KEY (project_id) REFERENCES projects(id)
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_projects_owner_updated ON projects(owner_id, updated_at)")

    def list_projects(self, owner_id: Optional[str] = None) -> List[Dict[str, Any]]:
        if not owner_id:
            return []
        with self._connect() as conn:
            rows = conn.execute("""
                SELECT p.id, p.name, p.updated_at, COUNT(v.id) AS versions_count
                FROM projects p LEFT JOIN project_versions v ON p.id = v.project_id
                WHERE p.owner_id = ?
                GROUP BY p.id ORDER BY p.updated_at DESC
            """, (owner_id,)).fetchall()
            return [dict(r) for r in rows]

    def save_version(self, project_id: str, name: str, payload: Dict[str, Any], owner_id: str) -> Dict[str, Any]:
        if not owner_id:
            raise PermissionError("Project owner is required.")
        now = time.strftime("%Y-%m-%d %H:%M:%S")
        with self._connect() as conn:
            existing = conn.execute("SELECT owner_id FROM projects WHERE id = ?", (project_id,)).fetchone()
            if existing and existing["owner_id"] != owner_id:
                raise PermissionError("Project belongs to another account.")
            if existing:
                conn.execute(
                    "UPDATE projects SET name = ?, updated_at = ? WHERE id = ? AND owner_id = ?",
                    (name, now, project_id, owner_id),
                )
            else:
                conn.execute(
                    "INSERT INTO projects (id, name, created_at, updated_at, owner_id) VALUES (?, ?, ?, ?, ?)",
                    (project_id, name, now, now, owner_id),
                )
            count = conn.execute(
                "SELECT COUNT(*) FROM project_versions WHERE project_id = ?", (project_id,)
            ).fetchone()[0]
            version = f"v{count + 1}"
            conn.execute(
                "INSERT INTO project_versions (project_id, version, saved_at, payload) VALUES (?, ?, ?, ?)",
                (project_id, version, now, json.dumps(payload, ensure_ascii=False)),
            )
        return self.get_project(project_id, owner_id)

    def get_project(self, project_id: str, owner_id: str) -> Dict[str, Any]:
        with self._connect() as conn:
            proj = conn.execute(
                "SELECT * FROM projects WHERE id = ? AND owner_id = ?", (project_id, owner_id)
            ).fetchone()
            if not proj:
                raise FileNotFoundError("Project not found.")
            vers = conn.execute(
                "SELECT version, saved_at, payload FROM project_versions WHERE project_id = ? ORDER BY id ASC",
                (project_id,),
            ).fetchall()
            return {
                "id": proj["id"], "name": proj["name"],
                "created_at": proj["created_at"], "updated_at": proj["updated_at"],
                "versions": [
                    {"version": v["version"], "saved_at": v["saved_at"], "data": json.loads(v["payload"])}
                    for v in vers
                ],
            }
