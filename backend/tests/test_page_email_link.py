"""The "Email Dakota about this role" link under a fit analysis (frontend/app.js)."""

from __future__ import annotations

import re
import shutil
import subprocess
import unittest
from pathlib import Path
from urllib.parse import unquote

APP_JS = Path(__file__).resolve().parents[2] / "frontend" / "app.js"


@unittest.skipUnless(shutil.which("node"), "needs node")
class TestEmailLink(unittest.TestCase):
    def test_a_role_line_is_never_cut_inside_an_emoji(self) -> None:
        # Half an emoji made encodeURIComponent throw, and the page then
        # showed a finished analysis as failed.
        source = APP_JS.read_text(encoding="utf-8")
        build_link = re.search(r"^function buildJDMailto\(.*?^}", source, re.M | re.S).group()
        script = (
            'const jdLastText = "x".repeat(59) + "\\u{1F680} PM";'
            'const getContactEmail = () => "a@b.example";'
            f"{build_link}\nconsole.log(buildJDMailto());"
        )
        result = subprocess.run(
            ["node", "-e", script], capture_output=True, text=True, check=True, timeout=30
        )
        self.assertIn("x\U0001f680 — fit analysis", unquote(result.stdout))
