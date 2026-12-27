"""The home page (frontend/index.html with frontend/next/) talks to the same
API as the classic page, with its own copy of that page's reader and renderer."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from urllib.parse import unquote

# Prevent importing app.main from initializing an external RAG connection.
os.environ["USE_RAG"] = "false"

from tests.test_chat_stream import ChatStreamTestCase, make_settings

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
HOME = FRONTEND / "index.html"
APP_JS = FRONTEND / "app.js"
LIVE_JS = FRONTEND / "next" / "live.js"
NEXT_APP_JS = FRONTEND / "next" / "app.js"
FIT_GRAPH_JS = FRONTEND / "fit-graph.js"

# live.js says these are word-for-word copies of app.js.
COPIED_FUNCTIONS = (
    "createSessionId", "getSessionId", "parseMarkdown", "stabilizeStreamingMarkdown",
    "looksLikeJD", "isProxyRestartError", "waitUnlessAborted", "postWithRestartRetry",
    "streamChat", "pdfPageLines", "joinPdfLines", "extractPdfText", "jdFileKind",
    "tidyFileText", "createFreshTextFader", "createPacedReveal",
)
COPIED_CONSTANTS = (
    "CHAT_MAX_CHARS", "JD_MAX_CHARS", "SESSION_STORAGE_KEY", "RESTART_RETRY_DELAY_MS",
    "JD_FILE_MAX_BYTES", "JD_PDF_MAX_PAGES", "JD_FILE_MIN_CHARS", "PDF_BULLET_RE",
    "REVEAL_BASE_CPS", "REVEAL_MAX_CPS", "REVEAL_DRAIN_MS", "REVEAL_EASE_MS", "REVEAL_FADE_MS",
)


def function_source(source: str, name: str) -> str:
    found = re.search(rf"^(?:async )?function {name}\(.*?^}}", source, re.M | re.S)
    assert found, f"no top-level function {name}"
    return found.group()


def constant_source(source: str, name: str) -> str:
    found = re.search(rf"^const {name} = [^\n]*;(?: //[^\n]*)?$", source, re.M)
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


class TestHomePageFitsThePolicy(unittest.TestCase):
    """The Content-Security-Policy allows this site's own files only. A page
    that breaks it does not fail loudly: the browser drops the part."""

    def setUp(self) -> None:
        self.html = HOME.read_text(encoding="utf-8")

    def test_every_script_is_a_file_of_this_site(self) -> None:
        scripts = re.findall(r"<script\b([^>]*)>", self.html)
        self.assertEqual(len(scripts), 2)
        for attrs in scripts:
            self.assertRegex(attrs, r'^ src="\./next/[\w.-]+\.js"$')
        self.assertIsNone(re.search(r"\son[a-z]+\s*=", self.html), "inline event handler")

    def test_nothing_is_loaded_from_another_host(self) -> None:
        loaded = re.findall(r'<(?:link|img|script|source|iframe)\b[^>]*?(?:href|src)="([^"]+)"', self.html)
        outside = [
            url for url in loaded
            if re.match(r"(?:https?:)?//", url) and not url.startswith("https://www.dakotaradigan.io/")
        ]
        self.assertEqual(outside, [])
        for name in ("styles.css", "app.js", "live.js", "scene.js"):
            source = (FRONTEND / "next" / name).read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"import\(\s*['\"]https?:|url\(\s*['\"]?https?:", source), name)


class TestHomePageIsServed(ChatStreamTestCase):
    def test_the_page_and_its_parts_answer(self) -> None:
        # With nosniff, a browser refuses a script whose content type is not
        # JavaScript; three.js and the scene are loaded as modules.
        parts = {
            "/": "text/html",
            "/classic.html": "text/html",
            "/next/styles.css": "text/css",
            "/next/live.js": "javascript",
            "/next/app.js": "javascript",
            "/next/scene.js": "javascript",
            "/vendor/three/three.module.min.js": "javascript",
            "/fonts/instrument-serif-400-latin.woff2": "font/woff2",
            "/fonts/archivo-100-900-latin.woff2": "font/woff2",
        }
        with self.build_client(make_settings()) as client:
            for path, kind in parts.items():
                with self.subTest(path=path):
                    response = client.get(path)
                    self.assertEqual(response.status_code, 200)
                    self.assertIn(kind, response.headers["content-type"])
            self.assertIn('id="desk"', client.get("/").text)


@unittest.skipUnless(shutil.which("node"), "needs node")
class TestTheFitChartTakesARole(ChatStreamTestCase):
    """After a job-fit analysis, the chart on the Fit view shows the visitor's
    own role, from the graph the server saved."""

    def test_the_columns_follow_the_saved_graph(self) -> None:
        # roleMap uses the graph page's own ties (weave), so the chart and
        # that page agree. Checked on the saved sample.
        live = LIVE_JS.read_text(encoding="utf-8")
        graph = re.sub(r"^export ", "", FIT_GRAPH_JS.read_text(encoding="utf-8"), flags=re.M)
        with self.build_client(make_settings()) as client:
            data = client.get("/api/fit/sample").json()
        script = "\n".join([
            constant_source(graph, "LEVEL_STRONG"), constant_source(graph, "LEVEL_PARTIAL"),
            function_source(graph, "shortName"), function_source(graph, "weave"),
            *(constant_source(live, name) for name in ("MAP_ASKS_MAX", "MAP_TIES_MAX", "MAP_WORKS_MAX", "MAP_NAME_CHARS")),
            function_source(live, "roleMap"),
            f"const data = {json.dumps(data)};",
            "const strongest = data.needs.slice().sort((a, b) => b.expected - a.expected)[0];",
            "console.log(JSON.stringify({...roleMap(data, weave, shortName), first: shortName(strongest.text, MAP_NAME_CHARS)}));",
        ])
        result = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True, timeout=30)
        chart = json.loads(result.stdout)

        # As small as the sample chart it replaces; the full graph has the rest.
        self.assertEqual(chart["total"], len(data["needs"]))
        self.assertEqual(chart["title"], data["role"])
        self.assertEqual(len(chart["asks"]), min(6, len(data["needs"])))
        self.assertEqual(chart["asks"][0], chart["first"], "strongest evidence first")
        self.assertLessEqual(len(chart["works"]), 7)
        self.assertEqual(len(set(chart["works"])), len(chart["works"]))
        known = {work["name"] for work in data["works"]} | {place["name"] for place in data["places"]}
        self.assertLessEqual(set(chart["works"]), known)
        self.assertTrue(chart["links"])
        for ask in range(len(chart["asks"])):
            tied = [work for row, work in chart["links"] if row == ask]
            self.assertLessEqual(len(tied), 2)
            self.assertTrue(all(0 <= work < len(chart["works"]) for work in tied))
        # No piece of work stands on the chart without a tie.
        self.assertEqual({work for _, work in chart["links"]}, set(range(len(chart["works"]))))

    def test_a_requirement_is_written_as_text(self) -> None:
        # The requirements come from the visitor's own job description.
        source = NEXT_APP_JS.read_text(encoding="utf-8")
        found = re.search(r"^const showRole=.*?^const toMap=", source, re.M | re.S)
        self.assertIsNotNone(found)
        self.assertNotRegex(found.group(), r"innerHTML|insertAdjacentHTML|outerHTML")


class TestKeptFromTheClassicPage(unittest.TestCase):
    """What the classic page does that this page keeps doing."""

    def test_the_page_says_what_is_saved(self) -> None:
        page = HOME.read_text(encoding="utf-8")
        self.assertIn("Chats are saved for Dakota to review", page)
        self.assertIn("It may make mistakes", page)
        self.assertIn("Job descriptions aren\u2019t kept; only the analysis is", page)

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_a_question_that_holds_a_command_word_goes_to_the_assistant(self) -> None:
        # "resume" opens the resume and "tour" starts the tour, at once. A
        # question that only holds such a word still reaches the assistant.
        source = NEXT_APP_JS.read_text(encoding="utf-8")
        helpers = re.search(r"^const FILL=.*?^const bare=[^\n]*", source, re.M | re.S).group()
        rules = re.findall(r"^ \[(/[^\n]*?/i),[^\n]*,true\],$", source, re.M)
        self.assertEqual(len(rules), 2)
        commands = ["resume", "Show me the resume?", "your CV please", "tour", "Give me the 60-second tour", "guide me"]
        questions = [
            "What gaps are there in Dakota's resume?", "Can I get a PDF of his certifications?",
            "What did Dakota do in his first 60 days?", "Has Dakota worked on a tour booking product?",
            "Summarize Dakota's resume",
        ]
        script = "\n".join([
            helpers,
            f"const rules = [{', '.join(rules)}];",
            f"const asked = {json.dumps(commands + questions)};",
            "console.log(JSON.stringify(asked.map((q) => rules.some((re) => re.test(q) && bare(q, re)))));",
        ])
        result = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True, timeout=30)
        self.assertEqual(json.loads(result.stdout), [True] * len(commands) + [False] * len(questions))

    def test_the_page_asks_for_the_resume_as_it_opens(self) -> None:
        # /api/resume is the server's cue to get its search ready
        # (routes/resume.py), so the call cannot wait for the resume sheet.
        source = NEXT_APP_JS.read_text(encoding="utf-8")
        self.assertRegex(source, r"(?m)^loadResume\(\)\.catch\(")

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_mail_link_names_the_job_title(self) -> None:
        source = NEXT_APP_JS.read_text(encoding="utf-8")
        mail_to = re.search(r"^const mailTo=.*?(?=^const fit=)", source, re.M | re.S).group()
        script = "\n".join([
            'const $ = () => ({href: "mailto:a@b.example"});',
            mail_to,
            'const titles = ["Sr PM \\u{1F680}", "Your role", undefined, "PM \\ud83d"];',
            "console.log(JSON.stringify(titles.map((title) => { const a = {}; mailTo(a, title); return a.href; })));",
        ])
        result = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True, timeout=30)
        titled, fallback, unknown, broken = (unquote(link) for link in json.loads(result.stdout))
        self.assertEqual(titled, "mailto:a@b.example?subject=Re: Sr PM \U0001f680 \u2014 fit analysis from your site")
        self.assertEqual(fallback, "mailto:a@b.example?subject=Re: your role \u2014 fit analysis from your site")
        self.assertEqual(unknown, fallback)
        # Half an emoji makes encodeURIComponent throw. The link still opens a mail.
        self.assertEqual(broken, "mailto:a@b.example?subject=Fit analysis from your site")


if __name__ == "__main__":
    unittest.main()
