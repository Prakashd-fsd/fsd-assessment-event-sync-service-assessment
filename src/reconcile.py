import re
from typing import Any


def clean(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def normalize_text(value: Any) -> str:
    text = re.sub(r"[^a-z0-9]+", " ", clean(value).lower()).strip()
    return re.sub(r"\b\d+(st|nd|rd|th)\b", "", text).strip()


def parse_crm_date(value: Any) -> str | None:
    raw = clean(value)
    match = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", raw)
    if match:
        return f"{match[1]}-{match[2]}-{match[3]}"
    match = re.match(r"^(\d{2})-(\d{2})/(\d{4})$", raw)
    if match:
        return f"{match[3]}-{match[1].zfill(2)}-{match[2].zfill(2)}"
    return None


def parse_calendar_date(value: Any) -> str | None:
    match = re.match(r"^(\d{4}-\d{2}-\d{2})", clean(value))
    return match[1] if match else None


def parse_time(value: Any) -> str | None:
    raw = clean(value)
    match = re.search(r"T(\d{2}):(\d{2})", raw)
    if match:
        return f"{match[1]}:{match[2]}"
    match = re.match(r"^(\d{1,2}):(\d{2})$", raw)
    if match:
        return f"{match[1].zfill(2)}:{match[2]}"
    return None


def minutes(value: Any) -> int | None:
    match = re.match(r"^(\d{2}):(\d{2})$", clean(value))
    return int(match[1]) * 60 + int(match[2]) if match else None


def overlap(left: Any, right: Any) -> int:
    left_tokens = {token for token in normalize_text(left).split() if len(token) > 2}
    right_tokens = {token for token in normalize_text(right).split() if len(token) > 2}
    return len(left_tokens & right_tokens)


def entity_matches(crm: dict[str, Any], calendar: dict[str, Any]) -> bool:
    company = normalize_text(crm.get("client_company"))
    title = normalize_text(calendar.get("title"))
    if company and company in title:
        return True

    client = normalize_text(crm.get("client_name"))
    if client and client in title:
        return True
    if company:
        if any(len(token) > 3 and token in title for token in company.split()):
            return True
    if client:
        first = client.split()[0]
        attendees = calendar.get("attendees") or []
        if first and any(first in normalize_text(email) for email in attendees):
            return True
    return False


def organizer_name(email: Any) -> str:
    local = clean(email).split("@")[0]
    return normalize_text(local.replace(".", " "))


def calendar_duplicate(left: dict[str, Any], right: dict[str, Any]) -> bool:
    left_date = parse_calendar_date(left.get("start_time"))
    right_date = parse_calendar_date(right.get("start_time"))
    if not left_date or left_date != right_date:
        return False

    left_time = minutes(parse_time(left.get("start_time")))
    right_time = minutes(parse_time(right.get("start_time")))
    if left_time is not None and right_time is not None and abs(left_time - right_time) > 60:
        return False

    title_overlap = overlap(left.get("title"), right.get("title"))
    left_attendees = left.get("attendees") or []
    right_attendees = right.get("attendees") or []
    shared = [
        email for email in left_attendees
        if email in right_attendees and not normalize_text(email).startswith("external")
    ]
    return title_overlap >= 2 or len(shared) >= 2


def merge_calendar_duplicates(events: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    parent = list(range(len(events)))

    def find(index: int) -> int:
        if parent[index] != index:
            parent[index] = find(parent[index])
        return parent[index]

    def union(left: int, right: int) -> None:
        left_root = find(left)
        right_root = find(right)
        if left_root != right_root:
            parent[right_root] = left_root

    for left in range(len(events)):
        for right in range(left + 1, len(events)):
            if calendar_duplicate(events[left], events[right]):
                union(left, right)

    groups: dict[int, list[dict[str, Any]]] = {}
    for index, event in enumerate(events):
        root = find(index)
        groups.setdefault(root, []).append(event)
    return list(groups.values())


def match_score(crm: dict[str, Any], calendars: list[dict[str, Any]]) -> int:
    crm_date = parse_crm_date(crm.get("meeting_date"))
    score = 0

    for calendar in calendars:
        calendar_date = parse_calendar_date(calendar.get("start_time"))
        if not crm_date or not calendar_date or crm_date != calendar_date:
            continue

        entity_match = entity_matches(crm, calendar)
        title_overlap = overlap(crm.get("subject"), calendar.get("title"))
        is_internal = normalize_text(crm.get("meeting_type")) == "internal"

        if clean(crm.get("client_name")) and not is_internal:
            if not entity_match and title_overlap == 0:
                continue
        elif is_internal:
            qbr_match = (
                "quarterly business review" in normalize_text(crm.get("subject"))
                and "qbr" in normalize_text(calendar.get("title"))
            )
            if title_overlap == 0 and not qbr_match:
                continue

        score += 100
        if entity_match:
            score += 55
        score += min(25, title_overlap * 12)

        crm_time = minutes(crm.get("meeting_time"))
        calendar_time = minutes(parse_time(calendar.get("start_time")))
        if crm_time is not None and calendar_time is not None:
            difference = abs(crm_time - calendar_time)
            if difference == 0:
                score += 30
            elif difference <= 30:
                score += 20
            elif difference <= 120:
                score += 10

        if normalize_text(crm.get("relationship_owner")) in organizer_name(calendar.get("organizer")):
            score += 10
    return score


def normalize_status(value: Any) -> str:
    status = clean(value).lower()
    return status.capitalize() if status else "Unknown"


def conflict_value(crm_value: Any, calendar_value: Any) -> dict[str, str] | None:
    crm_text = clean(crm_value)
    calendar_text = clean(calendar_value)
    if not crm_text or not calendar_text:
        return None
    if normalize_text(crm_text) == normalize_text(calendar_text):
        return None
    return {"crm": crm_text, "calendar": calendar_text}


def reconcile_meetings(
    crm_events: list[dict[str, Any]],
    calendar_events: list[dict[str, Any]],
) -> dict[str, Any]:
    calendar_groups = merge_calendar_duplicates(calendar_events)
    used_groups: set[int] = set()
    meetings: list[dict[str, Any]] = []

    for crm in crm_events:
        best_group: int | None = None
        best_score = 0
        for index, group in enumerate(calendar_groups):
            if index in used_groups:
                continue
            score = match_score(crm, group)
            if score > best_score:
                best_score = score
                best_group = index

        if best_score < 65:
            best_group = None
        if best_group is not None:
            used_groups.add(best_group)

        calendars = calendar_groups[best_group] if best_group is not None else []
        calendar = calendars[0] if calendars else None
        date = parse_crm_date(crm.get("meeting_date"))
        if not date and calendar:
            date = parse_calendar_date(calendar.get("start_time"))
        crm_time = clean(crm.get("meeting_time")) or None
        calendar_time = parse_time(calendar.get("start_time")) if calendar else None

        calendar_locations = list(dict.fromkeys(
            location for location in (clean(item.get("location")) for item in calendars)
            if location
        ))
        location = calendar_locations[0] if calendar_locations else clean(crm.get("location")) or None
        conflicts: dict[str, dict[str, str]] = {}

        title_conflict = conflict_value(crm.get("subject"), calendar.get("title")) if calendar else None
        if title_conflict:
            conflicts["title"] = title_conflict
        time_conflict = conflict_value(crm_time, calendar_time) if calendar else None
        if time_conflict:
            conflicts["time"] = time_conflict
        location_conflict = conflict_value(
            crm.get("location"), "; ".join(calendar_locations)
        ) if calendar else None
        if location_conflict:
            conflicts["location"] = location_conflict
        status_conflict = conflict_value(crm.get("status"), calendar.get("status")) if calendar else None
        if status_conflict:
            conflicts["status"] = status_conflict
        if calendar and normalize_text(crm.get("relationship_owner")):
            organizer = organizer_name(calendar.get("organizer"))
            owner = normalize_text(crm.get("relationship_owner"))
            if owner not in organizer:
                conflicts["owner"] = {
                    "crm": clean(crm.get("relationship_owner")),
                    "calendar": clean(calendar.get("organizer")),
                }

        duplicate_ids = [item["event_id"] for item in calendars] if len(calendars) > 1 else []
        meetings.append({
            "id": crm["crm_id"],
            "title": clean(crm.get("subject")) or (
                clean(calendar.get("title")) if calendar else "Untitled meeting"
            ),
            "date": date,
            "time": crm_time or calendar_time,
            "endTime": parse_time(calendar.get("end_time")) if calendar else None,
            "location": location,
            "client": clean(crm.get("client_name")) or None,
            "company": clean(crm.get("client_company")) or None,
            "owner": clean(crm.get("relationship_owner")) or (
                organizer_name(calendar.get("organizer")).title() if calendar else None
            ),
            "status": normalize_status(crm.get("status") or (calendar.get("status") if calendar else "")),
            "sources": ["crm", "calendar"] if calendar else ["crm"],
            "conflicts": conflicts,
            "provenance": {
                "crm": crm["crm_id"],
                "calendar": [item["event_id"] for item in calendars],
            },
            "sourceRecords": {"crm": crm, "calendar": calendars},
            "duplicateCalendarIds": duplicate_ids,
        })

    for index, group in enumerate(calendar_groups):
        if index in used_groups:
            continue
        calendar = group[0]
        duplicate_ids = [item["event_id"] for item in group] if len(group) > 1 else []
        meetings.append({
            "id": (group[0]["event_id"] if len(group) == 1 else
                   f"CAL-DUP-{'-'.join(item['event_id'] for item in group)}"),
            "title": clean(calendar.get("title")) or "Untitled meeting",
            "date": parse_calendar_date(calendar.get("start_time")),
            "time": parse_time(calendar.get("start_time")),
            "endTime": parse_time(calendar.get("end_time")),
            "location": clean(calendar.get("location")) or None,
            "client": None,
            "company": None,
            "owner": organizer_name(calendar.get("organizer")).title() or None,
            "status": normalize_status(calendar.get("status")),
            "sources": ["calendar"],
            "conflicts": {},
            "provenance": {"crm": None, "calendar": [item["event_id"] for item in group]},
            "sourceRecords": {"crm": None, "calendar": group},
            "duplicateCalendarIds": duplicate_ids,
        })

    meetings.sort(key=lambda meeting: (
        meeting["date"] or "9999",
        meeting["time"] or "99:99",
    ))

    matched = sum(len(meeting["sources"]) == 2 for meeting in meetings)
    crm_only = sum(meeting["sources"] == ["crm"] for meeting in meetings)
    calendar_only = sum(meeting["sources"] == ["calendar"] for meeting in meetings)
    conflict_count = sum(bool(meeting["conflicts"]) for meeting in meetings)
    duplicate_ids = list(dict.fromkeys(
        meeting_id
        for meeting in meetings
        for meeting_id in meeting["duplicateCalendarIds"]
    ))

    return {
        "meetings": meetings,
        "summary": {
            "sourceCounts": {"crm": len(crm_events), "calendar": len(calendar_events)},
            "reconciledCount": matched,
            "crmOnlyCount": crm_only,
            "calendarOnlyCount": calendar_only,
            "conflictCount": conflict_count,
            "duplicateCalendarCount": len(duplicate_ids),
            "duplicateCalendarIds": duplicate_ids,
            "totalMeetings": len(meetings),
        },
    }
