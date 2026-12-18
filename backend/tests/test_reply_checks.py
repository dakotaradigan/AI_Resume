"""Live evals: the reply checks (app/reply_checks.py) and the verdicts they
leave on the turn's trace (app/telemetry.py, record_reply_checks)."""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

os.environ["USE_RAG"] = "false"

from app import telemetry
from app.reply_checks import (
    CHECKS_BY_KIND,
    followups_no_false_framing,
    followups_shape,
    no_ai_cliches,
    no_followups_line,
    no_prose_followup,
    run_reply_checks,
    word_cap,
)
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

EXPORTER = InMemorySpanExporter()
GOOD = "Dakota has six years in product management and builds AI tools in Python."


def setUpModule() -> None:
    provider = trace.get_tracer_provider()
    if not isinstance(provider, TracerProvider):
        provider = TracerProvider()
        trace.set_tracer_provider(provider)
    provider.add_span_processor(SimpleSpanProcessor(EXPORTER))


class ChecksTest(unittest.TestCase):
    def test_followups_line(self) -> None:
        self.assertTrue(no_followups_line(GOOD).passed)
        self.assertFalse(no_followups_line(GOOD + "\nFOLLOWUPS: a | b").passed)

    def test_word_cap(self) -> None:
        self.assertTrue(word_cap(GOOD).passed)
        self.assertFalse(word_cap("word " * 221).passed)
        self.assertFalse(word_cap(GOOD, max_words=3).passed)

    def test_prose_followup_only_a_closing_offer_question(self) -> None:
        self.assertFalse(no_prose_followup(GOOD + " Want me to share his projects?").passed)
        self.assertTrue(no_prose_followup(GOOD + " Happy to dig into his projects.").passed)
        self.assertTrue(no_prose_followup("Want me to? " + GOOD).passed)

    def test_cliches(self) -> None:
        self.assertTrue(no_ai_cliches(GOOD).passed)
        result = no_ai_cliches("Yep, he is not just a PM.")
        self.assertFalse(result.passed)
        self.assertIn("Yep", result.reason)
        self.assertIn("not just X", result.reason)

    def test_fit_analysis_skips_the_word_cap(self) -> None:
        long_report = "Strong match. " * 200
        self.assertNotIn("word_cap", run_reply_checks(long_report, "fit_analysis"))
        self.assertFalse(run_reply_checks(long_report, "chat")["word_cap"].passed)

    def test_unknown_kind_runs_nothing(self) -> None:
        self.assertEqual(run_reply_checks(GOOD, "mystery"), {})
        self.assertEqual(set(CHECKS_BY_KIND), {"chat", "fit_analysis"})


GOOD_CHIPS = ["What AI systems has Dakota built?", "How did he become a PM?",
              "What does Applied AI Strategy involve?"]


class FollowupChecksTest(unittest.TestCase):
    def test_shape(self) -> None:
        self.assertTrue(followups_shape(GOOD_CHIPS).passed)
        self.assertFalse(followups_shape(GOOD_CHIPS[:2]).passed)
        self.assertFalse(followups_shape([]).passed)
        self.assertFalse(followups_shape(GOOD_CHIPS[:2] + ["x" * 81]).passed)
        self.assertFalse(followups_shape(GOOD_CHIPS[:2] + [GOOD_CHIPS[0].upper()]).passed)

    def test_ops_to_ai_is_a_false_framing(self) -> None:
        # A chip that skips his product management years.
        bad = GOOD_CHIPS[:2] + ["How did Dakota move from ops to AI?"]
        result = followups_no_false_framing(bad)
        self.assertFalse(result.passed)
        self.assertIn("ops to AI", result.reason)
        self.assertFalse(followups_no_false_framing(["How did he go from operations into applied AI?"]).passed)

    def test_real_steps_are_fine(self) -> None:
        ok = ["How did he go from client service to product?", "What did he do in account onboarding?",
              "How did he go from PM to AI?", "How does he work with ops teams?"]
        self.assertTrue(followups_no_false_framing(ok).passed)

    def test_putting_him_in_ops_is_a_false_framing(self) -> None:
        # He never worked in operations: his first stage was client service and onboarding.
        for chip in ["What did he do in operations?", "What was his path from ops to product?"]:
            self.assertFalse(followups_no_false_framing([chip]).passed, chip)


class SpanVerdictsTest(unittest.TestCase):
    def setUp(self) -> None:
        EXPORTER.clear()

    def _finished_root(self, kind: str, reply: str):
        span = telemetry.start_workflow_span(kind, "Does Dakota know Python?")
        telemetry.record_workflow_output(span, reply)
        span.end()
        (root,) = [s for s in EXPORTER.get_finished_spans() if s.name.startswith("invoke_workflow")]
        return root

    def test_passing_reply_is_tagged(self) -> None:
        attrs = self._finished_root("chat", GOOD).attributes
        self.assertEqual(attrs["app.eval.no_ai_cliches"], "pass")
        self.assertEqual(attrs["app.eval.word_cap"], "pass")
        self.assertTrue(attrs["app.eval.passed_all"])
        self.assertEqual(tuple(attrs["app.eval.failed"]), ())

    def test_failing_reply_names_the_failed_checks(self) -> None:
        attrs = self._finished_root("chat", "Yep. " + GOOD + " Want me to say more?").attributes
        self.assertEqual(attrs["app.eval.no_ai_cliches"], "fail")
        self.assertFalse(attrs["app.eval.passed_all"])
        self.assertEqual(set(attrs["app.eval.failed"]), {"no_ai_cliches", "no_prose_followup"})

    def test_chat_chips_are_graded_when_given(self) -> None:
        span = telemetry.start_workflow_span("chat", "What's his background?")
        telemetry.record_workflow_output(span, GOOD, GOOD_CHIPS[:2] + ["How did he move from ops to AI?"])
        span.end()
        (root,) = [s for s in EXPORTER.get_finished_spans() if s.name.startswith("invoke_workflow")]
        attrs = root.attributes
        self.assertEqual(attrs["app.eval.followups_shape"], "pass")
        self.assertEqual(attrs["app.eval.followups_no_false_framing"], "fail")
        self.assertEqual(tuple(attrs["app.eval.failed"]), ("followups_no_false_framing",))

    def test_no_chips_given_means_no_chip_checks(self) -> None:
        attrs = self._finished_root("chat", GOOD).attributes
        self.assertNotIn("app.eval.followups_shape", attrs)

    def test_verdicts_hold_no_visitor_text(self) -> None:
        attrs = self._finished_root("chat", GOOD).attributes
        for key, value in attrs.items():
            if key.startswith("app.eval."):
                self.assertNotIn("Python?", str(value))

    def test_no_submission_unless_enabled(self) -> None:
        with patch.object(telemetry, "_submit_evals") as submit:
            self._finished_root("chat", GOOD)
        submit.assert_not_called()


class EvalSubmissionTest(unittest.TestCase):
    def setUp(self) -> None:
        EXPORTER.clear()

    def test_metrics_join_on_the_live_span_ids(self) -> None:
        span = telemetry.start_workflow_span("chat", "q")
        results = run_reply_checks("Yep. " + GOOD, "chat")
        metrics = telemetry._eval_metrics(span, results)
        span.end()
        ctx = span.get_span_context()
        self.assertEqual(len(metrics), 4)
        by_label = {m["label"]: m for m in metrics}
        cliche = by_label["check_no_ai_cliches"]
        self.assertEqual(cliche["categorical_value"], "fail")
        self.assertEqual(cliche["ml_app"], "resume-assistant")
        self.assertEqual(cliche["join_on"]["span"], {
            "span_id": str(ctx.span_id), "trace_id": str(ctx.trace_id),
        })
        self.assertIn("run:live", cliche["tags"])

    def test_enabled_submission_posts_in_the_background(self) -> None:
        sent = []

        class InlineExecutor:
            def submit(self, fn, *args):
                fn(*args)

        class Resp:
            status_code = 202

        def fake_post(url, headers, json, timeout):
            sent.append((url, headers, json))
            return Resp()

        with patch.object(telemetry, "_evals_url", "https://api.example/eval-metric"), \
             patch.object(telemetry, "_evals_api_key", "test-key"), \
             patch.object(telemetry, "_evals_executor", InlineExecutor()), \
             patch("httpx.post", fake_post):
            span = telemetry.start_workflow_span("fit_analysis", "q")
            telemetry.record_workflow_output(span, GOOD)
            span.end()

        (url, headers, body) = sent[0]
        self.assertEqual(url, "https://api.example/eval-metric")
        self.assertEqual(headers["DD-API-KEY"], "test-key")
        labels = {m["label"] for m in body["data"]["attributes"]["metrics"]}
        self.assertEqual(labels, {"check_no_followups_line", "check_no_prose_followup",
                                  "check_no_ai_cliches"})
        # The POST itself must not show up as a trace of its own.
        self.assertFalse([s for s in EXPORTER.get_finished_spans() if "POST" in s.name])

    def test_a_failed_post_never_raises(self) -> None:
        def boom(*args, **kwargs):
            raise ConnectionError("down")

        with patch.object(telemetry, "_evals_url", "https://api.example/eval-metric"), \
             patch("httpx.post", boom), self.assertLogs("app.telemetry", "WARNING"):
            telemetry._post_evals([{"label": "check_x"}])


if __name__ == "__main__":
    unittest.main()
