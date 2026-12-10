# Basemaps

This document compares the free basemaps for this map. It gives the reason for
the current choice, Esri raster tiles, and the steps to change the provider.

## What the map needs

The page has these limits:

- It is one HTML file. It must work when a user opens it from disk. A page that
  a user opens from disk sends no referer.
- It must work with no API key and no signup.
- It must work on a phone with no WebGL guarantee.
- It shows 264 pins on a street map. It does not need terrain, 3D buildings, or
  map rotation.
- The traffic is personal and small.

## Raster and vector tiles

A basemap is a set of tiles in a grid. The grid is the same for all providers.
The tile format is different.

| | Raster | Vector |
| --- | --- | --- |
| Tile content | a 256 px image | geometry and attributes in a PBF file |
| Renderer in the browser | an image element | a vector renderer, MapLibre GL or Mapbox GL |
| Label text | the provider draws the text into the image | the browser draws the text from glyph files |
| Style change | a different tile URL | a different style file |
| CPU and battery | low. The browser decodes an image one time. | higher. The browser parses the geometry and draws the scene again on each frame. |
| Rotation and tilt | not possible | possible |
| Client size | Leaflet, already loaded | about 200 KB more JavaScript, plus WebGL and a worker |

Raster is better for this map for these reasons:

1. **No WebGL.** A vector map needs a WebGL renderer. The page uses plain
   Leaflet and DOM markers. A raster tile needs only an image element.
2. **Less CPU and less battery.** The browser decodes each raster tile one time.
   A vector renderer parses the geometry and draws the scene on each frame. A
   phone on a trip has a limited battery.
3. **The provider draws the labels.** The Vietnamese diacritics arrive as pixels
   that the provider rendered with its own font. A vector style needs a glyph
   file with these characters.
4. **Fewer dependencies.** One tile layer and one attribution string. There is no
   style JSON, no sprite, no glyph endpoint, and no version change.
5. **Simple dark mode.** The page uses a second raster URL for dark mode. A
   vector map can change the style at runtime, but this map needs only two fixed
   styles.

Vector tiles are better in these cases:

- The page needs crisp text at all zoom levels, or rotation.
- The page needs more than two styles.
- The page needs a smaller download, or one data source for many styles.
- The page can host its own data as PMTiles.

The 264 DOM markers cost more than the tiles. A vector basemap does not change
that cost.

## Providers

| Provider | Key | Format | Terms | Weakness |
| --- | --- | --- | --- | --- |
| **Esri** (current) | none | raster | Display use with attribution. No published quota. | No service guarantee. The keyless endpoint can start to need a key. |
| **OpenStreetMap** | none | raster | Light use only. The request must send a referer or user agent that identifies the page. | The tile server blocks app-style traffic. It returned an access-denied tile to this page. |
| **OpenFreeMap** | none | vector | Free, no limit, commercial use allowed, attribution | No service guarantee. One maintainer. Needs MapLibre. |
| **VersaTiles** | none | vector | Free, best effort, a rate limit for each IP | No service guarantee. Needs MapLibre. |
| **Maptoolkit** | none | vector | Non-commercial use, or small commercial use. A visible logo is necessary. | No raster tiles. No offline use. The logo is mandatory. |
| **Stadia** | key | raster and vector | Free tier with a quota. Non-commercial use. | Registration, quota, and terms that can change. |
| **MapTiler** | key | raster and vector | Free tier with a quota | Registration, quota, and terms that can change. |
| **Mapbox** | key | raster and vector | Free tier with a quota | Registration, quota, and terms that can change. |
| **CARTO** | key since 25 September 2026 | raster and vector | Paid | The raster tiles that this page used now need a key. |
| **Protomaps, self-host** | none | vector | Your own storage | You do the setup and the weekly data refresh. |

## Recommendation

Keep Esri. It is the best free raster option for this page.

- It needs no key and no referer. A page that a user opens from disk sends no
  referer. OpenStreetMap returned an access-denied tile for this reason.
- The CDN has global coverage at all zoom levels that this map uses.
- It has several styles from one host: street, topographic, gray canvas, and
  imagery.
- Raster tiles work in plain Leaflet, with no WebGL and no extra client code.
- Light personal use is inside the terms with the attribution that the page
  shows.

The caveat is important. This is not a published free tier with a quota. It is a
set of cached tiles with no authentication, on a best-effort basis. CARTO did the
same until it added a key on 25 September 2026. Therefore the tile URL is in one
small function. A provider change is a URL, an attribution string, and a
deployment.

OpenFreeMap is the best free option in general. It has better cartography and
weekly OSM data. But it needs vector tiles, MapLibre GL, WebGL, and trust in a
service with one maintainer.

## Recommendation order

Use this order. Each item costs more work than the item before it. Stop at the
first item that meets the need.

1. **Keep Esri.** The condition is the current one: personal traffic, a raster
   map is enough, and no signup is necessary.
2. **Move to OpenFreeMap.** The condition is a need for sharper text, rotation,
   or better cartography. This is the best free option in general.
3. **Host your own PMTiles.** The condition is no trust in a third party, or a
   need for one fixed style. Build the tiles with Planetiler and host them on
   Cloudflare R2.
4. **Get a key from Stadia or MapTiler.** The condition is commercial use, or
   traffic above a personal scale.
5. **Get a CARTO key.** The condition is a need for the original CARTO look.

## How to change the provider

The function `addBasemap` in `tools/map.tmpl.html` holds the tile URL and the
attribution. The function `basemapUrl` selects the light or dark URL.

To use a different raster provider:

1. Change the two URLs in `basemapUrl`.
2. Change the attribution string in `addBasemap`.
3. Set `maxZoom` to the highest zoom level of the new provider.
4. Run `python3 tools/build.py site/index.html`.
5. Push to `main`. The workflow deploys the page.

To use a vector provider, do these steps also:

1. Add MapLibre GL and `@maplibre/maplibre-gl-leaflet` to the page.
2. Replace the tile layer with a MapLibre layer that loads the style URL.
3. Test the page on a phone, and test the page from disk.

Check these items after a change:

- The tiles load and the labels are correct in Vietnamese.
- The attribution is correct.
- The dark style loads when the operating system uses dark mode.
- The page still works when a user opens it from disk.
