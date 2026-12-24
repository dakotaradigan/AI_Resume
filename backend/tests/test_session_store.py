"""The Redis client behind the session store."""

from __future__ import annotations

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app import session_store
from redis.exceptions import TimeoutError as RedisTimeoutError


class TestSilentRedis(unittest.IsolatedAsyncioTestCase):
    async def test_a_redis_that_stops_answering_fails_the_request(self) -> None:
        # Without a limit of our own the client waits forever, and so does
        # every visitor.
        async def never_answer(reader: asyncio.StreamReader, _: asyncio.StreamWriter) -> None:
            await reader.read()

        server = await asyncio.start_server(never_answer, "127.0.0.1", 0)
        self.addCleanup(server.close)
        port = server.sockets[0].getsockname()[1]
        settings = SimpleNamespace(
            redis_url=f"redis://127.0.0.1:{port}", session_max_age_seconds=60
        )
        session_store.reset_session_store()
        self.addCleanup(session_store.reset_session_store)
        with (
            patch.object(session_store, "get_settings", return_value=settings),
            patch.object(session_store, "REDIS_TIMEOUT_SECONDS", 0.05),
        ):
            store = session_store.get_session_store()
        with self.assertRaises(RedisTimeoutError):
            async with asyncio.timeout(5):
                await store.append_message("visitor", "user", "hello")
        await store._redis.aclose()


if __name__ == "__main__":
    unittest.main()
