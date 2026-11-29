# Google landmark connection test

This small backend change reads `GOOGLE_MAPS_API_KEY` from the existing Railway
service. It does not deploy the clay redesign or require a Meshy account.

`GET /api/places/status` reports whether a key and positive lookup budget are
configured. This is configuration status, not proof that Google accepted the key.

`POST /api/places/landmark` with `{"location":"98038"}` calls Google Geocoding,
then Places API (New), returning a nearby landmark/park, its place ID, a Google
Maps link and required source attributions. Five-digit ZIPs use the US. Named
places use Text Search. Unknown, partial or overly broad locations return an
explanation. No fixed city list, pictures or generated 3D models are involved.

After deployment, test without reading or exporting the Railway secret:

```sh
curl --fail-with-body https://www.dakotaradigan.io/api/places/status
curl --fail-with-body https://www.dakotaradigan.io/api/places/landmark \
  -H 'Content-Type: application/json' --data '{"location":"98038"}'
```

The endpoint allows five attempts per IP per minute and defaults to twenty
attempts globally per UTC day (`PLACES_DAILY_LIMIT`). These are lookup attempts,
each of which can call two Google APIs. They use the existing session store's
rate limiting and atomic daily reservations, with a separate budget namespace.
Redis persists/shares these counters when configured; supported single-process
development storage resets on restart. The existing proxy/IP configuration
applies. Attempts are counted even when Google rejects the request.

The key stays on the server. Geocoding URLs are redacted from logs because they
contain both the key and the visitor's input. Errors omit upstream URLs and key
values. No lookup results are stored by this feature; responses use no-store.
Any UI that displays the result must include the returned Google Maps/source
attributions. The actual Google connection still needs a live test after deploy.
