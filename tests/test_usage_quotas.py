import sqlite3
from datetime import datetime, timezone

import pytest

from vn_voice.usage import (
    PLAN_LIMITS,
    QuotaExceeded,
    consume_usage,
    current_period,
    period_reset_at,
    set_user_plan,
    usage_snapshot,
)


@pytest.fixture
def usage_db(tmp_path):
    path = str(tmp_path / "usage.db")
    with sqlite3.connect(path) as conn:
        conn.execute(
            "CREATE TABLE users (username TEXT PRIMARY KEY, role TEXT, plan TEXT DEFAULT 'free')"
        )
        conn.executemany(
            "INSERT INTO users (username, role, plan) VALUES (?, 'user', 'free')",
            [("alice",), ("bob",)],
        )
    return path


def test_free_plan_has_expected_monthly_limits(usage_db):
    snapshot = usage_snapshot(usage_db, "alice")
    assert snapshot["plan"] == "free"
    assert snapshot["limits"] == PLAN_LIMITS["free"]
    assert snapshot["used"]["ai_requests"] == 0


def test_usage_is_isolated_by_account_and_resource(usage_db):
    consume_usage(usage_db, "alice", "ai_requests", 2)
    consume_usage(usage_db, "alice", "tts_characters", 120)
    alice = usage_snapshot(usage_db, "alice")
    bob = usage_snapshot(usage_db, "bob")
    assert alice["used"]["ai_requests"] == 2
    assert alice["used"]["tts_characters"] == 120
    assert bob["used"]["ai_requests"] == 0


def test_free_plan_blocks_over_quota_atomically(usage_db):
    consume_usage(usage_db, "alice", "ai_requests", PLAN_LIMITS["free"]["ai_requests"])
    with pytest.raises(QuotaExceeded) as exc:
        consume_usage(usage_db, "alice", "ai_requests", 1)
    assert exc.value.payload["code"] == "quota_exceeded"
    assert exc.value.payload["limit"] == 30
    assert usage_snapshot(usage_db, "alice")["used"]["ai_requests"] == 30


def test_pro_plan_has_higher_limits_and_upgrade_keeps_history(usage_db):
    consume_usage(usage_db, "alice", "ai_requests", 30)
    assert set_user_plan(usage_db, "alice", "pro")
    snapshot = usage_snapshot(usage_db, "alice")
    assert snapshot["plan"] == "pro"
    assert snapshot["used"]["ai_requests"] == 30
    assert snapshot["remaining"]["ai_requests"] == 970


def test_admin_is_not_quota_limited(usage_db):
    with sqlite3.connect(usage_db) as conn:
        conn.execute("UPDATE users SET role = 'admin' WHERE username = 'alice'")
    snapshot = consume_usage(usage_db, "alice", "ai_requests", 100_000)
    assert snapshot["limits"]["ai_requests"] == -1
    assert snapshot["remaining"]["ai_requests"] is None


def test_month_period_and_reset_date_are_utc():
    assert current_period(datetime(2026, 12, 5, tzinfo=timezone.utc)) == "2026-12"
    assert period_reset_at("2026-12") == "2027-01-01T00:00:00+00:00"
