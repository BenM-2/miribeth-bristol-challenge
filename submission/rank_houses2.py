from contextlib import contextmanager
from pathlib import Path
import csv
import math
import re

# Folder holding the CSVs, resolved relative to this script (not the cwd)
RAW_DIR = Path(__file__).resolve().parent / ".." / "data" / "raw"
OUTPUT = Path("ranked_houses.csv")

CITY = "BRISTOL"           # keep price-paid rows with this town ("" = keep all)
POSTCODE_PREFIXES = ("BS",)  # only keep postcodes starting with these

# Land Registry Price Paid Data has no header row
PP_COLUMNS = [
    "transaction_id", "price", "date", "postcode", "property_type",
    "new_build", "tenure", "paon", "saon", "street", "locality",
    "town", "district", "county", "ppd_category", "record_status",
]

PC_REGEX = re.compile(r"\b([A-Z]{1,2}\d[A-Z\d]?)\s*(\d[A-Z]{2})\b")
ENCODINGS = ("utf-8-sig", "cp1252", "latin-1")

# File-name keywords used to classify files in data/raw
LOOKUP_WORDS = ("postcode", "onspd", "doogal")
SCHOOL_WORDS = ("school", "edubase", "gias", "establishment")
BUSINESS_WORDS = ("business", "shop", "retail", "amenity", "premises",
                  "licen", "osm")

PC_NAMES = ("postcode", "pcds", "pcd", "pcd7", "pcd8", "post code",
            "post_code", "postal code")
LAT_NAMES = ("lat", "latitude")
LON_NAMES = ("long", "lon", "lng", "longitude")


# ----------------------------------------------------------------- helpers

def norm_pc(value):
    """'bs5 7ls ' -> 'BS57LS' so postcodes match across files."""
    return "".join(str(value).split()).upper()


def in_area(pc):
    return not POSTCODE_PREFIXES or pc.startswith(POSTCODE_PREFIXES)


def numeric(value):
    try:
        text = str(value).strip().replace(",", "")
        return float(text) if text else None
    except (TypeError, ValueError):
        return None


def valid_latlon(lat, lon):
    # ONSPD uses 99.999999 for terminated postcodes with no location
    return (lat is not None and lon is not None
            and -90 <= lat <= 90 and -180 <= lon <= 180
            and lat != 0 and not (lat == 99.999999))


def distance(a, b):
    """Haversine distance in km between (lat, lon) pairs."""
    lat1, lon1 = a
    lat2, lon2 = b
    rad = math.pi / 180.0
    dlat = (lat2 - lat1) * rad
    dlon = (lon2 - lon1) * rad
    q = (math.sin(dlat / 2) ** 2
         + math.cos(lat1 * rad) * math.cos(lat2 * rad) * math.sin(dlon / 2) ** 2)
    return 6371.0088 * 2 * math.asin(math.sqrt(q))


def detect_encoding(path):
    for enc in ENCODINGS[:-1]:
        try:
            with path.open("r", encoding=enc, newline="") as stream:
                for _ in stream:
                    pass
            return enc
        except UnicodeDecodeError:
            continue
    return ENCODINGS[-1]  # latin-1 never fails


@contextmanager
def open_table(path):
    """Open a headed CSV with encoding fallback and stripped header names."""
    with path.open("r", encoding=detect_encoding(path), newline="") as stream:
        reader = csv.DictReader(stream)
        reader.fieldnames = [(h or "").strip() for h in (reader.fieldnames or [])]
        yield reader


def pick(fieldnames, names, contains=(), startswith=()):
    """Find the column matching one of `names` (case-insensitive)."""
    lowered = {f.lower(): f for f in fieldnames if f}
    for n in names:
        if n in lowered:
            return lowered[n]
    for low, orig in lowered.items():
        if any(c in low for c in contains) or low.startswith(tuple(startswith) or ("\0",)):
            return orig
    return None


def find_columns(fieldnames):
    pc = pick(fieldnames, PC_NAMES, contains=("postcode", "post code", "post_code"))
    lat = pick(fieldnames, LAT_NAMES, startswith=("lat",))
    lon = pick(fieldnames, LON_NAMES, startswith=("lon", "lng"))
    return pc, lat, lon


def classify(path):
    stem = path.stem.lower()
    if stem.startswith("pp-"):
        return "pp"
    if any(w in stem for w in LOOKUP_WORDS):
        return "lookup"
    if any(w in stem for w in SCHOOL_WORDS):
        return "school"
    if any(w in stem for w in BUSINESS_WORDS):
        return "business"
    return None


# ------------------------------------------------------------------ loaders

def read_houses(files):
    """Price Paid Data: headerless, 16 columns."""
    houses = []
    for path in files:
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            for rec in csv.reader(stream):
                if len(rec) < len(PP_COLUMNS):
                    continue
                row = dict(zip(PP_COLUMNS, rec))
                if CITY and row["town"].strip().upper() != CITY:
                    continue
                if not norm_pc(row["postcode"]):
                    continue
                houses.append(row)
    return houses


def load_postcode_lookup(files):
    """{normalised postcode: (lat, lon)} from Doogal / ONSPD style files."""
    lookup = {}
    for path in files:
        with open_table(path) as reader:
            pc_key, lat_key, lon_key = find_columns(reader.fieldnames)
            if not (pc_key and lat_key and lon_key):
                print(f"Skipping {path.name}: need postcode, lat and long columns "
                      f"(found {reader.fieldnames[:8]}...)")
                continue
            for row in reader:
                pc = norm_pc(row.get(pc_key, ""))
                if not pc or not in_area(pc):
                    continue
                lat, lon = numeric(row.get(lat_key)), numeric(row.get(lon_key))
                if valid_latlon(lat, lon):
                    lookup[pc] = (lat, lon)
    return lookup


def row_postcode(row, pc_key):
    """Postcode from the postcode column, else found inside any cell."""
    if pc_key:
        pc = norm_pc(row.get(pc_key, ""))
        if len(pc) > 3 and PC_REGEX.fullmatch(pc[:-3] + " " + pc[-3:]):
            return pc
    text = " ".join(str(v) for v in row.values() if isinstance(v, str)).upper()
    m = PC_REGEX.search(text)
    return norm_pc("".join(m.groups())) if m else None


def load_places(files, lookup, label):
    """Unique (lat, lon) points for schools/businesses.

    Uses lat/lon columns when present, otherwise the postcode via `lookup`.
    GIAS files are filtered to open establishments.
    """
    coords = set()
    for path in files:
        before = len(coords)
        total = 0
        with open_table(path) as reader:
            pc_key, lat_key, lon_key = find_columns(reader.fieldnames)
            status_key = pick(reader.fieldnames, ("establishmentstatus (name)",))
            for row in reader:
                total += 1
                if status_key and row.get(status_key, "").strip().lower() != "open":
                    continue
                lat = numeric(row.get(lat_key)) if lat_key else None
                lon = numeric(row.get(lon_key)) if lon_key else None
                if valid_latlon(lat, lon):
                    coords.add((lat, lon))
                    continue
                pc = row_postcode(row, pc_key)
                if pc and in_area(pc) and pc in lookup:
                    coords.add(lookup[pc])
        print(f"  {label}: {path.name}: {len(coords) - before} locations "
              f"from {total} rows")
    return list(coords)


# ------------------------------------------------------------------ scoring

def nearest(coord, places):
    """Distance in km to the closest place (cheap planar pre-pass, then haversine)."""
    if not places or coord is None:
        return None
    lat, lon = coord
    k = math.cos(lat * math.pi / 180.0)
    best, best_d = None, float("inf")
    for p in places:
        dy = p[0] - lat
        dx = (p[1] - lon) * k
        d = dx * dx + dy * dy
        if d < best_d:
            best, best_d = p, d
    return distance(coord, best)


def main():
    raw_dir = RAW_DIR.resolve()
    groups = {"pp": [], "lookup": [], "school": [], "business": []}
    for path in sorted(raw_dir.glob("*.csv")):
        kind = classify(path)
        if kind:
            groups[kind].append(path)
        else:
            print(f"Ignoring {path.name} (name not recognised)")

    if not groups["pp"]:
        raise SystemExit(f"No pp-*.csv files found in {raw_dir}")
    if not groups["lookup"]:
        raise SystemExit(
            "No postcode lookup found. Save the Doogal/ONSPD CSV in data/raw/ "
            "with 'postcode' in the file name (e.g. postcodes.csv)."
        )

    lookup = load_postcode_lookup(groups["lookup"])
    print(f"postcodes with coordinates: {len(lookup)}")
    schools = load_places(groups["school"], lookup, "schools")
    businesses = load_places(groups["business"], lookup, "businesses")
    print(f"schools: {len(schools)}, businesses: {len(businesses)}")
    if not schools:
        print("Warning: no school locations loaded")
    if not businesses:
        print("No business locations loaded: ranking on schools only")

    houses = read_houses(groups["pp"])
    print(f"house sales read: {len(houses)}")

    cache = {}  # postcode -> (coord, school_km, business_km)
    ranked = []
    skipped = 0
    for house in houses:
        pc = norm_pc(house["postcode"])
        if pc not in cache:
            coord = lookup.get(pc)
            cache[pc] = (coord, nearest(coord, schools), nearest(coord, businesses))
        coord, school_km, business_km = cache[pc]
        if coord is None:
            skipped += 1
            continue

        school_score = 0.0 if school_km is None else 1.0 / (1.0 + school_km)
        business_score = 0.0 if business_km is None else 1.0 / (1.0 + business_km)
        # Average only over the categories that were actually loaded
        scores = []
        if schools:
            scores.append(school_score)
        if businesses:
            scores.append(business_score)
        entry = {**house, "lat": coord[0], "lon": coord[1]}
        if schools:
            entry["nearest_school_km"] = "" if school_km is None else round(school_km, 3)
        if businesses:
            entry["nearest_business_km"] = "" if business_km is None else round(business_km, 3)
        entry["closeness_score"] = round(sum(scores) / len(scores), 6) if scores else 0.0
        ranked.append(entry)

    print(f"houses ranked: {len(ranked)}, skipped (postcode not in lookup): {skipped}")
    if not ranked:
        raise SystemExit("Nothing to write.")

    ranked.sort(key=lambda r: r["closeness_score"], reverse=True)
    with OUTPUT.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(ranked[0].keys()))
        writer.writeheader()
        writer.writerows(ranked)
    print(f"wrote {OUTPUT}")


if __name__ == "__main__":
    main()
