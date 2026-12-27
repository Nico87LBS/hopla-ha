"""Le lien entre un compte Home Assistant et une personne de Hopla."""
from __future__ import annotations

import pytest
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.hopla.const import CONF_MEMBER_USERS, CONF_PARENT_USERS, DOMAIN
from custom_components.hopla.people import linked_parent_users, linked_users, member_for_user, user_for_member

from helpers import make_member, make_task, setup_entry

FAMILY = [make_member(1, "Nico", "admin"), make_member(2, "Elena"), make_member(3, "Anna", isActive=False)]


def test_helpers() -> None:
    data = {CONF_MEMBER_USERS: {"1": "u-nico", "2": "u-elena", "3": "u-anna", "4": ""}}
    assert linked_users(data) == {1: "u-nico", 2: "u-elena", 3: "u-anna"}
    assert member_for_user(data, FAMILY, "u-elena").user_id == 2
    assert member_for_user(data, FAMILY, "u-anna") is None  # inactive
    assert member_for_user(data, FAMILY, None) is None and member_for_user({}, FAMILY, "x") is None
    assert linked_parent_users(data, FAMILY) == {"u-nico"}
    assert user_for_member(data, 2) == "u-elena" and user_for_member(data, 9) is None


@pytest.fixture
async def loaded(hass, mock_config_entry, mock_client):
    mock_client.async_get_family_members.return_value = FAMILY
    mock_client.async_get_tasks.return_value = [make_task()]
    mock_client.async_complete_task.return_value = make_task()
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(mock_config_entry, data={
        **mock_config_entry.data, CONF_PARENT_USERS: ["someone-else"],
        CONF_MEMBER_USERS: {"1": "u-nico", "2": "u-elena"}})
    await setup_entry(hass, mock_config_entry)
    return mock_client


async def call(hass, service, data, user):
    return await hass.services.async_call(DOMAIN, service, data, blocking=True, context=Context(user_id=user))


async def test_a_linked_account_acts_for_its_person(hass, loaded) -> None:
    await call(hass, "complete_task", {"task_id": 1}, "u-elena")
    loaded.async_complete_task.assert_awaited_with(1, 2, False)
    # Un compte relié à un enfant n'agit que pour lui ; un parent relié, ou un compte non relié (tablette), choisit.
    with pytest.raises(ServiceValidationError):
        await call(hass, "complete_task", {"task_id": 1, "completed_by": 3}, "u-elena")
    loaded.async_complete_task.assert_awaited_with(1, 2, False)
    await call(hass, "complete_task", {"task_id": 1, "completed_by": 3}, "u-nico")
    loaded.async_complete_task.assert_awaited_with(1, 3, False)
    await call(hass, "complete_task", {"task_id": 1}, "u-stranger")
    loaded.async_complete_task.assert_awaited_with(1, None, False)


async def test_complete_task_with_its_real_date(hass, loaded) -> None:
    data = {"task_id": 1, "external_id": "garmin-1", "performed_at": "2026-12-27 08:30:00"}
    await call(hass, "complete_task", data, "u-elena")
    sent = loaded.async_complete_task.await_args.kwargs
    assert sent["external_id"] == "garmin-1"
    assert sent["performed_at"].tzinfo is not None
    assert sent["performed_at"].replace(tzinfo=None).isoformat() == "2026-12-27T08:30:00"
    await call(hass, "complete_task", {**data, "performed_at": "2026-12-27T08:30:00+01:00"}, "u-elena")
    assert loaded.async_complete_task.await_args.kwargs["performed_at"].isoformat() == "2026-12-27T08:30:00+01:00"


async def test_a_linked_child_asks_for_a_reward_and_a_linked_parent_is_a_parent(hass, loaded) -> None:
    loaded.async_redeem_reward.return_value = type("R", (), {"id": 1, "status": 0, "points_cost": 5})()
    await call(hass, "redeem_reward", {"reward_id": 3}, "u-elena")
    loaded.async_redeem_reward.assert_awaited_with(3, 2, request=True)
    await call(hass, "approve_task", {"task_id": 1}, "u-nico")
    loaded.async_approve_task.assert_awaited_once()
    from homeassistant.exceptions import ServiceValidationError
    with pytest.raises(ServiceValidationError):
        await call(hass, "approve_task", {"task_id": 1}, "u-elena")


async def test_validate_points_is_for_parents(hass, loaded) -> None:
    await call(hass, "validate_points", {"task_id": 1, "points": 5, "flash_points": 2}, "u-nico")
    loaded.async_validate_points.assert_awaited_once_with(1, 5, 2)
    loaded.async_validate_points.side_effect = ValueError("non")
    with pytest.raises(HomeAssistantError):
        await call(hass, "validate_points", {"task_id": 1}, "u-nico")
    from homeassistant.exceptions import ServiceValidationError
    with pytest.raises(ServiceValidationError):
        await call(hass, "validate_points", {"task_id": 1}, "u-elena")


async def test_the_options_flow_links_people_in_a_second_step(hass, loaded, mock_config_entry) -> None:
    elena = await hass.auth.async_create_user("Elena d'HA")
    result = await hass.config_entries.options.async_init(mock_config_entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"parent_users": []})
    assert result["step_id"] == "people"
    assert set(result["data_schema"].schema) >= {"Nico", "Elena"} and "Anna" not in set(result["data_schema"].schema)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"Elena": elena.id, "Nico": elena.id})
    assert result["type"] == "create_entry"
    assert mock_config_entry.data[CONF_MEMBER_USERS] == {"1": elena.id}


async def test_undo_task_is_for_parents(hass, loaded) -> None:
    await call(hass, "undo_task", {"task_id": 1}, "u-nico")
    loaded.async_undo_task.assert_awaited_once_with(1)
    loaded.async_undo_task.side_effect = ValueError("non")
    with pytest.raises(HomeAssistantError):
        await call(hass, "undo_task", {"task_id": 1}, "u-nico")
    from homeassistant.exceptions import ServiceValidationError
    with pytest.raises(ServiceValidationError):
        await call(hass, "undo_task", {"task_id": 1}, "u-elena")


async def test_a_linked_child_cannot_spend_or_answer_for_someone_else(hass, loaded) -> None:
    loaded.async_redeem_reward.return_value = type("R", (), {"id": 1, "status": 0, "points_cost": 5})()
    with pytest.raises(ServiceValidationError):
        await call(hass, "redeem_reward", {"reward_id": 3, "user_id": 1}, "u-elena")
    loaded.async_redeem_reward.assert_not_awaited()
    await call(hass, "redeem_reward", {"reward_id": 3, "user_id": 2}, "u-elena")
    loaded.async_redeem_reward.assert_awaited_with(3, 2, request=True)
    # Le compte d'un parent relié, lui, peut dépenser pour un enfant.
    await call(hass, "redeem_reward", {"reward_id": 3, "user_id": 2}, "u-nico")
    assert loaded.async_redeem_reward.await_args.kwargs["request"] is False


def test_linking_parents_is_enough_to_protect_parent_actions() -> None:
    from custom_components.hopla.parental import ParentGuard
    guard = ParentGuard([])
    assert not guard.enabled and guard.is_parent("anyone")
    guard.linked_parents = {"u-nico"}
    assert guard.enabled and guard.is_parent("u-nico") and not guard.is_parent("u-elena")
