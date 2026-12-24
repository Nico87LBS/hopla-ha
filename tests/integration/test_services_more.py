"""Les actions de points, d'approbation, de défis, de chrono et de jeux."""
from __future__ import annotations


import pytest
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.hopla.const import CONF_PARENT_USERS, DOMAIN

from helpers import make_task, setup_entry

PARENT = "parent-user"

BOARD = {"challenges": [
    {"id": 1, "name": "Course", "status": "running", "goal": {"type": "levels", "id": 5},
     "occurrence": {"id": 9}, "levels": [{"key": "or", "name": "Or", "position": 1}], "members": []},
    {"id": 2, "name": "Dictée", "status": "running", "goal": {"type": "value", "id": 6, "unit": "points"},
     "occurrence": {"id": 10}, "levels": [], "members": []},
]}


async def call(hass, service, data, user=PARENT, response=False):
    return await hass.services.async_call(DOMAIN, service, data, blocking=True,
                                          return_response=response or None, context=Context(user_id=user))


@pytest.fixture
async def loaded(hass, mock_config_entry, mock_client):
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        mock_config_entry, data={**mock_config_entry.data, CONF_PARENT_USERS: [PARENT]})
    mock_client.async_get_challenge_board.return_value = BOARD
    await setup_entry(hass, mock_config_entry)
    return mock_client


@pytest.mark.parametrize(("service", "data", "method"), [
    ("approve_task", {"task_id": 1}, "async_approve_task"),
    ("reject_task", {"task_id": 1, "note": "non"}, "async_reject_task"),
    ("approve_task", {"task_id": 1, "slot": 0}, "async_slot_action"),
    ("reject_task", {"task_id": 1, "slot": 0, "note": "non"}, "async_slot_action"),
    ("catch_up_slot", {"task_id": 1, "slot": 0, "completed_by": 2}, "async_slot_action"),
    ("validate_missed", {"task_id": 1, "history_id": 9}, "async_validate_missed"),
    ("approve_reward", {"redemption_id": 4}, "async_resolve_redemption"),
    ("reject_reward", {"redemption_id": 4}, "async_resolve_redemption"),
    ("approve_challenge_result", {"result_id": 3}, "async_review_challenge_result"),
    ("reject_challenge_result", {"result_id": 3}, "async_review_challenge_result"),
])
async def test_parent_actions_reach_hopla(hass, loaded, service, data, method) -> None:
    await call(hass, service, data)
    getattr(loaded, method).assert_awaited_once()


@pytest.mark.parametrize(("service", "data", "method"), [
    ("approve_task", {"task_id": 1}, "async_approve_task"),
    ("reject_task", {"task_id": 1}, "async_reject_task"),
    ("catch_up_slot", {"task_id": 1, "slot": 0}, "async_slot_action"),
    ("validate_missed", {"task_id": 1, "history_id": 9}, "async_validate_missed"),
    ("approve_reward", {"redemption_id": 4}, "async_resolve_redemption"),
    ("approve_challenge_result", {"result_id": 3}, "async_review_challenge_result"),
    ("adjust_points", {"user_id": 2, "points": 5}, "async_adjust_points"),
    ("start_chrono", {"task_id": 1}, "async_start_chrono"),
    ("open_games", {"user_id": 2}, "async_new_play_link"),
    ("get_points_history", {"user_id": 2}, "async_get_points_journal"),
    ("set_family_timezone", {"timezone": "Europe/Paris"}, "async_set_family_timezone"),
])
async def test_failures_carry_the_server_message(hass, loaded, service, data, method) -> None:
    getattr(loaded, method).side_effect = ValueError("Hopla a refusé")
    with pytest.raises(HomeAssistantError, match="Hopla a refusé"):
        await call(hass, service, data, response=service in ("open_games", "get_points_history", "adjust_points",
                                                             "start_chrono"))


async def test_adjust_points_answers_with_the_change(hass, loaded) -> None:
    loaded.async_adjust_points.return_value = {"action": "bonus", "points": 5, "delta": 5, "reason": "bravo", "x": 1}
    assert await call(hass, "adjust_points", {"user_id": 2, "points": 5}, response=True) == {
        "action": "bonus", "points": 5, "delta": 5, "reason": "bravo"}


async def test_chrono_start_and_stop(hass, loaded) -> None:
    loaded.async_start_chrono.return_value = {"points": 5, "endsAt": "2026-12-24T10:00:00Z"}
    assert await call(hass, "start_chrono", {"task_id": 1}, response=True) == {
        "task_id": 1, "points": 5, "ends_at": "2026-12-24T10:00:00Z"}
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, "stop_chrono", {"task_id": 1})
    assert err.value.translation_key == "no_chrono"
    loaded.async_get_tasks.return_value = [make_task(flash={"liveId": 12})]
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    await entry.runtime_data.coordinator.async_refresh()
    await call(hass, "stop_chrono", {"task_id": 1})
    loaded.async_stop_chrono.assert_awaited_once_with(12)


async def test_open_games_builds_the_address(hass, loaded) -> None:
    loaded.async_new_play_link.return_value = {"path": "/jouer/abc", "expiresAt": "2026-12-24T10:00:00Z"}
    assert await call(hass, "open_games", {"user_id": 2}, user=None, response=True) == {
        "url": "https://hopla.example.test/jouer/abc", "expires_at": "2026-12-24T10:00:00Z"}


async def test_points_history_is_a_page(hass, loaded) -> None:
    loaded.async_get_points_journal.return_value = {"rows": [], "next": None}
    response = await call(hass, "get_points_history", {"user_id": 2, "limit": 5}, user="enfant", response=True)
    assert isinstance(response, dict)
    loaded.async_get_points_journal.assert_awaited_once_with(5, 2, None)


async def test_family_timezone_is_sent(hass, loaded) -> None:
    loaded.async_set_family_timezone.return_value = {"timezone": "Europe/Paris"}
    await call(hass, "set_family_timezone", {"timezone": "Europe/Paris"})
    loaded.async_set_family_timezone.assert_awaited_once_with("Europe/Paris")


@pytest.mark.parametrize(("data", "key"), [
    ({"challenge_id": 1, "user_id": 2}, "level_or_number"),
    ({"challenge_id": 1, "user_id": 2, "level_key": "or", "value": 3}, "level_or_number"),
    ({"challenge_id": 99, "user_id": 2, "level_key": "or"}, "challenge_not_running"),
    ({"challenge_id": 1, "user_id": 2, "value": 3}, "challenge_expects_level"),
    ({"challenge_id": 2, "user_id": 2, "level_key": "or"}, "challenge_expects_number"),
])
async def test_challenge_result_refusals(hass, loaded, data, key) -> None:
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, "submit_challenge_result", data, user="enfant")
    assert err.value.translation_key == key


async def test_challenge_result_is_sent_by_anyone(hass, loaded) -> None:
    await call(hass, "submit_challenge_result", {"challenge_id": 1, "user_id": 2, "level_key": "or"}, user="enfant")
    loaded.async_submit_challenge_result.assert_awaited_once_with(9, 5, 2, "or", None)
    await call(hass, "submit_challenge_result", {"challenge_id": 2, "user_id": 2, "value": 7}, user="enfant")
    loaded.async_submit_challenge_result.assert_awaited_with(10, 6, 2, None, 7.0)


async def test_parent_mode_lock_and_wrong_pin(hass, loaded) -> None:
    await call(hass, "lock_parent_mode", {})
    with pytest.raises(ServiceValidationError):
        await call(hass, "unlock_parent_mode", {"pin": "0000"}, user="tablette", response=True)
