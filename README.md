# Flight Destination Tracker

Clean starter structure for a Python app with:
- `src` package layout
- CLI entry point
- pytest setup
- live flight data from aviationstack

## Quick start

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .[dev]
$env:AVIATIONSTACK_API_KEY="your_api_key"
$env:PYTHONPATH="src"
python -m flight_tracker
pytest
```
