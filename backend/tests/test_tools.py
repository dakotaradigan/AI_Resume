"""The calculate_experience tool (app/tools.py) and the tool-use loop.

Three layers:
- the tool as a pure function (dates in, months out),
- run_tool's input checks (a bad call is an error result, never a crash),
- a streamed chat turn where the fake model calls the tool, then answers,
  checked through the SSE events, the requests sent, and the span tree.
"""

from __future__ import annotations

import json
import os
import unittest
from datetime import date
from types import SimpleNamespace

# Prevent importing app.main from initializing an external RAG connection.
os.environ["USE_RAG"] = "false"

from app import tools
from app.tools import EXPERIENCE_TOOL_NAME, add_usage, calculate_experience, run_tool
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from tests.test_chat_stream import (
    FAKE_USAGE,
    ChatStreamTestCase,
    FakeAnthropic,
    FakeStreamContext,
    FakeStreamingMessages,
    WholeMessage,
    make_settings,
)

EXPORTER = InMemorySpanExporter()
TODAY = date(2026, 12, 5)

RESUME = {
    "experience": [
        {"company": "Acme Corp", "role": "Senior PM", "duration": "Jan 2025 - Present"},
        {"company": "Acme Corp", "role": "PM", "duration": "Jan 2023 - Jan 2025"},
        {"company": "Globex", "role": "Analyst", "duration": "Jun 2020 - Jan 2023"},
    ]
}


def setUpModule() -> None:
    provider = trace.get_tracer_provider()
    if not isinstance(provider, TracerProvider):
        provider = TracerProvider()
        trace.set_tracer_provider(provider)
    provider.add_span_processor(SimpleSpanProcessor(EXPORTER))


class TestCalculateExperience(unittest.TestCase):
    def test_total_runs_from_the_first_start_to_today(self) -> None:
        result = calculate_experience(RESUME, today=TODAY)
        # Jun 2020 -> Dec 2026 is 78 months. Back-to-back roles share a
        # boundary month, which must not be counted twice.
        self.assertEqual(result["total_months"], 78)
        self.assertEqual(result["total_years"], 6.5)
        self.assertEqual(result["years_and_months"], "6 years, 6 months")
        self.assertEqual(result["as_of"], "2026-12-05")

    def test_each_role_has_its_own_length(self) -> None:
        roles = calculate_experience(RESUME, today=TODAY)["roles"]
        self.assertEqual([r["months"] for r in roles], [23, 24, 31])
        self.assertEqual(roles[0]["end"], "Present")

    def test_company_filter_is_case_insensitive_and_partial(self) -> None:
        result = calculate_experience(RESUME, company="acme", today=TODAY)
        self.assertEqual(result["total_months"], 47)  # Jan 2023 -> Dec 2026
        self.assertEqual({r["company"] for r in result["roles"]}, {"Acme Corp"})

    def test_overlapping_roles_count_once(self) -> None:
        resume = {"experience": [
            {"company": "A", "role": "x", "duration": "Jan 2020 - Jan 2022"},
            {"company": "B", "role": "y", "duration": "Jan 2021 - Jan 2023"},
        ]}
        self.assertEqual(calculate_experience(resume, today=TODAY)["total_months"], 36)

    def test_an_unknown_company_lists_the_known_ones(self) -> None:
        with self.assertRaises(ValueError) as caught:
            calculate_experience(RESUME, company="Initech", today=TODAY)
        self.assertIn("Acme Corp", str(caught.exception))

    def test_role_filter_counts_only_matching_titles(self) -> None:
        result = calculate_experience(RESUME, role="pm", today=TODAY)
        self.assertEqual(result["total_months"], 47)  # Jan 2023 -> Dec 2026
        self.assertEqual({r["role"] for r in result["roles"]}, {"Senior PM", "PM"})

    def test_internships_are_listed_but_not_counted(self) -> None:
        resume = {"experience": [
            {"company": "A", "role": "Associate", "duration": "Aug 2016 - Jun 2017"},
            {"company": "A", "role": "Summer Internship", "duration": "Jun 2016 - Aug 2016",
             "type": "Internship"},
        ]}
        result = calculate_experience(resume, today=TODAY)
        self.assertEqual(result["total_months"], 10)
        self.assertEqual([r["counted"] for r in result["roles"]], [True, False])

    def test_the_real_resume_parses(self) -> None:
        # Guards the date format: a new resume entry in another format
        # would break the tool, so this test runs over data/resume.json.
        from app.content import load_resume_json_public

        result = calculate_experience(load_resume_json_public(), today=TODAY)
        self.assertGreater(result["total_months"], 0)


class TestRunTool(unittest.TestCase):
    def test_a_good_call_returns_json(self) -> None:
        text, is_error = run_tool(EXPERIENCE_TOOL_NAME, {}, today=TODAY)
        self.assertFalse(is_error)
        self.assertIn("total_months", json.loads(text))

    def test_bad_calls_become_error_results_not_exceptions(self) -> None:
        cases = {
            "unknown tool": ("delete_everything", {}),
            "extra field": (EXPERIENCE_TOOL_NAME, {"company": "x", "sql": "drop"}),
            "wrong role type": (EXPERIENCE_TOOL_NAME, {"role": 7}),
            "wrong type": (EXPERIENCE_TOOL_NAME, {"company": 42}),
            "not a dict": (EXPERIENCE_TOOL_NAME, "Parametric"),
            "no match": (EXPERIENCE_TOOL_NAME, {"company": "Initech"}),
        }
        for label, (name, tool_input) in cases.items():
            with self.subTest(label):
                _, is_error = run_tool(name, tool_input, today=TODAY)
                self.assertTrue(is_error)

    def test_usage_is_summed_across_rounds(self) -> None:
        first = {"input_tokens": 10, "output_tokens": 5}
        self.assertEqual(add_usage(None, None), None)
        self.assertEqual(add_usage(add_usage(None, first), first), {"input_tokens": 20, "output_tokens": 10})


# --- A streamed turn where the model calls the tool --------------------------


class ScriptedStream(FakeStreamContext):
    """One response from a script: text chunks plus an optional tool call."""

    def __init__(self, chunks: list[str], tool_call: SimpleNamespace | None):
        super().__init__(chunks, None, 0, FAKE_USAGE)
        self._tool_call = tool_call

    async def get_final_message(self) -> SimpleNamespace:
        message = await super().get_final_message()
        if self._tool_call is not None:
            message.content = [*([] if not self._chunks else message.content), self._tool_call]
            message.stop_reason = "tool_use"
        else:
            message.stop_reason = "end_turn"
        return message


class ToolCallingMessages(FakeStreamingMessages):
    """First request: call the tool. Every later request: answer."""

    TOOL_CALL = SimpleNamespace(
        type="tool_use", id="toolu_test_1", name=EXPERIENCE_TOOL_NAME,
        input={"company": "Parametric"},
    )

    def stream(self, **kwargs) -> ScriptedStream:
        self.stream_calls.append(kwargs)
        if len(self.stream_calls) == 1:
            return ScriptedStream([], self.TOOL_CALL)
        return ScriptedStream(["Dakota has ", "years at Parametric."], None)


class TestToolLoop(ChatStreamTestCase):
    QUESTION = "How long has Dakota been at Parametric?"

    def setUp(self) -> None:
        super().setUp()
        EXPORTER.clear()
        FakeAnthropic.messages_api = ToolCallingMessages([])

    def run_turn(self) -> list[tuple[str, dict]]:
        with self.build_client(make_settings()) as client:
            return self.stream_events(client, self.QUESTION)

    def test_the_answer_comes_after_the_tool_result(self) -> None:
        events = self.run_turn()
        done = events[-1][1]
        self.assertEqual(events[-1][0], "done")
        self.assertEqual(done["reply"], "Dakota has years at Parametric.")

        calls = FakeAnthropic.messages_api.stream_calls
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0]["tools"], tools.TOOLS)
        # The second request carries the tool call and its result, paired by id.
        assistant, user = calls[1]["messages"][-2:]
        self.assertEqual(assistant["role"], "assistant")
        result = user["content"][0]
        self.assertEqual(result["type"], "tool_result")
        self.assertEqual(result["tool_use_id"], "toolu_test_1")
        self.assertFalse(result["is_error"])
        self.assertIn("Parametric", result["content"])

    def test_the_last_round_forbids_more_tool_calls(self) -> None:
        # A model that calls the tool every time still ends in an answer.
        class AlwaysCallsTool(ToolCallingMessages):
            def stream(self, **kwargs):
                self.stream_calls.append(kwargs)
                if kwargs.get("tool_choice") == {"type": "none"}:
                    return ScriptedStream(["Final answer."], None)
                return ScriptedStream([], self.TOOL_CALL)

        FakeAnthropic.messages_api = AlwaysCallsTool([])
        events = self.run_turn()
        calls = FakeAnthropic.messages_api.stream_calls
        self.assertEqual(len(calls), tools.MAX_TOOL_ROUNDS + 1)
        self.assertEqual(events[-1][1]["reply"], "Final answer.")

    def test_the_tool_is_a_span_under_the_turn(self) -> None:
        self.run_turn()
        spans = EXPORTER.get_finished_spans()
        root = next(s for s in spans if s.name == "invoke_workflow resume-assistant")
        tool = next(s for s in spans if s.name == f"execute_tool {EXPERIENCE_TOOL_NAME}")
        chats = [s for s in spans if s.name.startswith("chat ")]
        self.assertEqual(tool.parent.span_id, root.context.span_id)
        self.assertEqual(tool.attributes["gen_ai.tool.name"], EXPERIENCE_TOOL_NAME)
        self.assertEqual(tool.attributes["gen_ai.tool.call.id"], "toolu_test_1")
        # One chat span per request: before the tool, and after it.
        self.assertEqual(len(chats), 2)
        self.assertTrue(all(c.parent.span_id == root.context.span_id for c in chats))

    def test_tokens_from_both_requests_are_logged(self) -> None:
        from app import chat_service

        self.run_turn()
        usage = chat_service.log_query.call_args.kwargs["usage"]
        self.assertEqual(usage["input_tokens"], 2 * FAKE_USAGE.input_tokens)
        self.assertEqual(usage["output_tokens"], 2 * FAKE_USAGE.output_tokens)

    def test_the_json_route_runs_the_same_loop(self) -> None:
        # POST /api/chat and the MCP ask tool share create_with_tools.
        class ToolCallingWhole(ToolCallingMessages):
            def stream(self, **kwargs) -> WholeMessage:
                return WholeMessage(self.reply(**kwargs))

            async def reply(self, **kwargs):
                self.stream_calls.append(kwargs)
                if len(self.stream_calls) == 1:
                    return SimpleNamespace(
                        content=[self.TOOL_CALL], stop_reason="tool_use", usage=FAKE_USAGE
                    )
                return SimpleNamespace(
                    content=[SimpleNamespace(type="text", text="About four years.")],
                    stop_reason="end_turn", usage=FAKE_USAGE,
                )

        FakeAnthropic.messages_api = ToolCallingWhole([])
        with self.build_client(make_settings()) as client:
            response = client.post("/api/chat", json={"message": self.QUESTION})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["reply"], "About four years.")
        calls = FakeAnthropic.messages_api.stream_calls
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[1]["messages"][-1]["content"][0]["tool_use_id"], "toolu_test_1")


if __name__ == "__main__":
    unittest.main()
