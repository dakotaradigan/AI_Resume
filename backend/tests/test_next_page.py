"""The new design (frontend/next/) talks to the same API as the classic page,
with its own copy of the classic page's reader and renderer."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
APP_JS = FRONTEND / "app.js"
LIVE_JS = FRONTEND / "next" / "live.js"

# live.js says these are word-for-word copies of app.js.
COPIED_FUNCTIONS = (
    "createSessionId", "getSessionId", "parseMarkdown", "stabilizeStreamingMarkdown",
    "looksLikeJD", "isProxyRestartError", "waitUnlessAborted", "postWithRestartRetry",
    "streamChat", "pdfPageLines", "joinPdfLines", "extractPdfText", "jdFileKind",
    "tidyFileText",
)
COPIED_CONSTANTS = (
    "CHAT_MAX_CHARS", "JD_MAX_CHARS", "SESSION_STORAGE_KEY", "RESTART_RETRY_DELAY_MS",
    "JD_FILE_MAX_BYTES", "JD_PDF_MAX_PAGES", "JD_FILE_MIN_CHARS", "PDF_BULLET_RE",
)


def function_source(source: str, name: str) -> str:
    found = re.search(rf"^(?:async )?function {name}\(.*?^}}", source, re.M | re.S)
    assert found, f"no top-level function {name}"
    return found.group()


def constant_source(source: str, name: str) -> str:
    found = re.search(rf"^const {name} = [^\n]*;$", source, re.M)
    assert found, f"no top-level constant {name}"
    return found.group()


class TestCopiesStayInStep(unittest.TestCase):
    def test_each_copy_matches_the_classic_page(self) -> None:
        # A fix to the stream reader or the renderer in one file and not the
        # other would give the two pages different behaviour, silently.
        classic = APP_JS.read_text(encoding="utf-8")
        live = LIVE_JS.read_text(encoding="utf-8")
        for name in COPIED_FUNCTIONS:
            with self.subTest(function=name):
                self.assertEqual(function_source(live, name), function_source(classic, name))
        for name in COPIED_CONSTANTS:
            with self.subTest(constant=name):
                self.assertEqual(constant_source(live, name), constant_source(classic, name))


@unittest.skipUnless(shutil.which("node"), "needs node")
class TestModelTextIsEscaped(unittest.TestCase):
    def run_js(self, script: str):
        result = subprocess.run(
            ["node", "-e", script], capture_output=True, text=True, check=True, timeout=30
        )
        return json.loads(result.stdout)

    def test_markup_in_a_reply_is_shown_not_run(self) -> None:
        # The page assigns this function's output to innerHTML. It is the only
        # path from model text to the page.
        live = LIVE_JS.read_text(encoding="utf-8")
        reply = '**bold** <script>alert(1)</script>\n- item <img src=x onerror="alert(2)">\n# <b>head</b>'
        html = self.run_js(
            function_source(live, "parseMarkdown")
            + f"\nconsole.log(JSON.stringify(parseMarkdown({json.dumps(reply)})));"
        )
        self.assertIn("<strong>bold</strong>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertEqual(
            sorted(set(re.findall(r"<(\w+)", html))), ["h1", "li", "p", "strong", "ul"]
        )

    def test_the_followups_line_never_shows_while_a_reply_streams(self) -> None:
        live = LIVE_JS.read_text(encoding="utf-8")
        reply = "An answer.\nFOLLOWUPS: one? | two?"
        shown = self.run_js(
            'const FOLLOWUPS_MARKER = "FOLLOWUPS:";\n'
            + function_source(live, "stabilizeStreamingMarkdown")
            + "\n"
            + function_source(live, "streamingText")
            + f"\nconst reply = {json.dumps(reply)};"
            + "\nconsole.log(JSON.stringify("
            + "Array.from(reply, (_, i) => streamingText(reply.slice(0, i + 1)))));"
        )
        self.assertFalse([text for text in shown if "FOLLOW" in text])
        self.assertTrue(shown[-1].startswith("An"))


if __name__ == "__main__":
    unittest.main()
