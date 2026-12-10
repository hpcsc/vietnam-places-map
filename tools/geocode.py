"""Geocode the Vietnam places CSV with Nominatim, caching every lookup.

Writes geocoded.json: a list of rows with lat/lon/tier/resolved.
Tiers describe how much the sheet actually pinned the place:
  address - the street address in the sheet matched a point
  name    - the venue name matched a point in the right city
  area    - only the neighbourhood matched; the pin is a neighbourhood centre
  none    - nothing matched; the pin is the city centre
"""

import csv
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.environ.get("PLACES_CSV", os.path.join(HERE, "places.csv"))
CACHE_PATH = os.path.join(HERE, "nominatim-cache.json")
OUT_PATH = os.path.join(HERE, "geocoded.json")

BBOX = {
    "Sapa": (22.05, 22.60, 103.60, 104.10),
    "Hanoi": (20.70, 21.40, 105.40, 106.20),
    "Phu Quoc": (9.80, 10.60, 103.70, 104.30),
    "Ho Chi Minh City": (10.30, 11.25, 106.20, 107.30),
}

CITY_CENTRE = {
    "Sapa": (22.3364, 103.8438),
    "Hanoi": (21.0285, 105.8542),
    "Phu Quoc": (10.2270, 103.9640),
    "Ho Chi Minh City": (10.7769, 106.7009),
}

NAME_STOPWORDS = {
    "cafe", "caffe", "coffee", "ca", "phe", "restaurant", "nha", "hang", "hotel",
    "bar", "spa", "resort", "bakery", "dessert", "house", "center", "centre",
    "shop", "store", "garden", "beach", "villa", "bungalow", "studio", "studios",
    "kitchen", "dining", "market", "street", "bridge", "show", "mountain",
    "village", "tower", "museum", "bistro", "lounge", "club", "grill", "brew",
    "branch", "saigon", "hanoi", "sapa", "phu", "quoc", "food", "drinks",
    "tea", "teabar", "matcha", "gelato", "bake", "brunch", "night", "the",
    "and", "walking", "view", "viewpoint", "town", "city", "lake", "area",
}

GENERIC_TAIL = {
    "village", "beach", "waterfall", "bridge", "park", "market", "street",
    "road", "restaurant", "cafe", "hotel", "resort", "spa", "show", "area",
    "viewpoint", "tower", "museum", "temple", "pagoda", "island",
}

NOT_IN_POST = re.compile(
    r"not in post|not verified|no fixed address|no street address|area only|"
    r"street name only|street / area only|branch not specified|multiple branches|"
    r"two branches|multiple locations|address not|no street number|street only|"
    r"dm for location|brands from list|outside the main hubs|outside town|"
    r"route|journey|islands\b",
    re.I,
)

ADDRESS_NUMBER = re.compile(r"^\s*(?:no\.?\s*)?\d{1,4}[a-z]?\b", re.I)
FLOOR_PREFIX = re.compile(
    r"^(?:\d{1,2}(?:st|nd|rd|th) floor|ground floor|inside[^,]*),\s*", re.I
)

# Streets, districts and transit lines are the fallback, never the headline.
NON_POI = {"highway", "place", "boundary", "waterway", "route", "railway"}
ADMIN = {"place", "boundary"}

CITY_TOKENS = {
    "ho chi minh city": {"ho chi minh"},
    "hanoi": {"ha noi"},
    "sapa": {"sa pa", "sapa"},
    "phu quoc": {"phu quoc"},
}

# An attraction named after a hotel is a namesake, not the attraction.
MISMATCH = {
    "Attraction": {"hotel", "guest_house", "hostel", "apartment", "restaurant", "cafe",
                   "bar", "fast_food", "clothes", "shoes", "convenience", "supermarket"},
    "Food": {"hotel", "attraction", "peak", "museum"},
    "Shop": {"restaurant", "cafe", "hotel", "attraction"},
    "Accommodation": {"restaurant", "cafe", "attraction"},
}


def strip_accents(text):
    return "".join(
        ch for ch in unicodedata.normalize("NFD", text) if unicodedata.category(ch) != "Mn"
    )


def norm(text):
    return re.sub(r"[^a-z0-9 ]+", " ", strip_accents(text).lower()).split()


def address_core(address):
    """The address part before the reliability note, first branch only."""
    core = address.split(";")[0].split(" — ")[0]
    return re.sub(r"^[—\-\s]+", "", core).strip(" ,")


def looks_precise(core):
    if not core or NOT_IN_POST.search(core):
        return False
    bare = FLOOR_PREFIX.sub("", core)
    return bool(ADDRESS_NUMBER.match(bare))


def city_in_bounds(city, lat, lon):
    box = BBOX.get(city)
    if not box:
        return False
    south, north, west, east = box
    return south <= lat <= north and west <= lon <= east


def http_get(url):
    """curl rather than urllib: this python has no CA bundle wired up."""
    raw = subprocess.run(
        ["curl", "-sS", "--max-time", "30", "-A",
         "vietnam-places-map/1.0 (personal travel notes)", url],
        capture_output=True,
        check=True,
    ).stdout
    return json.loads(raw.decode("utf-8"))


def load_cache():
    if os.path.exists(CACHE_PATH):
        with open(CACHE_PATH) as fh:
            return json.load(fh)
    return {}


def save_cache(cache):
    tmp = CACHE_PATH + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(cache, fh, ensure_ascii=False)
    os.replace(tmp, CACHE_PATH)


def search(query, cache, pause=1.1):
    key = query.lower()
    if key in cache:
        return cache[key]
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
        {"q": query, "format": "jsonv2", "limit": 8, "addressdetails": 0}
    )
    for attempt in range(3):
        try:
            result = http_get(url)
            break
        except Exception as exc:
            print(f"  ! {exc} ({query})", file=sys.stderr)
            time.sleep(2 + attempt * 3)
    else:
        result = None
    cache[key] = result
    save_cache(cache)
    time.sleep(pause)
    return result


def name_tokens(name):
    return [t for t in norm(name) if len(t) >= 4 and t not in NAME_STOPWORDS]


def matched_name(name, display_name):
    tokens = name_tokens(name)
    if not tokens:
        return False
    haystack = " ".join(norm(display_name))
    return any(t in haystack for t in tokens)


def mentions_city(city, display_name):
    tokens = CITY_TOKENS.get(city.lower())
    haystack = " ".join(norm(display_name))
    return not tokens or any(token in haystack for token in tokens)


def rank(results, city, require_name=None, group=None):
    """In-bounds hits: named matches first, admin areas before stray POIs."""
    scored = []
    for index, row in enumerate(results or []):
        lat, lon = float(row["lat"]), float(row["lon"])
        if not city_in_bounds(city, lat, lon):
            continue
        category = row.get("category")
        if category in NON_POI and not mentions_city(city, row.get("display_name", "")):
            continue
        if group and row.get("type") in MISMATCH.get(group, set()):
            continue
        poi = category not in NON_POI and int(row.get("place_rank", 0)) >= 20
        matched = bool(require_name) and matched_name(require_name, row.get("display_name", ""))
        if require_name and not matched and not poi:
            continue
        penalty = 0 if matched else 1
        if category in NON_POI:
            penalty += 3
        scored.append((penalty, index, row))
    scored.sort(key=lambda item: (item[0], item[1]))
    return [row for _, _, row in scored]


CITY_ALIASES = {
    "ho chi minh city": {"thanh pho ho chi minh", "ho chi minh city", "saigon", "sai gon"},
    "hanoi": {"ha noi", "thanh pho ha noi", "hanoi"},
    "sapa": {"sa pa", "sapa", "thi xa sa pa", "thanh pho sa pa"},
    "phu quoc": {"phu quoc", "thanh pho phu quoc", "dac khu phu quoc"},
}


def is_city_itself(city, display_name):
    first = strip_accents(display_name.split(",")[0]).strip().lower()
    return first in CITY_ALIASES.get(city.lower(), set())


def pick_area(city, query, cache):
    """A neighbourhood centroid: admin area or landmark, never a road or a rail line."""
    hits = [
        row for row in rank(search(query, cache), city)
        if row.get("category") not in {"highway", "railway", "route", "waterway"}
        and not is_city_itself(city, row.get("display_name", ""))
    ]
    if not hits:
        return None
    admin = [row for row in hits if row.get("category") in ADMIN]
    return (admin or hits)[0]


def name_variants(name):
    """Sheet names carry asides (`— show`, `(Kissing Bridge)`); try both forms."""
    base = re.sub(r"\s*\([^)]*\)", "", name.split(" — ")[0]).split(" / ")[0].strip(" ,")
    variants = [base] if base else []

    for inner in re.findall(r"\(([^)]*)\)", name):
        inner = re.split(r"\s+(?:show|area|local|branch|budget|guide)\b", inner)[0]
        inner = inner.split(" — ")[0].strip(" ,")
        if len(inner) > 3 and inner not in variants:
            variants.append(inner)

    words = base.split()
    if len(words) > 1 and words[-1].lower() in GENERIC_TAIL:
        shortened = " ".join(words[:-1])
        if shortened not in variants:
            variants.append(shortened)

    if name not in variants and not re.search(r"[()/—]", name):
        variants.insert(0, name)
    return variants[:3]


def area_variants(group, city):
    """Neighbourhood phrases from the sheet's grouping, finest first."""
    text = re.sub(r"\([^)]*\)", "", group)
    halves = [part for part in re.split(r"\s+[—–-]\s+", text) if part.strip()]
    if len(halves) > 1:
        halves = [halves[1], halves[0]]
    phrases = []
    for half in halves:
        for chunk in re.split(r"\s*/\s*|\s*,\s*", half):
            chunk = chunk.strip(" ,")
            if len(chunk) < 3 or chunk.lower() == city.lower():
                continue
            if NOT_IN_POST.search(chunk) or chunk.lower() in {"address not in post"}:
                continue
            if chunk not in phrases:
                phrases.append(chunk)
    return phrases[:4]


def group_of(category):
    head = category.split(" - ")[0]
    return head if head in {"Food", "Attraction", "Shop", "Accommodation"} else "Other"


def name_score(variant, group, row):
    """Lower is better: exact name beats a name the match merely contains."""
    segment = norm(row.get("display_name", "").split(",")[0])
    tokens = name_tokens(variant)
    joined = " ".join(norm(variant))
    matched = [token for token in tokens if token in segment]
    if joined and joined == " ".join(segment):
        band = 0
    elif tokens and len(matched) == len(tokens):
        band = 1
    elif matched:
        band = 2
    else:
        band = 3
    extra = len(set(segment) - set(tokens))
    return band * 2 + min(extra, 4) * 0.1


# A handful of marquee sights whose English names OSM indexes only in
# Vietnamese; the search falls back to a street of the same name instead.
OVERRIDES = {
    ("Ho Chi Minh City", "Notre-Dame Cathedral Basilica of Saigon"): (10.7798, 106.6990),
    ("Ho Chi Minh City", "Bui Vien Walking Street"): (10.7677, 106.6931),
    ("Ho Chi Minh City", "Saigon Book Street"): (10.7794, 106.6999),
    ("Ho Chi Minh City", "Ho Chi Minh City Museum of Fine Arts"): (10.7699, 106.6995),
    ("Ho Chi Minh City", "The Cafe Apartments"): (10.7736, 106.7041),
    ("Ho Chi Minh City", "Landmark 81"): (10.7951, 106.7218),
    ("Sapa", "Fansipan"): (22.3034, 103.7754),
    ("Phu Quoc", "Ham Ninh Fishing Village"): (10.1696, 104.0198),
}


def geocode_row(row, cache):
    pinned = OVERRIDES.get((row["city"], row["name"]))
    if pinned:
        return {
            "tier": "pin",
            "lat": pinned[0],
            "lon": pinned[1],
            "resolved": "coordinate known for this landmark",
            "query": "",
        }
    city = row["city"]
    core = address_core(row["address"])
    name = row["name"]
    group = group_of(row["category"])
    tried = set()

    if looks_precise(core):
        for query in (f"{core}, Vietnam", f"{core}, {city}, Vietnam"):
            if query.lower() in tried:
                continue
            tried.add(query.lower())
            hits = rank(search(query, cache), city, group=group)
            if hits:
                hit = hits[0]
                return {
                    "tier": "address",
                    "lat": float(hit["lat"]),
                    "lon": float(hit["lon"]),
                    "resolved": hit.get("display_name", ""),
                    "query": query,
                }

    for variant in name_variants(name):
        candidates = []
        for query in (f"{variant}, {city}, Vietnam", f"{variant}, Vietnam"):
            if query.lower() in tried:
                continue
            tried.add(query.lower())
            for hit in rank(search(query, cache), city, require_name=variant, group=group):
                candidates.append((name_score(variant, group, hit), hit, query))
        if candidates:
            candidates.sort(key=lambda item: item[0])
            score, hit, query = candidates[0]
            return {
                "tier": "name",
                "lat": float(hit["lat"]),
                "lon": float(hit["lon"]),
                "resolved": hit.get("display_name", ""),
                "query": query,
            }

    for phrase in area_variants(row["nearby_group"], city):
        for query in (f"{phrase}, {city}, Vietnam", f"{phrase}, Vietnam"):
            if query.lower() in tried:
                continue
            tried.add(query.lower())
            hit = pick_area(city, query, cache)
            if hit:
                return {
                    "tier": "area",
                    "lat": float(hit["lat"]),
                    "lon": float(hit["lon"]),
                    "resolved": hit.get("display_name", ""),
                    "query": query,
                }

    lat, lon = CITY_CENTRE[city]
    return {"tier": "none", "lat": lat, "lon": lon, "resolved": "", "query": ""}


def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None

    with open(CSV_PATH, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    cache = load_cache()
    out = []
    for index, row in enumerate(rows[:limit] if limit else rows):
        result = geocode_row(row, cache)
        out.append({**row, "address_core": address_core(row["address"]),
                    "precise": looks_precise(address_core(row["address"])), **result})
        tier = result["tier"]
        print(f"{index + 1:3d}/{len(rows)} {tier:7s} {row['name'][:40]:40s} {row['city'][:6]}",
              flush=True)
        with open(OUT_PATH, "w") as fh:
            json.dump(out, fh, ensure_ascii=False, indent=1)

    counts = {}
    for item in out:
        counts[item["tier"]] = counts.get(item["tier"], 0) + 1
    print("\n" + json.dumps(counts, indent=1))


if __name__ == "__main__":
    main()
