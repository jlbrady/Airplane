# Flight Destination Tracker

Clean starter structure for a Python app with:
- `src` package layout
- CLI entry point
- pytest setup
- live nearby flight data from OpenSky, then local viewpoint filtering
- per-aircraft fallback route enrichment for visible flights that initially lack route data
- automatic OpenSky OAuth client-credentials auth via a local git-ignored credential file
- fixed Boston observer location at 50 Causeway St

## Quick start

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .[dev]
$env:PYTHONPATH="src"
python -m flight_tracker
pytest
```
