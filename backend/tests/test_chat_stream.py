"""Tests for the SSE chat endpoint, model router, and FOLLOWUPS contract."""

from __future__ import annotations

import asyncio
import dataclasses
import json
import os
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

# Prevent importing app.main from initializing an external RAG connection.
os.environ["USE_RAG"] = "false"

from anthropic import AnthropicError, AsyncAnthropic
from app import chat_service, config, content, identity, llm, session_store
from app import main as app_main
from app.config import Settings
from app.constants import GENERIC_CHAT_ERROR
from app.routes import health as health_route

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"

SIMPLE_MESSAGE = "Does Dakota know Python?"  # short, no multi-part markers -> fast-path
COMPLEX_MESSAGE = (
    "Compare Dakota's product management experience, his AI engineering work, "
    "and his client service background, and explain which roles fit him best?"
)


def make_settings(*, free_chat_limit: int = 20, use_rag: bool = False) -> Settings:
    return Settings(
        anthropic_api_key="test-anthropic-key",
        anthropic_model="test-opus",
        anthropic_max_tokens=256,
        environment="test",
        data_dir=DATA_DIR,
        anthropic_model_simple="test-sonnet",
        anthropic_router_model="test-router",
        rate_limit_requests_per_minute=100,
        session_max_age_seconds=3600,
        api_timeout_seconds=5.0,
        max_user_message_chars=2000,
        admin_token="test-admin-token",
        redis_url="",
        chat_password="test-chat-password",
        free_chat_limit=free_chat_limit,
        openai_api_key="",
        qdrant_url=None,
        qdrant_api_key="",
        use_rag=use_rag,
        analytics_retention_days=0,  # the suite must never prune a local log
    )


# The usage block every fake response carries: a cached prompt, a short reply.
FAKE_USAGE = SimpleNamespace(
    input_tokens=120, output_tokens=40,
    cache_read_input_tokens=3900, cache_creation_input_tokens=0,
)


class FakeStreamContext:
    """Mimics anthropic's messages.stream() async context manager."""

    def __init__(
        self, chunks: list[str], error_kind: str | None, error_at: int,
        usage: SimpleNamespace | None = FAKE_USAGE, stop_reason: str = "end_turn",
    ):
        self._chunks = chunks
        self._stop_reason = stop_reason
        self._error_kind = error_kind
        self._error_at = error_at
        self._usage = usage
        self._sent: list[str] | None = None  # None until the first event

    async def __aenter__(self) -> "FakeStreamContext":
        return self

    async def __aexit__(self, *exc_info) -> bool:
        return False

    @property
    def text_stream(self):
        async def gen():
            self._sent = []  # message_start: the SDK's snapshot now exists
            for idx, chunk in enumerate(self._chunks):
                if self._error_kind is not None and idx == self._error_at:
                    if self._error_kind == "cancel":
                        raise asyncio.CancelledError()
                    if self._error_kind == "dropped":  # the SDK lets this one through
                        raise httpx.RemoteProtocolError("peer closed connection")
                    raise AnthropicError("simulated mid-stream failure")
                self._sent.append(chunk)
                yield chunk

        return gen()

    @property
    def current_message_snapshot(self) -> SimpleNamespace:
        # Like the SDK: unreadable before the first event; mid-stream it has
        # message_start's usage (the real input count, a placeholder output
        # count of 1) and the text sent so far.
        assert self._sent is not None
        usage = None
        if self._usage is not None:
            usage = SimpleNamespace(**{**vars(self._usage), "output_tokens": 1})
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text="".join(self._sent))],
            usage=usage,
        )

    async def get_final_message(self) -> SimpleNamespace:
        if self._sent is None:  # nobody read text_stream: read it all now
            async for _ in self.text_stream:
                pass
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text="".join(self._chunks))],
            usage=self._usage, stop_reason=self._stop_reason,
        )


class WholeMessage:
    """messages.stream() of a fake that makes its reply in one step."""

    def __init__(self, reply):
        self._reply = reply

    async def __aenter__(self) -> "WholeMessage":
        self._message = await self._reply
        return self

    async def __aexit__(self, *exc_info) -> bool:
        return False

    async def get_final_message(self) -> SimpleNamespace:
        return self._message


class FakeStreamingMessages:
    def __init__(
        self,
        chunks: list[str],
        router_label: str = "complex",
        error_kind: str | None = None,
        error_at: int = 0,
        router_raises: bool = False,
        fail_models: set[str] | None = None,
        usage: SimpleNamespace | None = FAKE_USAGE,
    ):
        self.chunks = chunks
        self.router_label = router_label
        self.error_kind = error_kind
        self.error_at = error_at
        self.router_raises = router_raises
        self.fail_models = fail_models or set()
        self.usage = usage
        self.stop_reason = "end_turn"
        self.create_calls: list[dict] = []
        self.stream_calls: list[dict] = []

    async def create(self, **kwargs):
        self.create_calls.append(kwargs)
        if self.router_raises:
            raise AnthropicError("router unavailable")
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=self.router_label)],
            usage=self.usage, stop_reason=self.stop_reason,
        )

    def stream(self, **kwargs) -> FakeStreamContext:
        self.stream_calls.append(kwargs)
        if kwargs.get("model") in self.fail_models:
            raise AnthropicError(f"model {kwargs['model']} unavailable")
        return FakeStreamContext(
            self.chunks, self.error_kind, self.error_at, self.usage, self.stop_reason
        )


class FakeAnthropic:
    messages_api: FakeStreamingMessages | None = None
    models_api = None

    def __init__(self, **_kwargs) -> None:
        self.messages = type(self).messages_api
        self.models = type(self).models_api


def system_text(call: dict) -> str:
    """The prose of a call's ``system`` blocks, for substring assertions."""
    return "\n".join(block["text"] for block in call["system"])


def parse_sse(raw: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for frame in raw.strip().split("\n\n"):
        event_name = None
        data = None
        for line in frame.split("\n"):
            if line.startswith("event: "):
                event_name = line[len("event: "):]
            elif line.startswith("data: "):
                data = json.loads(line[len("data: "):])
        if event_name is not None:
            events.append((event_name, data))
    return events


class ChatStreamTestCase(unittest.TestCase):
    def setUp(self) -> None:
        session_store.reset_session_store()
        chat_service.clear_starter_cache()
        session_store._daily_conversation_count.clear()
        content.load_system_prompt.cache_clear()
        content.load_resume_context.cache_clear()
        content.load_resume_json_public.cache_clear()
        patcher = patch.object(llm, "AsyncAnthropic", FakeAnthropic)
        patcher.start()
        self.addCleanup(patcher.stop)
        log_patcher = patch.object(chat_service, "log_query")
        log_patcher.start()
        self.addCleanup(log_patcher.stop)

    def tearDown(self) -> None:
        session_store.reset_session_store()
        content.load_system_prompt.cache_clear()
        content.load_resume_context.cache_clear()
        content.load_resume_json_public.cache_clear()

    def build_client(self, settings: Settings) -> TestClient:
        with (
            patch.object(app_main, "get_settings", return_value=settings),
            patch.object(app_main, "initialize_rag", return_value=None),
        ):
            return TestClient(app_main.build_app())

    def stream_events(self, client: TestClient, message: str, session_id: str | None = None) -> list[tuple[str, dict]]:
        payload = {"message": message}
        if session_id:
            payload["session_id"] = session_id
        with client.stream("POST", "/api/chat/stream", json=payload) as response:
            self.assertEqual(response.status_code, 200)
            self.assertTrue(
                response.headers["content-type"].startswith("text/event-stream")
            )
            raw = "".join(response.iter_text())
        return parse_sse(raw)


class TestEventOrdering(ChatStreamTestCase):
    def test_event_sequence_and_reply_assembly(self) -> None:
        FakeAnthropic.messages_api = FakeStreamingMessages(
            ["Dakota is ", "PCAP-certified.", "\nFOLLOWUPS: q1 | q2 | q3"]
        )
        with self.build_client(make_settings()) as client:
            events = self.stream_events(client, SIMPLE_MESSAGE)

        names = [name for name, _ in events]
        self.assertEqual(names[0], "session")
        self.assertEqual(
            names[1:5],
            ["status", "status", "status", "status"],
            f"expected 4 status events, got {names}",
        )
        self.assertEqual(names[-1], "done")
        self.assertIn("delta", names)

        stages = [d["stage"] for name, d in events if name == "status"]
        self.assertEqual(stages, ["rag_search", "rag_search", "routing", "generation"])

        deltas = "".join(d["text"] for name, d in events if name == "delta")
        done = events[-1][1]
        # done.reply is the FOLLOWUPS-stripped concatenation of the deltas
        self.assertEqual(done["reply"], "Dakota is PCAP-certified.")
        self.assertTrue(deltas.startswith(done["reply"]))
        self.assertEqual(done["followups"], ["q1", "q2", "q3"])
        self.assertNotIn(chat_service.FOLLOWUPS_MARKER, done["reply"])
        self.assertIsInstance(done["quota_remaining"], int)

    def test_fast_path_routes_to_simple_model_without_classifier(self) -> None:
        FakeAnthropic.messages_api = FakeStreamingMessages(["Yes."])
        with self.build_client(make_settings()) as client:
            events = self.stream_events(client, SIMPLE_MESSAGE)

        routing = next(d for name, d in events if name == "status" and d["stage"] == "routing")
        self.assertEqual(routing["reason"], "fast-path")
        self.assertEqual(routing["router"], "Rules")
        self.assertEqual(routing["model"], "Sonnet")
        # Classifier never called on the fast path
        self.assertEqual(FakeAnthropic.messages_api.create_calls, [])
        self.assertEqual(
            FakeAnthropic.messages_api.stream_calls[0]["model"], "test-sonnet"
        )

    def test_complex_message_uses_classifier_and_primary_model(self) -> None:
        FakeAnthropic.messages_api = FakeStreamingMessages(
            ["Long answer."], router_label="complex"
        )
        with self.build_client(make_settings()) as client:
            events = self.stream_events(client, COMPLEX_MESSAGE)

        routing = next(d for name, d in events if name == "status" and d["stage"] == "routing")
        self.assertEqual(routing["reason"], "complex")
        self.assertEqual(routing["router"], "test-router")
        self.assertEqual(len(FakeAnthropic.messages_api.create_calls), 1)
        self.assertEqual(
            FakeAnthropic.messages_api.create_calls[0]["model"], "test-router"
        )
        self.assertEqual(
            FakeAnthropic.messages_api.stream_calls[0]["model"], "test-opus"
        )


class TestGuardrailsBeforeStream(ChatStreamTestCase):
    def test_free_limit_is_plain_http_403_not_sse(self) -> None:
        FakeAnthropic.messages_api = FakeStreamingMessages(["Hi."])
        with self.build_client(make_settings(free_chat_limit=1)) as client:
            first = self.stream_events(client, SIMPLE_MESSAGE, session_id="quota-session")
            self.assertEqual(first[-1][0], "done")

            response = client.post(
                "/api/chat/stream",
                json={"message": SIMPLE_MESSAGE, "session_id": "quota-session"},
            )
            self.assertEqual(response.status_code, 403)
            self.assertIn("detail", response.json())

    def test_last_free_exchange_reports_zero_quota_remaining(self) -> None:
        FakeAnthropic.messages_api = FakeStreamingMessages(["Hi."])
        with self.build_client(make_settings(free_chat_limit=1)) as client:
            events = self.stream_events(client, SIMPLE_MESSAGE, session_id="quota-session")
        self.assertEqual(events[-1][1]["quota_remaining"], 0)

    def test_upstream_failure_refunds_chat_quota(self) -> None:
        # With one free exchange, a failed generation must refund the turn so an
        # upstream 5xx doesn't push a legitimate visitor to the password wall.
        FakeAnthropic.messages_api = FakeStreamingMessages(
            ["never"], error_kind="anthropic", error_at=0
        )
        with self.build_client(make_settings(free_chat_limit=1)) as client:
            first = client.post(
                "/api/chat/stream",
                json={"message": COMPLEX_MESSAGE, "session_id": "s1"},
            )
            self.assertEqual(first.status_code, 200)
            self.assertIn("event: error", first.text)

            # Quota was refunded, so the retry is allowed (not the 403 wall).
            FakeAnthropic.messages_api = FakeStreamingMessages(["Recovered."])
            retry = client.post(
                "/api/chat/stream",
                json={"message": COMPLEX_MESSAGE, "session_id": "s1"},
            )
            self.assertEqual(retry.status_code, 200)
            self.assertIn("event: done", retry.text)


class TestPerIpDailyCap(ChatStreamTestCase):
    """The per-IP daily cap: no single IP can burn tokens past the cap; the
    password moves a visitor to a higher cap with its own counter.
    free_chat_limit is set high so the cap, not the chat quota, is what
    rejects."""

    def _settings(self, **over) -> Settings:
        import dataclasses

        fields = {"trust_proxy_headers": True, "per_ip_daily_limit": 2}
        fields.update(over)
        return dataclasses.replace(make_settings(free_chat_limit=100), **fields)

    def _post(self, client: TestClient, session_id: str, ip: str):
        return client.post(
            "/api/chat/stream",
            json={"message": SIMPLE_MESSAGE, "session_id": session_id},
            headers={"X-Forwarded-For": ip},
        )

    def test_ip_cap_survives_cookie_rotation(self) -> None:
        FakeAnthropic.messages_api = FakeStreamingMessages(["ok"])
        with self.build_client(self._settings()) as client:
            ip = "203.0.113.9"
            self.assertEqual(self._post(client, "a", ip).status_code, 200)
            client.cookies.clear()  # drop the visitor cookie...
            self.assertEqual(self._post(client, "b", ip).status_code, 200)
            client.cookies.clear()  # ...again: fresh identity, same IP
            blocked = self._post(client, "c", ip)
            self.assertEqual(blocked.status_code, 403)
            self.assertIn("password", blocked.json()["detail"].lower())

    def test_cap_is_scoped_per_ip(self) -> None:
        FakeAnthropic.messages_api = FakeStreamingMessages(["ok"])
        with self.build_client(self._settings()) as client:
            for i in range(2):
                self.assertEqual(self._post(client, f"a{i}", "198.51.100.1").status_code, 200)
            self.assertEqual(self._post(client, "a2", "198.51.100.1").status_code, 403)
            # A different client IP has its own budget.
            self.assertEqual(self._post(client, "b0", "198.51.100.2").status_code, 200)

    def test_unlocked_visitor_has_a_higher_cap_of_its_own(self) -> None:
        FakeAnthropic.messages_api = FakeStreamingMessages(["ok"])
        settings = self._settings(per_ip_unlocked_daily_limit=5)
        with self.build_client(settings) as client:
            visitor_id = "11111111-2222-4333-8444-555555555555"
            client.cookies.set(
                "resume_assistant_visitor_id", identity.visitor_cookie_value(visitor_id, settings)
            )
            store = session_store.get_session_store()
            asyncio.run(store.update_metadata(visitor_id))
            asyncio.run(store.set_unlimited(visitor_id, True))
            ip = "203.0.113.50"
            for i in range(5):  # well past per_ip_daily_limit=2
                self.assertEqual(self._post(client, f"s{i}", ip).status_code, 200)
            # Past the cap: 429, because a 403 would show the password form to
            # someone who already has the password.
            blocked = self._post(client, "s5", ip)
            self.assertEqual(blocked.status_code, 429)
            self.assertIn("tomorrow", blocked.json()["detail"])
            # Free visitors on the same network keep their own share.
            client.cookies.clear()
            self.assertEqual(self._post(client, "free", ip).status_code, 200)

    def test_cap_inactive_without_proxy_trust(self) -> None:
        # Without trusted client IPs every visitor shares the proxy IP, so the
        # cap fails open rather than locking out the whole site.
        FakeAnthropic.messages_api = FakeStreamingMessages(["ok"])
        with self.build_client(self._settings(trust_proxy_headers=False)) as client:
            ip = "203.0.113.77"
            for i in range(4):  # would be capped at 2 if active
                self.assertEqual(self._post(client, f"s{i}", ip).status_code, 200)


class TestStarterCache(ChatStreamTestCase):
    STARTER = "What's Dakota's background?"

    def test_cached_starter_streams_single_delta(self) -> None:
        chat_service._starter_cache[self.STARTER.lower().rstrip("?") + "?"] = "Cached answer."
        FakeAnthropic.messages_api = FakeStreamingMessages(["should not be used"])
        with self.build_client(make_settings()) as client:
            events = self.stream_events(client, self.STARTER, session_id="fresh-1")

        names = [name for name, _ in events]
        self.assertEqual(names, ["session", "status", "delta", "done"])
        self.assertEqual(events[1][1]["stage"], "cached")
        self.assertEqual(events[-1][1]["reply"], "Cached answer.")
        self.assertEqual(FakeAnthropic.messages_api.stream_calls, [])

    def test_starter_cache_population_strips_followups(self) -> None:
        FakeAnthropic.messages_api = FakeStreamingMessages(
            ["Background answer.", "\nFOLLOWUPS: a | b"]
        )
        with self.build_client(make_settings()) as client:
            self.stream_events(client, self.STARTER, session_id="fresh-2")

        cache_key = self.STARTER.lower().rstrip("?") + "?"
        self.assertIn(cache_key, chat_service._starter_cache)
        self.assertNotIn(
            chat_service.FOLLOWUPS_MARKER, chat_service._starter_cache[cache_key]
        )

    def test_cached_starter_hit_does_not_consume_daily_budget(self) -> None:
        # A cache hit makes no model call, so it must return the daily unit
        # reserved in the guardrails — otherwise free responses could drain the
        # global budget and 503 every visitor for the day.
        chat_service._starter_cache[self.STARTER.lower().rstrip("?") + "?"] = "Cached answer."
        FakeAnthropic.messages_api = FakeStreamingMessages(["unused"])
        today = date.today().isoformat()
        with self.build_client(make_settings()) as client:
            for i in range(5):
                self.stream_events(client, self.STARTER, session_id=f"cache-{i}")
        self.assertEqual(session_store._daily_conversation_count.get(today, 0), 0)


class TestModelFallback(ChatStreamTestCase):
    def test_failed_routed_model_falls_back_to_primary(self) -> None:
        # Fast-path routes SIMPLE_MESSAGE to test-sonnet; that model "fails"
        # (e.g. the org's key lacks access) and the primary must rescue it.
        FakeAnthropic.messages_api = FakeStreamingMessages(
            ["Rescued answer."], fail_models={"test-sonnet"}
        )
        with self.build_client(make_settings()) as client:
            events = self.stream_events(client, SIMPLE_MESSAGE)

        done = events[-1]
        self.assertEqual(done[0], "done")
        self.assertEqual(done[1]["reply"], "Rescued answer.")
        self.assertEqual(done[1]["model"], "Opus")
        models_tried = [c["model"] for c in FakeAnthropic.messages_api.stream_calls]
        self.assertEqual(models_tried, ["test-sonnet", "test-opus"])

    def test_primary_model_failure_still_errors(self) -> None:
        FakeAnthropic.messages_api = FakeStreamingMessages(
            ["never"], fail_models={"test-sonnet", "test-opus"}
        )
        with self.build_client(make_settings()) as client:
            events = self.stream_events(client, SIMPLE_MESSAGE)
        self.assertEqual(events[-1][0], "error")

    def test_a_connection_dropped_before_any_text_falls_back_too(self) -> None:
        class DropsTheRoutedModel(FakeStreamingMessages):
            def stream(self, **kwargs) -> FakeStreamContext:
                self.error_kind = "dropped" if kwargs["model"] == "test-sonnet" else None
                return super().stream(**kwargs)

        FakeAnthropic.messages_api = DropsTheRoutedModel(["Rescued answer."])
        with self.build_client(make_settings()) as client:
            events = self.stream_events(client, SIMPLE_MESSAGE)
            whole = client.post("/api/chat", json={"message": SIMPLE_MESSAGE, "session_id": "json"})

        self.assertEqual(events[-1][0], "done")
        self.assertEqual(events[-1][1]["reply"], "Rescued answer.")
        self.assertEqual(whole.json()["reply"], "Rescued answer.")
        models_tried = [c["model"] for c in FakeAnthropic.messages_api.stream_calls]
        self.assertEqual(models_tried, ["test-sonnet", "test-opus"] * 2)

    def test_a_connection_dropped_after_some_text_does_not_start_over(self) -> None:
        FakeAnthropic.messages_api = FakeStreamingMessages(
            ["Half an ", "answer."], error_kind="dropped", error_at=1
        )
        with self.build_client(make_settings()) as client:
            events = self.stream_events(client, SIMPLE_MESSAGE)

        self.assertEqual(events[-1], ("error", {"detail": chat_service.GENERIC_CHAT_ERROR}))
        self.assertEqual(len(FakeAnthropic.messages_api.stream_calls), 1)


class TestStorageFailureAfterTheAnswer(ChatStreamTestCase):
    def test_the_visitor_keeps_an_answer_that_could_not_be_saved(self) -> None:
        # An error event here made the page replace the finished answer with
        # an apology.
        FakeAnthropic.messages_api = FakeStreamingMessages(["Dakota ", "leads AI work."])
        broken = patch.object(
            session_store.SessionStore, "append_message", side_effect=ConnectionError("store down")
        )
        with (
            self.build_client(make_settings()) as client,
            broken,
            self.assertLogs("app.chat_service", "ERROR") as logs,
        ):
            events = self.stream_events(client, SIMPLE_MESSAGE)

        self.assertNotIn("error", [name for name, _ in events])
        self.assertEqual(events[-1][0], "done")
        self.assertEqual(events[-1][1]["reply"], "Dakota leads AI work.")
        self.assertIn("Could not save a finished turn", logs.output[0])


class TestStreamErrors(ChatStreamTestCase):
    def test_mid_stream_anthropic_error_yields_error_event(self) -> None:
        FakeAnthropic.messages_api = FakeStreamingMessages(
            ["partial ", "never sent"], error_kind="anthropic", error_at=1
        )
        with self.build_client(make_settings()) as client:
            events = self.stream_events(client, SIMPLE_MESSAGE)

        names = [name for name, _ in events]
        self.assertEqual(names[-1], "error")
        self.assertNotIn("done", names)
        self.assertEqual(events[-1][1]["detail"], GENERIC_CHAT_ERROR)

    def test_cancelled_stream_does_not_persist_history(self) -> None:
        FakeAnthropic.messages_api = FakeStreamingMessages(
            ["partial "], error_kind="cancel", error_at=0
        )
        with self.build_client(make_settings()) as client:
            try:
                with client.stream(
                    "POST",
                    "/api/chat/stream",
                    json={"message": SIMPLE_MESSAGE, "session_id": "cancelled-session"},
                ) as response:
                    "".join(response.iter_text())
            except Exception:
                pass  # cancellation may surface as a transport error; that's fine

            stored = session_store.get_session_store()._messages.values()
            roles = [msg.get("role") for history in stored for msg in history]
            self.assertNotIn("assistant", roles)

    def test_cancelled_stream_keeps_the_daily_unit(self) -> None:
        # The model call is billed once it starts. A refund on disconnect let
        # a caller read most of an answer, hang up, and never spend budget,
        # which made the global daily cap no ceiling at all.
        FakeAnthropic.messages_api = FakeStreamingMessages(
            ["partial "], error_kind="cancel", error_at=0
        )
        with self.build_client(make_settings()) as client:
            try:
                with client.stream(
                    "POST",
                    "/api/chat/stream",
                    json={"message": SIMPLE_MESSAGE, "session_id": "cancelled-session"},
                ) as response:
                    "".join(response.iter_text())
            except Exception:
                pass  # cancellation may surface as a transport error; that's fine

        today = date.today().isoformat()
        self.assertEqual(session_store._daily_conversation_count.get(today, 0), 1)


class TestNonStreamingContract(ChatStreamTestCase):
    def test_chat_sources_are_strings(self) -> None:
        FakeAnthropic.messages_api = FakeStreamingMessages(["Answer."])
        settings = make_settings(use_rag=True)
        with self.build_client(settings) as client:
            fake_pipeline = SimpleNamespace(
                search=lambda query, limit, score_threshold: [
                    {"text": "chunk", "title": "Scout AI: Assistant", "type": "project",
                     "score": 0.61, "timeframe": ""},
                ]
            )
            client.app.state.rag_pipeline = fake_pipeline
            response = client.post("/api/chat", json={"message": SIMPLE_MESSAGE})

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["used_rag"])
        self.assertEqual(data["sources"], ["Scout AI: Assistant"])
        for source in data["sources"]:
            self.assertIsInstance(source, str)

    def test_chat_reply_has_followups_stripped(self) -> None:
        FakeAnthropic.messages_api = FakeStreamingMessages(["Plain answer.\nFOLLOWUPS: x | y"])
        with self.build_client(make_settings()) as client:
            response = client.post("/api/chat", json={"message": SIMPLE_MESSAGE})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["reply"], "Plain answer.")


class TestPromptCaching(ChatStreamTestCase):
    """The system prompt and the static resume context are cache-marked
    blocks; retrieved context never is (it changes with every question)."""

    MARKER = {"type": "ephemeral"}

    def test_static_context_marks_both_blocks(self) -> None:
        FakeAnthropic.messages_api = FakeStreamingMessages(["Hi."])
        with self.build_client(make_settings()) as client:
            self.stream_events(client, SIMPLE_MESSAGE, "s1")
        system = FakeAnthropic.messages_api.stream_calls[0]["system"]
        self.assertEqual(len(system), 2)
        self.assertEqual(system[0]["text"], content.load_system_prompt())
        self.assertEqual(system[0]["cache_control"], self.MARKER)
        self.assertTrue(system[1]["text"].startswith("[RESUME DATA]\n"))
        self.assertEqual(system[1]["cache_control"], self.MARKER)

    def test_json_chat_sends_the_same_blocks(self) -> None:
        FakeAnthropic.messages_api = FakeStreamingMessages(["Hi."])
        with self.build_client(make_settings()) as client:
            self.stream_events(client, SIMPLE_MESSAGE, "s1")
            response = client.post(
                "/api/chat", json={"message": SIMPLE_MESSAGE, "session_id": "s2"}
            )
        self.assertEqual(response.status_code, 200)
        # SIMPLE_MESSAGE takes the no-model fast path, so each call is a
        # generation: the streamed one, then the JSON one.
        streamed, whole = FakeAnthropic.messages_api.stream_calls
        self.assertEqual(whole["system"], streamed["system"])

    def test_retrieved_context_is_not_cache_marked(self) -> None:
        class FakePipeline:
            def search(self, query, limit, score_threshold):
                return [{"title": "Parametric", "text": "Built Scout AI.", "score": 0.9}]

        system, used_rag, sources = chat_service.build_chat_context(
            "What did he build?", FakePipeline(), make_settings(use_rag=True)
        )
        self.assertTrue(used_rag)
        self.assertEqual([s["title"] for s in sources], ["Parametric"])
        self.assertEqual(system[0]["cache_control"], self.MARKER)
        self.assertTrue(system[1]["text"].startswith("[RETRIEVED CONTEXT]\n"))
        self.assertNotIn("cache_control", system[1])


class TestUsageCapture(ChatStreamTestCase):
    """Every generation records its token counts and a list-price estimate."""

    EXPECTED_USAGE = {
        "input_tokens": 120, "output_tokens": 40,
        "cache_read_input_tokens": 3900, "cache_creation_input_tokens": 0,
    }
    # "test-sonnet" at $2/$10 per MTok: (120 + 3900 * 0.1) * 2 + 40 * 10, per million.
    EXPECTED_SONNET_COST = 0.00142

    def logged_kwargs(self) -> dict:
        return chat_service.log_query.call_args.kwargs

    def test_stream_turn_records_usage_and_cost(self) -> None:
        FakeAnthropic.messages_api = FakeStreamingMessages(["Hi."])
        with self.build_client(make_settings()) as client:
            self.stream_events(client, SIMPLE_MESSAGE, "s1")
        kwargs = self.logged_kwargs()
        self.assertEqual(kwargs["usage"], self.EXPECTED_USAGE)
        self.assertEqual(kwargs["cost_usd"], self.EXPECTED_SONNET_COST)

    def test_json_turn_records_usage_and_cost(self) -> None:
        FakeAnthropic.messages_api = FakeStreamingMessages(["Hi."])
        with self.build_client(make_settings()) as client:
            response = client.post(
                "/api/chat", json={"message": SIMPLE_MESSAGE, "session_id": "s1"}
            )
        self.assertEqual(response.status_code, 200)
        kwargs = self.logged_kwargs()
        self.assertEqual(kwargs["usage"], self.EXPECTED_USAGE)
        self.assertEqual(kwargs["cost_usd"], self.EXPECTED_SONNET_COST)

    def test_response_without_usage_records_none(self) -> None:
        FakeAnthropic.messages_api = FakeStreamingMessages(["Hi."], usage=None)
        with self.build_client(make_settings()) as client:
            self.stream_events(client, SIMPLE_MESSAGE, "s1")
        kwargs = self.logged_kwargs()
        self.assertIsNone(kwargs["usage"])
        self.assertIsNone(kwargs["cost_usd"])

    def test_price_arithmetic_and_unknown_family(self) -> None:
        usage = {
            "input_tokens": 1000, "output_tokens": 100,
            "cache_read_input_tokens": 2000, "cache_creation_input_tokens": 400,
        }
        # Opus 4.8 at $5/$25: (1000 + 200 + 500) * 5 + 100 * 25, per million.
        self.assertEqual(llm.estimate_cost_usd("claude-opus-4-8", usage), 0.011)
        # Haiku 5.5 at $0.10/$0.50: 1700 * 0.1 + 100 * 0.5, per million.
        self.assertEqual(llm.estimate_cost_usd("claude-haiku-5-5", usage), 0.00022)
        # Opus 5.6 at $4/$20, cache reads $0.20: 1500 * 4 + 2000 * 0.2 + 100 * 20.
        self.assertEqual(llm.estimate_cost_usd("claude-opus-5-6", usage), 0.0084)
        self.assertIsNone(llm.estimate_cost_usd("gpt-5.6-luna", usage))


class TestRouterUnits(unittest.TestCase):
    def test_fast_path_rules(self) -> None:
        self.assertTrue(llm.is_fast_path_simple("Does Dakota know Python?"))
        self.assertFalse(llm.is_fast_path_simple("Python, SQL?"))  # comma
        self.assertFalse(llm.is_fast_path_simple("Python and SQL?"))  # " and "
        self.assertFalse(llm.is_fast_path_simple("What? Why?"))  # two questions
        self.assertFalse(llm.is_fast_path_simple("x" * 120))  # long

    def test_router_error_fails_safe_to_primary_model(self) -> None:
        settings = make_settings()
        client = SimpleNamespace(messages=FakeStreamingMessages([], router_raises=True))
        model, reason = asyncio.run(
            llm.route_model(COMPLEX_MESSAGE, client, settings)
        )
        self.assertEqual(model, "test-opus")
        self.assertEqual(reason, "router-error")

    def test_router_simple_label_routes_to_simple_model(self) -> None:
        settings = make_settings()
        client = SimpleNamespace(
            messages=FakeStreamingMessages([], router_label="simple")
        )
        model, reason = asyncio.run(
            llm.route_model(COMPLEX_MESSAGE, client, settings)
        )
        self.assertEqual(model, "test-sonnet")
        self.assertEqual(reason, "simple")


def typesafe_settings() -> Settings:
    return Settings(
        anthropic_api_key="test-anthropic-key",
        anthropic_model="test-opus",
        anthropic_max_tokens=256,
        environment="test",
        data_dir=DATA_DIR,
        anthropic_model_simple="test-sonnet",
        anthropic_router_model="test-router",
        typesafe_api_key="test-typesafe-key",
        typesafe_base_url="https://typesafe.test",
        admin_token="test-admin-token",
        use_rag=False,
    )


def typesafe_http(handler) -> httpx.AsyncClient:
    """httpx client whose transport is an in-process handler — no network."""
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def typesafe_answer(p_complex: float) -> dict:
    """A Jev Choice answer with the given probability for `complex`."""
    return {
        "model": "jev-latest",
        "answers": {
            "model_route": {
                "type": "choice",
                "choice": "complex" if p_complex >= 0.5 else "simple",
                "probabilities": {"simple": 1 - p_complex, "complex": p_complex},
                "confidence": abs(p_complex - 0.5) * 2,
            }
        },
    }


class TestTypeSafeRouter(unittest.TestCase):
    def route(self, handler) -> tuple[str, str]:
        client = SimpleNamespace(messages=FakeStreamingMessages([], router_raises=True))
        return asyncio.run(
            llm.route_model(
                COMPLEX_MESSAGE, client, typesafe_settings(), http=typesafe_http(handler)
            )
        )

    def test_sends_typed_choice_question_with_bearer_auth(self) -> None:
        seen: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return httpx.Response(200, json=typesafe_answer(0.9))

        model, reason = self.route(handler)

        self.assertEqual((model, reason), ("test-opus", "complex"))
        request = seen[0]
        self.assertEqual(str(request.url), "https://typesafe.test/v1/systemone")
        self.assertEqual(request.headers["authorization"], "Bearer test-typesafe-key")
        body = json.loads(request.content)
        self.assertEqual(body["state"], {"visitor_question": COMPLEX_MESSAGE})
        self.assertEqual(body["model"], "jev-latest")
        question = body["questions"]["model_route"]
        self.assertEqual(question["type"], "choice")
        self.assertEqual(set(question["criteria"]), {"simple", "complex"})
        self.assertIn("visitor_question", question["instructions"])

    def test_simple_routes_to_simple_model(self) -> None:
        model, reason = self.route(lambda _: httpx.Response(200, json=typesafe_answer(0.1)))
        self.assertEqual((model, reason), ("test-sonnet", "simple"))

    def test_uncertain_questions_default_to_simple_model(self) -> None:
        """Opus needs Jev to be clearly convinced; a 'complex' label at 0.6 is not enough."""
        model, reason = self.route(lambda _: httpx.Response(200, json=typesafe_answer(0.6)))
        self.assertEqual((model, reason), ("test-sonnet", "simple"))

    def test_threshold_is_inclusive(self) -> None:
        model, reason = self.route(lambda _: httpx.Response(200, json=typesafe_answer(0.7)))
        self.assertEqual((model, reason), ("test-opus", "complex"))

    def test_http_error_fails_safe_to_primary_model(self) -> None:
        model, reason = self.route(lambda _: httpx.Response(503, json={}))
        self.assertEqual((model, reason), ("test-opus", "router-error"))

    def test_missing_probabilities_fail_safe_to_primary_model(self) -> None:
        body = typesafe_answer(0.9)
        body["answers"]["model_route"]["probabilities"] = {"other": 1.0}
        model, reason = self.route(lambda _: httpx.Response(200, json=body))
        self.assertEqual((model, reason), ("test-opus", "router-error"))

    def test_short_messages_still_go_to_typesafe(self) -> None:
        """No rule-based fast path when Jev is configured: it judges every turn."""
        model, reason = asyncio.run(
            llm.route_model(
                SIMPLE_MESSAGE,
                None,
                typesafe_settings(),
                http=typesafe_http(lambda _: httpx.Response(200, json=typesafe_answer(0.1))),
            )
        )
        self.assertEqual((model, reason), ("test-sonnet", "simple"))

    def test_fast_path_still_spares_claude_classifier(self) -> None:
        client = SimpleNamespace(messages=FakeStreamingMessages([], router_raises=True))
        model, reason = asyncio.run(llm.route_model(SIMPLE_MESSAGE, client, make_settings()))
        self.assertEqual((model, reason), ("test-sonnet", "fast-path"))
        self.assertEqual(client.messages.create_calls, [])

    def test_claude_classifier_still_used_without_typesafe_key(self) -> None:
        settings = make_settings()
        self.assertEqual(settings.typesafe_api_key, "")
        client = SimpleNamespace(messages=FakeStreamingMessages([], router_label="simple"))
        model, reason = asyncio.run(llm.route_model(COMPLEX_MESSAGE, client, settings))
        self.assertEqual((model, reason), ("test-sonnet", "simple"))


class TestRouterLabel(unittest.TestCase):
    def test_labels_each_routing_source(self) -> None:
        self.assertEqual(llm.router_short_label("simple", typesafe_settings()), "Jev")
        self.assertEqual(llm.router_short_label("complex", make_settings()), "test-router")
        self.assertEqual(llm.router_short_label("fast-path", typesafe_settings()), "Rules")
        self.assertEqual(llm.router_short_label("router-error", typesafe_settings()), "Fallback")


class TestRequestParams(ChatStreamTestCase):
    """What every messages call sends: nothing a current model rejects."""

    def calls(self, settings) -> list[dict]:
        """The kwargs of one streamed chat, one JSON chat (with the Claude
        router) and one fit analysis."""
        FakeAnthropic.messages_api = FakeStreamingMessages(["Fine."])
        with self.build_client(settings) as client:
            self.stream_events(client, COMPLEX_MESSAGE, "s1")
            client.post("/api/chat", json={"message": COMPLEX_MESSAGE, "session_id": "s2"})
            client.post("/api/jd-match", json={"jd_text": "Requirements: SQL and Python."})
        api = FakeAnthropic.messages_api
        self.assertEqual((len(api.stream_calls), len(api.create_calls)), (3, 2))
        return api.stream_calls + api.create_calls

    def test_no_call_sets_a_sampling_param(self) -> None:
        # Opus 4.7 and later answer temperature, top_p and top_k with a 400.
        for call in self.calls(make_settings()):
            self.assertFalse({"temperature", "top_p", "top_k"} & set(call), call["model"])
            self.assertNotIn("output_config", call)

    def test_effort_goes_to_the_answers_and_not_to_the_router(self) -> None:
        # Haiku 4.5, the default router model, rejects the effort setting.
        settings = dataclasses.replace(make_settings(), anthropic_effort="low")
        for call in self.calls(settings):
            expected = None if call["model"] == "test-router" else {"effort": "low"}
            self.assertEqual(call.get("output_config"), expected, call["model"])

    def test_an_unknown_effort_falls_back_to_the_model_default(self) -> None:
        self.assertEqual(config._to_effort(" High "), "high")
        self.assertEqual(config._to_effort(None), "")
        with self.assertLogs("app.config", level="WARNING"):
            self.assertEqual(config._to_effort("hihg"), "")


class TestWholeAnswers(unittest.TestCase):
    """llm.complete_message, behind POST /api/chat and the MCP tools."""

    def test_the_timeout_applies_to_each_wait_and_not_to_the_answer(self) -> None:
        # A long answer used to outlast the timeout. The SDK then asked for it
        # again, up to three times, and each try was billed.
        requests: list[httpx.Request] = []
        events = [
            ("message_start", {"message": {
                "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-test",
                "content": [], "stop_reason": None, "stop_sequence": None,
                "usage": {"input_tokens": 5, "output_tokens": 1},
            }}),
            ("content_block_start", {"index": 0, "content_block": {"type": "text", "text": ""}}),
            *[("content_block_delta", {"index": 0, "delta": {"type": "text_delta", "text": "word "}})] * 6,
            ("content_block_stop", {"index": 0}),
            ("message_delta", {
                "delta": {"stop_reason": "end_turn", "stop_sequence": None}, "usage": {"output_tokens": 6},
            }),
            ("message_stop", {}),
        ]

        async def serve(reader, writer):
            head = await reader.readuntil(b"\r\n\r\n")
            requests.append(head)
            writer.write(b"HTTP/1.1 200 OK\r\ncontent-type: text/event-stream\r\nconnection: close\r\n\r\n")
            for name, data in events:
                writer.write(f"event: {name}\ndata: {json.dumps({'type': name, **data})}\n\n".encode())
                await writer.drain()
                await asyncio.sleep(0.1)
            writer.close()

        async def run():
            server = await asyncio.start_server(serve, "127.0.0.1", 0)
            port = server.sockets[0].getsockname()[1]
            async with server, AsyncAnthropic(
                api_key="test", base_url=f"http://127.0.0.1:{port}", timeout=0.5, max_retries=3,
                http_client=httpx.AsyncClient(trust_env=False),
            ) as client:
                return await llm.complete_message(
                    client, model="claude-test", max_tokens=50, messages=[{"role": "user", "content": "Hi"}],
                )

        message = asyncio.run(run())  # takes 1.1 s in all, over twice the timeout
        self.assertEqual(message.content[0].text, "word " * 6)
        self.assertEqual(len(requests), 1)


class TestRepliesCutShort(ChatStreamTestCase):
    """Out of tokens, or stopped by a safety classifier: a 200 response with
    part of a reply. The visitor sees it once; it is never cached."""

    STARTER = "What's Dakota's background?"

    def test_a_cut_reply_is_logged_and_not_cached_for_the_next_visitor(self) -> None:
        for stop_reason, cached in (("max_tokens", False), ("refusal", False), ("end_turn", True)):
            with self.subTest(stop_reason=stop_reason):
                chat_service.clear_starter_cache()
                api = FakeStreamingMessages(["Dakota is a"], router_label="Dakota is a")
                api.stop_reason = stop_reason
                FakeAnthropic.messages_api = api
                with self.build_client(make_settings()) as client:
                    if cached:
                        self.stream_events(client, self.STARTER, f"s-{stop_reason}")
                    else:
                        with self.assertLogs("app.llm", level="WARNING") as logs:
                            self.stream_events(client, self.STARTER, f"s-{stop_reason}")
                        self.assertIn(stop_reason, logs.output[0])
                        with self.assertLogs("app.llm", level="WARNING"):
                            client.post("/api/chat", json={
                                "message": self.STARTER, "session_id": f"j-{stop_reason}",
                            })
                self.assertEqual(bool(chat_service._starter_cache), cached)


class TestModelIdGuard(unittest.TestCase):
    def test_malformed_claude_ids_are_flagged(self) -> None:
        import dataclasses

        bad = dataclasses.replace(make_settings(), anthropic_model="Claude-Opus-4.8")
        with self.assertLogs("app.llm", level="ERROR") as captured:
            llm.warn_on_suspicious_model_ids(bad)
        self.assertTrue(any("ANTHROPIC_MODEL" in line for line in captured.output))

    def test_valid_and_non_claude_ids_pass_silently(self) -> None:
        import dataclasses

        ok = dataclasses.replace(
            make_settings(),
            anthropic_model="claude-opus-4-8",
            anthropic_model_simple="claude-sonnet-5",
            anthropic_router_model="claude-haiku-4-5-20251001",
        )
        with self.assertNoLogs("app.llm", level="ERROR"):
            llm.warn_on_suspicious_model_ids(ok)
        # Test fixtures like "test-opus" are not claude ids and must not warn.
        with self.assertNoLogs("app.llm", level="ERROR"):
            llm.warn_on_suspicious_model_ids(make_settings())


class TestModelsHealth(ChatStreamTestCase):
    def test_reports_ok_and_error_per_configured_model(self) -> None:
        class FakeModelsAPI:
            async def retrieve(self, model_id):
                if model_id == "test-sonnet":
                    raise AnthropicError("This model is not available to your organization")
                return SimpleNamespace(id=model_id)

        FakeAnthropic.messages_api = FakeStreamingMessages(["x"])
        FakeAnthropic.models_api = FakeModelsAPI()
        self.addCleanup(lambda: setattr(FakeAnthropic, "models_api", None))

        with self.build_client(make_settings()) as client:
            # Admin-gated: anonymous callers are rejected so the endpoint can't be
            # used to amplify upstream Anthropic calls or enumerate model config.
            unauth = client.get("/health/models")
            self.assertEqual(unauth.status_code, 401)

            response = client.get(
                "/health/models", headers={"X-Admin-Token": "test-admin-token"}
            )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["ANTHROPIC_MODEL"]["status"], "ok")
        self.assertEqual(data["ANTHROPIC_ROUTER_MODEL"]["status"], "ok")
        self.assertEqual(data["ANTHROPIC_MODEL_SIMPLE"]["status"], "error")
        self.assertIn("not available", data["ANTHROPIC_MODEL_SIMPLE"]["detail"])
        self.assertEqual(data["TYPESAFE_API_KEY"]["status"], "unset")

    def test_reports_typesafe_credential_check(self) -> None:
        class FakeModelsAPI:
            async def retrieve(self, model_id):
                return SimpleNamespace(id=model_id)

        FakeAnthropic.messages_api = FakeStreamingMessages(["x"])
        FakeAnthropic.models_api = FakeModelsAPI()
        self.addCleanup(lambda: setattr(FakeAnthropic, "models_api", None))
        seen: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return httpx.Response(401, json={"error": "invalid key"})

        with patch.object(health_route, "typesafe_http_client", lambda: typesafe_http(handler)):
            with self.build_client(typesafe_settings()) as client:
                response = client.get(
                    "/health/models", headers={"X-Admin-Token": "test-admin-token"}
                )

        self.assertEqual(response.status_code, 200)
        row = response.json()["TYPESAFE_API_KEY"]
        self.assertEqual(row["status"], "error")
        self.assertIn("401", row["detail"])
        self.assertEqual(str(seen[0].url), "https://typesafe.test/v1/models")


class TestFollowupsSplit(unittest.TestCase):
    def test_marker_line_is_split(self) -> None:
        reply, followups = chat_service.split_followups("Answer.\nFOLLOWUPS: a | b | c")
        self.assertEqual(reply, "Answer.")
        self.assertEqual(followups, ["a", "b", "c"])

    def test_no_marker_returns_reply_unchanged(self) -> None:
        reply, followups = chat_service.split_followups("Answer with no marker.")
        self.assertEqual(reply, "Answer with no marker.")
        self.assertEqual(followups, [])

    def test_followups_capped_at_three(self) -> None:
        _, followups = chat_service.split_followups("A.\nFOLLOWUPS: a | b | c | d | e")
        self.assertEqual(followups, ["a", "b", "c"])

    def test_marker_mid_text_is_not_split(self) -> None:
        text = "The FOLLOWUPS: feature emits chips.\nMore prose."
        reply, followups = chat_service.split_followups(text)
        self.assertEqual(reply, text)
        self.assertEqual(followups, [])


if __name__ == "__main__":
    unittest.main()
