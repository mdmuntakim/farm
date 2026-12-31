"""Fail-closed check that the runner's public egress IP geolocates to the US."""
import json
import urllib.request

URL = "https://ipapi.co/json/"
request = urllib.request.Request(URL, headers={"User-Agent": "browser-qa-location-check/1.0"})
with urllib.request.urlopen(request, timeout=15) as response:
    data = json.load(response)

country = str(data.get("country_code", "")).upper()
timezone = data.get("timezone") or "unknown"
city = data.get("city") or "unknown"
region = data.get("region") or "unknown"

print(f"Runner egress geolocation: country={country or 'unknown'}, region={region}, city={city}, timezone={timezone}")
if country != "US":
    raise SystemExit("Refusing to run browser QA: public egress IP did not geolocate to the United States.")
print("US egress check passed.")
