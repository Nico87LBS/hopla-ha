"""Les calendriers : échéances projetées, tâches en cours et journal d'activité."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from homeassistant.core import HomeAssistant

from custom_components.hopla import calendar as cal
from custom_components.hopla.model import HoplaChoreHistory

from helpers import make_member, make_task, setup_entry

UTC = timezone.utc
START = datetime(2026, 12, 21, 8, 0, tzinfo=UTC)  # un lundi


def task(**fields: Any) -> Any:
    return make_task(nextDueDate=START.isoformat(), **fields)


@pytest.mark.parametrize(("fields", "expected"), [
    ({"frequencyType": "once"}, None),
    ({"frequencyType": "adaptive"}, None),
    ({"frequencyType": "unknown"}, None),
    ({"frequencyType": "daily"}, START + timedelta(days=1)),
    ({"frequencyType": "weekly"}, START + timedelta(days=7)),
    ({"frequencyType": "monthly"}, datetime(2027, 1, 21, 8, tzinfo=UTC)),
    ({"frequencyType": "yearly"}, datetime(2027, 12, 21, 8, tzinfo=UTC)),
    ({"frequencyType": "interval", "frequency": 3, "frequencyMetadata": {"unit": "hours"}},
     START + timedelta(hours=3)),
    ({"frequencyType": "interval", "frequency": 2, "frequencyMetadata": {"unit": "days"}}, START + timedelta(days=2)),
    ({"frequencyType": "interval", "frequency": 2, "frequencyMetadata": {"unit": "weeks"}},
     START + timedelta(weeks=2)),
    ({"frequencyType": "interval", "frequency": 2, "frequencyMetadata": {"unit": "months"}},
     datetime(2027, 2, 21, 8, tzinfo=UTC)),
    ({"frequencyType": "interval", "frequency": 2, "frequencyMetadata": {"unit": "years"}},
     datetime(2028, 12, 21, 8, tzinfo=UTC)),
    ({"frequencyType": "interval", "frequency": 2, "frequencyMetadata": {"unit": "lustres"}}, None),
    ({"frequencyType": "days_of_the_week", "frequencyMetadata": {"days": ["Wednesday"]}},
     datetime(2026, 12, 23, 8, tzinfo=UTC)),
    ({"frequencyType": "days_of_the_week", "frequencyMetadata": {"days": []}}, None),
    ({"frequencyType": "days_of_the_week",
      "frequencyMetadata": {"days": ["friday"], "weekPattern": "week_of_month", "occurrences": [1]}},
     datetime(2027, 1, 1, 8, tzinfo=UTC)),
    ({"frequencyType": "days_of_the_week",
      "frequencyMetadata": {"days": ["friday"], "weekPattern": "week_of_month", "weekNumbers": [-1]}}, None),
    ({"frequencyType": "days_of_the_week",
      "frequencyMetadata": {"days": ["friday"], "weekPattern": "week_of_month", "occurrences": [-1]}},
     datetime(2026, 12, 25, 8, tzinfo=UTC)),
    ({"frequencyType": "days_of_the_week",
      "frequencyMetadata": {"days": ["friday"], "weekPattern": "week_of_quarter", "occurrences": [-1]}},
     datetime(2026, 12, 25, 8, tzinfo=UTC)),
    ({"frequencyType": "days_of_the_week",
      "frequencyMetadata": {"days": ["friday"], "weekPattern": "week_of_quarter", "occurrences": [1]}},
     datetime(2027, 1, 1, 8, tzinfo=UTC)),
    ({"frequencyType": "days_of_the_week", "frequencyMetadata": {"days": ["friday"], "weekPattern": "autre",
                                                                "occurrences": [1]}}, None),
    ({"frequencyType": "days_of_the_week",
      "frequencyMetadata": {"days": ["friday"], "weekPattern": "week_of_month"}}, None),
    ({"frequencyType": "day_of_the_month", "frequency": 31, "frequencyMetadata": {"months": ["january"]}},
     datetime(2027, 1, 31, 8, tzinfo=UTC)),
    ({"frequencyType": "day_of_the_month", "frequency": 15, "isRolling": True,
      "frequencyMetadata": {"months": ["march"], "time": "2026-12-21T09:30:00Z"}},
     datetime(2027, 3, 15, 9, 30, tzinfo=UTC)),
    ({"frequencyType": "day_of_the_month", "frequency": 40, "frequencyMetadata": {"months": ["march"]}}, None),
    ({"frequencyType": "day_of_the_month", "frequency": 5, "frequencyMetadata": {"months": []}}, None),
])
def test_next_due_mirrors_hopla(fields: dict[str, Any], expected: datetime | None) -> None:
    assert cal._schedule_next_due(task(**fields), START) == expected


def test_week_pattern_helpers() -> None:
    day = datetime(2026, 12, 25, tzinfo=UTC)
    assert cal._get_nth_occurrence_in_month(day) == 4
    assert cal._is_last_occurrence_in_month(day)
    assert cal._is_last_occurrence_in_quarter(day)
    assert cal._get_nth_occurrence_in_quarter(day) == 13
    assert cal._add_years(datetime(2028, 2, 29, tzinfo=UTC), 1).day == 28
    assert cal._add_months(datetime(2026, 1, 31, tzinfo=UTC), 1).day == 28
    assert cal._month_last_day(2026, 12) == 31


def test_metadata_helpers_survive_bad_values() -> None:
    odd = make_task(frequencyMetadata={"time": "pas une date", "timezone": "Nulle/Part", "days": "lundi",
                                       "months": "mars", "unit": 3, "weekPattern": "", "occurrences": ["x"]})
    assert cal._metadata_time(odd) is None
    assert cal._metadata_timezone(odd) == timezone.utc
    assert cal._metadata_days(odd) == [] and cal._metadata_months(odd) == []
    assert cal._metadata_unit(odd) is None and cal._metadata_week_pattern(odd) == "every_week"
    assert cal._metadata_occurrences(odd) == []
    assert cal._metadata_dict(make_task(frequencyMetadata="x")) == {}
    zoned = make_task(frequencyMetadata={"timezone": "Europe/Paris", "days": ["Monday", 3, ""], "months": ["May"]})
    assert str(cal._metadata_timezone(zoned)) == "Europe/Paris"
    assert cal._metadata_days(zoned) == ["monday"] and cal._metadata_months(zoned) == ["may"]


def test_events_are_all_day_without_a_time() -> None:
    day = make_task(nextDueDate="2026-12-21T00:00:00Z")
    event = cal._task_to_event(day, [make_member(2, "Elena")])
    assert event is not None and event.start == datetime(2026, 12, 21).date()
    assert cal._task_to_event(make_task(), []) is None
    assert cal._event_end(datetime(2026, 12, 21).date(), timedelta(hours=1)) == datetime(2026, 12, 22).date()


def test_occurrences_are_projected_in_the_range() -> None:
    weekly = task(frequencyType="weekly", assignedTo=2)
    events = cal._generate_occurrences(weekly, [make_member(2, "Elena")], START - timedelta(days=1),
                                       START + timedelta(days=22))
    assert len(events) == 4
    assert "Elena" in events[0].description
    assert cal._generate_occurrences(make_task(), [], START, START + timedelta(days=3)) == []
    once = cal._generate_occurrences(task(frequencyType="once"), [], START, START + timedelta(days=30))
    assert len(once) == 1


def test_a_running_task_is_one_event() -> None:
    running = task(status=1, startTime=START.isoformat())
    assert len(cal._generate_occurrences(running, [], START - timedelta(hours=1), START + timedelta(hours=1))) == 1
    assert cal._generate_occurrences(running, [], START + timedelta(days=1), START + timedelta(days=2)) == []
    no_start = make_task(status=2)
    assert cal._generate_occurrences(no_start, [], START, START + timedelta(days=1)) == []


def history(**fields: Any) -> HoplaChoreHistory:
    return HoplaChoreHistory.from_json({"id": 1, "choreId": 1, "status": 1, "completedBy": 2, "assignedTo": 3,
                                        "notes": "bravo", "dueDate": START.isoformat(), **fields})


@pytest.mark.parametrize("fields", [
    {"performedAt": START.isoformat()},
    {"performedAt": START.isoformat(), "duration": 600},
    {"startTime": START.isoformat(), "endTime": (START + timedelta(minutes=5)).isoformat()},
    {"startTime": START.isoformat(), "endTime": START.isoformat()},
])
def test_history_rows_become_events(fields: dict[str, Any]) -> None:
    event = cal._history_to_event(history(**fields), {1: make_task()}, [make_member(2, "Elena")])
    assert event is not None and event.summary.startswith("Completed: ")
    assert "Completed by: Elena" in event.description and "bravo" in event.description
    assert event.end > event.start


def test_history_without_date_or_task() -> None:
    assert cal._history_to_event(history(), {}, []) is None
    event = cal._history_to_event(history(performedAt=START.isoformat(), status=42), {}, [])
    assert event is not None and event.summary == "Logged: Hopla chore 1"


async def test_calendar_entities(hass: HomeAssistant, mock_config_entry: Any, mock_client: Any) -> None:
    now = datetime.now(UTC)
    mock_client.async_get_tasks.return_value = [
        make_task(id=1, name="Dans une heure", nextDueDate=(now + timedelta(hours=1)).isoformat()),
        make_task(id=2, name="Hier", nextDueDate=(now - timedelta(days=3)).isoformat()),
        make_task(id=3, name="Inactive", isActive=False, nextDueDate=now.isoformat()),
        make_task(id=4, name="Sans date"),
        make_task(id=5, name="En cours", status=1),
    ]
    mock_client.async_get_task_detail.return_value = make_task(id=5, startTime=now.isoformat(), duration=60)
    mock_client.async_get_task_history.return_value = [
        HoplaChoreHistory.from_json({"id": 9, "choreId": 1, "status": 1, "performedAt": now.isoformat()})]
    await setup_entry(hass, mock_config_entry)
    states = {s.name: s for s in hass.states.async_all("calendar")}
    assert len(states) == 3
    start = (now - timedelta(days=1)).isoformat()
    end = (now + timedelta(days=2)).isoformat()
    for entity_id in [s.entity_id for s in states.values() if "agenda" not in s.entity_id]:
        response = await hass.services.async_call(
            "calendar", "get_events", {"entity_id": entity_id, "start_date_time": start, "end_date_time": end},
            blocking=True, return_response=True)
        assert entity_id in response
    assert any(s.attributes.get("message") == "Dans une heure" for s in states.values())
    mock_client.async_get_task_detail.assert_awaited()
