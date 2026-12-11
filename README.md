# Overhead

**What plane am I looking at, and where is it going?**

Point the dial the way you're facing. Overhead lists the planes in that part of the sky,
nearest first: airline, flight, origin and destination city, height, distance, and where to
look ("NE, 12° above horizon"). It uses live, open ADS-B data and works on your phone.

Live at **[planes.jamesbrady.dev](https://planes.jamesbrady.dev)**.

<p>
  <img src="docs/screenshot-desktop.png" alt="Overhead on a desktop: a map of Boston with a view cone and plane markers, the compass dial, and a list of planes in view" width="720">
  <img src="docs/screenshot-phone.png" alt="Overhead on a phone" width="180">
</p>

## How it works

```mermaid
flowchart LR
    B[Browser<br/>map, dial, list] -- "GET /api/visible<br/>rounded lat/lon, bearing, fov, radius" --> CDN[Vercel CDN<br/>s-maxage=15]
    CDN --> V["/api/visible<br/>(FastAPI)"]
    V -- "same 0.1° cell, 110 km" --> A["/api/area<br/>(via the CDN)"]
    A --> L[adsb.lol] 
    A -. fallback .-> F[adsb.fi]
    A -. both down .-> D[Recorded demo]
    V -- "callsign → route" --> R[adsbdb]
    V --> X[Bundled airports<br/>and airlines]
```

1. **Positions.** The browser rounds your position to about 1 km and your bearing to 5°, so
   nearby visitors ask for identical URLs and the CDN answers most of them. On the server,
   every view inside a 0.1° grid cell reads the same 110 km area through `/api/area`, which is
   also CDN-cached, so one upstream request serves a whole neighbourhood for 15 seconds.
   adsb.lol is tried first, then adsb.fi. If both fail, a recorded snapshot over Boston is
   shown, clearly labelled as demo data.
2. **Filtering.** Planes are dropped if they are on the ground, their position is over a
   minute old, they are beyond your distance, outside your field of view, or below the
   horizon. Each count is kept, so an empty list can say *why* it is empty. Planes almost
   straight up are kept whatever way you face.
3. **Height above the horizon** is computed on a spherical earth, so a plane 100 km away at
   10,000 m sits lower than flat-earth trigonometry says.
4. **Routes.** Airline callsigns are looked up in adsbdb, concurrently, with a time budget and
   a cache. One rule decides the result: the first source with both ends wins and sources are
   never mixed; bundled airport and airline data only fill gaps. If the plane is far off the
   great-circle path between those airports, the route is marked *unconfirmed*, since callsign
   databases go stale.

The same pipeline powers a command-line version (`overhead`).

## Run it locally

You need [uv](https://docs.astral.sh/uv/) and [Node.js 24](https://nodejs.org/). These
commands work the same on macOS, Linux and Windows (PowerShell).

```sh
uv sync && npm --prefix web ci && npm --prefix web run build
uv run uvicorn overhead.api.app:app --reload
```

Open <http://localhost:8000>. With Docker instead:

```sh
docker build -t overhead . && docker run --rm -p 8000:8000 overhead
```

**Frontend development** with hot reload: run the API as above on port 8000, then
`npm --prefix web run dev` and open <http://localhost:5173> (Vite proxies `/api`).

**Command line:**

```sh
uv run overhead                                   # Boston, facing NNE
uv run overhead --lat 51.47 --lon -0.45 --bearing 270 --fov 120 --radius-km 50 --units metric
```

### Configuration

Everything is optional and set by environment variables; [.env.example](.env.example) lists
each one with its default. For local runs, copy it to `.env` (gitignored). Nothing secret
is needed: the public feeds work without keys.

### Checks

```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
npm --prefix web run check        # eslint, tsc, vitest
```

Tests never touch the network. GitHub Actions runs all of this, plus a Docker build and
smoke test, on every push.

## Deploy

### Vercel (primary)

One Vercel project serves both the FastAPI app (as a Python function) and the built
frontend (from the CDN). The configuration is in [vercel.json](vercel.json) and the
`[tool.vercel]` table of [pyproject.toml](pyproject.toml).

1. Import this repository in Vercel. Leave the framework preset as detected (FastAPI) and
   the root directory as the repository root.
2. In **Settings → Environment Variables**, set `OVERHEAD_AREA_BASE_URL` to the site's public
   URL (for example `https://planes.jamesbrady.dev`) so visitors share upstream requests.
   Add any other variables from `.env.example` you want to change. Secrets, if any, go only
   here.
3. Deploy. Check `/api/health` and the page.
4. Map tiles: create a free [Stadia Maps](https://client.stadiamaps.com/) account and add the
   production domain under domain authentication. Until then, the map falls back to muted
   OpenStreetMap tiles.

To deploy from the command line instead: `npx vercel@latest` (preview) and
`npx vercel@latest --prod`.

OpenSky is reachable from home networks but not from Vercel (it blocks large cloud
providers), so it is off by default.

### Docker (fallback)

The [Dockerfile](Dockerfile) builds the API and frontend into one image that runs anywhere
containers do (Fly.io, Railway, a VPS). It listens on port 8000, runs as a non-root user
and has a health check. Pass configuration with `-e` or `--env-file`.

## Data sources and licences

| Data | Source | Licence / terms |
| --- | --- | --- |
| Live positions | [adsb.lol](https://www.adsb.lol/) | [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1.0/) |
| Live positions (backup) | [adsb.fi](https://adsb.fi/) | Free for personal, non-commercial use, with attribution |
| Live positions (optional, CLI) | [OpenSky Network](https://opensky-network.org/) | OpenSky terms of use |
| Routes | [adsbdb](https://www.adsbdb.com/) | Looked up live; not stored or republished |
| Airports (bundled) | [OurAirports](https://ourairports.com/data/) | Public domain |
| Airlines, demo routes (bundled) | [Virtual Radar Server standing data](https://github.com/vradarserver/standing-data) | CC0 1.0 |
| Demo snapshot (bundled) | adsb.lol | ODbL 1.0 |
| Map tiles | [Stadia Maps](https://stadiamaps.com/), [Stamen Design](https://stamen.com/), [OpenMapTiles](https://openmaptiles.org/), [OpenStreetMap](https://www.openstreetmap.org/copyright) | Stadia terms; © OpenStreetMap contributors |

Details are in [src/overhead/data/LICENSES.md](src/overhead/data/LICENSES.md).
`scripts/build_reference_data.py` and `scripts/record_demo.py` rebuild the bundled data.

## Known limitations

- **Routes can be wrong.** They come from a callsign database, not the flight plan. Overhead
  flags routes the plane is clearly not flying, but can't catch every stale one.
- **Small and private planes** usually have no route, and some aircraft don't broadcast a
  callsign. Coverage depends on volunteer receivers, so remote areas may show nothing.
- **Positions are a few seconds old** and refresh every 30 seconds; an airliner at cruise covers
  about 7 km in that time.
- **Height above the horizon assumes you are at sea level**, and doesn't account for
  terrain, buildings or atmospheric refraction.
- **The device compass** depends on the phone's sensors and is easily disturbed by metal or
  magnets nearby; the dial is the dependable input.
- **Free-tier limits.** adsb.lol allows about 500 requests a day per IP without a key. The
  shared CDN caching keeps usage low, but a sudden spike of visitors in many different places
  could hit the limit; the app then says when to try again, or shows the demo.

## Project layout

```
src/overhead/
  core/        pure logic: geometry, visibility, routes, explanations (no I/O)
  providers/   adsb.lol / adsb.fi, OpenSky, adsbdb, demo data, CDN area reader
  data/        bundled airports, airlines, demo snapshot (and their licences)
  api/         FastAPI app and response schemas
  service.py   fetch → filter → enrich, with explicit fallbacks
  cli.py       command-line interface
web/           Vite + TypeScript + Tailwind frontend (styles shared with jamesbrady.dev)
tests/         pytest suite (no network)
```

## Licence

The code is [MIT licensed](LICENSE). Bundled and live data keep their own licences and
terms, listed under [Data sources and licences](#data-sources-and-licences).
