"""Offline tests for judge_datadog_traces.py (no network, no API keys).

Run from the repo root:
    ./venv/bin/python -m unittest evals/scripts/test_judge_datadog_traces.py

The span below is synthetic, shaped like what the Datadog Export API returns
for this app's root `invoke_workflow` span.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import judge_datadog_traces as jdt  # noqa: E402

OTEL_HEX = "80eeb65abbbfd059486012553bf899df"


def make_span(**overrides):
    span = {
        "span_id": "7473855107861368815",
        "trace_id": "c0993da799e6588ca623b1bf4e85dcaa",
        "parent_id": "undefined",
        "status": "ok",
        "start_ns": 1796444821929,
        "input": {"value": "Where is Dakota based?"},
        "output": {"value": "Seattle, WA."},
        "tags": ["app.turn.kind:chat", f"otel.trace_id:{OTEL_HEX}", "env:production"],
    }
    span.update(overrides)
    return span


JUDGES = [{"name": "conciseness", "needs_source_data": False}]


class SpanToCaseTests(unittest.TestCase):
    def test_maps_question_reply_and_ids(self):
        case = jdt.span_to_case(make_span())
        self.assertEqual(case["query"], "Where is Dakota based?")
        self.assertEqual(case["response"], "Seattle, WA.")
        self.assertEqual(case["turn_kind"], "chat")
        self.assertIsNone(case["category"])

    def test_trace_id_is_otel_id_in_decimal(self):
        case = jdt.span_to_case(make_span())
        self.assertEqual(case["trace_id"], str(int(OTEL_HEX, 16)))

    def test_skips_span_without_text(self):
        self.assertIsNone(jdt.span_to_case(make_span(output={})))

    def test_skips_failed_turn(self):
        self.assertIsNone(jdt.span_to_case(make_span(status="error")))


class SelectCasesTests(unittest.TestCase):
    def test_skips_fit_analysis_and_already_judged(self):
        chat = jdt.span_to_case(make_span())
        fit = jdt.span_to_case(make_span(tags=["app.turn.kind:fit_analysis",
                                               f"otel.trace_id:{OTEL_HEX}"]))
        done = jdt.span_to_case(make_span(evaluation={"judge_conciseness": {}}))
        self.assertEqual(jdt.select_cases([chat, fit, done], JUDGES, 10), [chat])

    def test_respects_limit(self):
        cases = [jdt.span_to_case(make_span()) for _ in range(5)]
        self.assertEqual(len(jdt.select_cases(cases, JUDGES, 2)), 2)


class EvalMetricTests(unittest.TestCase):
    def test_shape_matches_evaluations_api(self):
        case = jdt.span_to_case(make_span())
        metric = jdt.to_eval_metric(case, "judge_conciseness", {"verdict": "fail", "reason": "Too long"})
        self.assertEqual(metric["label"], "judge_conciseness")
        self.assertEqual(metric["metric_type"], "categorical")
        self.assertEqual(metric["assessment"], "fail")
        self.assertIn("source:otel", metric["tags"])
        self.assertEqual(metric["join_on"]["span"]["span_id"], "7473855107861368815")


if __name__ == "__main__":
    unittest.main()
