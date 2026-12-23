"""L'agenda de la famille : jours d'école, congés et calendrier."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import aiohttp
import pytest
from homeassistant.core import HomeAssistant

from custom_components.hopla import agenda
from custom_components.hopla.api import HoplaApiClient
from helpers import URL, make_member, setup_entry

PARIS = ZoneInfo("Europe/Paris")


def days_from(start: date, **overrides: Any) -> list[dict[str, Any]]:
    out = []
    for i in range(7):
        d = start + timedelta(days=i)
        out.append({"date": d.isoformat(), "weekday": d.strftime("%A").lower(), "school": d.weekday() < 5,
                    "holiday": "", "public": "", "events": [], **overrides.get(str(i), {})})
    return out


def test_day_helpers() -> None:
    days = days_from(date(2026, 12, 21), **{"1": {"events": [
        {"id": 4, "name": "Judo", "startTime": "17:30", "endTime": "18:30", "members": [2, 9], "categoryId": 1},
        {"id": 5, "name": "Anniversaire", "members": []},
        {"id": 6, "name": "Court", "startTime": "10:00", "endTime": "09:00"},
        {"id": 7, "name": "Sans fin", "startTime": "bientôt"}]}, "2": {"holiday": "Noël", "public": "Noël"}})
    assert agenda.day_on(days, date(2026, 12, 22)) is days[1] and agenda.day_on(days, date(2027, 1, 1)) is None
    events = agenda.day_events(days[1], PARIS, {2: "Elena"})
    assert [e.summary for e in events] == ["Judo", "Anniversaire", "Court", "Sans fin"]
    assert events[0].description == "Elena" and events[0].start == datetime(2026, 12, 22, 17, 30, tzinfo=PARIS)
    assert events[0].end == datetime(2026, 12, 22, 18, 30, tzinfo=PARIS)
    assert events[1].start == date(2026, 12, 22) and events[1].end == date(2026, 12, 23)
    assert events[2].end == events[2].start + timedelta(hours=1)
    assert events[3].start == date(2026, 12, 22)
    assert [e.summary for e in agenda.day_marks(days[2], PARIS)] == ["Noël", "Noël"]
    assert agenda.day_events({"date": "pas une date"}, PARIS, {}) == [] and agenda.day_marks({}, PARIS) == []


async def test_api_week(hass: HomeAssistant, aioclient_mock: Any) -> None:
    from homeassistant.helpers.aiohttp_client import async_get_clientsession
    client = HoplaApiClient(URL, "jeton", async_get_clientsession(hass))
    aioclient_mock.get(f"{URL}/api/v1/families/agenda/week", json={"res": [{"date": "2026-12-23"}, "x"]})
    assert await client.async_get_agenda_week("2026-12-23") == [{"date": "2026-12-23"}]
    assert aioclient_mock.mock_calls[0][1].query["from"] == "2026-12-23"
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/api/v1/families/agenda/week", json=[{"date": "2026-12-23"}])
    assert len(await client.async_get_agenda_week("2026-12-23") or []) == 1
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/api/v1/families/agenda/week", json={"res": "x"})
    assert await client.async_get_agenda_week("2026-12-23") == []
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/api/v1/families/agenda/week", status=404)
    assert await client.async_get_agenda_week("2026-12-23") is None
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/api/v1/families/agenda/week", status=500)
    with pytest.raises(aiohttp.ClientError):
        await client.async_get_agenda_week("2026-12-23")


@pytest.fixture
async def loaded(hass: HomeAssistant, mock_config_entry: Any, mock_client: Any) -> Any:
    today = datetime.now(hass.config.time_zone and ZoneInfo(hass.config.time_zone)).date()
    mock_client.async_get_family_members.return_value = [make_member(2, "Elena")]
    mock_client.async_get_agenda_week.return_value = days_from(today, **{
        "0": {"school": False, "holiday": "Vacances de Noël",
              "events": [{"id": 1, "name": "Cinéma", "startTime": "14:00", "endTime": "16:00", "members": [2]}]},
        "1": {"school": True}})
    await setup_entry(hass, mock_config_entry)
    return mock_client


async def test_sensors_say_what_today_and_tomorrow_are(hass: HomeAssistant, loaded: Any) -> None:
    school = hass.states.get("binary_sensor.hopla_school_day")
    off = hass.states.get("binary_sensor.hopla_day_off")
    assert school.state == "off" and school.attributes["tomorrow_school_day"] is True
    assert off.state == "on" and off.attributes["holiday"] == "Vacances de Noël"
    assert off.attributes["public_holiday"] is None and off.attributes["tomorrow_day_off"] is False


async def test_sensors_are_unavailable_without_an_agenda(hass: HomeAssistant, mock_config_entry: Any,
                                                         mock_client: Any) -> None:
    await setup_entry(hass, mock_config_entry)
    assert hass.states.get("binary_sensor.hopla_school_day").state == "unavailable"
    assert hass.states.get("calendar.hopla_family_agenda").state == "unavailable"


async def test_the_calendar_lists_the_week(hass: HomeAssistant, loaded: Any) -> None:
    state = hass.states.get("calendar.hopla_family_agenda")
    assert state is not None and state.state != "unavailable"
    now = datetime.now(ZoneInfo(hass.config.time_zone))
    response = await hass.services.async_call(
        "calendar", "get_events", {"entity_id": "calendar.hopla_family_agenda",
                                   "start_date_time": (now - timedelta(days=1)).isoformat(),
                                   "end_date_time": (now + timedelta(days=3)).isoformat()},
        blocking=True, return_response=True)
    summaries = {e["summary"] for e in response["calendar.hopla_family_agenda"]["events"]}
    assert {"Cinéma", "Vacances de Noël"} <= summaries
