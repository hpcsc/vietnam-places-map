"""Fold the map config and the geocoded rows into the single-file map."""

import json
import os
import sys
from html import escape

HERE = os.path.dirname(os.path.abspath(__file__))
GEOCODED = os.path.join(HERE, "geocoded.json")
CONFIG = os.path.join(HERE, "map.config.json")
TEMPLATE = os.path.join(HERE, "map.tmpl.html")
TARGET = os.path.join(os.path.dirname(HERE), "site", "index.html")

FIELDS = ("name", "category", "city", "nearby_group", "address", "address_core",
          "source_post_url", "lat", "lon", "tier")

TEXT_TOKENS = {"__TITLE__": "title", "__SITE__": "site", "__HEADING__": "heading"}


def load_config(rows):
    config = json.load(open(CONFIG))
    for city in config["cities"]:
        for key in ("name", "centre"):
            if key not in city:
                raise SystemExit(f"city {city.get('name')} has no {key} in map.config.json")
    known = {city["name"] for city in config["cities"]}
    unknown = sorted({row["city"] for row in rows} - known)
    if unknown:
        raise SystemExit(f"city not in map.config.json: {', '.join(unknown)}")
    return config


def as_json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def main():
    target = sys.argv[1] if len(sys.argv) > 1 else TARGET
    rows = json.load(open(GEOCODED))
    config = load_config(rows)

    seen = set()
    places = []
    for row in rows:
        key = (row["city"], row["name"].strip().lower(), row["address"].strip().lower())
        if key in seen:
            continue
        seen.add(key)
        places.append({field: row[field] for field in FIELDS})

    places.sort(key=lambda p: (p["city"], p["nearby_group"], p["name"]))

    page = open(TEMPLATE).read()
    page = page.replace("__DATA__", as_json(places))
    page = page.replace("__CONFIG__", as_json(config))
    for token, key in TEXT_TOKENS.items():
        page = page.replace(token, escape(config[key]))

    os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
    with open(target, "w", encoding="utf-8") as fh:
        fh.write(page)

    tiers = {}
    for place in places:
        tiers[place["tier"]] = tiers.get(place["tier"], 0) + 1
    print(f"{len(places)} places -> {target} ({os.path.getsize(target) / 1024:.0f} KB)")
    print(json.dumps(tiers, indent=1))


if __name__ == "__main__":
    main()
