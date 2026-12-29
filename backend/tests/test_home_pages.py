"""The home pages hold a little display copy of their own. These tests tie it
to the data behind it (data/resume.json and the saved sample role), so an edit
there can't leave the pages out of date without a failing test."""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from app.chat_service import STARTER_QUESTIONS, starter_cache_key

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
STRONG = 3


def read(path: str) -> str:
    return (FRONTEND / path).read_text(encoding="utf-8")


def block(source: str, name: str) -> str:
    """The body of ``const NAME = [...]`` (or ``{...}``) in a module."""
    match = re.search(rf"const {name} = [\[{{]\n(.*?)\n[\]}}];", source, re.DOTALL)
    if not match:
        raise AssertionError(f"no const {name}")
    return match.group(1)


class TestCareerCards(unittest.TestCase):
    def setUp(self) -> None:
        self.steps = block(read("home/career.js"), "STEPS")
        self.resume = json.loads((ROOT / "data" / "resume.json").read_text(encoding="utf-8"))

    def test_every_job_has_a_card(self) -> None:
        carded = re.findall(r'"([A-Z][a-z]{2} \d{4})"', self.steps)
        starts = [job["duration"].split(" - ")[0] for job in self.resume["experience"]]
        self.assertCountEqual(carded, starts)

    def test_every_figure_is_in_the_resume(self) -> None:
        source = json.dumps(self.resume, ensure_ascii=False)
        # "2 agentic applications" counts the two by name; every other figure is quoted.
        copy = re.sub(r'(year|starts|label|role): (\[[^\]]*\]|"[^"]*")', "", self.steps)
        copy = copy.replace("2 agentic applications", "")
        for figure in re.findall(r"\$?\d[\d,]*[MB]?", copy):
            with self.subTest(figure=figure):
                self.assertRegex(source, rf"(?<![\d,]){re.escape(figure)}(?![\d,]*\d)")


class TestWorkCards(unittest.TestCase):
    def test_every_project_card_is_a_resume_project(self) -> None:
        resume = json.loads((ROOT / "data" / "resume.json").read_text(encoding="utf-8"))
        named = [project["name"].split(":")[0] for project in resume["projects"]]
        self.assertCountEqual(re.findall(r'data-project="([^"]+)"', read("index.html")), named)


class TestFitLines(unittest.TestCase):
    def test_every_need_has_a_strong_match_in_the_sample(self) -> None:
        sample = json.loads(read("sample-fitmap.json"))["graph"]["needs"]
        phrases = re.findall(r'^\s*\["([^"]+)",', block(read("home/fit.js"), "NEEDS"), re.MULTILINE)
        self.assertTrue(phrases)
        for phrase in phrases:
            with self.subTest(phrase=phrase):
                need = next((n for n in sample if phrase.lower() in n["text"].lower()), None)
                self.assertIsNotNone(need, "no such requirement in sample-fitmap.json")
                self.assertIn(STRONG, need["links"].values())


class TestAskBoxes(unittest.TestCase):
    def test_every_example_has_a_saved_answer(self) -> None:
        on_landing = re.findall(r'"([^"]+)"', block(read("home/landing.js"), "EXAMPLES"))
        on_pages = re.findall(r'data-ask-example="([^"]+)"', read("index.html"))
        self.assertTrue(on_landing and on_pages)
        for question in on_landing + on_pages:
            with self.subTest(question=question):
                self.assertIn(starter_cache_key(question), STARTER_QUESTIONS)


class TestHeadline(unittest.TestCase):
    def test_every_letter_has_an_outline(self) -> None:
        headline = re.search(r'id="headline"[^>]*>([^<]+)<', read("index.html")).group(1)
        outlined = set(re.findall(r"^\s+(\w): \{ width", read("home/wall-letters.js"), re.MULTILINE))
        self.assertEqual(set(headline) - {" "} - outlined, set())


class TestPageLinks(unittest.TestCase):
    def test_every_link_leads_somewhere(self) -> None:
        html = read("index.html")
        pages = set(re.findall(r'<section class="view[^"]*" id="page-[\w-]+" data-view="(\w+)"', html))
        routes = block(read("home/pages.js"), "PLACES")
        places = set(re.findall(r'^\s*"?([\w-]+)"?: \[', routes, re.MULTILINE))
        ids = set(re.findall(r'\sid="([\w-]+)"', html))
        links = set(re.findall(r'<a [^>]*href="#([\w-]+)"', html))
        self.assertTrue(pages and places and links)
        self.assertEqual(links - pages - places - ids, set())


if __name__ == "__main__":
    unittest.main()
