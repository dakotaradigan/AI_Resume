"""Tests for server-minted visitor identity: cookies, quota rekey, daily budget."""

from __future__ import annotations

import asyncio
import dataclasses
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

# Prevent importing app.main from initializing an external RAG connection.
os.environ["USE_RAG"] = "false"

from analytics.analytics import anonymize_session_id
from app import chat_service, content, llm, session_store
from app import main as app_main
from app.config import Settings
from app.constants import JD_LIMIT_MESSAGE
from app.routes import feedback
from app.routes import unlock as unlock_route
from app.session_store import SessionStore

from tests.test_chat_stream import FakeAnthropic, FakeStreamingMessages, make_settings

COOKIE = "resume_assistant_visitor_id"


class VisitorQuotaTestCase(unittest.TestCase):
    def setUp(self) -> None:
        session_store.reset_session_store()
        chat_service.clear_starter_cache()
        session_store._daily_conversation_count.clear()
        content.load_system_prompt.cache_clear()
        content.load_jd_match_prompt.cache_clear()
        content.load_resume_context.cache_clear()
        content.load_resume_json_public.cache_clear()
        FakeAnthropic.messages_api = FakeStreamingMessages(["Hello."])
        patcher = patch.object(llm, "AsyncAnthropic", FakeAnthropic)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self) -> None:
        session_store.reset_session_store()
        content.load_system_prompt.cache_clear()
        content.load_jd_match_prompt.cache_clear()
        content.load_resume_context.cache_clear()
        content.load_resume_json_public.cache_clear()

    def build_client(self, settings: Settings) -> TestClient:
        with (
            patch.object(app_main, "get_settings", return_value=settings),
            patch.object(app_main, "initialize_rag", return_value=None),
        ):
            return TestClient(app_main.build_app())

    def chat(self, client: TestClient, session_id: str, message: str = "Does Dakota know Python?"):
        return client.post(
            "/api/chat/stream", json={"message": message, "session_id": session_id}
        )


class TestVisitorCookie(VisitorQuotaTestCase):
    def test_cookie_minted_when_absent(self) -> None:
        with (
            self.build_client(make_settings()) as client,
            patch.object(chat_service, "log_query"),
        ):
            response = self.chat(client, "s1")
        self.assertEqual(response.status_code, 200)
        set_cookie = response.headers.get("set-cookie", "")
        self.assertIn(COOKIE, set_cookie)
        self.assertIn("HttpOnly", set_cookie)
        self.assertIn("SameSite=lax", set_cookie)
        # Test env is not production: Secure must be absent so local dev works.
        self.assertNotIn("Secure", set_cookie)

    def test_valid_cookie_is_reused_and_malformed_replaced(self) -> None:
        with (
            self.build_client(make_settings()) as client,
            patch.object(chat_service, "log_query"),
        ):
            first = self.chat(client, "s1")
            minted = first.cookies.get(COOKIE)
            self.assertTrue(minted)
            # TestClient persists cookies: the next response re-sets the SAME id.
            second = self.chat(client, "s1")
            self.assertEqual(second.cookies.get(COOKIE), minted)

            # The value is the id plus its signature.
            self.assertRegex(minted, r"^[0-9a-f-]{36}\.[0-9a-f]{32}$")

            # A tampered, non-UUID cookie is replaced with a fresh mint.
            client.cookies.clear()  # set() alone would send the minted one too
            client.cookies.set(COOKIE, "totally-not-a-uuid")
            third = self.chat(client, "s1")
            replaced = third.cookies.get(COOKIE)
            self.assertTrue(replaced)
            self.assertNotEqual(replaced, "totally-not-a-uuid")

            # So is a UUID-shaped value with no signature (the old accepted
            # form) or with a wrong one: only server-minted ids are returning
            # visitors.
            unsigned = minted.split(".")[0]
            for forged in (unsigned, unsigned + "." + "0" * 32):
                client.cookies.clear()
                client.cookies.set(COOKIE, forged)
                again = self.chat(client, "s1").cookies.get(COOKIE)
                self.assertTrue(again)
                self.assertNotEqual(again, forged)
                self.assertNotEqual(again.split(".")[0], unsigned)


class TestIdentityRowsAfterLimits(VisitorQuotaTestCase):
    def test_refused_requests_write_no_identity_rows(self) -> None:
        settings = dataclasses.replace(make_settings(), rate_limit_requests_per_minute=1)
        with (
            self.build_client(settings) as client,
            patch.object(chat_service, "log_query"),
        ):
            self.assertEqual(self.chat(client, "answered").status_code, 200)
            self.assertEqual(self.chat(client, "rate-limited").status_code, 429)
        # Conversation rows are keyed "<visitor id>:<session id>".
        rows = session_store.get_session_store()._metadata
        self.assertTrue(any(key.endswith(":answered") for key in rows))
        self.assertFalse(any(key.endswith(":rate-limited") for key in rows))

    def test_rejected_input_writes_no_identity_rows(self) -> None:
        with (
            self.build_client(make_settings()) as client,
            patch.object(chat_service, "log_query"),
        ):
            too_long = self.chat(client, "too-long", message="x" * 5000)
            self.assertEqual(too_long.status_code, 413)
        rows = session_store.get_session_store()._metadata
        self.assertFalse(any(key.endswith(":too-long") for key in rows))

    def test_production_warns_when_the_secret_is_generated(self) -> None:
        # per_ip_daily_limit=0 silences the unrelated proxy-header warning.
        generated = dataclasses.replace(
            make_settings(), environment="production",
            session_hash_secret_generated=True, per_ip_daily_limit=0,
        )
        with self.assertLogs("app.main", level="WARNING") as logs:
            app_main._log_startup_warnings(generated)
        self.assertTrue(any("SESSION_HASH_SECRET" in line for line in logs.output))
        stable = dataclasses.replace(generated, session_hash_secret_generated=False)
        with self.assertNoLogs("app.main", level="WARNING"):
            app_main._log_startup_warnings(stable)


class TestQuotaRekeyedToVisitor(VisitorQuotaTestCase):
    def test_new_session_id_does_not_reset_quota(self) -> None:
        """The old bypass: clear localStorage -> new session_id -> fresh quota."""
        with (
            self.build_client(make_settings(free_chat_limit=1)) as client,
            patch.object(chat_service, "log_query"),
        ):
            self.assertEqual(self.chat(client, "session-A").status_code, 200)
            # Same visitor cookie, brand-new session id: still blocked.
            blocked = self.chat(client, "session-B")
            self.assertEqual(blocked.status_code, 403)

    def test_unlock_persists_across_session_ids_and_mints_cookie(self) -> None:
        settings = make_settings(free_chat_limit=1)
        with (
            self.build_client(settings) as client,
            patch.object(chat_service, "log_query"),
        ):
            # Unlock FIRST (no prior cookie): must mint one and key unlock to it.
            unlock = client.post(
                "/api/unlock", json={"password": "test-chat-password"}
            )
            self.assertEqual(unlock.status_code, 200)
            self.assertTrue(unlock.json()["success"])
            self.assertIn(COOKIE, unlock.headers.get("set-cookie", ""))

            # Unlimited across arbitrary session ids on the same visitor.
            for sid in ("x1", "x2", "x3"):
                self.assertEqual(self.chat(client, sid).status_code, 200)

    def test_non_ascii_password_is_refused_not_a_server_error(self) -> None:
        # hmac.compare_digest raises TypeError for a str holding non-ASCII
        # characters, so a wrong password such as "café" was a 500.
        with self.build_client(make_settings()) as client:
            unlock = client.post("/api/unlock", json={"password": "café"})
        self.assertEqual(unlock.status_code, 200)
        self.assertFalse(unlock.json()["success"])

    def try_password(self, client: TestClient, password: str, ip: str) -> dict:
        """One try as a new visitor, with the 5-a-minute limit out of the way."""
        client.cookies.clear()
        session_store.get_session_store()._rate_limits.clear()
        response = client.post(
            "/api/unlock", json={"password": password}, headers={"X-Forwarded-For": ip}
        )
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_feedback_has_a_daily_cap_per_ip(self) -> None:
        # Each entry is kept for 90 days, so one address must not fill the store.
        settings = dataclasses.replace(make_settings(), trust_proxy_headers=True)

        def send(ip: str) -> int:
            session_store.get_session_store()._rate_limits.clear()  # not the 10-a-minute limit
            return client.post(
                "/api/feedback", json={"session_id": "s1", "rating": "up"}, headers={"X-Forwarded-For": ip},
            ).status_code

        with (
            self.build_client(settings) as client,
            patch.object(feedback, "FEEDBACK_PER_DAY", 2),
            patch.object(feedback, "log_feedback") as saved,
        ):
            self.assertEqual([send("203.0.113.9") for _ in range(3)], [200, 200, 429])
            self.assertEqual(send("203.0.113.10"), 200)
        self.assertEqual(saved.call_count, 3)

    def test_wrong_passwords_have_a_daily_cap_per_ip(self) -> None:
        settings = dataclasses.replace(make_settings(), trust_proxy_headers=True)
        with (
            self.build_client(settings) as client,
            patch.object(unlock_route, "WRONG_PASSWORDS_PER_DAY", 3),
            self.assertLogs("app.chat_service", level="INFO") as logs,
        ):
            # The right password never uses up a try.
            for _ in range(5):
                self.assertTrue(self.try_password(client, "test-chat-password", "203.0.113.5")["success"])
            for _ in range(3):
                self.assertIn("Incorrect", self.try_password(client, "guess", "203.0.113.5")["message"])
            # At the cap, a right guess is refused too; another IP is not.
            capped = self.try_password(client, "test-chat-password", "203.0.113.5")
            self.assertFalse(capped["success"])
            self.assertIn("tomorrow", capped["message"])
            self.assertTrue(self.try_password(client, "test-chat-password", "203.0.113.6")["success"])
        output = "\n".join(logs.output)
        self.assertEqual(output.count("reason=unlock_wrong_password"), 3)
        self.assertEqual(output.count("reason=unlock_daily_cap"), 1)
        self.assertNotIn("guess", output)

    def test_cleanup_keeps_a_ten_minute_limit_for_ten_minutes(self) -> None:
        async def run() -> tuple[bool, bool]:
            store = SessionStore()
            with patch.object(session_store.time, "time", return_value=1000.0):
                await store.check_rate_limit("jd:ip", max_requests=1, window=600.0)
            with patch.object(session_store.time, "time", return_value=1300.0):
                await store.cleanup_stale_rate_limits()
                during = await store.check_rate_limit("jd:ip", max_requests=1, window=600.0)
            with patch.object(session_store.time, "time", return_value=1601.0):
                await store.cleanup_stale_rate_limits()
                self.assertNotIn("jd:ip", store._rate_limits)
                after = await store.check_rate_limit("jd:ip", max_requests=1, window=600.0)
            return during, after

        self.assertEqual(asyncio.run(run()), (False, True))

    def test_jd_budget_keyed_to_visitor_not_session(self) -> None:
        jd = "Requirements: 5+ years of experience in product management, SQL. " * 5
        with (
            self.build_client(dataclasses.replace(make_settings(), jd_daily_limit=1)) as client,
            patch.object(chat_service, "log_query"),
        ):
            # Default budget: ONE free analysis per visitor per day.
            self.assertEqual(
                client.post("/api/jd-match", json={"jd_text": jd, "session_id": "a"}).status_code,
                200,
            )
            # Second analysis on a fresh session id, same visitor: blocked —
            # the budget follows the cookie, not the session id.
            second = client.post("/api/jd-match", json={"jd_text": jd, "session_id": "b"})
            self.assertEqual(second.status_code, 403)
            self.assertEqual(second.json()["detail"], JD_LIMIT_MESSAGE)


class TestDailyBudgetReserveRelease(VisitorQuotaTestCase):
    def test_reserve_blocks_at_limit_and_release_returns_unit(self) -> None:
        store = SessionStore()

        async def scenario() -> tuple[bool, bool, bool]:
            first = await store.reserve_daily_conversation("2026-07-19", 1)
            second = await store.reserve_daily_conversation("2026-07-19", 1)
            await store.release_daily_conversation("2026-07-19")
            third = await store.reserve_daily_conversation("2026-07-19", 1)
            return first, second, third

        first, second, third = asyncio.run(scenario())
        self.assertTrue(first)
        self.assertFalse(second)
        self.assertTrue(third)

    def test_reserve_is_atomic_under_concurrency(self) -> None:
        store = SessionStore()

        async def scenario() -> int:
            results = await asyncio.gather(
                *[store.reserve_daily_conversation("2026-07-19", 5) for _ in range(20)]
            )
            return sum(1 for r in results if r)

        self.assertEqual(asyncio.run(scenario()), 5)

    def test_failed_generation_releases_daily_unit(self) -> None:
        FakeAnthropic.messages_api = FakeStreamingMessages(
            ["never"], error_kind="anthropic", error_at=0
        )
        import dataclasses

        with (
            self.build_client(
                dataclasses.replace(make_settings(), daily_conversation_limit=1)
            ) as client,
            patch.object(chat_service, "log_query"),
        ):
            failed = self.chat(client, "s1")
            self.assertEqual(failed.status_code, 200)  # SSE error event, budget released

            FakeAnthropic.messages_api = FakeStreamingMessages(["Recovered."])
            ok = self.chat(client, "s1")
            self.assertEqual(ok.status_code, 200)
            self.assertIn("event: done", ok.text)

    def test_guardrail_rejections_do_not_consume_budget(self) -> None:
        import dataclasses

        with (
            self.build_client(
                dataclasses.replace(make_settings(), daily_conversation_limit=1)
            ) as client,
            patch.object(chat_service, "log_query"),
        ):
            too_long = self.chat(client, "s1", message="x" * 5000)
            self.assertEqual(too_long.status_code, 413)
            ok = self.chat(client, "s1")
            self.assertEqual(ok.status_code, 200)


class TestAnalyticsAnonymization(VisitorQuotaTestCase):
    def test_logged_ids_are_hashed_never_raw(self) -> None:
        captured: list[str] = []

        def capture(session_id, *args, **kwargs):
            captured.append(session_id)

        with (
            self.build_client(make_settings()) as client,
            patch.object(chat_service, "log_query", side_effect=capture),
        ):
            self.chat(client, "raw-session-id-12345")

        self.assertTrue(captured)
        for logged in captured:
            self.assertNotEqual(logged, "raw-session-id-12345")
            self.assertNotIn("raw-session-id", logged)
            self.assertRegex(logged, r"^[0-9a-f]{16}$")

    def test_anonymize_is_deterministic_per_secret(self) -> None:
        a = anonymize_session_id("session-1", "secret-A")
        self.assertEqual(a, anonymize_session_id("session-1", "secret-A"))
        self.assertNotEqual(a, anonymize_session_id("session-1", "secret-B"))
        self.assertNotEqual(a, anonymize_session_id("session-2", "secret-A"))
        self.assertRegex(a, r"^[0-9a-f]{16}$")


if __name__ == "__main__":
    unittest.main()
