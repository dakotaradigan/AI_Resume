"""Tests for /llms.txt and the password-gated /api/resume.pdf download."""

from __future__ import annotations

import json
import os
import re
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

# Prevent importing app.main from initializing an external RAG connection.
os.environ["USE_RAG"] = "false"

from app import content, resume_pdf
from app.constants import PDF_LOCKED_MESSAGE

from tests.test_chat_stream import make_settings
from tests.test_visitor_quota import VisitorQuotaTestCase


def _real_phone() -> str:
    resume_path = Path(__file__).resolve().parents[2] / "data" / "resume.json"
    data = json.loads(resume_path.read_text(encoding="utf-8"))
    return str(data.get("personal", {}).get("phone", ""))


class RenderCacheMixin(unittest.TestCase):
    def setUp(self) -> None:
        super().setUp()
        content.render_llms_text.cache_clear()
        resume_pdf.render_resume_pdf.cache_clear()
        self.addCleanup(content.render_llms_text.cache_clear)
        self.addCleanup(resume_pdf.render_resume_pdf.cache_clear)


class TestLlmsTxt(RenderCacheMixin, VisitorQuotaTestCase):
    def test_llms_txt_renders_from_resume_without_phone(self) -> None:
        with self.build_client(make_settings()) as client:
            response = client.get("/llms.txt")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/plain", response.headers["content-type"])
        body = response.text
        self.assertIn("Dakota Radigan", body)
        self.assertIn("/mcp", body)
        self.assertIn("## Experience", body)
        phone = _real_phone()
        if phone:
            self.assertNotIn(phone, body)

    def test_llms_txt_and_fit_context_leave_no_resume_line_out(self) -> None:
        resume = content.load_resume_json_public()
        texts = {
            "llms.txt": content.render_llms_text(),
            "fit context": content._format_resume_context(resume),
        }
        expected = [a for job in resume["experience"] for a in job["achievements"]]
        expected += [edu["degree"] for edu in resume["education"]]
        expected += [cert["name"] for cert in resume["certifications"]]
        for name, text in texts.items():
            for line in expected:
                self.assertIn(line, text, name)

    def test_crawler_and_security_files_are_served(self) -> None:
        with self.build_client(make_settings()) as client:
            robots = client.get("/robots.txt")
            sitemap = client.get("/sitemap.xml")
            security = client.get("/.well-known/security.txt")
        for response in (robots, sitemap, security):
            self.assertEqual(response.status_code, 200)
        self.assertIn("Sitemap: https://www.dakotaradigan.io/sitemap.xml", robots.text)
        self.assertNotIn("Disallow", robots.text)

        # Every page in the sitemap is a page this app serves.
        pages = re.findall(r"<loc>https://www\.dakotaradigan\.io(/[^<]*)</loc>", sitemap.text)
        self.assertEqual(pages, ["/", "/how-it-works.html"])
        with self.build_client(make_settings()) as client:
            for page in pages:
                self.assertEqual(client.get(page).status_code, 200, page)

        # RFC 9116: a contact, and an expiry in the future, under a year away.
        fields = dict(line.split(": ", 1) for line in security.text.splitlines())
        self.assertTrue(fields["Contact"].startswith("mailto:"))
        expires = datetime.fromisoformat(fields["Expires"])
        left = expires - datetime.now(timezone.utc)
        self.assertTrue(timedelta(days=30) < left < timedelta(days=365))

    def test_llms_txt_cache_cleared_by_admin_endpoint(self) -> None:
        with self.build_client(make_settings()) as client:
            client.get("/llms.txt")
            self.assertEqual(content.render_llms_text.cache_info().currsize, 1)
            cleared = client.post(
                "/admin/cache/clear", headers={"X-Admin-Token": "test-admin-token"}
            )
            self.assertEqual(cleared.status_code, 200)
            self.assertEqual(content.render_llms_text.cache_info().currsize, 0)


class TestResumePdf(RenderCacheMixin, VisitorQuotaTestCase):
    def unlock(self, client) -> None:
        response = client.post(
            "/api/unlock", json={"password": "test-chat-password"}
        )
        self.assertTrue(response.json()["success"])

    def test_locked_visitor_gets_403_with_unlock_hint(self) -> None:
        with self.build_client(make_settings()) as client:
            response = client.get("/api/resume.pdf")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["detail"], PDF_LOCKED_MESSAGE)

    def test_unlocked_visitor_downloads_pdf(self) -> None:
        with self.build_client(make_settings()) as client:
            self.unlock(client)
            response = client.get("/api/resume.pdf")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "application/pdf")
        self.assertIn("Dakota-Radigan-Resume.pdf", response.headers["content-disposition"])
        self.assertTrue(response.content.startswith(b"%PDF-"))

    def test_pdf_renders_from_scrubbed_payload(self) -> None:
        # The renderer must read load_resume_json_public (phone already
        # stripped) — never the raw file. Guarded by patching the loader.
        marker = {"personal": {"name": "Scrub Check", "title": "PM"}}
        with patch.object(resume_pdf, "load_resume_json_public", return_value=marker):
            resume_pdf.render_resume_pdf.cache_clear()
            pdf = resume_pdf.render_resume_pdf()
        self.assertTrue(pdf.startswith(b"%PDF-"))

    def test_pdf_fits_on_two_pages(self) -> None:
        # New resume rows once pushed three certifications onto a third page.
        pdf = resume_pdf.render_resume_pdf()
        self.assertLessEqual(len(re.findall(rb"/Type /Page\b", pdf)), 2)

    def test_download_rate_limited(self) -> None:
        with self.build_client(make_settings()) as client:
            for _ in range(5):
                self.assertEqual(client.get("/api/resume.pdf").status_code, 403)
            self.assertEqual(client.get("/api/resume.pdf").status_code, 429)


class TestMcpEndpoint(RenderCacheMixin, VisitorQuotaTestCase):
    def test_initialize_handshake_succeeds_on_bare_mcp_path(self) -> None:
        # Clients connect to exactly <domain>/mcp — no trailing slash. A
        # naive Mount 405s bare POSTs, so this guards the Route re-rooting.
        body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "0"},
            },
        }
        with self.build_client(make_settings()) as client:
            response = client.post(
                "/mcp",
                json=body,
                headers={"Accept": "application/json, text/event-stream"},
            )
        self.assertEqual(response.status_code, 200)
        self.assertIn("dakota-resume", response.text)

    def test_browser_get_redirects_to_connect_instructions(self) -> None:
        with self.build_client(make_settings()) as client:
            response = client.get(
                "/mcp",
                headers={"Accept": "text/html"},
                follow_redirects=False,
            )
        self.assertEqual(response.status_code, 302)
        self.assertIn("connect-mcp", response.headers["location"])


if __name__ == "__main__":
    unittest.main()
