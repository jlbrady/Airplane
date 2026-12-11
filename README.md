# Overhead

**What plane am I looking at, and where is it going?**

Point the dial the way you're facing and Overhead lists the planes in that part of the sky:
airline, route, height, distance and where to look ("NE, 12° above horizon"). Live at
**[planes.jamesbrady.dev](https://planes.jamesbrady.dev)**.

<p>
  <img src="docs/screenshot-desktop.png" alt="Overhead on a desktop: a map with a view cone and planes, the compass dial, and the list of planes in view" width="720">
  <img src="docs/screenshot-phone.png" alt="Overhead on a phone" width="180">
</p>

## How it works

```mermaid
flowchart LR
    B[Browser] -- "/api/visible" --> CDN[Vercel CDN]
    CDN --> V[FastAPI]
    V -- "/api/area, via CDN" --> L[adsb.lol]
    L -. fallback .-> F[adsb.fi]
    F -. both down .-> D[Recorded demo]
    V -- callsign --> R[adsbdb routes]
```

- **Positions** come from adsb.lol, then adsb.fi. If both are down, a labelled demo snapshot
  is shown. Requests are rounded and CDN-cached for 15 s, so nearby visitors share them.
- **Filtering** drops planes that are on the ground, stale, too far, outside your view or
  below the horizon, and counts each so an empty list can say why.
- **Height above the horizon** allows for the curve of the earth.
- **Routes** come from adsbdb. A route the plane is clearly not flying is marked
  *unconfirmed*.

## Run locally

Needs [uv](https://docs.astral.sh/uv/) and [Node.js 24](https://nodejs.org/); works on
macOS, Linux and Windows.

```sh
uv sync && npm --prefix web ci && npm --prefix web run build
uv run uvicorn overhead.api.app:app --reload     # http://localhost:8000
```

Or with Docker: `docker build -t overhead . && docker run --rm -p 8000:8000 overhead`.

- Frontend hot reload: `npm --prefix web run dev` (port 5173, proxies `/api` to 8000).
- Command line: `uv run overhead --lat 42.37 --lon -71.06 --bearing 20`.
- Settings are optional environment variables, listed in [.env.example](.env.example).
- Checks: `uv run ruff check . && uv run mypy && uv run pytest` and
  `npm --prefix web run check`. CI runs these and a Docker build on every push.

## Deploy

**Vercel.** Import this repo in Vercel and deploy. The settings are already in
[vercel.json](vercel.json) and [pyproject.toml](pyproject.toml). Then:

1. Set `OVERHEAD_AREA_BASE_URL` to the public URL, so visitors share upstream requests.
2. Add the domain under **Settings → Domains**.
3. Register the domain with [Stadia Maps](https://client.stadiamaps.com/) for map tiles.
   Until then, the map uses muted OpenStreetMap tiles.

OpenSky blocks cloud hosts, so it is off by default.

**Docker.** The [Dockerfile](Dockerfile) builds one image that runs anywhere on port 8000.

## Data and licences

| Data | Source | Terms |
| --- | --- | --- |
| Positions | [adsb.lol](https://www.adsb.lol/), [adsb.fi](https://adsb.fi/) | ODbL 1.0; adsb.fi non-commercial with attribution |
| Routes | [adsbdb](https://www.adsbdb.com/) | Looked up live, never stored |
| Airports | [OurAirports](https://ourairports.com/data/) | Public domain |
| Airlines | [VRS standing data](https://github.com/vradarserver/standing-data) | CC0 1.0 |
| Map | [Stadia Maps](https://stadiamaps.com/), [Stamen](https://stamen.com/), [OpenMapTiles](https://openmaptiles.org/), [OpenStreetMap](https://www.openstreetmap.org/copyright) | © contributors |

The code is [MIT licensed](LICENSE). Details on the bundled data are in
[LICENSES.md](src/overhead/data/LICENSES.md).

## Limitations

- Routes come from a callsign database, not the flight plan, so some may be out of date.
- Private planes rarely have routes. Coverage depends on volunteer receivers.
- Positions refresh every 30 s for two minutes, then pause until you press Refresh or
  change the view, to save requests. Heights above the horizon assume you are at sea level.
- Phone compasses are easily disturbed. The dial is the dependable input.
- adsb.lol allows about 500 requests a day per IP without a key. Caching shares requests
  between visitors. If the limit is hit, the app says when to retry or shows the demo.
