"""Les listes de tâches : lecture, ajout, modification, fin et suppression."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from homeassistant.components.todo import TodoItem
from homeassistant.components.todo.const import TodoItemStatus
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.hopla.model import HoplaChoreHistory
from custom_components.hopla.const import CONF_CREATE_ASSIGNEE_LISTS, CONF_PARENT_USERS, CONF_SHOW_NO_DUE_DATE, DOMAIN

from helpers import make_member, make_task, setup_entry

USERS: dict[str, str] = {}
ALL = "todo.hopla_all_tasks"
ELENA = "todo.elena_tasks"


async def todo(hass: HomeAssistant, service: str, data: dict[str, Any], entity: str = ALL, user: str = "parent",
               response: bool = False) -> Any:
    return await hass.services.async_call("todo", service, {"entity_id": entity, **data}, blocking=True,
                                          return_response=response or None, context=Context(user_id=USERS[user]))


@pytest.fixture
async def loaded(hass, mock_config_entry, mock_client):
    now = datetime.now(timezone.utc)
    for name in ("parent", "tablette"):
        USERS[name] = (await hass.auth.async_create_user(name, group_ids=["system-admin"])).id
    mock_client.async_get_family_members.return_value = [make_member(1, "Nico", "admin"), make_member(2, "Elena")]
    mock_client.async_get_tasks.return_value = [
        make_task(id=1, name="Ranger", nextDueDate=(now + timedelta(days=1)).isoformat(), assignedTo=2),
        make_task(id=2, name="Loin", nextDueDate=(now + timedelta(days=60)).isoformat()),
        make_task(id=3, name="Sans date"),
        make_task(id=4, name="Pour tous", assignStrategy="together", assignees=[{"userId": 2}, {"userId": 1}]),
        make_task(id=5, name="Archivée", isActive=False),
    ]
    mock_client.async_complete_task.return_value = make_task(id=1, frequencyType="daily")
    mock_client.async_create_task.return_value = make_task(id=9)
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(mock_config_entry, data={
        **mock_config_entry.data, CONF_PARENT_USERS: [USERS["parent"]], CONF_CREATE_ASSIGNEE_LISTS: True})
    await setup_entry(hass, mock_config_entry)
    return mock_client


async def uid_of(hass: HomeAssistant, summary: str, entity_id: str = ALL) -> str:
    items = (await todo(hass, "get_items", {}, entity_id, response=True))[entity_id]["items"]
    return str(next(item["uid"] for item in items if item["summary"] == summary))


async def test_the_lists_show_the_window_of_days(hass, loaded) -> None:
    items = (await todo(hass, "get_items", {}, response=True))[ALL]["items"]
    assert {item["summary"] for item in items} == {"Ranger", "Sans date", "Pour tous"}
    elena = (await todo(hass, "get_items", {}, ELENA, response=True))[ELENA]["items"]
    assert {item["summary"] for item in elena} == {"Ranger", "Pour tous"}
    attrs = hass.states.get(ELENA).attributes
    assert attrs["hopla_user_id"] == 2 and attrs["completed_tasks"] == []
    assert {task["task_id"] for task in attrs["anyone_tasks"]} == {3}


async def test_the_window_can_hide_undated_tasks(hass, mock_config_entry, loaded) -> None:
    hass.config_entries.async_update_entry(mock_config_entry, data={**mock_config_entry.data,
                                                                    CONF_SHOW_NO_DUE_DATE: False})
    await hass.config_entries.async_reload(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    items = (await todo(hass, "get_items", {}, response=True))[ALL]["items"]
    assert "Sans date" not in {item["summary"] for item in items}


async def test_adding_a_task_is_for_parents_and_credits_the_list_owner(hass, loaded) -> None:
    await todo(hass, "add_item", {"item": "Arroser", "description": "vite", "due_date": "2026-12-30"}, ELENA)
    kwargs = loaded.async_create_task.await_args.kwargs
    assert kwargs["name"] == "Arroser" and kwargs["created_by"] == 2 and kwargs["due_date"].startswith("2026-12-30")
    with pytest.raises(ServiceValidationError) as err:
        await todo(hass, "add_item", {"item": "Non"}, user="tablette")
    assert err.value.translation_key == "parent_required"


async def test_adding_reports_a_failure(hass, loaded) -> None:
    loaded.async_create_task.side_effect = ValueError("serveur")
    with pytest.raises(ValueError):
        await todo(hass, "add_item", {"item": "x"})


async def test_ticking_a_task_completes_it_for_its_assignee(hass, loaded) -> None:
    uid = next(i["uid"] for i in (await todo(hass, "get_items", {}, response=True))[ALL]["items"]
               if i["summary"] == "Ranger")
    await todo(hass, "update_item", {"item": uid, "status": "completed"}, user="tablette")
    loaded.async_complete_task.assert_awaited_once_with(1, 2)


async def test_ticking_a_shared_task_goes_to_the_list_owner(hass, loaded) -> None:
    uid = next(i["uid"] for i in (await todo(hass, "get_items", {}, ELENA, response=True))[ELENA]["items"]
               if i["summary"] == "Pour tous")
    await todo(hass, "update_item", {"item": uid, "status": "completed"}, ELENA, user="tablette")
    loaded.async_complete_task.assert_awaited_once_with(4, 2)


def entity(hass: HomeAssistant, entity_id: str = ALL) -> Any:
    found = hass.data["todo"].get_entity(entity_id)
    found._context = Context(user_id=USERS["parent"])
    return found


async def test_ticking_a_task_that_disappeared(hass, loaded) -> None:
    with pytest.raises(ServiceValidationError) as err:
        await entity(hass).async_update_todo_item(TodoItem(uid="77--None", summary="x", status=TodoItemStatus.COMPLETED))
    assert err.value.translation_key == "task_gone"


async def test_renaming_a_task_is_for_parents(hass, loaded) -> None:
    loaded.async_update_task.return_value = make_task(id=1)
    uid = await uid_of(hass, "Ranger")
    await todo(hass, "update_item", {"item": uid, "rename": "Nouveau", "description": "d", "due_date": "2026-12-30"})
    assert loaded.async_update_task.await_args.kwargs["name"] == "Nouveau"
    with pytest.raises(ServiceValidationError):
        await todo(hass, "update_item", {"item": uid, "rename": "Non"}, user="tablette")


async def test_deleting_tasks(hass, loaded) -> None:
    loaded.async_delete_task.return_value = True
    ranger, shared = await uid_of(hass, "Ranger"), await uid_of(hass, "Pour tous")
    await todo(hass, "remove_item", {"item": [ranger, shared]})
    assert loaded.async_delete_task.await_count == 2
    loaded.async_delete_task.return_value = False
    with pytest.raises(HomeAssistantError):
        await todo(hass, "remove_item", {"item": [ranger]})
    loaded.async_delete_task.side_effect = ValueError("non")
    with pytest.raises(ValueError):
        await todo(hass, "remove_item", {"item": [ranger]})
    with pytest.raises(ServiceValidationError):
        await todo(hass, "remove_item", {"item": [ranger]}, user="tablette")


async def test_history_items_are_read_only(hass, loaded) -> None:
    with pytest.raises(ServiceValidationError) as err:
        await entity(hass).async_update_todo_item(TodoItem(uid="history--1", summary="x"))
    assert err.value.translation_key == "history_read_only"
    with pytest.raises(ServiceValidationError):
        await entity(hass).async_delete_todo_items(["history--1"])


async def test_todays_completions_are_listed_as_done(hass, loaded) -> None:
    now = datetime.now(timezone.utc)
    loaded.async_get_task_history.return_value = [HoplaChoreHistory.from_json(
        {"id": 3, "choreId": 1, "status": 1, "performedAt": now.isoformat(), "completedBy": 2})]
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    await entry.runtime_data.coordinator.async_refresh()
    items = (await todo(hass, "get_items", {"status": "completed"}, ELENA, response=True))[ELENA]["items"]
    assert [item["summary"] for item in items] == ["Ranger"]
    assert hass.states.get(ALL).attributes["completed_tasks"]


async def test_ticking_a_task_already_done_changes_nothing(hass, loaded) -> None:
    from custom_components.hopla.api import TaskAlreadyDone
    loaded.async_complete_task.side_effect = TaskAlreadyDone("déjà faite")
    uid = await uid_of(hass, "Ranger")
    await todo(hass, "update_item", {"item": uid, "status": "completed"}, user="tablette")
    loaded.async_complete_task.assert_awaited_once()
