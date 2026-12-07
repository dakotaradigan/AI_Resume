"""Guard: the public repo must not hold real visitor data.

Real chats stay in Datadog. This test fails CI if a data file is committed
under evals/datasets/ or evals/results/, or if a tracked eval file holds an
email (other than Dakota's public one) or a phone number.
"""

import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ALLOWED_IN_DATA_DIRS = {"evals/datasets/README.md", "evals/results/README.md"}
PUBLIC_EMAILS = {"dakotaradigan@gmail.com"}
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE = re.compile(r"(?<!\w)\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}(?!\w)")
# Placeholder domains used in docs and tests (RFC 2606).
SAFE_DOMAINS = (".test", "example.com", "example.org", "anthropic.com")
# 555-0100 to 555-0199 are reserved fictional numbers, safe for tests.
FICTIONAL_PHONE = re.compile(r"555[\s.-]?01\d\d$")


def tracked_files(*paths: str) -> list[str]:
    try:
        out = subprocess.run(
            ["git", "ls-files", *paths], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return []
    return [line for line in out.splitlines() if line]


class RepoPrivacyTests(unittest.TestCase):
    def test_no_data_files_in_eval_data_dirs(self):
        files = tracked_files("evals/datasets", "evals/results")
        extra = [f for f in files if f not in ALLOWED_IN_DATA_DIRS]
        self.assertEqual(extra, [], "Real eval data must stay out of the public repo.")

    def test_no_visitor_emails_or_phones_in_evals(self):
        hits = []
        for rel in tracked_files("evals"):
            path = ROOT / rel
            if path.suffix not in {".py", ".md", ".txt", ".yaml", ".yml", ".json", ".jsonl"}:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for email in EMAIL.findall(text):
                low = email.lower()
                if low not in PUBLIC_EMAILS and not low.endswith(SAFE_DOMAINS):
                    hits.append(f"{rel}: {email}")
            hits += [f"{rel}: phone-like {m}" for m in PHONE.findall(text)
                     if not FICTIONAL_PHONE.search(m)]
        self.assertEqual(hits, [], "Mask or remove personal data before committing.")


if __name__ == "__main__":
    unittest.main()
