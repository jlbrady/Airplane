# Bundled data and licences

The code in this repository is MIT-licensed. The data files in this folder come from
other projects and keep their own licences.

| File | Source | Licence |
| --- | --- | --- |
| `airports.csv` | [OurAirports](https://ourairports.com/data/) `airports.csv`, trimmed to large and medium airports plus any with scheduled service | Public domain |
| `airlines.csv` | [Virtual Radar Server standing data](https://github.com/vradarserver/standing-data), `airlines/schema-01/airlines.csv`, trimmed to airlines with an ICAO code | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| `demo/positions.json` | One recorded snapshot from the [adsb.lol](https://www.adsb.lol/) API over Boston | [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1.0/): contains information from adsb.lol, made available under the Open Database License |
| `demo/routes.json` | Routes for the demo callsigns from the Virtual Radar Server standing data, `routes/schema-01` | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |

Regenerate the airport and airline tables with `uv run python scripts/build_reference_data.py`,
and the demo snapshot with `uv run python scripts/record_demo.py`.

Route data from adsbdb is looked up live and never stored here: its route data may not be
copied or republished without permission from its authors.
