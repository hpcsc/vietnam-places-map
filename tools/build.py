"""Fold geocoded.json into the single-file map."""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GEOCODED = os.path.join(HERE, "geocoded.json")
TEMPLATE = os.path.join(HERE, "map.tmpl.html")
TARGET = os.path.join(HERE, "index.html")

FIELDS = ("name", "category", "city", "nearby_group", "address", "address_core",
          "source_post_url", "lat", "lon", "tier")


def main():
    target = sys.argv[1] if len(sys.argv) > 1 else TARGET
    rows = json.load(open(GEOCODED))

    seen = set()
    places = []
    for row in rows:
        key = (row["city"], row["name"].strip().lower(), row["address"].strip().lower())
        if key in seen:
            continue
        seen.add(key)
        places.append({field: row[field] for field in FIELDS})

    places.sort(key=lambda p: (p["city"], p["nearby_group"], p["name"]))

    data = json.dumps(places, ensure_ascii=False, separators=(",", ":"))
    data = data.replace("</", "<\\/")

    html = open(TEMPLATE).read().replace("__DATA__", data)
    os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
    with open(target, "w", encoding="utf-8") as fh:
        fh.write(html)

    tiers = {}
    for place in places:
        tiers[place["tier"]] = tiers.get(place["tier"], 0) + 1
    print(f"{len(places)} places -> {target} ({os.path.getsize(target) / 1024:.0f} KB)")
    print(json.dumps(tiers, indent=1))


if __name__ == "__main__":
    main()
