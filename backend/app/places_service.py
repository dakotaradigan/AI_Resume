"""Google-only landmark lookup. No mesh generation, images or location caching."""

from __future__ import annotations

import re
from urllib.parse import urlencode

import httpx


class PlacesLookupError(Exception):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


async def find_landmark(location: str, key: str, http: httpx.AsyncClient) -> dict:
    params = {"address": location, "key": key}
    if re.fullmatch(r"\d{5}(?:-\d{4})?", location):
        params["components"] = "country:US"
    response = await http.get("https://maps.googleapis.com/maps/api/geocode/json", params=params)
    response.raise_for_status()
    data = response.json()
    if data.get("status") == "ZERO_RESULTS":
        raise PlacesLookupError("No location found. Try a city and country, US ZIP, or full place name.", 404)
    if data.get("status") != "OK":
        raise PlacesLookupError("Google Geocoding declined the lookup. Check API access, key restrictions and billing.")
    origin = data["results"][0]
    if origin.get("partial_match"):
        raise PlacesLookupError("That location is ambiguous. Please add a state or country.", 422)
    headers = {
        "X-Goog-Api-Key": key,
        "X-Goog-FieldMask": "places.id,places.displayName,places.types,places.attributions",
    }
    if {"country", "administrative_area_level_1", "administrative_area_level_2"}.intersection(origin.get("types", [])):
        raise PlacesLookupError("Please enter a city, US ZIP or specific place rather than a whole region.", 422)
    if {"locality", "postal_code", "postal_code_prefix", "sublocality"}.intersection(origin.get("types", [])):
        point = origin["geometry"]["location"]
        response = await http.post("https://places.googleapis.com/v1/places:searchNearby", headers=headers, json={
            "includedTypes": ["tourist_attraction", "national_park", "park", "historical_landmark"],
            "maxResultCount": 10, "rankPreference": "DISTANCE",
            "locationRestriction": {"circle": {
                "center": {"latitude": point["lat"], "longitude": point["lng"]}, "radius": 10000.0,
            }},
        })
    else:
        response = await http.post("https://places.googleapis.com/v1/places:searchText", headers=headers,
                                   json={"textQuery": location, "pageSize": 5})
    if response.status_code in {400, 401, 403}:
        raise PlacesLookupError("Google Places declined the lookup. Check that Places API (New) is enabled and allowed on the key.")
    response.raise_for_status()
    candidates = [p for p in response.json().get("places", []) if p.get("id") and p.get("displayName", {}).get("text")]
    if not candidates:
        raise PlacesLookupError("No nearby landmark or park found. Try a named place.", 404)
    selected = candidates[0]
    label = selected["displayName"]["text"]
    maps_url = "https://www.google.com/maps/search/?" + urlencode({
        "api": "1", "query": label, "query_place_id": selected["id"],
    })
    return {"label": label, "place_id": selected["id"], "types": selected.get("types", []),
            "maps_url": maps_url, "source": "Google Maps", "attributions": selected.get("attributions", [])}
