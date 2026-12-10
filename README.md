# Vietnam places map

An interactive map of 264 places saved for a Vietnam trip: 39 in Sapa, 43 in
Hanoi, 36 on Phu Quoc and 146 in Ho Chi Minh City. Each place has the street
address or venue from the source sheet, a link to Google Maps and a link to the
post it came from.

The page is live at **https://vietnam.pnguyen.au/**.

It is one self-contained HTML file: all places are embedded as JSON, so it also
works when opened straight from disk.

## What a pin means

| tier | meaning |
| --- | --- |
| `address` | the sheet's street address matched a point |
| `name` | the venue name matched a point in the right city |
| `pin` | a hand-written coordinate from `OVERRIDES` (English names OSM indexes only in Vietnamese) |
| `area` | only the neighbourhood matched; the pin is a neighbourhood centre |
| `none` | nothing matched; listed in the page but not pinned |

Pins whose street address or venue was found are solid. Neighbourhood pins are
hollow and fanned out on a small spiral so they stay clickable.

## Rebuild

The page is generated from the geocoded rows, the map config and a template:

```sh
python3 tools/build.py site/index.html
```

`tools/map.config.json` holds everything that names the place: the page title,
the country, the first view, and the cities with their bounds, centre and
aliases. `tools/geocoded.json` holds the geocoded rows, so a rebuild makes no
network requests. `tools/places.csv` is the source sheet. `tools/geocode.py`
regenerates the row data from it with OpenStreetMap's Nominatim; it caches every
lookup in `tools/nominatim-cache.json`, so only new or edited rows hit the
network, and it reads a different sheet when `PLACES_CSV` names one. Nominatim
allows one request per second and the script waits to stay inside that.

See [docs/build.md](docs/build.md) for the pipeline diagrams and the tier
decision.

### Another trip

1. Put the new sheet in `tools/places.csv`, with the same six columns.
2. Set `title`, `heading`, `site`, `country`, `user_agent` and `cities` in
   `tools/map.config.json`. Each city needs `name`, `centre` and `bbox`, and can
   have `short`, `tokens`, `names` and `search`. The `bbox` order is south,
   north, west, east. `name_stopwords` holds the local words that must not
   count as a venue name.
3. Run `python3 tools/geocode.py`. Check the `area` and `none` rows, because a
   new country usually needs its own `OVERRIDES` and `name_stopwords`.
4. Run `python3 tools/build.py site/index.html`.

A city in the sheet but not in the config stops the build with a message, so a
new city cannot deploy without a tab and a centre.

## Basemap

The tiles come from Esri's cached services: `World_Street_Map` in light mode and
`Canvas/World_Dark_Gray_Base` in dark mode. They need no API key and no referer,
so the page works opened from disk. CARTO's raster tiles were dropped because
they started requiring a key on 25 September 2026.

See [docs/basemaps.md](docs/basemaps.md) for the comparison with the other free
providers, the reason for the raster choice, and the steps to change provider.

## Deploy

Every push to `main` builds `site/index.html` and uploads it to GitHub Pages
through `.github/workflows/pages.yml`.
