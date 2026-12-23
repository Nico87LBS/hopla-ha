"""Turn each task's and routine's reminders from Hopla into Home Assistant events.

The Hopla server sends no notifications. A task's reminders are offsets from
its due date (negative before, 0 at the due time, positive after), and this
module fires one event at each of those moments so automations can notify the
right person. A reminder can also be counted from the opening or the end of the
task's moment, or be set at a time of the day.
"""
from __future__ import annotations
from collections.abc import Callable, Iterable
from datetime import datetime, time, timedelta, timezone, tzinfo
from typing import Any

EVENT_TASK_REMINDER = "hopla_task_reminder"
EVENT_ROUTINE_REMINDER = "hopla_routine_reminder"

UNITS = {"m": "minutes", "h": "hours", "d": "days"}


def reminder_kind(offset_minutes: int) -> str:
    """Name a reminder by its position relative to the due date."""
    if offset_minutes < 0:
        return "before"
    if offset_minutes > 0:
        return "after"
    return "due"


def _parse(value: Any) -> datetime | None:
    """Read an ISO date from Hopla, or None."""
    if isinstance(value, datetime):
        moment = value
    elif isinstance(value, str) and value:
        try:
            moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _current_moment(task: Any, due: datetime) -> dict[str, Any] | None:
    """Return the moment of today the task is due at, or None."""
    for slot in getattr(task, "slots_today", None) or []:
        at = _parse(slot.get("at"))
        if at is not None and abs((at - due).total_seconds()) < 60:
            return dict(slot)
    return None


def _clock_time(value: Any) -> time | None:
    """Read a "17:00" time of day, or None."""
    try:
        hour, minute = str(value).split(":")
        return time(int(hour), int(minute))
    except ValueError:
        return None


def reminder_plan(task: Any, tz: tzinfo = timezone.utc) -> list[dict[str, Any]]:
    """Return what to fire for each reminder of a task.

    A reminder is counted from the due time (the hour of the moment) unless it
    names another reference: `opens` and `closes` of the moment (the deadline
    of a task without moments) or `clock`, a time of the day on the day of the
    passage, in the family's time zone. A reference the task does not have yet
    (the moment of another day) gives no reminder until it does.
    """
    due = _parse(task.next_due_date)
    if not task.is_active or not task.notification or due is None:
        return []
    slot = _current_moment(task, due)
    opens = _parse(slot.get("opensAt")) if slot else None
    closes = _parse(slot.get("closesAt")) if slot else None
    if closes is None:
        closes = _parse(getattr(task, "deadline", None))
    plans: list[dict[str, Any]] = []
    for template in task.reminder_templates or []:
        ref = template.get("ref") or "at"
        if ref == "clock":
            clock = _clock_time(template.get("clock"))
            if clock is None:
                continue
            day = due.astimezone(tz).date()
            when = datetime.combine(day, clock, tzinfo=tz).astimezone(timezone.utc)
            ref_offset = 0
        else:
            unit = UNITS.get(template.get("unit"))
            value = template.get("value")
            if unit is None or not isinstance(value, (int, float)):
                continue
            base = {"at": due, "opens": opens, "closes": closes}.get(ref)
            if base is None:
                continue
            offset = timedelta(**{unit: value})
            when = base + offset
            ref_offset = int(offset.total_seconds() // 60)
        plans.append({
            "when": when, "ref": ref, "ref_offset": ref_offset,
            "offset": int((when - due).total_seconds() // 60),
            "slot": slot, "closes": closes,
        })
    return plans


def task_reminders(task: Any, tz: tzinfo = timezone.utc) -> list[tuple[datetime, int]]:
    """Return (fire time, offset in minutes from the due time) for each reminder."""
    return [(plan["when"], plan["offset"]) for plan in reminder_plan(task, tz)]


def routine_reminder_plan(routine: dict[str, Any], tz: tzinfo = timezone.utc, now: datetime | None = None) -> list[dict[str, Any]]:
    """Return what to fire for each reminder of a routine.

    A routine's reminders are counted, as a task's, before, at or after its
    opening (`opens`) or its end (`closes`), or at a time of the day (`clock`,
    in the family's time zone). The opening and the end need the hours the
    routine has today; a routine nobody has a step in today (not one of its
    days) or that everybody finished has nothing to announce.
    """
    members = [m for m in routine.get("members") or [] if m.get("total", 0) > 0]
    todo = [m for m in members if not m.get("finished")]
    opens, closes = _parse(routine.get("opens_at")), _parse(routine.get("closes_at"))
    plans: list[dict[str, Any]] = []
    if not todo:
        return plans
    for template in routine.get("reminders") or []:
        ref = template.get("ref") or "opens"
        if ref == "clock":
            clock = _clock_time(template.get("clock"))
            if clock is None:
                continue
            day = (opens or now or datetime.now(timezone.utc)).astimezone(tz).date()
            when = datetime.combine(day, clock, tzinfo=tz).astimezone(timezone.utc)
            offset = 0
        else:
            unit = UNITS.get(template.get("unit"))
            value = template.get("value")
            base = {"opens": opens, "closes": closes}.get(ref)
            if unit is None or not isinstance(value, (int, float)) or base is None:
                continue
            delta = timedelta(**{unit: value})
            when, offset = base + delta, int(delta.total_seconds() // 60)
        plans.append({"when": when, "ref": ref, "offset": offset, "todo": todo,
                      "opens": opens, "closes": closes})
    return plans


class ReminderScheduler:
    """Keep one timer per upcoming reminder, in step with the latest tasks.

    `schedule(when, action)` must return a function that cancels the timer.
    """

    def __init__(
        self,
        schedule: Callable[[datetime, Callable[..., Any]], Callable[[], None]],
        fire: Callable[[str, dict[str, Any]], Any],
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        self._schedule = schedule
        self._fire = fire
        self._now = now
        self._timers: dict[Any, Callable[[], None]] = {}
        self._payloads: dict[Any, dict[str, Any]] = {}

    def update(
        self,
        tasks: Iterable[Any],
        members: Iterable[Any],
        entry_id: str,
        tz: tzinfo = timezone.utc,
        routines: Iterable[dict[str, Any]] = (),
    ) -> None:
        """Schedule new reminders and cancel those that no longer apply."""
        names = {member.user_id: member.display_name or member.username for member in members}
        now = self._now()
        wanted: dict[Any, tuple[datetime, dict[str, Any]]] = {}
        groups: dict[Any, Any] = {}
        for task in tasks:
            for plan in reminder_plan(task, tz):
                when = plan["when"]
                if when <= now:
                    continue
                # Each child's copy of a task (same group, same hour) is one
                # reminder naming everyone, not one per child.
                same = (task.copy_key, when.isoformat(), plan["offset"], plan["ref"])
                data = self._event_data(task, plan, names, entry_id)
                if same in groups:
                    known = wanted[groups[same]][1]
                    known["task_ids"].append(task.id)
                    for user_id, name in zip(data["member_ids"], data["member_names"]):
                        if user_id not in known["member_ids"]:
                            known["member_ids"].append(user_id)
                            known["member_names"].append(name)
                else:
                    # The timer is known by its first task, so a rename keeps it.
                    key: Any = (task.id, when.isoformat(), plan["offset"], plan["ref"])
                    groups[same] = key
                    wanted[key] = (when, data)

        for routine in routines or []:
            for plan in routine_reminder_plan(routine, tz, now):
                if plan["when"] <= now:
                    continue
                key = ("routine", routine["id"], plan["when"].isoformat(), plan["offset"], plan["ref"])
                wanted[key] = (plan["when"], self._routine_event_data(routine, plan, names, entry_id))

        for key in list(self._timers):
            if key not in wanted:
                self._timers.pop(key)()
                self._payloads.pop(key, None)
        for key, (when, data) in wanted.items():
            # A renamed or reassigned task keeps its timer but fires the latest details.
            self._payloads[key] = data
            if key not in self._timers:
                self._timers[key] = self._schedule(when, self._trigger(key))

    def cancel_all(self) -> None:
        """Cancel every pending reminder."""
        for cancel in self._timers.values():
            cancel()
        self._timers.clear()
        self._payloads.clear()

    def _trigger(self, key: Any) -> Callable[..., None]:
        def action(*_: Any) -> None:
            self._timers.pop(key, None)
            data = self._payloads.pop(key, None)
            if data is not None:
                self._fire(EVENT_ROUTINE_REMINDER if "routine_id" in data else EVENT_TASK_REMINDER, data)
        return action

    @staticmethod
    def _routine_event_data(routine: dict[str, Any], plan: dict[str, Any], names: dict[int, str], entry_id: str) -> dict[str, Any]:
        ids = [m["user_id"] for m in plan["todo"]]
        offset = plan["offset"]
        opens, closes = plan["opens"], plan["closes"]
        return {
            "routine_id": routine["id"],
            "routine_name": routine.get("name"),
            "member_ids": ids,
            "member_names": [names.get(user_id) for user_id in ids],
            "reminder_at": plan["when"].isoformat(),
            "ref": plan["ref"],
            "offset_minutes": offset,
            "kind": "clock" if plan["ref"] == "clock" else reminder_kind(offset),
            "opens_at": opens.isoformat() if opens else None,
            "closes_at": closes.isoformat() if closes else None,
            "config_entry_id": entry_id,
        }

    @staticmethod
    def _event_data(task: Any, plan: dict[str, Any], names: dict[int, str], entry_id: str) -> dict[str, Any]:
        assignee = task.assigned_to
        ids = list(getattr(task, "members_now", None) or ([assignee] if assignee is not None else []))
        when, offset, slot, closes = plan["when"], plan["offset"], plan["slot"], plan["closes"]
        return {
            "task_id": task.id,
            "task_ids": [task.id],
            "task_name": task.name,
            "member_ids": ids,
            "member_names": [names.get(user_id) for user_id in ids],
            "due_date": task.next_due_date.isoformat(),
            "reminder_at": when.isoformat(),
            "offset_minutes": offset,
            "kind": reminder_kind(offset),
            "assigned_to": assignee,
            "assigned_to_name": names.get(assignee),
            "assignee_ids": list(task.assignee_ids or []),
            "points": task.points,
            "ref": plan["ref"],
            "ref_offset_minutes": plan["ref_offset"],
            "slot_id": (slot or {}).get("slotId"),
            "slot_name": (slot or {}).get("name") or None,
            "closes_at": closes.isoformat() if closes else None,
            "config_entry_id": entry_id,
        }
