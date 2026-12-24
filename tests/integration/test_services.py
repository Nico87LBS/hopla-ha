"""Les actions de Hopla : aiguillage, droits des parents et réponses."""
from __future__ import annotations


import pytest
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.hopla.const import CONF_PARENT_USERS, DOMAIN

from helpers import make_task, setup_entry

PARENT = "parent-user"
TABLET = "tablet-user"


async def call(hass: HomeAssistant, service: str, data: dict, user: str | None = PARENT):
    return await hass.services.async_call(
        DOMAIN, service, data, blocking=True, return_response=service in ("open_games",) or None,
        context=Context(user_id=user))


@pytest.fixture
async def loaded(hass, mock_config_entry, mock_client):
    """Une entrée chargée où seul PARENT est parent."""
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        mock_config_entry, data={**mock_config_entry.data, CONF_PARENT_USERS: [PARENT]})
    await setup_entry(hass, mock_config_entry)
    return mock_client


async def test_actions_exist_before_any_entry(hass: HomeAssistant) -> None:
    from homeassistant.setup import async_setup_component
    assert await async_setup_component(hass, DOMAIN, {})
    assert hass.services.has_service(DOMAIN, "complete_task")
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(DOMAIN, "complete_task", {"task_id": 1}, blocking=True)
    assert err.value.translation_key == "no_entry"


async def test_unknown_entry_is_refused(hass, loaded) -> None:
    for selector in ("missing", "todo.nothing"):
        with pytest.raises(ServiceValidationError) as err:
            await call(hass, "complete_task", {"task_id": 1, "config_entry_id": selector})
        assert err.value.translation_key == "entry_not_found"


async def test_entry_is_found_by_its_todo_list(hass, loaded, mock_config_entry) -> None:
    from homeassistant.helpers import entity_registry as er
    todo = next(e for e in er.async_entries_for_config_entry(er.async_get(hass), mock_config_entry.entry_id)
                if e.domain == "todo")
    loaded.async_complete_task.return_value = make_task()
    await call(hass, "complete_task", {"task_id": 1, "config_entry_id": todo.entity_id})
    loaded.async_complete_task.assert_awaited_once()


async def test_complete_task_answers_with_the_approval_state(hass, loaded) -> None:
    loaded.async_complete_task.return_value = make_task(status=3)
    response = await hass.services.async_call(
        DOMAIN, "complete_task", {"task_id": 1, "completed_by": 2}, blocking=True, return_response=True)
    assert response == {"task_id": 1, "pending_approval": True, "already_done": False}
    loaded.async_complete_task.assert_awaited_once_with(1, 2, False)


async def test_a_task_already_done_is_not_an_error(hass, loaded) -> None:
    from custom_components.hopla.api import TaskAlreadyDone
    loaded.async_complete_task.side_effect = TaskAlreadyDone("déjà faite")
    response = await hass.services.async_call(
        DOMAIN, "complete_task", {"task_id": 1}, blocking=True, return_response=True)
    assert response == {"task_id": 1, "pending_approval": False, "already_done": True}
    loaded.async_complete_task.side_effect = None
    loaded.async_complete_task.return_value = make_task()
    await hass.services.async_call(DOMAIN, "complete_task", {"task_id": 1, "early": True}, blocking=True)
    loaded.async_complete_task.assert_awaited_with(1, None, True)


async def test_a_failure_reaches_the_automation(hass, loaded) -> None:
    loaded.async_complete_task.side_effect = ValueError("Hopla a refusé")
    with pytest.raises(HomeAssistantError, match="Hopla a refusé"):
        await call(hass, "complete_task", {"task_id": 1})


@pytest.mark.parametrize("service,data", [
    ("create_task", {"name": "Nouvelle"}),
    ("update_task", {"task_id": 1, "name": "x"}),
    ("delete_task", {"task_id": 1}),
    ("skip_task", {"task_id": 1}),
    ("postpone_task", {"task_id": 1}),
    ("approve_task", {"task_id": 1}),
    ("reject_task", {"task_id": 1}),
    ("approve_reward", {"redemption_id": 1}),
    ("reject_reward", {"redemption_id": 1}),
    ("adjust_points", {"user_id": 2, "points": 3}),
    ("start_chrono", {"task_id": 1}),
    ("stop_chrono", {"task_id": 1}),
    ("start_routine", {"routine_id": 4}),
    ("catch_up_slot", {"task_id": 1, "slot": 0}),
    ("validate_missed", {"task_id": 1, "history_id": 9}),
    ("set_family_timezone", {"timezone": "Europe/Paris"}),
    ("approve_challenge_result", {"result_id": 1}),
    ("reject_challenge_result", {"result_id": 1}),
])
async def test_the_tablet_cannot_do_parent_actions(hass, loaded, service, data) -> None:
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, service, data, user=TABLET)
    assert err.value.translation_key == "parent_required"


async def test_start_routine_for_each_child(hass, loaded) -> None:
    await call(hass, "start_routine", {"routine_id": 4, "user_id": [2, 3]})
    assert [c.args for c in loaded.async_start_routine.await_args_list] == [(4, 2), (4, 3)]
    loaded.async_start_routine.reset_mock()
    await call(hass, "start_routine", {"routine_id": 4})
    loaded.async_start_routine.assert_awaited_once_with(4, None)


async def test_start_routine_refusal_reaches_the_automation(hass, loaded) -> None:
    loaded.async_start_routine.side_effect = RuntimeError("routine fermée")
    with pytest.raises(HomeAssistantError, match="routine fermée"):
        await call(hass, "start_routine", {"routine_id": 4, "user_id": [2]})


async def test_redeem_is_immediate_for_a_parent_and_a_request_for_the_tablet(hass, loaded) -> None:
    from types import SimpleNamespace
    async def redeem(reward_id, user_id, request=False):
        return SimpleNamespace(id=5, status=0 if request else 1, points_cost=10)
    loaded.async_redeem_reward.side_effect = redeem
    parent = await hass.services.async_call(DOMAIN, "redeem_reward", {"reward_id": 7, "user_id": 2},
                                            blocking=True, return_response=True, context=Context(user_id=PARENT))
    tablet = await hass.services.async_call(DOMAIN, "redeem_reward", {"reward_id": 7, "user_id": 2},
                                            blocking=True, return_response=True, context=Context(user_id=TABLET))
    assert parent["approved"] and not parent["pending"]
    assert tablet["pending"] and not tablet["approved"]


async def test_update_task_needs_a_field_and_combines_actions(hass, loaded) -> None:
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, "update_task", {"task_id": 1})
    assert err.value.translation_key == "nothing_to_update"
    loaded.async_update_task.return_value = make_task()
    await call(hass, "update_task", {"task_id": 1, "assigned_to": 2, "force_unarchive": True})
    loaded.async_update_task.assert_awaited_once()
    loaded.async_assign_task.assert_awaited_once_with(1, 2)
    loaded.async_assign_task.reset_mock()
    await call(hass, "update_task", {"task_id": 1, "assigned_to": None})
    loaded.async_assign_task.assert_awaited_once_with(1, None)


async def test_update_that_stays_archived_is_reported(hass, loaded) -> None:
    loaded.async_update_task.return_value = make_task(isActive=False)
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, "update_task", {"task_id": 1, "name": "x"})
    assert err.value.translation_key == "task_archived"


async def test_create_and_skip_report_failures(hass, loaded) -> None:
    """Avant 0.54, ces deux actions avalaient l'erreur sans rien dire."""
    loaded.async_create_task.side_effect = ValueError("Permission denied")
    with pytest.raises(HomeAssistantError, match="Permission denied"):
        await call(hass, "create_task", {"name": "x"})
    loaded.async_skip_task.side_effect = ValueError("Permission denied")
    with pytest.raises(HomeAssistantError, match="Permission denied"):
        await call(hass, "skip_task", {"task_id": 1})


async def test_delete_reports_failures(hass, loaded) -> None:
    loaded.async_delete_task.side_effect = ValueError("Permission denied")
    with pytest.raises(HomeAssistantError, match="Permission denied"):
        await call(hass, "delete_task", {"task_id": 47})
    loaded.async_delete_task.side_effect = None
    loaded.async_delete_task.return_value = False
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, "delete_task", {"task_id": 47})
    assert err.value.translation_key == "task_not_deleted"


def row(task_id: int = 1, **fields):
    return make_task(**{"id": task_id, "assignedTo": 2, "assignees": [{"userId": 2}], "frequencyType": "weekly",
                        "nextDueDate": "2026-10-24T16:00:00Z", **fields})


async def test_row_completion_uses_the_current_server_assignee(hass, loaded) -> None:
    loaded.async_get_tasks.return_value = [row()]
    await call(hass, "complete_assigned_task", {"task_id": 1}, user=TABLET)
    loaded.async_complete_task.assert_awaited_once_with(1, completed_by=2)


async def test_row_completion_of_a_task_for_anyone_uses_the_token_owner(hass, loaded) -> None:
    loaded.async_get_tasks.return_value = [make_task(id=1, frequencyType="weekly")]
    await call(hass, "complete_assigned_task", {"task_id": 1}, user=TABLET)
    loaded.async_complete_task.assert_awaited_once_with(1, completed_by=None)


async def test_row_completion_of_a_shared_task_goes_to_who_ticked_it(hass, loaded, monkeypatch) -> None:
    task = make_task(id=1, assignStrategy="together", assignees=[{"userId": 2}, {"userId": 3}],
                     frequencyType="weekly")
    loaded.async_get_tasks.return_value = [task]
    await call(hass, "complete_assigned_task", {"task_id": 1, "completed_by": 3}, user=TABLET)
    loaded.async_complete_task.assert_awaited_with(1, completed_by=3)
    await call(hass, "complete_assigned_task", {"task_id": 1, "completed_by": 9}, user=TABLET)
    loaded.async_complete_task.assert_awaited_with(1, completed_by=None)


async def test_row_actions_refuse_missing_and_inactive_tasks(hass, loaded) -> None:
    for tasks in ([], [row(isActive=False)], [row(task_id=2)]):
        loaded.async_get_tasks.return_value = tasks
        with pytest.raises(ServiceValidationError) as err:
            await call(hass, "complete_assigned_task", {"task_id": 1}, user=TABLET)
        assert err.value.translation_key == "task_gone"
    loaded.async_complete_task.assert_not_awaited()


async def test_postpone_uses_the_server_scheduler_and_refuses_one_shot_tasks(hass, loaded) -> None:
    loaded.async_get_tasks.return_value = [row()]
    await call(hass, "postpone_task", {"task_id": 1})
    loaded.async_reschedule_task.assert_awaited_once_with(1)
    loaded.async_get_tasks.return_value = [row(frequencyType="once")]
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, "postpone_task", {"task_id": 1})
    assert err.value.translation_key == "no_next_occurrence"


async def test_parent_mode_opens_with_the_pin_and_closes(hass, mock_config_entry, mock_client) -> None:
    from custom_components.hopla.const import CONF_PARENT_PIN_HASH, CONF_PARENT_PIN_SALT
    from custom_components.hopla.parental import hash_pin
    pin_hash, salt = hash_pin("1234")
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(mock_config_entry, data={
        **mock_config_entry.data, CONF_PARENT_USERS: [PARENT],
        CONF_PARENT_PIN_HASH: pin_hash, CONF_PARENT_PIN_SALT: salt})
    await setup_entry(hass, mock_config_entry)
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, "unlock_parent_mode", {"pin": "0000"}, user=TABLET)
    assert err.value.translation_key == "pin_wrong"
    answer = await hass.services.async_call(DOMAIN, "unlock_parent_mode", {"pin": "1234"}, blocking=True,
                                            return_response=True, context=Context(user_id=TABLET))
    assert "unlocked_until" in answer
    state = hass.states.get("binary_sensor.hopla_parent_mode")
    assert state is not None and state.state == "on"
    mock_client.async_delete_task.return_value = True
    await call(hass, "delete_task", {"task_id": 1}, user=TABLET)
    await call(hass, "lock_parent_mode", {}, user=TABLET)
    assert hass.states.get("binary_sensor.hopla_parent_mode").state == "off"
    with pytest.raises(ServiceValidationError):
        await call(hass, "delete_task", {"task_id": 1}, user=TABLET)


async def test_the_lockout_survives_a_restart(hass, mock_config_entry, mock_client) -> None:
    from homeassistant.helpers.storage import Store
    from custom_components.hopla.const import CONF_PARENT_PIN_HASH, CONF_PARENT_PIN_SALT
    from custom_components.hopla.parental import hash_pin
    digest, salt = hash_pin("1234")
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(mock_config_entry, data={
        **mock_config_entry.data, CONF_PARENT_USERS: [PARENT], CONF_PARENT_PIN_HASH: digest, CONF_PARENT_PIN_SALT: salt})
    await setup_entry(hass, mock_config_entry)
    for _ in range(5):
        with pytest.raises(ServiceValidationError):
            await call(hass, "unlock_parent_mode", {"pin": "0000"}, user="tablette")
    guard = mock_config_entry.runtime_data.parental
    assert guard.locked_out_until is not None
    assert hass.states.get("binary_sensor.hopla_parent_mode").attributes["locked_out_until"]
    await hass.async_block_till_done()
    store = Store(hass, 1, f"hopla_parent_attempts_{mock_config_entry.entry_id}")
    await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert (await store.async_load())["locked_out_until"]
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, "unlock_parent_mode", {"pin": "1234"}, user="tablette")
    assert err.value.translation_key == "pin_locked"
    await hass.config_entries.async_remove(mock_config_entry.entry_id)
    assert await Store(hass, 1, f"hopla_parent_attempts_{mock_config_entry.entry_id}").async_load() is None
