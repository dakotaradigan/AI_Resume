"""The analytics logs in Redis: writes, export, retention, and the copy from
the old volume's files.

The Redis tests need a real server: set TEST_REDIS_URL (CI starts one). They
use keys of their own and delete only those.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import tempfile
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

# Prevent importing app.main from initializing an external RAG connection.
os.environ["USE_RAG"] = "false"

import redis
from analytics import analytics
from app import main as app_main

from tests.test_security import SecurityTestCase, make_settings

TEST_REDIS_URL = os.getenv("TEST_REDIS_URL", "")
NOW = datetime(2026, 10, 13, 12, 0, tzinfo=timezone.utc)


def line(days_ago: float, query: str) -> str:
    stamp = (NOW - timedelta(days=days_ago)).isoformat()
    return json.dumps({"timestamp": stamp, "query": query})


@unittest.skipUnless(TEST_REDIS_URL, "TEST_REDIS_URL is not set")
class TestLogsInRedis(SecurityTestCase):
    def setUp(self) -> None:
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        run = uuid.uuid4().hex
        self.queries = Path(tmp.name) / f"queries-{run}.jsonl"
        self.feedback = Path(tmp.name) / f"feedback-{run}.jsonl"
        for patcher in (
            patch.dict(os.environ, {"REDIS_URL": TEST_REDIS_URL}),
            patch.object(analytics, "ANALYTICS_FILE", self.queries),
            patch.object(analytics, "FEEDBACK_FILE", self.feedback),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        client = redis.Redis.from_url(TEST_REDIS_URL)
        self.addCleanup(client.close)
        self.addCleanup(
            client.delete,
            analytics._redis_key(self.queries),
            analytics._redis_key(self.feedback),
        )

    def test_entries_come_back_in_order_and_no_file_is_written(self) -> None:
        analytics.log_query("s1", "zebra first", "réponse\nline two")
        analytics.log_query("s1", "apple second", "b")
        analytics.log_feedback("s1", "up")

        entries = [json.loads(x) for x in analytics.read_log(self.queries).splitlines()]
        self.assertEqual([e["query"] for e in entries], ["zebra first", "apple second"])
        self.assertEqual(entries[0]["response"], "réponse\nline two")
        self.assertEqual(json.loads(analytics.read_log(self.feedback))["rating"], "up")
        self.assertFalse(self.queries.exists() or self.feedback.exists())

    def test_the_admin_export_reads_redis(self) -> None:
        analytics.log_query("s1", "exported", "a")
        with self.build_client(make_settings()) as client:
            response = client.get(
                "/admin/analytics/export", headers={"X-Admin-Token": "test-admin-token"}
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.text)["query"], "exported")

    def test_prune_drops_only_entries_past_the_window(self) -> None:
        self.queries.write_text(
            "\n".join([line(100, "old"), line(90, "on-the-cutoff"), line(1, "fresh")]) + "\n"
        )
        analytics.copy_files_to_redis()
        self.assertEqual(analytics.prune_old_entries(self.queries, 0, now=NOW), 0)
        self.assertEqual(analytics.prune_old_entries(self.queries, 90, now=NOW), 1)
        kept = [json.loads(x)["query"] for x in analytics.read_log(self.queries).splitlines()]
        self.assertEqual(kept, ["on-the-cutoff", "fresh"])

    def test_the_copy_is_complete_repeatable_and_leaves_the_files(self) -> None:
        text = "\n".join([line(3, "a"), line(2, "b"), "not json at all", ""]) + "\n"
        self.queries.write_text(text)
        expected = {self.queries.stem: "3 of 3"}

        self.assertEqual(analytics.copy_files_to_redis(), expected)
        analytics.log_query("s1", "written after the copy", "r")
        self.assertEqual(analytics.copy_files_to_redis(), expected)

        lines = analytics.read_log(self.queries).splitlines()
        self.assertEqual(len(lines), 4)
        self.assertIn("not json at all", lines)  # undated lines are kept
        self.assertEqual(self.queries.read_text(), text)


class TestWithoutTheVolume(unittest.TestCase):
    def test_the_app_starts_when_the_log_folder_cannot_be_made(self) -> None:
        # ANALYTICS_DIR may still name the mount after the volume is detached,
        # and the app user cannot create folders at the root of the disk.
        result = subprocess.run(
            [sys.executable, "-c", "import analytics.analytics"],
            env={**os.environ, "ANALYTICS_DIR": "/dev/null/analytics"},
            cwd=Path(analytics.__file__).parents[1],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_dead_redis_costs_the_log_line_not_the_reply(self) -> None:
        with (
            patch.dict(os.environ, {"REDIS_URL": "redis://127.0.0.1:1"}),
            self.assertLogs("analytics.analytics", "WARNING") as logs,
        ):
            analytics.log_query("s1", "q", "r")
        self.assertIn("Failed to log query", logs.output[0])


class TestUpkeep(unittest.TestCase):
    def test_failures_are_logged_and_the_daily_loop_goes_on(self) -> None:
        sleep = AsyncMock(side_effect=[None, asyncio.CancelledError])
        down = redis.ConnectionError("redis is down")
        with (
            patch.object(app_main, "copy_files_to_redis", side_effect=down),
            patch.object(app_main, "prune_analytics", side_effect=down) as prune,
            patch.object(app_main.asyncio, "sleep", sleep),
            self.assertLogs("app.main", "WARNING") as logs,
            self.assertRaises(asyncio.CancelledError),
        ):
            asyncio.run(app_main._analytics_upkeep(90))
        self.assertEqual(prune.call_count, 2)
        self.assertEqual(len(logs.output), 3)


if __name__ == "__main__":
    unittest.main()
