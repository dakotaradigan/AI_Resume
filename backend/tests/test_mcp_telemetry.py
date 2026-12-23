"""Caller telemetry on /mcp server spans (app/mcp_telemetry.py).

Requests go through the whole app and the real MCP SDK, so a change in the
SDK's error messages, or in when FastAPI ends its span, fails here.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import unittest
from unittest.mock import patch

# Prevent importing app.main from initializing an external RAG connection.
os.environ["USE_RAG"] = "false"

from app import mcp_server, mcp_telemetry
from app.mcp_telemetry import MAX_CLIENT_TEXT_CHARS
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import SpanKind

from tests.test_mcp_tools import (
    CLIENT_INFO,
    MCP_HEADERS,
    REPLY,
    McpTestCase,
    new_protocol,
    tool_json,
)

EXPORTER = InMemorySpanExporter()
IP = "203.0.113.9"
QUESTION = "Does Dakota know Python?"
SESSION_ID = "live-session-id-1234"
USER_AGENT = "test-agent/1.0"
HASH_KEY = "caller-hash-key"
OWNER_TOKEN = "owner-token"
ASK = {"name": "ask", "arguments": {"question": QUESTION}}


def setUpModule() -> None:
    provider = trace.get_tracer_provider()
    if not isinstance(provider, TracerProvider):
        provider = TracerProvider()
        trace.set_tracer_provider(provider)
    provider.add_span_processor(SimpleSpanProcessor(EXPORTER))


class McpTelemetryTestCase(McpTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.settings = self.trusted(
            mcp_caller_hash_secret=HASH_KEY, mcp_owner_token=OWNER_TOKEN
        )

    def send(self, method: str = "tools/list", params: dict | None = None, *,
             http_method: str = "POST", headers: dict | None = None, **request):
        """One request, and the attributes of its server span."""
        if not request and http_method == "POST":
            request = {"json": {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}}
        all_headers = {
            **MCP_HEADERS,
            "X-Forwarded-For": IP,
            "User-Agent": USER_AGENT,
            "Mcp-Session-Id": SESSION_ID,
            **(headers or {}),
        }
        EXPORTER.clear()
        with self.build_client(self.settings) as client:
            response = client.request(http_method, "/mcp", headers=all_headers, **request)
        (span,) = [s for s in EXPORTER.get_finished_spans() if s.kind is SpanKind.SERVER]
        return response, dict(span.attributes)

    def initialize(self, client_info: dict, **kwargs):
        return self.send("initialize", {
            "protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": client_info,
        }, **kwargs)

    def ask(self, **kwargs):
        return self.send("tools/call", ASK, **kwargs)


class TestCallerAttributes(McpTelemetryTestCase):
    def assert_caller_recorded(self, attributes: dict) -> None:
        """What every request carries, and what none may."""
        self.assertEqual(attributes["user_agent.original"], USER_AGENT)
        expected = hmac.new(HASH_KEY.encode(), IP.encode(), hashlib.sha256).hexdigest()[:16]
        self.assertEqual(attributes["app.mcp.caller_hash"], expected)
        self.assertRegex(attributes["app.mcp.session_hash"], r"^[0-9a-f]{16}$")
        self.assertNotIn("app.mcp.error_reason", attributes)
        recorded = repr(attributes)
        for private in (IP, SESSION_ID, QUESTION, REPLY):
            self.assertNotIn(private, recorded)

    def test_initialize(self) -> None:
        response, attributes = self.initialize(CLIENT_INFO)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(attributes["mcp.method.name"], "initialize")
        self.assertEqual(attributes["app.mcp.client_name"], "test-client")
        self.assertEqual(attributes["app.mcp.client_version"], "9.9")
        self.assertNotIn("app.mcp.tool_name", attributes)
        self.assert_caller_recorded(attributes)

    def test_tools_list(self) -> None:
        response, attributes = self.send("tools/list")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(attributes["mcp.method.name"], "tools/list")
        self.assertNotIn("app.mcp.tool_name", attributes)
        self.assertNotIn("app.mcp.client_name", attributes)  # stateless: only on initialize
        self.assert_caller_recorded(attributes)

    def test_tools_call(self) -> None:
        response, attributes = self.ask()
        self.assertEqual(tool_json(response)["reply"], REPLY)
        self.assertEqual(attributes["mcp.method.name"], "tools/call")
        self.assertEqual(attributes["app.mcp.tool_name"], "ask")
        self.assert_caller_recorded(attributes)
        # A gen_ai.* attribute here would count each tool call twice in
        # Datadog LLM Observability.
        self.assertFalse([key for key in attributes if key.startswith("gen_ai.")])

    def test_a_new_protocol_client_is_named_on_its_tool_call(self) -> None:
        response, attributes = self.send(**new_protocol("tools/call", ASK))
        self.assertEqual(tool_json(response)["reply"], REPLY)
        self.assertEqual(attributes["app.mcp.client_name"], "test-client")
        self.assertEqual(attributes["app.mcp.client_version"], "9.9")
        self.assertEqual(attributes["app.mcp.tool_name"], "ask")
        self.assert_caller_recorded(attributes)
        # One tool span, under the request's: the SDK's own tracing is off.
        (tool,) = [s for s in EXPORTER.get_finished_spans()
                   if s.attributes.get("gen_ai.operation.name") == "execute_tool"]
        self.assertEqual(tool.name, "execute_tool ask")
        (server,) = [s for s in EXPORTER.get_finished_spans() if s.kind is SpanKind.SERVER]
        self.assertEqual(tool.parent.span_id, server.context.span_id)

    def test_client_text_is_cleaned_and_cut(self) -> None:
        _, attributes = self.initialize(
            {"name": "bad\x00\r\n\x1b[31m\u202ename", "version": "9" * 500},
            headers={"User-Agent": "a" * 500},
        )
        self.assertEqual(attributes["app.mcp.client_name"], "bad[31mname")
        self.assertEqual(attributes["app.mcp.client_version"], "9" * MAX_CLIENT_TEXT_CHARS)
        self.assertEqual(attributes["user_agent.original"], "a" * MAX_CLIENT_TEXT_CHARS)

    def test_client_info_of_the_wrong_type_is_left_out(self) -> None:
        for client_info in ("test-client", ["test-client"], {"name": {"nested": 1}, "version": 2}):
            with self.subTest(client_info=client_info):
                _, attributes = self.initialize(client_info)
                self.assertEqual(attributes["mcp.method.name"], "initialize")
                self.assertNotIn("app.mcp.client_name", attributes)
                self.assertNotIn("app.mcp.client_version", attributes)

    def test_a_question_in_the_wrong_field_is_not_recorded(self) -> None:
        _, attributes = self.send(QUESTION)
        self.assertEqual(attributes["mcp.method.name"], "_OTHER")
        _, attributes = self.send("tools/call", {"name": QUESTION, "arguments": {}})
        self.assertEqual(attributes["app.mcp.tool_name"], "_OTHER")
        self.assertNotIn(QUESTION, repr(attributes))


class TestOwnerAndCallerKeys(McpTelemetryTestCase):
    def test_only_the_right_token_marks_the_owner(self) -> None:
        _, attributes = self.send(headers={"X-Auth-Token": OWNER_TOKEN})
        self.assertIs(attributes["app.mcp.is_owner"], True)
        self.assertNotIn(OWNER_TOKEN, repr(attributes))
        for headers in ({}, {"X-Auth-Token": "wrong"}, {"X-Auth-Token": "é".encode("latin-1")}):
            with self.subTest(headers=headers):
                _, attributes = self.send(headers=headers)
                self.assertNotIn("app.mcp.is_owner", attributes)

    def test_unset_keys_leave_their_attributes_out(self) -> None:
        self.settings = self.trusted()
        response, attributes = self.send(headers={"X-Auth-Token": ""})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("app.mcp.is_owner", attributes)
        self.assertNotIn("app.mcp.caller_hash", attributes)

    def test_a_new_key_gives_the_same_caller_a_new_hash(self) -> None:
        _, before = self.send()
        self.settings = self.trusted(mcp_caller_hash_secret="next-month")
        _, after = self.send()
        self.assertNotEqual(before["app.mcp.caller_hash"], after["app.mcp.caller_hash"])


class TestErrorReasons(McpTelemetryTestCase):
    def assert_reason(self, status: int, reason: str, **kwargs) -> dict:
        response, attributes = self.send(**kwargs)
        self.assertEqual(response.status_code, status)
        self.assertEqual(attributes["app.mcp.error_reason"], reason)
        self.assertNotIn(QUESTION, repr(attributes))
        return attributes

    def test_every_4xx_gets_its_reason(self) -> None:
        json_type = {"Content-Type": "application/json"}
        mismatch = new_protocol("tools/call", ASK)
        mismatch["headers"]["Mcp-Name"] = "get_resume"
        cases = {
            "invalid_json": (400, {"content": f'{{"question": "{QUESTION}"', "headers": json_type}),
            "invalid_jsonrpc": (400, {"json": {"question": QUESTION}}),
            "invalid_params": (400, {"headers": {"MCP-Protocol-Version": "2026-07-28"}}),
            "header_mismatch": (400, mismatch),
            "unsupported_protocol_version": (400, new_protocol("tools/list", version="2099-01-01")),
            "method_not_found": (404, new_protocol("nope")),
            "not_acceptable": (406, {"headers": {"Accept": "application/json"}}),
            "unsupported_media_type": (400, {"content": "hi", "headers": {"Content-Type": "text/plain"}}),
            "body_too_large": (413, {"json": {"question": "x" * 500_000}}),
            "method_not_allowed": (405, {"http_method": "DELETE"}),
        }
        for reason, (status, request) in cases.items():
            with self.subTest(reason=reason):
                self.assert_reason(status, reason, **request)

    def test_a_foreign_origin(self) -> None:
        self.settings = self.trusted(environment="production")
        self.assert_reason(403, "origin_not_allowed", headers={"Origin": "https://evil.example"})

    def test_a_refused_client_is_still_named(self) -> None:
        # The next protocol version will show up here first.
        attributes = self.assert_reason(
            400, "unsupported_protocol_version",
            **new_protocol("server/discover", version="2099-01-01"),
        )
        self.assertEqual(attributes["mcp.method.name"], "server/discover")
        self.assertEqual(attributes["app.mcp.client_name"], "test-client")

    def test_a_caller_that_hangs_up(self) -> None:
        # The SDK cancels a new-protocol tool call when its caller hangs up.
        async def never_answers(*_args, **_kwargs):
            await asyncio.Event().wait()

        request = new_protocol("tools/call", ASK)
        incoming = [
            {"type": "http.request", "body": json.dumps(request["json"]).encode()},
            {"type": "http.disconnect"},
        ]

        async def receive() -> dict:
            return incoming.pop(0) if len(incoming) > 1 else incoming[0]

        async def send(_message: dict) -> None:
            pass

        headers = {**request["headers"], "Content-Type": "application/json"}
        scope = {
            "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
            "method": "POST", "scheme": "http", "path": "/mcp", "raw_path": b"/mcp",
            "query_string": b"", "root_path": "", "client": (IP, 1), "server": ("testserver", 80),
            "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
        }
        EXPORTER.clear()
        with (
            patch.object(mcp_server, "run_json_chat_turn", never_answers),
            self.build_client(self.settings) as client,
        ):
            client.portal.call(client.app, scope, receive, send)
        spans = {span.name: span.attributes for span in EXPORTER.get_finished_spans()}
        self.assertEqual(spans["POST /mcp"]["app.mcp.error_reason"], "client_disconnected")
        self.assertEqual(spans["execute_tool ask"]["error.type"], "cancelled")


class TestSideChannel(McpTelemetryTestCase):
    def test_a_telemetry_error_never_breaks_a_tool_call(self) -> None:
        with (
            patch.object(mcp_telemetry, "_record_request", side_effect=RuntimeError("bug")),
            self.assertLogs(mcp_telemetry.logger, "WARNING"),
        ):
            response, attributes = self.ask()
        self.assertEqual(tool_json(response)["reply"], REPLY)
        self.assertNotIn("mcp.method.name", attributes)


if __name__ == "__main__":
    unittest.main()
