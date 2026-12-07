"""POST /api/stop-event: the browser reports a press of the Stop button.

Spans are collected in memory, as in test_telemetry.
"""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

# Prevent importing app.main from initializing an external RAG connection.
os.environ["USE_RAG"] = "false"

from app import main as app_main
from app import session_store
from fastapi.testclient import TestClient
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from tests.test_security import make_settings

EXPORTER = InMemorySpanExporter()

VALID = {
    "session_id": "visitor-session-123",
    "kind": "chat",
    "phase": "streaming",
    "chars_shown": 120,
    "chars_received": 400,
    "elapsed_ms": 5300,
}


def setUpModule() -> None:
    provider = trace.get_tracer_provider()
    if not isinstance(provider, TracerProvider):
        provider = TracerProvider()
        trace.set_tracer_provider(provider)
    provider.add_span_processor(SimpleSpanProcessor(EXPORTER))


class StopEventTest(unittest.TestCase):
    def setUp(self) -> None:
        session_store.reset_session_store()
        EXPORTER.clear()
        self.settings = make_settings()

    def tearDown(self) -> None:
        session_store.reset_session_store()

    def client(self) -> TestClient:
        with (
            patch.object(app_main, "get_settings", return_value=self.settings),
            patch.object(app_main, "initialize_rag", return_value=None),
        ):
            return TestClient(app_main.build_app())

    def stop_spans(self) -> list:
        return [s for s in EXPORTER.get_finished_spans() if s.name == "visitor_stop"]

    def test_records_a_span_with_counts_and_a_hashed_session(self) -> None:
        with self.client() as client:
            response = client.post("/api/stop-event", json=VALID)
        self.assertEqual(response.status_code, 204)

        (span,) = self.stop_spans()
        attrs = dict(span.attributes)
        self.assertEqual(attrs["app.stop.kind"], "chat")
        self.assertEqual(attrs["app.stop.phase"], "streaming")
        self.assertEqual(attrs["app.stop.chars_shown"], 120)
        self.assertEqual(attrs["app.stop.chars_received"], 400)
        self.assertEqual(attrs["app.stop.elapsed_ms"], 5300)
        self.assertEqual(attrs["app.stop.shown_ratio"], 0.3)
        # Grouped with the conversation, but the live session id never leaves.
        self.assertIn("gen_ai.conversation.id", attrs)
        self.assertNotEqual(attrs["gen_ai.conversation.id"], VALID["session_id"])
        self.assertNotIn(VALID["session_id"], str(attrs))

    def test_stop_before_any_text_has_no_ratio(self) -> None:
        body = {**VALID, "phase": "before_text", "chars_shown": 0, "chars_received": 0}
        with self.client() as client:
            self.assertEqual(client.post("/api/stop-event", json=body).status_code, 204)
        (span,) = self.stop_spans()
        self.assertNotIn("app.stop.shown_ratio", span.attributes)

    def test_rejects_unknown_values_and_extra_text(self) -> None:
        bad_bodies = [
            {**VALID, "kind": "essay"},
            {**VALID, "phase": "later"},
            {**VALID, "chars_shown": -1},
            {**VALID, "elapsed_ms": 10**9},
            {key: value for key, value in VALID.items() if key != "session_id"},
        ]
        with self.client() as client:
            for body in bad_bodies:
                with self.subTest(body=body):
                    self.assertEqual(client.post("/api/stop-event", json=body).status_code, 422)
        self.assertEqual(self.stop_spans(), [])

    def test_rate_limited(self) -> None:
        with self.client() as client:
            codes = [client.post("/api/stop-event", json=VALID).status_code for _ in range(21)]
        self.assertEqual(codes[:20], [204] * 20)
        self.assertEqual(codes[20], 429)


if __name__ == "__main__":
    unittest.main()
