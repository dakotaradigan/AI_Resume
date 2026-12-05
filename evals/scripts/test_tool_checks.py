"""Offline tests for tool_checks.py (no network, no API keys).

Run from the repo root:
    ./venv/bin/python -m unittest evals/scripts/test_tool_checks.py

Uses a small made-up résumé so the expected numbers are easy to check by hand.
"""

import json
import sys
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import tool_checks as tc  # noqa: E402

RESUME = {"experience": [
    {"company": "Acme", "role": "PM", "duration": "Jan 2020 - Jan 2023"},       # 36 months
    {"company": "Acme", "role": "Senior PM", "duration": "Jan 2023 - Jul 2024"},  # 18 months
]}
RUN_DAY = date(2026, 12, 5)
START_MS = int(datetime(2026, 12, 5, 12, tzinfo=timezone.utc).timestamp() * 1000)


def tool_span(total_months=54, status="ok", company=None):
    result = tc.calculate_experience(RESUME, company=company, today=RUN_DAY)
    result["total_months"] = total_months
    result["total_years"] = round(total_months / 12, 1)
    return {
        "name": "calculate_experience",
        "status": status,
        "start_ns": START_MS,
        "input": {"value": json.dumps({"company": company} if company else {})},
        "output": {"value": json.dumps(result)},
    }


class SelectionTests(unittest.TestCase):
    def test_experience_question_needs_tool(self):
        self.assertTrue(tc.needs_tool("How many years of experience does Dakota have?"))
        self.assertTrue(tc.needs_tool("how long at Parametric?"))
        self.assertFalse(tc.needs_tool("What is the RFP Agentic System?"))

    def test_called_when_needed_passes(self):
        self.assertEqual(tc.tool_selection("How long has he worked?", [tool_span()]), "pass")

    def test_missed_call_fails(self):
        self.assertEqual(tc.tool_selection("How long has he worked?", []), "fail")

    def test_needless_call_fails(self):
        self.assertEqual(tc.tool_selection("Where is he based?", [tool_span()]), "fail")


class ResultTests(unittest.TestCase):
    def test_matching_result_passes(self):
        self.assertEqual(tc.tool_result(tool_span(54), resume=RESUME), "pass")

    def test_changed_result_fails(self):
        self.assertEqual(tc.tool_result(tool_span(60), resume=RESUME), "fail")

    def test_errored_call_not_applicable(self):
        self.assertIsNone(tc.tool_result(tool_span(status="error"), resume=RESUME))


class AnswerTests(unittest.TestCase):
    def test_reply_with_tool_years_passes(self):
        self.assertEqual(tc.tool_answer("About 4.5 years in product.", tool_span(54)), "pass")
        self.assertEqual(tc.tool_answer("He has 4+ years of experience.", tool_span(54)), "pass")

    def test_reply_with_other_years_fails(self):
        self.assertEqual(tc.tool_answer("He has 8 years of experience.", tool_span(54)), "fail")

    def test_reply_without_years_not_applicable(self):
        self.assertIsNone(tc.tool_answer("He is a product manager.", tool_span(54)))


class RunAllTests(unittest.TestCase):
    def test_turn_without_tool_gets_selection_only(self):
        self.assertEqual(tc.run_tool_checks("Where is he based?", "Seattle.", []),
                         {"tool_selection": "pass"})

    def test_span_date_handles_ms_and_ns(self):
        self.assertEqual(tc.span_date(START_MS), RUN_DAY)
        self.assertEqual(tc.span_date(START_MS * 1_000_000), RUN_DAY)


if __name__ == "__main__":
    unittest.main()
