import json
from pathlib import Path

from fastapi import FastAPI, Query
from fastapi.staticfiles import StaticFiles

from src.reconcile import reconcile_meetings

BASE_DIR = Path(__file__).resolve().parent


def load_json(filename: str) -> list[dict]:
    with (BASE_DIR / "data" / filename).open("r", encoding="utf-8") as file:
        return json.load(file)


crm_events = load_json("crm_events.json")
calendar_events = load_json("calendar_events.json")
reconciliation = reconcile_meetings(crm_events, calendar_events)

app = FastAPI(title="Event Sync Service", version="1.0.0")


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", **reconciliation["summary"]}


@app.get("/api/summary")
def summary() -> dict:
    return reconciliation["summary"]


@app.get("/api/meetings")
def meetings(
    source: str | None = Query(default=None),
    status: str | None = Query(default=None),
    date: str | None = Query(default=None),
    search: str | None = Query(default=None),
) -> dict:
    filtered = reconciliation["meetings"]

    if source:
        filtered = [meeting for meeting in filtered if source in meeting["sources"]]
    if status:
        filtered = [
            meeting for meeting in filtered
            if meeting["status"].lower() == status.lower()
        ]
    if date:
        filtered = [meeting for meeting in filtered if meeting["date"] == date]
    if search:
        needle = search.strip().lower()
        filtered = [
            meeting for meeting in filtered
            if needle in " ".join(
                str(meeting[field])
                for field in ("title", "client", "company", "location", "owner")
                if meeting[field]
            ).lower()
        ]

    return {"count": len(filtered), "meetings": filtered}


@app.get("/api/reconciliation")
def reconciliation_api() -> dict:
    return reconciliation


app.mount("/", StaticFiles(directory=BASE_DIR / "public", html=True), name="public")
