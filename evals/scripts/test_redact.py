"""Offline tests for redact.py.

Run from the repo root:
    ./venv/bin/python -m unittest evals/scripts/test_redact.py
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from redact import redact_pii  # noqa: E402


class RedactTests(unittest.TestCase):
    def test_masks_visitor_email_keeps_dakotas(self):
        out = redact_pii("I'm jane.doe@example.com, or email dakotaradigan@gmail.com")
        self.assertEqual(out, "I'm [EMAIL], or email dakotaradigan@gmail.com")

    def test_masks_phone_formats(self):
        for phone in ["425-555-0100", "(425) 555-0100", "+1 425.555.0100", "4255550100"]:
            self.assertEqual(redact_pii(f"call {phone} today"), "call [PHONE] today", phone)

    def test_masks_ip_key_and_card(self):
        out = redact_pii("from 203.0.113.9 key sk-ant-abcdefghijklmnop card 4111 1111 1111 1111")
        self.assertEqual(out, "from [IP] key [API_KEY] card [NUMBER]")

    def test_leaves_resume_facts_alone(self):
        text = "6 years in PM, $56M integration, 2,500+ inquiries/yr, Jan 2018-Jul 2019."
        self.assertEqual(redact_pii(text), text)

    def test_empty(self):
        self.assertEqual(redact_pii(None), "")
        self.assertEqual(redact_pii(""), "")


if __name__ == "__main__":
    unittest.main()
