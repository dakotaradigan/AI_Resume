"""Offline Google contracts and cost controls; no real keys or network calls."""

import unittest
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
from app.config import Settings
from app.logging_setup import redact
from app.places_service import PlacesLookupError, find_landmark
from app.routes.places import router
from app.session_store import SessionStore, _daily_conversation_count
from fastapi import FastAPI


def settings():
    return Settings(anthropic_api_key="", anthropic_model="test", anthropic_max_tokens=100,
                    environment="test", data_dir=Path("data"), google_maps_api_key="test-map-key",
                    session_hash_secret="test-secret")


class TestPlaceProvider(unittest.IsolatedAsyncioTestCase):
    async def lookup(self, query, *, geocode=None, places=None, place_status=200):
        self.calls = []

        def respond(request):
            self.calls.append(request)
            if request.url.host == "maps.googleapis.com":
                return httpx.Response(200, json=geocode or {"status": "OK", "results": [{
                    "types": ["postal_code"], "geometry": {"location": {"lat": 47.4, "lng": -122.0}}}]})
            return httpx.Response(place_status, json=places if places is not None else {"places": [{
                "id": "park-id", "displayName": {"text": "Lake Wilderness Park"}, "types": ["park"],
                "attributions": [{"provider": "Example source", "providerUri": "https://example.com"}],
            }]})

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
            return await find_landmark(query, "test-map-key", http)

    async def test_zip_calls_geocoding_then_nearby_and_preserves_attribution(self):
        result = await self.lookup("98038")
        self.assertEqual(self.calls[0].url.params["components"], "country:US")
        self.assertEqual(self.calls[1].url.path, "/v1/places:searchNearby")
        self.assertEqual(self.calls[1].headers["X-Goog-Api-Key"], "test-map-key")
        self.assertEqual(result["label"], "Lake Wilderness Park")
        self.assertEqual(result["source"], "Google Maps")
        self.assertEqual(result["attributions"][0]["provider"], "Example source")
        self.assertIn("query_place_id=park-id", result["maps_url"])

    async def test_new_city_is_not_restricted_to_a_saved_list(self):
        await self.lookup("Lisbon, Portugal", geocode={"status": "OK", "results": [{
            "types": ["locality"], "geometry": {"location": {"lat": 38.7, "lng": -9.1}}}]})
        self.assertEqual(self.calls[0].url.params["address"], "Lisbon, Portugal")
        self.assertNotIn("components", self.calls[0].url.params)
        self.assertEqual(self.calls[1].url.path, "/v1/places:searchNearby")

    async def test_specific_place_uses_text_search(self):
        await self.lookup("Yosemite National Park", geocode={"status": "OK", "results": [{"types": ["park"]}]})
        self.assertEqual(self.calls[1].url.path, "/v1/places:searchText")

    async def test_unknown_partial_and_broad_input_do_not_call_places(self):
        for response in ({"status": "ZERO_RESULTS"},
                         {"status": "OK", "results": [{"partial_match": True}]},
                         {"status": "OK", "results": [{"types": ["country"]}]}):
            with self.subTest(response=response), self.assertRaises(PlacesLookupError):
                await self.lookup("unclear", geocode=response)
            self.assertEqual(len(self.calls), 1)

    async def test_places_permission_error_and_empty_results_are_explicit(self):
        with self.assertRaisesRegex(PlacesLookupError, "Places API \\(New\\)"):
            await self.lookup("98038", place_status=403)
        with self.assertRaisesRegex(PlacesLookupError, "No nearby"):
            await self.lookup("98038", places={"places": []})

    def test_geocoding_url_is_redacted_without_key_or_user_location(self):
        self.assertEqual(redact("GET https://maps.googleapis.com/maps/api/geocode/json?address=98038&key=test-map-key"),
                         "GET https://maps.googleapis.com/maps/api/geocode/json?***")


class TestPlaceRoutes(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.app = FastAPI()
        self.app.state.settings = settings()
        self.app.include_router(router)
        self.store = SessionStore()
        self.key = datetime.now(timezone.utc).date().isoformat() + ":places"
        self.previous_count = _daily_conversation_count.pop(self.key, None)
        self.store_patch = patch("app.routes.places.get_session_store", return_value=self.store)
        self.store_patch.start()
        self.lookup = AsyncMock(return_value={"label": "Nearby Park", "source": "Google Maps"})
        self.lookup_patch = patch("app.routes.places.find_landmark", self.lookup)
        self.lookup_patch.start()
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url="http://testserver")

    async def asyncTearDown(self):
        await self.client.aclose()
        self.lookup_patch.stop()
        self.store_patch.stop()
        _daily_conversation_count.pop(self.key, None)
        if self.previous_count is not None:
            _daily_conversation_count[self.key] = self.previous_count

    async def post(self, location="98038"):
        return await self.client.post("/api/places/landmark", json={"location": location})

    async def test_google_key_alone_enables_lookup_without_a_meshy_dependency(self):
        self.assertEqual((await self.client.get("/api/places/status")).json(), {"lookup_available": True})
        response = await self.post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(self.lookup.await_args.args[:2], ("98038", "test-map-key"))

    async def test_missing_key_and_invalid_input_never_call_google(self):
        self.app.state.settings = replace(settings(), google_maps_api_key="")
        self.assertEqual((await self.post()).status_code, 503)
        self.assertEqual((await self.client.get("/api/places/status")).json(), {"lookup_available": False})
        self.app.state.settings = settings()
        for value in ["  ", "x" * 161]:
            self.assertEqual((await self.post(value)).status_code, 422)
        self.lookup.assert_not_called()

    async def test_global_budget_is_separate_and_failure_cannot_bypass_it(self):
        self.app.state.settings = replace(settings(), places_daily_limit=1)
        self.lookup.side_effect = httpx.ReadTimeout("secret upstream URL")
        first = await self.post()
        self.assertEqual(first.status_code, 502)
        self.assertNotIn("secret upstream", first.text)
        self.assertEqual((await self.post()).status_code, 429)
        self.assertEqual(self.lookup.await_count, 1)
        self.assertEqual(_daily_conversation_count[self.key], 1)

    async def test_ip_rate_limit_blocks_before_provider_call(self):
        for _ in range(5):
            self.assertEqual((await self.post()).status_code, 200)
        self.assertEqual((await self.post()).status_code, 429)
        self.assertEqual(self.lookup.await_count, 5)
