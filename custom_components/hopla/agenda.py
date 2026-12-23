"""L'agenda de la famille : jours d'école, vacances, jours fériés et événements.

Hopla l'expose par semaines (`/api/v1/families/agenda/week`) : pour chaque jour,
s'il y a école, les vacances ou le jour férié qui tombent dessus, et les
événements (ajoutés par un parent ou venus d'un calendrier suivi).
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, tzinfo
from typing import Any

from homeassistant.components.calendar import CalendarEvent


def day_on(days: list[dict[str, Any]], when: date) -> dict[str, Any] | None:
    """Le jour de l'agenda qui tombe à cette date, s'il est connu."""
    wanted = when.isoformat()
    return next((day for day in days if day.get("date") == wanted), None)


def _time_of(value: Any) -> time | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return time.fromisoformat(value[:5])
    except ValueError:
        return None


def day_events(day: dict[str, Any], tz: tzinfo, names: dict[int, str],
               categories: dict[int, str] | None = None) -> list[CalendarEvent]:
    """Les événements d'un jour, en événements de calendrier (toute la journée sans heure)."""
    try:
        when = date.fromisoformat(str(day.get("date")))
    except ValueError:
        return []
    events: list[CalendarEvent] = []
    for event in day.get("events") or []:
        start_time = _time_of(event.get("startTime"))
        end_time = _time_of(event.get("endTime"))
        who = ", ".join(names[m] for m in event.get("members") or [] if m in names)
        category = (categories or {}).get(event.get("categoryId") or 0)
        description = "\n".join(part for part in (category, who) if part)
        start: datetime | date
        end: datetime | date
        if start_time is None:
            start, end = when, when + timedelta(days=1)
        else:
            start = datetime.combine(when, start_time, tzinfo=tz)
            end = datetime.combine(when, end_time, tzinfo=tz) if end_time and end_time > start_time \
                else start + timedelta(hours=1)
        events.append(CalendarEvent(
            summary=str(event.get("name") or ""), start=start, end=end, description=description,
            uid=f"hopla_agenda_{event.get('id')}_{when.isoformat()}"))
    return events


def day_marks(day: dict[str, Any], tz: tzinfo) -> list[CalendarEvent]:
    """Les vacances et le jour férié d'un jour, en événements de toute la journée."""
    try:
        when = date.fromisoformat(str(day.get("date")))
    except ValueError:
        return []
    marks: list[CalendarEvent] = []
    for key, label in (("holiday", "holiday"), ("public", "public")):
        name = day.get(key)
        if name:
            marks.append(CalendarEvent(summary=str(name), start=when, end=when + timedelta(days=1),
                                       uid=f"hopla_agenda_{label}_{when.isoformat()}"))
    return marks
