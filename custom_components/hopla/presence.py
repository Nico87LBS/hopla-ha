"""Children away, such as at the other parent's home: their tasks wait for them."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any


def away_ids(members: Iterable[Any]) -> set[int]:
    """Return the members who are away now."""
    return {member.user_id for member in members if getattr(member, "away", False)}


def waits_for_absent(task: Any, away: set[int]) -> bool:
    """Return True when the task waits for its people to come back.

    The server decides, once, for every copy (`today` of the task): the integration reads it.
    The rule below only serves a server that does not send it yet.
    """
    today_state = getattr(task, "today_state", "")
    if today_state:
        return today_state == "away"
    if getattr(task, "waiting", False):
        return True  # the server counts those away and those kept by the agenda together
    members = task.members_now
    return bool(away) and bool(members) and all(user_id in away for user_id in members)


def present_tasks(tasks: list[Any], members: Iterable[Any]) -> list[Any]:
    """Return the tasks, without those that wait for a child who is away."""
    away = away_ids(members)
    if not away:
        return tasks
    return [task for task in tasks if not waits_for_absent(task, away)]
