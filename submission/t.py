from pathlib import Path
import csv
import math


RAW_DIR = Path("../data/raw")
OUTPUT = Path("ranked_houses.csv")


def lower(value):
    return str(value).strip().lower()


def numeric(value):
    try:
        text = str(value).strip().replace(",", "")
        return float(text) if text else None
    except (TypeError, ValueError):
        return None


def find_coord(row):
    """Find latitude/longitude columns or Bristol-like coordinate pair."""
    for lat_name in ("lat", "latitude", "y", "northing"):
        for lon_name in ("lon", "lng", "longitude", "x", "easting"):
            lat = numeric(row.get(lat_name))
            lon = numeric(row.get(lon_name))
            if lat is not None and lon is not None:
                return lat, lon

    keys = {lower(k): k for k in row if k is not None}
    lat_key = next((keys[k] for k in keys if "lat" in k), None)
    lon_key = next((keys[k] for k in keys if "lon" in k or "lng" in k), None)
    if lat_key and lon_key:
        lat, lon = numeric(row[lat_key]), numeric(row[lon_key])
        if lat is not None and lon is not None:
            return lat, lon
    return None


def distance(a, b):
    """Approximate distance in kilometres for WGS84 coordinates."""
    lat1, lon1 = a
    lat2, lon2 = b
    if abs(lat1) > 90 or abs(lat2) > 90:
        # A British National Grid eastings/northings value does not need
        # trigonometric latitude conversion.
        return math.hypot(lat1 - lat2, lon1 - lon2) / 1000.0
    rad = math.pi / 180.0
    dlat = (lat2 - lat1) * rad
    dlon = (lon2 - lon1) * rad
    q1 = math.sin(dlat / 2.0) ** 2
    q2 = math.cos(lat1 * rad) * math.cos(lat2 * rad) * math.sin(dlon / 2.0) ** 2
    return 6371.0088 * 2 * math.asin(math.sqrt(q1 + q2))


def nearest_distance(house, places):
    if not places:
        return None
    hc = find_coord(house)
    if hc is None:
        return None
    distances = [distance(hc, coord) for place in places
                 if (coord := find_coord(place)) is not None]
    return min(distances) if distances else None


def main():
    raw_dir = RAW_DIR.resolve()
    files = sorted(raw_dir.glob("*.csv"))

    categories = {"house": [], "school": [], "business": []}
    all_rows = []
    for path in files:
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if not reader.fieldnames:
                continue
            for row in reader:
                all_rows.append(row)

                text = " ".join(
                    str(row.get(field, "")) for field in reader.fieldnames
                ).lower()
                name = " ".join(str(row.get(field, "")).lower()
                                 for field in reader.fieldnames
                                 if "name" in lower(field) or "type" in lower(field) or "class" in lower(field))

                filename = lower(path.stem)
                if any(word in filename or word in name for word in ("school", "college", "academy", "nursery")):
                    categories["school"].append(row)
                elif any(word in filename or word in name for word in ("business", "shop", "office", "amenity", "store", "retail", "work")):
                    categories["business"].append(row)
                elif any(word in filename or word in text for word in ("house", "property", "listing", "home", "address")):
                    categories["house"].append(row)

    # Fall back to a coordinate-bearing table when filenames do not classify it.
    if not categories["house"]:
        for row in all_rows:
            if find_coord(row) is not None:
                text = " ".join(str(v).lower() for v in row.values())
                if not any(word in text for word in ("school", "college", "academy", "business", "shop", "office", "store", "retail")):
                    categories["house"].append(row)

    houses = categories["house"]
    schools = categories["school"]
    businesses = categories["business"]

    ranked = []
    for house in houses:
        school_km = nearest_distance(house, schools)
        business_km = nearest_distance(house, businesses)

        if school_km is None:
            school_score = 0.0
        else:
            school_score = 1.0 / (1.0 + school_km)
        if business_km is None:
            business_score = 0.0
        else:
            business_score = 1.0 / (1.0 + business_km)

        average = (school_score + business_score) / 2.0
        ranked.append({**house,
                       "nearest_school_km": "" if school_km is None else round(school_km, 3),
                       "nearest_business_km": "" if business_km is None else round(business_km, 3),
                       "closeness_score": round(average, 6)})

    ranked.sort(key=lambda row: row["closeness_score"], reverse=True)

    fieldnames = []
    for row in ranked:
        for key in row:
            if key not in fieldnames:
                fieldnames.append(key)

    with OUTPUT.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(ranked)


if __name__ == "__main__":
    main()
