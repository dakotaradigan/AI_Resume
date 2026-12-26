"""What screen readers hear while the page writes an answer (frontend/app.js)."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

APP_JS = Path(__file__).resolve().parents[2] / "frontend" / "app.js"

# Just enough of a page for setSending to run in.
FAKE_PAGE = """
let sending = false, live = "polite";
const part = () => ({ setAttribute() {} });
const chatInput = part(), chatForm = part(), sendButton = part();
const stopButton = part(), jdUploadButton = part();
const document = { getElementById: part };
const chatLog = { setAttribute: (name, value) => { if (name === "aria-live") live = value; } };
"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class TestChatLogLiveRegion(unittest.TestCase):
    def test_the_log_is_quiet_while_an_answer_grows(self) -> None:
        # The page redraws a growing answer many times a second. With the log
        # live, a fit analysis was sent to the screen reader on each redraw.
        source = APP_JS.read_text(encoding="utf-8")
        set_sending = re.search(r"^function setSending\(.*?^}", source, re.M | re.S).group()
        script = (
            FAKE_PAGE + set_sending
            + "\nconst heard = [];"
            + "\nfor (const busy of [true, false]) { setSending(busy); heard.push(live); }"
            + "\nconsole.log(JSON.stringify(heard));"
        )
        result = subprocess.run(
            ["node", "-e", script], capture_output=True, text=True, check=True, timeout=30
        )
        self.assertEqual(json.loads(result.stdout), ["off", "polite"])
