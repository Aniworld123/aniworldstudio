"""Monthly plan entitlements and atomic usage metering for ANIWORLD STUDIO."""

from __future__ import annotations

import calendar
import sqlite3
from datetime import datetime, timezone
from typing import Dict

PLAN_LIMITS: Dict[str, Dict[str, int]] = {
    "free": {
        "ai_requests": 30,
        "tts_characters": 30_000,
        "render_jobs": 10,
    },
    "pro": {
        "ai_requests": 1_000,
        "tts_characters": 1_000_000,
        "render_jobs": 300,
    },
}
RESOURCE_LABELS = {
    "ai_requests": "lượt AI",
    "tts_characters": "ký tự TTS",
    "render_jobs": "tác vụ Render",
}


class QuotaExceeded(Exception):
    def __init__(self, payload: dict):
        self.payload = payload
        super().__init__(payload.get("message", "Đã vượt hạn mức sử dụng."))


def current_period(now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    return now.astimezone(timezone.utc).strftime("%Y-%m")


def period_reset_at(period: str) -> str:
    year, month = (int(part) for part in period.split("-"))
    if month == 12:
        year, month = year + 1, 1
    else:
        month += 1
    return datetime(year, month, 1, tzinfo=timezone.utc).isoformat()


def ensure_usage_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS usage_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            resource TEXT NOT NULL,
            units INTEGER NOT NULL CHECK(units > 0),
            period TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_usage_user_period "
        "ON usage_events(username, period, resource)"
    )


def _snapshot(conn: sqlite3.Connection, username: str, role: str = "user") -> dict:
    ensure_usage_schema(conn)
    period = current_period()
    row = conn.execute(
        "SELECT COALESCE(plan, 'free') AS plan FROM users WHERE username = ?",
        (username,),
    ).fetchone()
    plan = (row["plan"] if row else "free") or "free"
    if plan not in PLAN_LIMITS:
        plan = "free"
    if role == "admin":
        limits = {key: -1 for key in PLAN_LIMITS["pro"]}
        used = {key: 0 for key in limits}
        remaining = {key: None for key in limits}
    else:
        limits = dict(PLAN_LIMITS[plan])
        rows = conn.execute(
            "SELECT resource, SUM(units) AS total FROM usage_events "
            "WHERE username = ? AND period = ? GROUP BY resource",
            (username, period),
        ).fetchall()
        used = {key: 0 for key in limits}
        for item in rows:
            if item["resource"] in used:
                used[item["resource"]] = int(item["total"] or 0)
        remaining = {
            key: max(0, limit - used[key]) for key, limit in limits.items()
        }
    return {
        "plan": plan,
        "period": period,
        "reset_at": period_reset_at(period),
        "limits": limits,
        "used": used,
        "remaining": remaining,
    }


def usage_snapshot(db_path: str, username: str, role: str = "user") -> dict:
    with sqlite3.connect(db_path, timeout=30) as conn:
        conn.row_factory = sqlite3.Row
        return _snapshot(conn, username, role)


def consume_usage(db_path: str, username: str, resource: str, units: int = 1) -> dict:
    if resource not in RESOURCE_LABELS:
        raise ValueError(f"Unknown usage resource: {resource}")
    if not isinstance(units, int) or units <= 0:
        raise ValueError("Usage units must be a positive integer.")

    with sqlite3.connect(db_path, timeout=30, isolation_level=None) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 30000")
        conn.execute("BEGIN IMMEDIATE")
        ensure_usage_schema(conn)
        user = conn.execute(
            "SELECT role, COALESCE(plan, 'free') AS plan FROM users WHERE username = ?",
            (username,),
        ).fetchone()
        if not user:
            conn.rollback()
            raise ValueError("Usage account does not exist.")
        plan = user["plan"] if user["plan"] in PLAN_LIMITS else "free"
        if user["role"] == "admin":
            conn.commit()
            return _snapshot(conn, username, "admin")

        period = current_period()
        limit = PLAN_LIMITS[plan][resource]
        row = conn.execute(
            "SELECT COALESCE(SUM(units), 0) AS total FROM usage_events "
            "WHERE username = ? AND period = ? AND resource = ?",
            (username, period, resource),
        ).fetchone()
        used = int(row["total"] or 0)
        if used + units > limit:
            conn.rollback()
            label = RESOURCE_LABELS[resource]
            raise QuotaExceeded({
                "code": "quota_exceeded",
                "plan": plan,
                "resource": resource,
                "used": used,
                "limit": limit,
                "requested": units,
                "reset_at": period_reset_at(period),
                "message": (
                    f"Bạn đã sử dụng {used:,}/{limit:,} {label} của gói "
                    f"{plan.upper()}. Hạn mức sẽ làm mới vào đầu tháng tiếp theo (UTC)."
                ),
            })
        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            "INSERT INTO usage_events (username, resource, units, period, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (username, resource, units, period, now),
        )
        conn.commit()
    return usage_snapshot(db_path, username)


def set_user_plan(db_path: str, username: str, plan: str) -> bool:
    if plan not in PLAN_LIMITS:
        raise ValueError("Plan must be 'free' or 'pro'.")
    with sqlite3.connect(db_path, timeout=30) as conn:
        cursor = conn.execute(
            "UPDATE users SET plan = ? WHERE username = ? AND role != 'admin'",
            (plan, username),
        )
        return cursor.rowcount == 1
