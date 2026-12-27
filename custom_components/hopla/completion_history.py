"""Build completed occurrences independently of the next scheduled task."""
from __future__ import annotations

from typing import Any


def _occurrence_assignees(task: Any, occurrence: Any) -> list[int]:
    """Return who had the task when it was done; empty when it was anyone's."""
    everyone = list(getattr(task, "assignee_ids", None) or [])
    if getattr(task, "assign_strategy", None) == "together" or not occurrence.assigned_to:
        return everyone
    return [occurrence.assigned_to]


async def async_completed_occurrences(
    client: Any, tasks: list[Any], history: list[Any] | None = None
) -> list[dict[str, Any]]:
    """Read a week of history, resolving archived tasks when necessary."""
    if history is None:
        history = await client.async_get_task_history(days=7)
    by_id = {task.id: task for task in tasks}
    completed: list[dict[str, Any]] = []
    seen: set[int] = set()
    for occurrence in history:
        if occurrence.status != 1 or occurrence.performed_at is None or occurrence.id in seen:
            continue
        seen.add(occurrence.id)
        if occurrence.chore_id not in by_id:
            by_id[occurrence.chore_id] = await client.async_get_task_detail(occurrence.chore_id)
        task = by_id[occurrence.chore_id]
        # Do not invent names or expose tasks no longer accessible to this token.
        if task is None:
            continue
        completed.append({
            "uid": f"history--{occurrence.id}",
            "task_id": task.id,
            "copy_group": task.copy_group,
            "name": task.name,
            "description": task.description,
            "labels": task.labels,
            "points": getattr(task, "points", None),
            "assigned_to": occurrence.assigned_to,
            "assignees": _occurrence_assignees(task, occurrence),
            "completed_by": occurrence.completed_by,
            "completed_at": occurrence.performed_at.isoformat(),
            "next_due_date": occurrence.due_date.isoformat() if occurrence.due_date else None,
        })
    return sorted(completed, key=lambda item: str(item["completed_at"]), reverse=True)
