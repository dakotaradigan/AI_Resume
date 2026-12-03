"""The container runtime: which user the app runs as, and what happens on the
platform's stop signal (the queued trace spans are sent, within a cap)."""

from __future__ import annotations

import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

# Prevent importing app.main from initializing an external RAG connection.
os.environ["USE_RAG"] = "false"

from app import main as app_main
from app import telemetry

from tests.test_chat_stream import ChatStreamTestCase, make_settings


class TestProcessUserLine(unittest.TestCase):
    def run_as(self, uid: int, name: str | None) -> list[str]:
        passwd = (
            patch.object(app_main.pwd, "getpwuid", side_effect=KeyError(uid))
            if name is None
            else patch.object(
                app_main.pwd, "getpwuid", return_value=SimpleNamespace(pw_name=name)
            )
        )
        with patch.object(app_main.os, "geteuid", return_value=uid), passwd:
            with self.assertLogs("app.main", "INFO") as logs:
                app_main._log_process_user()
        return logs.output

    def test_the_app_user_is_one_info_line(self) -> None:
        self.assertEqual(
            self.run_as(1000, "appuser"),
            ["INFO:app.main:Running as user appuser (uid 1000)"],
        )

    def test_root_adds_a_warning_that_names_the_fix(self) -> None:
        info, warning = self.run_as(0, "root")
        self.assertEqual(info, "INFO:app.main:Running as user root (uid 0)")
        self.assertTrue(warning.startswith("WARNING:app.main:Running as root"))
        self.assertIn("Custom Start Command", warning)

    def test_a_uid_without_a_passwd_entry_still_logs(self) -> None:
        self.assertEqual(
            self.run_as(4242, None), ["INFO:app.main:Running as user unknown (uid 4242)"]
        )


class TestShutdownFlush(ChatStreamTestCase):
    def test_shutdown_flushes_queued_spans(self) -> None:
        with patch.object(app_main, "flush_tracing") as flush:
            with self.build_client(make_settings()):
                flush.assert_not_called()
        flush.assert_called_once_with()

    def test_the_flush_runs_even_when_closing_the_store_fails(self) -> None:
        store = MagicMock()
        store.close = AsyncMock(side_effect=RuntimeError("redis went away"))
        with (
            patch.object(app_main, "flush_tracing") as flush,
            patch.object(app_main, "get_session_store", return_value=store),
        ):
            with self.assertRaises(RuntimeError):
                with self.build_client(make_settings()):
                    pass
        flush.assert_called_once_with()


class TestFlushTracing(unittest.TestCase):
    def provider(self, **force_flush_behavior) -> MagicMock:
        provider = MagicMock()
        provider.force_flush.configure_mock(**force_flush_behavior)
        patcher = patch.object(telemetry.trace, "get_tracer_provider", return_value=provider)
        patcher.start()
        self.addCleanup(patcher.stop)
        return provider

    def test_queued_spans_are_sent_within_the_timeout(self) -> None:
        provider = self.provider(return_value=True)
        with self.assertNoLogs("app.telemetry", "WARNING"):
            telemetry.flush_tracing(1_234)
        provider.force_flush.assert_called_once_with(1_234)

    def test_nothing_happens_while_tracing_is_off(self) -> None:
        # The no-op proxy provider has no force_flush.
        with patch.object(telemetry.trace, "get_tracer_provider", return_value=object()):
            telemetry.flush_tracing()

    def test_a_slow_or_failing_backend_is_logged_never_raised(self) -> None:
        self.provider(return_value=False)
        with self.assertLogs("app.telemetry", "WARNING") as logs:
            telemetry.flush_tracing()
        self.assertIn("timed out", logs.output[0])

        self.provider(side_effect=RuntimeError("backend down"))
        with self.assertLogs("app.telemetry", "WARNING") as logs:
            telemetry.flush_tracing()
        self.assertIn("failed", logs.output[0])


if __name__ == "__main__":
    unittest.main()
