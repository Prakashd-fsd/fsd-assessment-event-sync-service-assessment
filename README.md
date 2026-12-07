# Event Sync Service

This project brings meeting data from the CRM and calendar files together in one place. It includes a small FastAPI backend and a simple web page for browsing meetings and checking where the data came from.

## Running it on Windows

Need Python 3.10 or newer. Open PowerShell in the project folder and run:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1 --port 3000 --reload
```

Once the dependencies are installed, the last command starts the app. Open [http://127.0.0.1:3000](http://127.0.0.1:3000) to use it. Press `Ctrl+C` in PowerShell to stop it.

## What’s included

The service reads `data/crm_events.json` and `data/calendar_events.json` when it starts. It matches likely meetings, keeps records that only appear in one source, and reports differences between matched records.

The web page lets you search and filter the meeting list. Open a meeting’s “View field sources and original values” section to see where each field came from, compare conflicting values, and check the original source record IDs.

## API

- `GET /api/health` — service status and totals
- `GET /api/summary` — counts of matches, unmatched records, conflicts, and duplicates
- `GET /api/meetings` — the reconciled meeting list
- `GET /api/reconciliation` — reconciled meetings with their source records

The meetings endpoint accepts optional `source`, `status`, `date`, and `search` filters. For example:

```powershell
Invoke-RestMethod "http://127.0.0.1:3000/api/meetings?source=calendar"
Invoke-RestMethod "http://127.0.0.1:3000/api/meetings?date=2025-03-21"
Invoke-RestMethod "http://127.0.0.1:3000/api/meetings?search=pinnacle"
```

## How matching works

The records don’t share IDs, so the service uses the meeting date along with names, company, title, and time to find likely matches. It avoids joining records just because they happen on the same day: a client or title clue is needed, and internal meetings need a title match. If it can’t find a good match, it leaves the record on its own rather than silently merging it with something unrelated.

Calendar records that look like duplicates are grouped too. In the supplied data, `CAL-A5` and `CAL-A6` look like two records for the same Pinnacle meeting. Both IDs are kept so the grouping is visible.

The merged view uses CRM details for the title and client context, and calendar details for the meeting time and location when available. When values disagree, both are included in the conflict information and the original records remain available through the API.

The CRM date `03-15/2025` is converted to `2025-03-15`. Missing values are left empty rather than guessed. Calendar timestamps are shown as supplied; no timezone conversion is assumed because the files don’t specify a shared timezone.

## Tests

From the project folder, run:

```powershell
python -m pytest
```

The tests cover supported date/time formats and reconciliation of matched, CRM-only, and calendar-only records.

## AI assistance

I used AI to help with parts and There’s a little more detail in [AI_USAGE.md](./AI_USAGE.md).

## Time spent

Approximately 2 hours 20 minutes.

## Project files

- `app.py` — FastAPI app and API routes
- `src/reconcile.py` — matching and reconciliation logic
- `public/` — web page, styles, and browser code
- `data/` — the provided CRM and calendar data
- `test/` — Python tests
- `requirements.txt` — Python dependencies
- `AI_USAGE.md` — notes on AI assistance
