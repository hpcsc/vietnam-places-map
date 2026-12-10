# How the page is built

The repo holds three inputs and a generated file. Two scripts make the file. A
workflow publishes it.

| File | Role |
| --- | --- |
| `tools/places.csv` | The source sheet. One row for each place. |
| `tools/map.config.json` | The title, the country, the first view, and the cities. |
| `tools/map.tmpl.html` | The page template. It holds the style, the script, and two placeholders. |
| `tools/geocode.py` | Turns the sheet into coordinates. |
| `tools/nominatim-cache.json` | The stored answer for each query. The script writes it. |
| `tools/geocoded.json` | The rows with coordinates and a tier. The script writes it. |
| `site/index.html` | The page. The build writes it, and git ignores it. |

## The pipeline

```mermaid
flowchart LR
  csv["tools/places.csv"] --> geo["tools/geocode.py"]
  cfg["tools/map.config.json"] --> geo
  geo <--> cache["tools/nominatim-cache.json"]
  geo --> gj["tools/geocoded.json"]
  gj --> build["tools/build.py"]
  cfg --> build
  tpl["tools/map.tmpl.html"] --> build
  build --> page["site/index.html"]
  page --> wf["GitHub Actions"]
  wf --> live["GitHub Pages"]
```

The geocode step is optional. `tools/geocoded.json` is committed, so a rebuild
of the page makes no network request.

## Geocode step by step

```mermaid
sequenceDiagram
  participant G as geocode.py
  participant C as nominatim-cache.json
  participant N as Nominatim
  participant O as geocoded.json
  G->>C: read the cache
  loop for each row in places.csv
    G->>G: split the address, test for a street number
    alt query is in the cache
      C-->>G: stored answer
    else query is not in the cache
      G->>N: search, one request per second
      N-->>G: hits
      G->>C: save the answer
    end
    G->>G: rank the hits and set the tier
    G->>O: write the rows
  end
```

## The tier decision

```mermaid
flowchart TD
  row["CSV row"] --> over{"city and name in OVERRIDES?"}
  over -->|yes| pin["tier pin"]
  over -->|no| precise{"street number in the address?"}
  precise -->|yes| addrhit["search: address, country"]
  addrhit -->|hit| addr["tier address"]
  addrhit -->|no hit| name["search each name variant"]
  precise -->|no| name
  name -->|hit| named["tier name"]
  name -->|no hit| area["search each area phrase"]
  area -->|hit| areatier["tier area"]
  area -->|no hit| none["tier none, city centre"]
```

A hit must fall inside the city `bbox`, and it must not be a namesake of the
wrong type. For example, a search for an attraction must not match a hotel.

## Build step by step

```mermaid
sequenceDiagram
  participant B as build.py
  participant C as map.config.json
  participant D as geocoded.json
  participant T as map.tmpl.html
  participant O as site/index.html
  B->>C: read the config
  B->>D: read the rows
  B->>B: stop if a row has a city that the config does not list
  B->>B: drop duplicate rows, keep 10 fields
  B->>O: copy the template
  B->>O: replace __CONFIG__ with the config JSON
  B->>O: replace __DATA__ with the places JSON
  B->>O: replace __TITLE__, __SITE__ and __HEADING__
```

The replacement is a string swap, not a template language. Each placeholder
appears one time in `tools/map.tmpl.html`.

## What the browser gets

```mermaid
flowchart TB
  page["site/index.html"]
  page --> cfg["map-config JSON"]
  page --> data["places-data JSON"]
  page --> styleblock["style block"]
  page --> script["script block"]
  script --> cfg
  script --> data
  page --> libs["Leaflet and markercluster from unpkg"]
  page --> tiles["Esri tiles at runtime"]
```

The page holds every place, so it works when a user opens it from disk. The
tiles are the only network request. See [basemaps.md](basemaps.md) for the tile
choice.

## Deploy step by step

```mermaid
sequenceDiagram
  participant Dev as git push
  participant CI as GitHub Actions
  participant P as GitHub Pages
  participant U as Browser
  Dev->>CI: push to main
  CI->>CI: build site/index.html
  CI->>P: upload the artifact and deploy
  U->>P: GET vietnam.pnguyen.au
  P-->>U: the page
  U->>U: fetch tiles from Esri
```

The workflow is `.github/workflows/pages.yml`. It builds the file in CI, because
`site/` is not in the repo.
