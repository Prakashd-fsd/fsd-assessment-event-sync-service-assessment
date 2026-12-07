from src.reconcile import parse_crm_date, parse_calendar_date, parse_time, reconcile_meetings


def test_normalizes_supported_dates_and_times():
    assert parse_crm_date("03-15/2025") == "2025-03-15"
    assert parse_crm_date("2025-03-15") == "2025-03-15"
    assert parse_calendar_date("2025-03-13T19:00:00Z") == "2025-03-13"
    assert parse_time("2025-03-21T09:00:00") == "09:00"
    assert parse_time("09:30") == "09:30"


def test_reconciles_matches_and_source_only_records():
    crm = [
        {
            "crm_id": "CRM-1",
            "subject": "Pinnacle Update",
            "client_name": "Kevin",
            "client_company": "Pinnacle Group",
            "relationship_owner": "James Wu",
            "meeting_date": "2025-03-17",
            "meeting_time": "11:00",
            "meeting_type": "In-Person",
            "location": "Boston Office",
            "status": "Confirmed",
        },
        {
            "crm_id": "CRM-2",
            "subject": "Unique CRM",
            "client_name": None,
            "client_company": None,
            "relationship_owner": "Sarah Chen",
            "meeting_date": "2025-04-02",
            "meeting_time": "11:00",
            "status": "Tentative",
        },
    ]
    calendar = [
        {
            "event_id": "CAL-1",
            "title": "Investor Update - Pinnacle",
            "organizer": "james.wu@firma.com",
            "attendees": ["kevin@pinnacle.com"],
            "start_time": "2025-03-17T11:00:00",
            "end_time": "2025-03-17T12:00:00",
            "location": "Boston Office - Room 301",
            "status": "confirmed",
        },
        {
            "event_id": "CAL-2",
            "title": "Only Calendar",
            "organizer": "priya.sharma@firma.com",
            "attendees": [],
            "start_time": "2025-03-20T18:00:00",
            "end_time": "2025-03-20T20:00:00",
            "location": None,
            "status": "tentative",
        },
    ]

    result = reconcile_meetings(crm, calendar)
    assert result["summary"]["reconciledCount"] == 1
    assert result["summary"]["crmOnlyCount"] == 1
    assert result["summary"]["calendarOnlyCount"] == 1
