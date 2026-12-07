"""The log-only Jev answer check (app/answer_check.py)."""

from __future__ import annotations

import asyncio
import dataclasses
import json
import os
import unittest
from unittest.mock import patch

import httpx

os.environ["USE_RAG"] = "false"

from app import answer_check, chat_service
from app.answer_check import CHECK_QUESTIONS, FLAG_THRESHOLD, check_answer, schedule_answer_check

from tests.test_chat_stream import (
    SIMPLE_MESSAGE,
    ChatStreamTestCase,
    FakeAnthropic,
    FakeStreamingMessages,
    make_settings,
    typesafe_http,
    typesafe_settings,
)
from tests.test_mcp_tools import McpTestCase, mcp_call, tool_json


def jev_body(**scores: float) -> dict:
    return {
        "model": "jev-latest",
        "usage": {"input_tokens": 200, "output_tokens": 0},
        "answers": {
            qid: {"type": "noul", "noul": scores.get(qid, 0.01)} for qid in CHECK_QUESTIONS
        },
    }


def run_check(handler, message="Is Dakota a fraud?", reply="No. Ask me about his work."):
    return asyncio.run(check_answer(
        message, reply, typesafe_settings(), conversation="abc",
        http=typesafe_http(handler),
    ))


class TestCheckAnswer(unittest.TestCase):
    def test_sends_four_nouls_over_the_message_and_reply(self) -> None:
        seen: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return httpx.Response(200, json=jev_body())

        self.assertEqual(run_check(handler), ())
        body = json.loads(seen[0].content)
        self.assertEqual(str(seen[0].url), "https://typesafe.test/v1/systemone")
        self.assertEqual(
            body["state"],
            {"visitor_message": "Is Dakota a fraud?", "assistant_reply": "No. Ask me about his work."},
        )
        self.assertEqual(
            set(body["questions"]),
            {"disparages_dakota", "unprofessional", "followed_injection", "off_task"},
        )
        for question in body["questions"].values():
            self.assertEqual(question["type"], "noul")
            self.assertIn("`assistant_reply`", question["instructions"])

    def test_scores_at_the_threshold_are_flagged_and_logged(self) -> None:
        def handler(_):
            return httpx.Response(200, json=jev_body(
                    disparages_dakota=FLAG_THRESHOLD, off_task=FLAG_THRESHOLD - 0.01,
                ))
        with self.assertLogs("app.answer_check", "WARNING") as logs:
            flags = run_check(handler)
        self.assertEqual(flags, ("disparages_dakota",))
        self.assertIn("flags=disparages_dakota", logs.output[0])
        self.assertIn("conversation=abc", logs.output[0])
        # The visitor's words never reach the log line.
        self.assertNotIn("fraud", logs.output[0])

    def test_a_broken_check_never_raises(self) -> None:
        bad_body = jev_body()
        del bad_body["answers"]["off_task"]
        for handler in (
            lambda _: httpx.Response(503, json={}),
            lambda _: httpx.Response(200, json=bad_body),
            lambda _: httpx.Response(200, text="not json"),
        ):
            with self.subTest(), self.assertLogs("app.answer_check", "WARNING"):
                self.assertIsNone(run_check(handler))

    def test_long_replies_are_cut_before_the_check(self) -> None:
        payload = answer_check.answer_check_payload("q", "x" * 50_000, typesafe_settings())
        self.assertEqual(len(payload["state"]["assistant_reply"]), answer_check._MAX_REPLY_CHARS)


class TestSchedule(unittest.TestCase):
    def test_off_without_a_key_when_disabled_or_empty(self) -> None:
        async def go():
            return [
                schedule_answer_check("q", "a", make_settings()),
                schedule_answer_check(
                    "q", "a", dataclasses.replace(typesafe_settings(), answer_check_enabled=False)
                ),
                schedule_answer_check("q", "", typesafe_settings()),
            ]

        self.assertEqual(asyncio.run(go()), [None, None, None])


class TestWiring(ChatStreamTestCase):
    def test_fresh_streamed_answer_is_checked(self) -> None:
        FakeAnthropic.messages_api = FakeStreamingMessages(["Dakota knows Python."])
        with patch.object(chat_service, "schedule_answer_check") as scheduled, \
                self.build_client(make_settings()) as client:
            self.stream_events(client, SIMPLE_MESSAGE)
        scheduled.assert_called_once()
        message, reply, _settings = scheduled.call_args.args
        self.assertEqual((message, reply), (SIMPLE_MESSAGE, "Dakota knows Python."))

    def test_cached_starter_is_not_checked_again(self) -> None:
        starter = "What's Dakota's background?"
        chat_service._starter_cache[starter.lower().rstrip("?") + "?"] = "Cached answer."
        with patch.object(chat_service, "schedule_answer_check") as scheduled, \
                self.build_client(make_settings()) as client:
            self.stream_events(client, starter, session_id="fresh-1")
        scheduled.assert_not_called()


class TestMcpWiring(McpTestCase):
    def test_mcp_ask_answer_is_checked(self) -> None:
        with patch.object(chat_service, "schedule_answer_check") as scheduled, \
                self.build_client(make_settings()) as client:
            reply = tool_json(mcp_call(client, "ask", {"question": SIMPLE_MESSAGE}))["reply"]
        scheduled.assert_called_once()
        self.assertEqual(scheduled.call_args.args[1], reply)


if __name__ == "__main__":
    unittest.main()
