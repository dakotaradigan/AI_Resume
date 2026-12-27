"""Tests for the fit graph: the resume cut into pieces of work, the typed
requests, the saved graph, and how its link reaches the page."""

from __future__ import annotations

import asyncio
import dataclasses
import json
import time
import unittest
from unittest.mock import patch

import httpx
from app.fit_graph import (
    LINES_PER_REQUEST,
    LINK_LEVELS,
    WORK_LABELS,
    build_fit_graph,
    fit_graph_payload,
    graph_record,
    graph_view,
    resume_graph,
    role_title,
)
from app.fit_map import extract_candidate_lines
from app.session_store import SessionStore

from tests import test_jd_match as jd_tests
from tests.test_chat_stream import (
    FakeAnthropic,
    FakeStreamingMessages,
    parse_sse,
    typesafe_http,
    typesafe_settings,
)
from tests.test_fit_matrix import REAL_RESUME, jev_handler
from tests.test_jd_match import REALISTIC_JD

WORKS = resume_graph(REAL_RESUME)["works"]
FIT_MAP = {
    "columns": [{"key": "current_role", "label": "Current role"}],
    "requirements": [
        {"text": line, "level": 2, "expected": 2.1, "sources": [{"level": 2, "expected": 2.1}]}
        for line in extract_candidate_lines(REALISTIC_JD)
    ],
}


def graph_answers(payload: dict, *, level: int = 2, shareable: float = 0.9) -> dict:
    """A Jev response that gives every link the same level."""
    answers: dict = {}
    for name in payload["questions"]:
        if name == "shareable":
            answers[name] = {"type": "noul", "noul": shareable}
        else:
            answers[name] = {
                "type": "score", "score": float(level),
                "probabilities": {str(k): 0.85 if k == level else 0.05 for k in range(len(LINK_LEVELS))},
            }
    return {"model": "jev-latest", "answers": answers, "usage": {"input_tokens": 9}}


def with_graph(calls: list | None = None, *, status: int = 200, change=lambda body: body, **answers):
    """Answers all of one analysis's Jev requests: the map, the matrix and the graph."""
    others = jev_handler()

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        if "work" not in payload["state"]:
            return others(request)
        if calls is not None:
            calls.append(payload)
        if status != 200:
            return httpx.Response(status)
        return httpx.Response(200, json=change(graph_answers(payload, **answers)))
    return handler


class TestResumeGraph(unittest.TestCase):
    def test_every_label_names_exactly_one_piece_of_work(self) -> None:
        # A resume edit that breaks a phrase would give its work a clipped name.
        names = [work["name"] for work in WORKS]
        self.assertEqual(sorted(names), sorted(label.name for label in WORK_LABELS))
        self.assertEqual(len(set(names)), len(names))

    def test_places_put_the_newest_employer_first(self) -> None:
        places = resume_graph(REAL_RESUME)["places"]
        self.assertEqual(
            [place["name"] for place in places],
            ["Parametric", "Side projects", "Education", "Merrill Lynch"],
        )
        self.assertEqual(places[0]["under"], "Morgan Stanley Investment Management")

    def test_jev_reads_the_employer_and_dates_of_each_piece(self) -> None:
        evals = next(work for work in WORKS if work["name"] == "Evals for both agents")
        self.assertIn("Parametric (Morgan Stanley Investment Management)", evals["judge"])
        self.assertIn("present", evals["judge"])
        self.assertEqual(evals["place"], 0)

    def test_new_work_without_a_label_still_shows(self) -> None:
        resume = {"experience": [{
            "role": "Lead PM", "company": "Acme", "duration": "2024 - Present",
            "achievements": ["Shipped a payments product in six months"],
        }]}
        self.assertEqual(resume_graph(resume)["works"][0]["name"], "Shipped a payments product")

    def test_an_empty_resume_has_no_graph(self) -> None:
        self.assertEqual(resume_graph({}), {"places": [], "works": []})


class TestBuildFitGraph(unittest.TestCase):
    def build(self, handler, *, jd: str = REALISTIC_JD, fit_map: dict | None = FIT_MAP):
        store = SessionStore()

        async def run():
            async def fit() -> dict | None:
                return fit_map
            return await build_fit_graph(
                jd, REAL_RESUME, typesafe_settings(), store, asyncio.create_task(fit()),
                http=typesafe_http(handler),
            )
        return asyncio.run(run()), store

    def saved(self, link: dict, store: SessionStore) -> dict:
        return asyncio.run(store.get_fit_graph(link["path"].removeprefix("/fit/")))

    def test_every_line_is_scored_against_every_piece_of_work(self) -> None:
        calls: list = []
        link, _ = self.build(with_graph(calls))
        self.assertTrue(link)
        lines = extract_candidate_lines(REALISTIC_JD)
        asked = [name for payload in calls for name in payload["questions"] if name != "shareable"]
        self.assertEqual(len(set(asked)), len(lines) * len(WORKS))
        self.assertEqual(sum("shareable" in payload["questions"] for payload in calls), 1)
        for payload in calls:
            self.assertLessEqual(len(payload["state"]["job_lines"]), LINES_PER_REQUEST)

    def test_a_full_batch_of_long_lines_stays_under_the_request_limit(self) -> None:
        # Jev takes 64k tokens per request; this counts 3 characters a token.
        lines = ["x" * 500] * 20
        payload = fit_graph_payload("Role", lines, list(range(LINES_PER_REQUEST)), WORKS, typesafe_settings())
        self.assertLess(len(json.dumps(payload)) / 3, 64_000)

    def test_the_link_keeps_the_scores_and_not_the_posting(self) -> None:
        jd = REALISTIC_JD + "\n\nThe secret paragraph about our culture and history."
        link, store = self.build(with_graph(), jd=jd)
        record = self.saved(link, store)
        self.assertEqual(record["needs"][0]["links"][WORKS[0]["name"]], 2)
        self.assertNotIn("secret paragraph", json.dumps(record))
        self.assertEqual(set(record), {"role", "expires", "parts", "needs"})

    def test_weak_links_are_not_drawn(self) -> None:
        link, store = self.build(with_graph(level=1))
        self.assertEqual(self.saved(link, store)["needs"][0]["links"], {})

    def test_a_level_that_only_just_wins_is_not_drawn(self) -> None:
        def split(body: dict) -> dict:
            for name, answer in body["answers"].items():
                if name != "shareable":
                    answer.update(score=1.3, probabilities={"0": 0.3, "1": 0.3, "2": 0.35, "3": 0.05})
            return body
        link, store = self.build(with_graph(change=split))
        self.assertEqual(self.saved(link, store)["needs"][0]["links"], {})

    def test_no_link_on_any_failure(self) -> None:
        def drop_one(body: dict) -> dict:
            body["answers"].pop("link_0_0")
            return body
        cases = {
            "Jev refuses": (with_graph(status=429), FIT_MAP),
            "an answer is missing": (with_graph(change=drop_one), FIT_MAP),
            "not a job posting": (with_graph(shareable=0.1), FIT_MAP),
            "no requirement map": (with_graph(), None),
        }
        for name, (handler, fit_map) in cases.items():
            with self.subTest(name):
                link, store = self.build(handler, fit_map=fit_map)
                self.assertIsNone(link)
                self.assertEqual(store._fit_graphs, {})

    def test_the_shown_title_is_judged_with_the_lines(self) -> None:
        # A short title line is no candidate line, but the page shows it.
        calls: list = []
        link, store = self.build(with_graph(calls), jd="Lead PM\n\n" + REALISTIC_JD)
        judged = next(payload["state"]["posting"] for payload in calls if "shareable" in payload["questions"])
        self.assertEqual(judged["title"], "Lead PM")
        self.assertEqual(judged["title"], self.saved(link, store)["role"])
        self.assertNotIn("Lead PM", judged["lines"])

    def test_links_contacts_and_hidden_characters_are_removed(self) -> None:
        line = "Email me@example.com or see https://evil.example/now\u202e today"
        fit_map = {"requirements": [{"text": line, "level": 1, "expected": 1.0}]}
        record = graph_record(role_title("Lead\u200b PM at https://evil.example/x"), [line], {0: {}}, fit_map)
        text = json.dumps(record, ensure_ascii=False)
        for gone in ("me@example.com", "evil.example", "\u202e", "\u200b"):
            self.assertNotIn(gone, text)

    def test_contact_details_stay_off_the_page_and_tool_names_stay_on(self) -> None:
        def shown(line: str) -> str:
            fit_map = {"requirements": [{"text": line, "level": 1, "expected": 1.0}]}
            return graph_record("Lead PM", [line], {0: {}}, fit_map)["needs"][0]["text"]

        for line, gone in (
            ("Call Sam at 415-555-0199 today", "0199"), ("WhatsApp +1 (555) 010-0199", "0199"),
            ("Ring +44 20 7946 0958", "7946"), ("Apply at t.me/some_recruiter", "some_recruiter"),
            ("Write to jobs.example/offer?id=1 now", "jobs.example"),
        ):
            with self.subTest(line):
                self.assertNotIn(gone, shown(line))
                self.assertIn("removed]", shown(line))
        for line in (
            "Node.js/React, ASP.NET/C# and CI/CD", "PM work at Booking.com or Monday.com",
            "$150,000 - $180,000 a year, 2019 - 2024", "B.S./M.S. or Ph.D./MBA, 5+ years",
        ):
            with self.subTest(line):
                self.assertEqual(shown(line), line)

    def test_jev_judges_the_text_the_page_would_show(self) -> None:
        # Cleaning can join what looked harmless in pieces.
        line = "Experience as a fra<img>udster is a plus"
        payload = fit_graph_payload("Lead PM", [line], [0], resume_graph(REAL_RESUME)["works"], typesafe_settings())
        self.assertEqual(payload["state"]["posting"]["lines"], ["Experience as a fraudster is a plus"])

    def test_a_barely_met_requirement_gets_no_line(self) -> None:
        fit_map = {"requirements": [{"text": "GDPR", "level": 1, "expected": 1.0}]}
        record = graph_record("Lead PM", ["GDPR"], {0: {"Resume Assistant": 2}}, fit_map)
        self.assertEqual(record["needs"][0]["links"], {})

    def test_the_title_is_the_job_title_the_posting_gives(self) -> None:
        body = "\nAbout the role\nYou will own the roadmap for the AI platform.\n"
        for posting, title in (
            ("Senior Product Manager, AI Platform" + body, "Senior Product Manager, AI Platform"),
            ("Acme Corp\nSr. Product Manager - Technical\nNew York, NY" + body, "Sr. Product Manager - Technical"),
            ("HEAD OF PRODUCT" + body, "HEAD OF PRODUCT"),
            ("Acme\nJob Title: VP of Product\nLocation: Remote" + body, "VP of Product"),
            ("About the job\nRole: Principal Product Manager\n" + body, "Principal Product Manager"),
            ("Are you excited about shaping products that reach millions of customers? Do you love data? "
             "We are looking for a Senior Product Manager - Technical to own the roadmap.", "Senior Product Manager - Technical"),
            ("Our team builds agents.\nAs a Principal Product Manager, you will set the roadmap.", "Principal Product Manager"),
            ("We build tools. We are hiring a highly motivated Staff Engineer, Search (Remote) who ships.", "Staff Engineer, Search (Remote)"),
            ("Join our team as a Director of Product Management and lead the group.", "Director of Product Management"),
            ("WE ARE SEEKING A SENIOR PRODUCT MANAGER TO LEAD OUR PLATFORM.", "SENIOR PRODUCT MANAGER"),
            ("We Are Hiring\nWe are looking for a Product Manager", "Product Manager"),
            ("Senior product manager, payments\nLondon" + body, "Senior product manager, payments"),
            ("We're Hiring: Staff Product Manager\nApply today" + body, "Staff Product Manager"),
            ("About us\nWe are looking for a Sr. Product Manager to lead agents.", "Sr. Product Manager"),
            # A line near the top that only looks like a title does not win over the title.
            ("Posted 3 days ago\nReports To Director of Product\nSenior Product Manager\nRemote", "Senior Product Manager"),
            ("Lead Bank\nKansas City\nProduct Manager, Payments" + body, "Product Manager, Payments"),
            ("Tech Lead\nAcme" + body, "Tech Lead"),
            ("Chief of Staff\nAcme" + body, "Chief of Staff"),
            ("Product Management Intern, Summer 2027" + body, "Product Management Intern, Summer 2027"),
        ):
            with self.subTest(posting=posting[:50]):
                self.assertEqual(role_title(posting), title)

    def test_a_posting_that_gives_no_title_is_your_role(self) -> None:
        # The title is the heading of a public page: a sentence, a section
        # heading or a tag line of the posting is not one.
        for posting in (
            "",
            "Are you excited about shaping products that reach millions of customers? Do you love data?",
            "We need a product manager " * 8,
            "We are looking for someone to manage a product",
            "Lead product strategy for agents\nwe are looking for a senior product manager to join.",
            "1. Product Manager\n2. Software Engineer",
            "Senior Product Manager https://evil.example/x",
            "About the Product Manager Role\nYou will lead the roadmap for the platform.",
            "Job Description\nPrincipal Responsibilities\n- Lead the roadmap\n- Partner with engineering",
            "Lead the roadmap for the AI platform\nPartner With Engineering to Ship",
            "Hiring Manager: Sam Lee\nReports to: Director of Product\nPosition: Full-time",
            "Experience as a Software Engineer is a plus. Background as an Analyst helps.",
            "As an Equal Opportunity Employer, we welcome everyone. We are looking for someone great.",
            # A company or a perk that holds a role word.
            "Principal Financial Group\nDes Moines\nAbout us\nWe build retirement products.",
            "Head Office: London\nIntern Housing Provided",
        ):
            with self.subTest(posting=posting[:50]):
                self.assertEqual(role_title(posting), "Your role")

    def test_a_long_title_is_cut_at_a_word(self) -> None:
        role = role_title("Senior Product Manager, AI Platform, Agents, Retrieval, Evaluation and Developer Experience (Remote, US)")
        self.assertTrue(role.startswith("Senior Product Manager, AI Platform") and role.endswith("…"), role)
        self.assertLessEqual(len(role), 80)

    def test_a_hostile_first_line_cannot_hold_up_the_site(self) -> None:
        # role_title runs on the event loop, on text the visitor pasted.
        for line in ("[" * 1000 + "](a" + " " * 13_000 + "x", "<" + " " * 14_000 + "x"):
            start = time.perf_counter()
            role_title(line)
            self.assertLess(time.perf_counter() - start, 0.1)

    def test_the_page_draws_todays_resume(self) -> None:
        record = graph_record("Lead PM", ["Evals"], {0: {"Evals for both agents": 3, "Since removed": 3}}, {
            "requirements": [{"text": "Evals", "level": 3, "expected": 2.9, "sources": []}],
        })
        view = graph_view(record, REAL_RESUME)
        at = [work["name"] for work in view["works"]].index("Evals for both agents")
        self.assertEqual(view["needs"][0]["evidence"][at], 3)
        self.assertEqual(sum(view["needs"][0]["evidence"]), 3)
        self.assertNotIn("judge", view["works"][0])


class TestSavedGraphs(unittest.TestCase):
    def test_a_link_stops_working_when_it_expires(self) -> None:
        async def run() -> None:
            store = SessionStore()
            graph_id = await store.save_fit_graph({"role": "Lead PM"}, 60)
            self.assertEqual((await store.get_fit_graph(graph_id))["role"], "Lead PM")
            later = time.time() + 61
            with patch("app.session_store.time.time", return_value=later):
                self.assertIsNone(await store.get_fit_graph(graph_id))
                await store.cleanup_expired(3600)
            self.assertEqual(store._fit_graphs, {})
        asyncio.run(run())


class TestFitGraphRoutes(jd_tests.JDMatchTestCase):
    def analyze(self, client, handler) -> list[tuple[str, dict]]:
        FakeAnthropic.messages_api = FakeStreamingMessages(["Strong ", "match."])
        http = typesafe_http(handler)
        with patch("app.fit_map.typesafe_http_client", return_value=http), \
                patch("app.fit_graph.typesafe_http_client", return_value=http):
            response = client.post("/api/jd-match", json={"jd_text": REALISTIC_JD})
        return parse_sse(response.text)

    def test_the_link_arrives_before_done_and_opens(self) -> None:
        with self.build_client(typesafe_settings()) as client:
            events = self.analyze(client, with_graph())
            names = [name for name, _ in events]
            self.assertIn("fitmap", names)
            self.assertLess(names.index("fitgraph"), names.index("done"))
            path = dict(events)["fitgraph"]["path"]
            page = client.get(path)
            data = client.get(f"/api{path}")
        self.assertEqual(page.status_code, 200)
        self.assertIn("noindex", page.headers["X-Robots-Tag"])
        self.assertIn("noindex", data.headers["X-Robots-Tag"])
        self.assertEqual(len(data.json()["needs"][0]["evidence"]), len(WORKS))
        self.assertFalse(data.json()["sample"])

    def test_a_failed_graph_leaves_the_analysis_and_the_map(self) -> None:
        with self.build_client(typesafe_settings()) as client:
            names = [name for name, _ in self.analyze(client, with_graph(status=500))]
        self.assertNotIn("fitgraph", names)
        self.assertIn("fitmap", names)
        self.assertEqual(names[-1], "done")

    def test_a_slow_graph_does_not_hold_the_answer(self) -> None:
        async def slow(*_args, **_kwargs):
            await asyncio.sleep(30)
        with self.build_client(typesafe_settings()) as client, \
                patch("app.jd_service.build_fit_graph", slow), \
                patch("app.routes.jd_match.FIT_MAP_GRACE_SECONDS", 0.05):
            started = time.monotonic()
            names = [name for name, _ in self.analyze(client, with_graph())]
        self.assertLess(time.monotonic() - started, 5)
        self.assertEqual(names[-1], "done")

    def test_switched_off_asks_nothing_and_promises_nothing(self) -> None:
        calls: list = []
        settings = dataclasses.replace(typesafe_settings(), fit_graph_enabled=False)
        with self.build_client(settings) as client:
            events = self.analyze(client, with_graph(calls))
        self.assertEqual(calls, [])
        self.assertNotIn("fit_graph", [data.get("stage") for _, data in events if isinstance(data, dict)])

    def test_an_unknown_link_is_not_found(self) -> None:
        with self.build_client(typesafe_settings()) as client:
            for graph_id in ("aaaaaaaaaaaa", "..%2f..%2fdata", "a" * 80):
                self.assertEqual(client.get(f"/api/fit/{graph_id}").status_code, 404)
