"""The site opens in a real browser. The other page tests read the scripts as
text or run one function, so a typo that stops the whole page got past them."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import threading
import time
import unittest

import uvicorn

from tests.test_security_hardening import configured_app

CHROME = os.getenv("CHROME_BIN") or shutil.which("google-chrome") or shutil.which("chromium")


# In CI a missing browser is a failure, not a skip.
@unittest.skipUnless(CHROME or os.getenv("CI"), "needs Chrome (or CHROME_BIN)")
class TestPageOpens(unittest.TestCase):
    def setUp(self) -> None:
        app = self.enterContext(configured_app())
        self.server = uvicorn.Server(uvicorn.Config(app, port=0, log_config=None, access_log=False))
        thread = threading.Thread(target=self.server.run, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 10)
        self.addCleanup(setattr, self.server, "should_exit", True)
        deadline = time.monotonic() + 10
        while not self.server.started:
            self.assertLess(time.monotonic(), deadline, "the app did not start")
            time.sleep(0.05)

    def open(self, path: str) -> str:
        """The page as it stands once its scripts have run."""
        port = self.server.servers[0].sockets[0].getsockname()[1]
        with tempfile.TemporaryDirectory() as profile:
            result = subprocess.run(
                [
                    CHROME, "--headless", "--no-sandbox", "--disable-gpu",
                    "--disable-background-networking", f"--user-data-dir={profile}",
                    "--enable-logging=stderr", "--virtual-time-budget=5000", "--dump-dom",
                    f"http://127.0.0.1:{port}{path}",
                ],
                capture_output=True, text=True, timeout=60,
            )
        errors = [line for line in result.stderr.splitlines() if "Uncaught" in line]
        self.assertEqual(errors, [])
        return result.stdout

    def test_the_site_starts(self) -> None:
        page = self.open("/#career")
        self.assertIn("What do you want to know?", page)  # the chat (app.js)
        self.assertRegex(page, r'<html[^>]* data-view="career"')  # the pages (home/)
        self.assertIn("Own the AI platform roadmap", page)  # the saved sample role

    def test_a_fit_graph_link_opens(self) -> None:
        self.assertIn("12 job requirements", self.open("/fit/sample"))
