"""Input that no form on the page sends must get a clean 4xx, never a 500."""

from __future__ import annotations

from tests.test_chat_stream import ChatStreamTestCase, make_settings


class TestInvalidRequests(ChatStreamTestCase):
    def test_input_that_json_cannot_hold_gets_a_422(self) -> None:
        cases = (
            ("/api/chat", '{"message": NaN}'),
            ("/api/chat", '{"message": "hi", "session_id": "\\ud83d"}'),
            ("/api/chat", '{"message": %s}' % ("[" * 5000 + "]" * 5000)),
            ("/api/feedback", '{"session_id": "a", "rating": "\\ud83d"}'),
        )
        with self.build_client(make_settings()) as client:
            for path, body in cases:
                with self.subTest(body=body[:50]):
                    response = client.post(
                        path, content=body, headers={"Content-Type": "application/json"}
                    )
                    self.assertEqual(response.status_code, 422)
                    self.assertEqual(set(response.json()["detail"][0]), {"type", "loc", "msg"})
