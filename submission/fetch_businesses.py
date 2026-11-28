"""Download Bristol shops, offices and amenities from OpenStreetMap (Overpass API)
and save them as data/raw/businesses.csv for rank_houses.py.

Data (c) OpenStreetMap contributors, ODbL licence.
"""
from pathlib import Path
import csv
import json
import time
import urllib.error
import urllib.parse
import urllib.request

# Same location rank_houses.py reads from (relative to this script)
OUTPUT = Path(__file__).resolve().parent / ".." / "data" / "raw" / "businesses.csv"

# Bounding box around Bristol: south, west, north, east
BBOX = (51.38, -2.72, 51.54, -2.46)

# Amenity types that count as "businesses" (edit to taste)
AMENITIES = ("restaurant|cafe|pub|bar|fast_food|bank|pharmacy|post_office|"
             "marketplace|cinema|dentist|doctors|veterinary|fuel")

# Public Overpass servers; tried in turn because any one can be overloaded
OVERPASS_URLS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
)
ROUNDS = 3  # full passes over the server list, with a pause between passes


def build_query():
    bbox = ",".join(str(v) for v in BBOX)
    return f"""
[out:json][timeout:180];
(
  nwr["shop"]({bbox});
  nwr["office"]({bbox});
  nwr["amenity"~"^({AMENITIES})$"]({bbox});
);
out center tags;
"""


def fetch():
    data = urllib.parse.urlencode({"data": build_query()}).encode()
    for attempt in range(1, ROUNDS + 1):
        for url in OVERPASS_URLS:
            req = urllib.request.Request(
                url, data=data,
                headers={"User-Agent": "bristol-house-ranking/1.0"})
            try:
                print(f"Trying {url} (round {attempt}/{ROUNDS})...")
                with urllib.request.urlopen(req, timeout=240) as resp:
                    return json.load(resp)["elements"]
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                print(f"  failed: {exc}")
        if attempt < ROUNDS:
            wait = 20 * attempt
            print(f"All servers failed; waiting {wait}s before retrying...")
            time.sleep(wait)
    raise SystemExit("Could not reach any Overpass server. Try again later.")


def to_row(el):
    tags = el.get("tags", {})
    # nodes have lat/lon; ways and relations have a computed centre
    lat = el.get("lat") or el.get("center", {}).get("lat")
    lon = el.get("lon") or el.get("center", {}).get("lon")
    if lat is None or lon is None:
        return None
    for category in ("shop", "office", "amenity"):
        if category in tags:
            return {"name": tags.get("name", ""), "category": category,
                    "type": tags[category], "latitude": lat, "longitude": lon,
                    "postcode": tags.get("addr:postcode", "")}
    return None


def main():
    print("Querying Overpass (can take a minute)...")
    rows = [r for r in map(to_row, fetch()) if r]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(
            stream, fieldnames=["name", "category", "type",
                                "latitude", "longitude", "postcode"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"Saved {len(rows)} places to {OUTPUT.resolve()}")


if __name__ == "__main__":
    main()