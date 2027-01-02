"""Hardening tests: proxy trust, compaction, admin auth, key non-disclosure."""

from __future__ import annotations

import asyncio
import os
import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from anthropic import AnthropicError, RateLimitError
from app import chat_service, config, identity, llm, session_store
from app import main as app_main
from app.constants import BUSY_MESSAGE, JD_SENTINEL
from app.routes import health as health_route
from fastapi.testclient import TestClient
from starlette.requests import Request

# A recognizable fake secret. If any /api/chat error path ever forwards exception
# text (or the key itself) to the client, this string will show up in the response
# body and the assertions below will fail.
SENTINEL_KEY = "sk-ant-SENTINEL-DO-NOT-LEAK"


class _FakeMessages:
    """Stand-in for client.messages that raises a preset exception."""

    def __init__(self, exc: BaseException):
        self._exc = exc

    def stream(self, **_kwargs):
        raise self._exc


class _FakeAsyncAnthropic:
    """Drop-in for AsyncAnthropic whose messages.stream() always raises."""

    def __init__(self, exc: BaseException):
        self.messages = _FakeMessages(exc)


def _fake_client_factory(exc: BaseException):
    """Return a callable matching AsyncAnthropic(...) that yields a raising client."""

    def _factory(**_kwargs):
        return _FakeAsyncAnthropic(exc)

    return _factory


def _rate_limit_error() -> RateLimitError:
    """Build a real RateLimitError whose message embeds the sentinel key.

    Embedding the secret in the exception proves that even a key-bearing upstream
    error does not reach the client, because only HTTPException.detail is serialized.
    """
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    response = httpx.Response(429, request=request)
    return RateLimitError(
        f"rate limit exceeded for key {SENTINEL_KEY}",
        response=response,
        body=None,
    )


@contextmanager
def configured_app(**env: str):
    """Build a fresh app against a controlled environment.

    Settings are cached and the session store is process-wide, so both are
    reset around the patched environment.
    """
    base_env = {
        "ADMIN_TOKEN": "",
        "ANTHROPIC_API_KEY": "",
        "OPENAI_API_KEY": "",
        "QDRANT_URL": "",
        "TRUST_PROXY_HEADERS": "",
        # The test client has no proxy in front; a production app refuses to
        # boot otherwise (tests/test_boot_guard.py).
        "ALLOW_UNTRUSTED_CLIENT_IPS": "true",
        "ANALYTICS_RETENTION_DAYS": "0",  # never prune a local log from the suite
        "USE_RAG": "false",
    }
    base_env.update(env)

    with patch.dict(os.environ, base_env, clear=False):
        config.get_settings.cache_clear()
        session_store.reset_session_store()
        try:
            yield app_main.build_app()
        finally:
            config.get_settings.cache_clear()
            session_store.reset_session_store()


def make_request(
    client_host: str = "203.0.113.20",
    forwarded_for: str | None = None,
    real_ip: str | None = None,
) -> Request:
    headers = []
    if forwarded_for is not None:
        headers.append((b"x-forwarded-for", forwarded_for.encode("utf-8")))
    if real_ip is not None:
        headers.append((b"x-real-ip", real_ip.encode("utf-8")))
    return Request({
        "type": "http",
        "method": "GET",
        "path": "/",
        "headers": headers,
        "client": (client_host, 12345),
    })


class TestSecurityHardening(unittest.TestCase):
    def test_trust_proxy_headers_defaults_to_false(self) -> None:
        with configured_app():
            settings = config.get_settings()

        self.assertFalse(settings.trust_proxy_headers)

    def test_trust_proxy_headers_parses_truthy_values(self) -> None:
        with configured_app(TRUST_PROXY_HEADERS="true"):
            settings = config.get_settings()

        self.assertTrue(settings.trust_proxy_headers)

    def test_client_ip_ignores_forwarded_for_by_default(self) -> None:
        with configured_app(TRUST_PROXY_HEADERS="false"):
            request = make_request(
                client_host="198.51.100.10",
                forwarded_for="192.0.2.1, 192.0.2.2",
            )

            self.assertEqual(
                identity.get_client_ip(request, config.get_settings()), "198.51.100.10"
            )

    def test_client_ip_uses_forwarded_for_when_enabled(self) -> None:
        with configured_app(TRUST_PROXY_HEADERS="true"):
            request = make_request(
                client_host="198.51.100.10",
                forwarded_for="192.0.2.1, 192.0.2.2",
            )

            # Right-most entry is the one appended by the trusted proxy;
            # left-most entries are client-supplied and spoofable.
            self.assertEqual(
                identity.get_client_ip(request, config.get_settings()), "192.0.2.2"
            )

    def test_client_ip_falls_back_when_forwarded_for_is_not_an_ip(self) -> None:
        with configured_app(TRUST_PROXY_HEADERS="true"):
            request = make_request(
                client_host="198.51.100.10",
                forwarded_for="spoofed-garbage",
            )

            self.assertEqual(
                identity.get_client_ip(request, config.get_settings()), "198.51.100.10"
            )

    def test_client_ip_header_defaults_to_forwarded_for(self) -> None:
        with configured_app():
            self.assertEqual(config.get_settings().client_ip_header, "x-forwarded-for")

    def test_client_ip_header_defaults_to_real_ip_on_railway(self) -> None:
        with configured_app(RAILWAY_ENVIRONMENT_NAME="production"):
            self.assertEqual(config.get_settings().client_ip_header, "x-real-ip")
        with configured_app(RAILWAY_ENVIRONMENT_NAME="production", CLIENT_IP_HEADER="x-other"):
            self.assertEqual(config.get_settings().client_ip_header, "x-other")

    def test_client_ip_reads_the_configured_header_as_one_address(self) -> None:
        # Some platforms put the visitor's address in a header of its own and
        # leave X-Forwarded-For holding their edge's address. Pointed at that
        # header, the app reads it and ignores X-Forwarded-For entirely.
        with configured_app(TRUST_PROXY_HEADERS="true", CLIENT_IP_HEADER="X-Real-IP"):
            request = make_request(
                client_host="198.51.100.10",
                forwarded_for="192.0.2.1, 192.0.2.2",
                real_ip="203.0.113.77",
            )

            self.assertEqual(
                identity.get_client_ip(request, config.get_settings()), "203.0.113.77"
            )

    def test_client_ip_falls_back_to_the_peer_when_the_header_is_unusable(self) -> None:
        # Missing, malformed, or a list where one address belongs: the shared
        # socket-peer bucket, which fails closed.
        with configured_app(TRUST_PROXY_HEADERS="true", CLIENT_IP_HEADER="x-real-ip"):
            settings = config.get_settings()
            for real_ip in (None, "not-an-ip", "203.0.113.77, 203.0.113.78"):
                with self.subTest(real_ip=real_ip):
                    request = make_request(
                        client_host="198.51.100.10",
                        forwarded_for="192.0.2.2",
                        real_ip=real_ip,
                    )
                    self.assertEqual(identity.get_client_ip(request, settings), "198.51.100.10")

    def test_client_ip_header_is_ignored_without_proxy_trust(self) -> None:
        with configured_app(TRUST_PROXY_HEADERS="false", CLIENT_IP_HEADER="x-real-ip"):
            request = make_request(client_host="198.51.100.10", real_ip="203.0.113.77")

            self.assertEqual(
                identity.get_client_ip(request, config.get_settings()), "198.51.100.10"
            )

    def test_compacted_history_uses_supported_roles(self) -> None:
        store = session_store.SessionStore()

        async def scenario() -> list[dict]:
            for i in range(8):
                await store.append_message("sid", "user", f"question {i}")
                await store.append_message("sid", "assistant", f"answer {i}")
            await chat_service.compact_session_history("sid", store)
            return await store.get_history("sid")

        history = asyncio.run(scenario())

        self.assertGreater(len(history), 0)
        # The Anthropic Messages API rejects any role besides user/assistant.
        self.assertTrue(
            all(msg["role"] in ("user", "assistant") for msg in history),
            f"Unsupported role in compacted history: {[m['role'] for m in history]}",
        )
        self.assertIn("Earlier conversation summary", history[0]["content"][0]["text"])

    def test_history_compacts_after_seventh_completed_exchange(self) -> None:
        store = session_store.SessionStore()

        async def scenario() -> tuple[list[dict], list[dict]]:
            for i in range(6):
                await store.append_message("sid", "user", f"question {i}")
                await store.append_message("sid", "assistant", f"answer {i}")
            await chat_service.compact_session_history("sid", store)
            before_threshold = await store.get_history("sid")
            await store.append_message("sid", "user", "question 6")
            await store.append_message("sid", "assistant", "answer 6")
            await chat_service.compact_session_history("sid", store)
            return before_threshold, await store.get_history("sid")

        before_threshold, compacted = asyncio.run(scenario())

        self.assertEqual(len(before_threshold), 12)
        self.assertEqual(len(compacted), 11)
        self.assertIn("Earlier conversation summary", compacted[0]["content"][0]["text"])
        self.assertEqual(compacted[1:9], before_threshold[4:])
        self.assertEqual(
            [message["content"][0]["text"] for message in compacted[-2:]],
            ["question 6", "answer 6"],
        )

    def test_a_long_chat_remembers_its_start(self) -> None:
        store = session_store.SessionStore()

        async def scenario() -> list[dict]:
            for i in range(12):
                await store.append_message("sid", "user", f"question {i}")
                await store.append_message("sid", "assistant", f"answer {i} " + "word " * 200)
                await chat_service.compact_session_history("sid", store)
            return await store.get_history("sid")

        summary = asyncio.run(scenario())[0]["content"][0]["text"]

        # Compaction runs after every turn. It used to summarize its own summary,
        # which soon held its title many times over and hardly any of the chat.
        self.assertEqual(summary.count(chat_service.COMPACT_HEADER), 1)
        for i in range(7):  # the last five questions are kept whole
            self.assertIn(f"User: question {i}\nAssistant: answer {i} word", summary)

    def test_the_summary_of_a_very_long_chat_drops_its_oldest_lines(self) -> None:
        store = session_store.SessionStore()

        async def scenario() -> list[dict]:
            for i in range(40):
                await store.append_message("sid", "user", f"question {i}")
                await store.append_message("sid", "assistant", "word " * 200)
                await chat_service.compact_session_history("sid", store)
            return await store.get_history("sid")

        summary = asyncio.run(scenario())[0]["content"][0]["text"]

        self.assertLessEqual(
            len(summary), len(chat_service.COMPACT_HEADER) + 1 + chat_service.COMPACT_CHAR_LIMIT
        )
        self.assertNotIn("question 0\n", summary)
        self.assertIn("question 34\n", summary)

    def test_the_last_fit_analysis_stays_whole(self) -> None:
        # "Generate screening brief" works from it, however long the chat after it.
        store = session_store.SessionStore()
        analysis = "## Strong matches" + " detail" * 300

        async def scenario() -> list[dict]:
            for text in ("an older analysis", analysis):
                await store.append_message("sid", "user", JD_SENTINEL)
                await store.append_message("sid", "assistant", text)
            for i in range(12):
                await store.append_message("sid", "user", f"question {i}")
                await store.append_message("sid", "assistant", f"answer {i}")
                await chat_service.compact_session_history("sid", store)
            return await store.get_history("sid")

        texts = [message["content"][0]["text"] for message in asyncio.run(scenario())]

        self.assertEqual(texts[1:3], [JD_SENTINEL, analysis])
        self.assertEqual(len(texts), 13)
        self.assertIn("an older analysis", texts[0])

    def test_a_summary_title_or_analysis_marker_in_the_chat_is_plain_text(self) -> None:
        store = session_store.SessionStore()
        long = " word" * 200

        async def scenario() -> list[dict]:
            await store.append_message("sid", "user", JD_SENTINEL)
            await store.append_message("sid", "assistant", "the real analysis")
            await store.append_message("sid", "user", f"{chat_service.COMPACT_HEADER}\n{long}")
            await store.append_message("sid", "assistant", JD_SENTINEL)
            await store.append_message("sid", "user", f"kept short{long}")
            for i in range(10):
                await store.append_message("sid", "user", f"question {i}")
            await chat_service.compact_session_history("sid", store)
            return await store.get_history("sid")

        history = asyncio.run(scenario())
        summary, _, analysis = (message["content"][0]["text"] for message in history[:3])

        self.assertEqual(analysis, "the real analysis")
        self.assertEqual(len(history), 13)
        for line in summary.splitlines()[1:]:
            self.assertLessEqual(len(line), len("Assistant: ") + chat_service.COMPACT_LINE_CHARS)

    def test_in_memory_session_expires_after_default_idle_window(self) -> None:
        with configured_app():
            store = session_store.SessionStore()
            max_age_seconds = config.get_settings().session_max_age_seconds

            async def scenario() -> tuple[int, int, list[dict]]:
                with patch("time.time", return_value=100.0):
                    await store.update_metadata("sid")
                    await store.append_message("sid", "user", "remember me")
                with patch("time.time", return_value=3700.0):
                    at_boundary = await store.cleanup_expired(max_age_seconds)
                with patch("time.time", return_value=3700.1):
                    after_boundary = await store.cleanup_expired(max_age_seconds)
                return at_boundary, after_boundary, await store.get_history("sid")

            at_boundary, after_boundary, history = asyncio.run(scenario())

        self.assertEqual(max_age_seconds, 3600)
        self.assertEqual(at_boundary, 0)
        self.assertEqual(after_boundary, 1)
        self.assertEqual(history, [])

    def test_admin_export_rejects_query_token(self) -> None:
        with configured_app(
            ADMIN_TOKEN="secret",
            ENVIRONMENT="production",
        ) as app:
            response = TestClient(app).get("/admin/analytics/export?token=secret")

        self.assertEqual(response.status_code, 401)

    def test_admin_export_accepts_header_token(self) -> None:
        with configured_app(
            ADMIN_TOKEN="secret",
            ENVIRONMENT="production",
        ) as app:
            response = TestClient(app).get(
                "/admin/analytics/export",
                headers={"X-Admin-Token": "secret"},
            )

        self.assertEqual(response.status_code, 200)

    def test_missing_admin_token_fails_closed_outside_local_dev(self) -> None:
        with configured_app(ADMIN_TOKEN="", ENVIRONMENT="production") as app:
            response = TestClient(app).post("/admin/cache/clear")

        self.assertEqual(response.status_code, 503)

    def test_rag_health_reports_static_fallback_when_uninitialized(self) -> None:
        with configured_app(USE_RAG="false", QDRANT_URL="https://qdrant.example") as app:
            response = TestClient(app).get("/health/rag")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertFalse(payload["rag_enabled"])
        self.assertFalse(payload["rag_initialized"])
        self.assertEqual(payload["mode"], "static_fallback")
        self.assertFalse(payload["vector_db_live"])
        self.assertFalse(payload["keyword_index_ready"])
        self.assertFalse(payload["indexes_ready"])
        self.assertEqual(payload["dense_retrieval_status"], "not_initialized")
        self.assertFalse(payload["retrieval_ready"])
        self.assertNotIn("qdrant.example", str(payload))

    def test_rag_health_checks_collection_without_exposing_url(self) -> None:
        class FakeQdrantClient:
            def collection_exists(self, collection_name: str) -> bool:
                return collection_name == "resume"

            def count(self, collection_name: str, exact: bool) -> SimpleNamespace:
                return SimpleNamespace(count=7)

        with configured_app(USE_RAG="true", QDRANT_URL="https://qdrant.example") as app:
            app.state.rag_pipeline = SimpleNamespace(
                collection_name="resume",
                qdrant_client=FakeQdrantClient(),
                keyword_documents_count=7,
                keyword_index_ready=True,
                corpus_current=True,
                dense_retrieval_status="healthy",
            )
            response = TestClient(app).get("/health/rag")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["rag_enabled"])
        self.assertTrue(payload["rag_initialized"])
        self.assertEqual(payload["mode"], "rag")
        self.assertTrue(payload["collection_exists"])
        self.assertEqual(payload["points_count"], 7)
        self.assertTrue(payload["vector_db_live"])
        self.assertEqual(payload["keyword_documents_count"], 7)
        self.assertTrue(payload["keyword_index_ready"])
        self.assertTrue(payload["corpus_current"])
        self.assertTrue(payload["indexes_ready"])
        self.assertEqual(payload["dense_retrieval_status"], "healthy")
        self.assertTrue(payload["retrieval_ready"])
        self.assertNotIn("qdrant.example", str(payload))

    def test_rag_health_checks_the_collection_once_per_window(self) -> None:
        # The endpoint is public and unthrottled. Each call used to cost the
        # vector database two requests; now a burst costs one check.
        calls = {"exists": 0, "count": 0}

        class CountingQdrantClient:
            def collection_exists(self, collection_name: str) -> bool:
                calls["exists"] += 1
                return True

            def count(self, collection_name: str, exact: bool) -> SimpleNamespace:
                calls["count"] += 1
                return SimpleNamespace(count=7)

        clock = {"now": 1000.0}
        with (
            configured_app(USE_RAG="true", QDRANT_URL="https://qdrant.example") as app,
            patch.object(health_route.time, "monotonic", lambda: clock["now"]),
        ):
            app.state.rag_pipeline = SimpleNamespace(
                collection_name="resume",
                qdrant_client=CountingQdrantClient(),
                keyword_documents_count=7,
                keyword_index_ready=True,
                corpus_current=True,
                dense_retrieval_status="healthy",
            )
            client = TestClient(app)
            payloads = [client.get("/health/rag").json() for _ in range(5)]
            self.assertEqual(calls, {"exists": 1, "count": 1})
            self.assertTrue(all(payload["points_count"] == 7 for payload in payloads))

            # Past the window the next call checks again...
            clock["now"] += health_route.COLLECTION_CHECK_TTL_SECONDS + 1
            client.get("/health/rag")
            self.assertEqual(calls, {"exists": 2, "count": 2})

            # ...and a reindex makes the very next call check, whatever the clock.
            health_route.clear_collection_check(app)
            client.get("/health/rag")
            self.assertEqual(calls, {"exists": 3, "count": 3})

    def test_rag_health_reports_count_mismatch_as_not_ready(self) -> None:
        class FakeQdrantClient:
            def collection_exists(self, collection_name: str) -> bool:
                return True

            def count(self, collection_name: str, exact: bool) -> SimpleNamespace:
                return SimpleNamespace(count=7)

        with configured_app(USE_RAG="true", QDRANT_URL="https://qdrant.example") as app:
            app.state.rag_pipeline = SimpleNamespace(
                collection_name="resume",
                qdrant_client=FakeQdrantClient(),
                keyword_documents_count=6,
                keyword_index_ready=True,
                corpus_current=True,
                dense_retrieval_status="healthy",
            )
            response = TestClient(app).get("/health/rag")

        payload = response.json()
        self.assertTrue(payload["vector_db_live"])
        self.assertFalse(payload["indexes_ready"])
        self.assertFalse(payload["retrieval_ready"])

    def test_rag_health_reports_last_dense_failure_as_degraded(self) -> None:
        class FakeQdrantClient:
            def collection_exists(self, collection_name: str) -> bool:
                return True

            def count(self, collection_name: str, exact: bool) -> SimpleNamespace:
                return SimpleNamespace(count=7)

        with configured_app(USE_RAG="true", QDRANT_URL="https://qdrant.example") as app:
            app.state.rag_pipeline = SimpleNamespace(
                collection_name="resume",
                qdrant_client=FakeQdrantClient(),
                keyword_documents_count=7,
                keyword_index_ready=True,
                corpus_current=True,
                dense_retrieval_status="degraded",
            )
            response = TestClient(app).get("/health/rag")

        payload = response.json()
        self.assertTrue(payload["indexes_ready"])
        self.assertEqual(payload["dense_retrieval_status"], "degraded")
        self.assertFalse(payload["retrieval_ready"])

    def test_rag_health_requires_a_successful_dense_query(self) -> None:
        class FakeQdrantClient:
            def collection_exists(self, collection_name: str) -> bool:
                return True

            def count(self, collection_name: str, exact: bool) -> SimpleNamespace:
                return SimpleNamespace(count=7)

        with configured_app(USE_RAG="true", QDRANT_URL="https://qdrant.example") as app:
            app.state.rag_pipeline = SimpleNamespace(
                collection_name="resume",
                qdrant_client=FakeQdrantClient(),
                keyword_documents_count=7,
                keyword_index_ready=True,
                corpus_current=True,
                dense_retrieval_status="not_tested",
            )
            response = TestClient(app).get("/health/rag")

        payload = response.json()
        self.assertTrue(payload["indexes_ready"])
        self.assertEqual(payload["dense_retrieval_status"], "not_tested")
        self.assertFalse(payload["retrieval_ready"])

    def test_rag_health_rejects_stale_corpus_with_matching_counts(self) -> None:
        class FakeQdrantClient:
            def collection_exists(self, collection_name: str) -> bool:
                return True

            def count(self, collection_name: str, exact: bool) -> SimpleNamespace:
                return SimpleNamespace(count=7)

        with configured_app(USE_RAG="true", QDRANT_URL="https://qdrant.example") as app:
            app.state.rag_pipeline = SimpleNamespace(
                collection_name="resume",
                qdrant_client=FakeQdrantClient(),
                keyword_documents_count=7,
                keyword_index_ready=True,
                corpus_current=False,
                dense_retrieval_status="healthy",
            )
            response = TestClient(app).get("/health/rag")

        payload = response.json()
        self.assertTrue(payload["vector_db_live"])
        self.assertFalse(payload["indexes_ready"])
        self.assertFalse(payload["retrieval_ready"])


class TestApiKeyNeverLeaks(unittest.TestCase):
    """Prove no /api/chat error path can expose the Anthropic API key."""

    def _chat_response(self, exc: BaseException):
        """Send one chat request with the Anthropic client patched to raise `exc`."""
        with configured_app(
            ANTHROPIC_API_KEY=SENTINEL_KEY,
            USE_RAG="false",
        ) as app:
            with patch.object(llm, "AsyncAnthropic", _fake_client_factory(exc)):
                client = TestClient(app)
                return client.post("/api/chat", json={"message": "Tell me about Dakota"})

    def test_rate_limit_returns_busy_message_without_key(self) -> None:
        response = self._chat_response(_rate_limit_error())

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"], BUSY_MESSAGE)
        # The secret must not appear anywhere in what the client receives.
        self.assertNotIn(SENTINEL_KEY, response.text)

    def test_generic_anthropic_error_hides_key(self) -> None:
        response = self._chat_response(
            AnthropicError(f"upstream failure for {SENTINEL_KEY}")
        )

        self.assertEqual(response.status_code, 502)
        self.assertNotIn(SENTINEL_KEY, response.text)
        # A generic, non-revealing message is returned instead of the exception text.
        self.assertIn("try again", response.json()["detail"].lower())

    def test_unexpected_error_hides_key(self) -> None:
        response = self._chat_response(
            RuntimeError(f"boom while using {SENTINEL_KEY}")
        )

        self.assertEqual(response.status_code, 500)
        self.assertNotIn(SENTINEL_KEY, response.text)
        self.assertIn("unexpected", response.json()["detail"].lower())

    def test_app_never_runs_in_debug_mode(self) -> None:
        # Starlette's debug traceback page renders frame-local variables (which would
        # include the API key). The app must never be constructed in debug mode.
        with configured_app(ANTHROPIC_API_KEY=SENTINEL_KEY) as app:
            self.assertFalse(app.debug)


if __name__ == "__main__":
    unittest.main()
