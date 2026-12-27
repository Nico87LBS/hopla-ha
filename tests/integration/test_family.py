"""La famille : appareils par personne, nettoyage, signalement sans parent, diagnostic."""
from __future__ import annotations

from homeassistant.helpers import device_registry as dr, issue_registry as ir
from homeassistant.components.diagnostics import REDACTED
from pytest_homeassistant_custom_component.components.diagnostics import get_diagnostics_for_config_entry

from custom_components.hopla.const import CONF_PARENT_USERS, DOMAIN

from helpers import make_member, make_task, setup_entry

FAMILY = [make_member(1, "Nico", "admin"), make_member(2, "Elena"), make_member(3, "Anna")]


def device_names(hass, entry):
    return {d.name for d in dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)}


async def test_each_person_has_a_device_with_their_entities(hass, mock_config_entry, mock_client) -> None:
    mock_client.async_get_family_members.return_value = FAMILY
    await setup_entry(hass, mock_config_entry)
    assert {"Hopla", "Nico", "Elena", "Anna"} <= device_names(hass, mock_config_entry)
    registry = dr.async_get(hass)
    elena = registry.async_get_device(identifiers={(DOMAIN, f"member_{mock_config_entry.entry_id}_2")})
    assert elena.model == "Child"
    assert registry.async_get_device(identifiers={(DOMAIN, f"member_{mock_config_entry.entry_id}_1")}).model == "Parent"
    assert elena.via_device_id == registry.async_get_device(
        identifiers={(DOMAIN, f"family_{mock_config_entry.entry_id}")}).id


async def test_devices_are_linked_to_the_family_without_deprecated_call(
    hass, mock_config_entry, mock_client, caplog
) -> None:
    mock_client.async_get_family_members.return_value = FAMILY
    mock_client.async_get_tasks.return_value = [make_task(id=5)]
    await setup_entry(hass, mock_config_entry)
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), mock_config_entry.entry_id)
    family = next(d for d in devices if (DOMAIN, f"family_{mock_config_entry.entry_id}") in d.identifiers)
    others = [d for d in devices if d.id != family.id]
    assert {"Hopla Chores", "Nico", "Elena", "Anna"} <= {d.name for d in others}
    assert all(d.via_device_id == family.id for d in others)
    assert "via_device" not in caplog.text
    assert "device infos are dataclasses" not in caplog.text


async def test_a_person_who_leaves_loses_the_device_and_a_new_one_appears(hass, mock_config_entry, mock_client) -> None:
    mock_client.async_get_family_members.return_value = FAMILY
    await setup_entry(hass, mock_config_entry)
    mock_client.async_get_family_members.return_value = [FAMILY[0], FAMILY[1], make_member(4, "Zoé")]
    await mock_config_entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    names = device_names(hass, mock_config_entry)
    assert "Anna" not in names and "Zoé" in names


async def test_nobody_is_removed_when_hopla_answers_without_members(hass, mock_config_entry, mock_client) -> None:
    mock_client.async_get_family_members.return_value = FAMILY
    await setup_entry(hass, mock_config_entry)
    mock_client.async_get_family_members.return_value = []
    await mock_config_entry.runtime_data.coordinator.async_refresh()
    assert "Elena" in device_names(hass, mock_config_entry)


async def test_the_user_may_delete_only_a_departed_persons_device(hass, mock_config_entry, mock_client) -> None:
    from custom_components.hopla import async_remove_config_entry_device
    mock_client.async_get_family_members.return_value = FAMILY
    await setup_entry(hass, mock_config_entry)
    registry = dr.async_get(hass)
    family = registry.async_get_device(identifiers={(DOMAIN, f"family_{mock_config_entry.entry_id}")})
    elena = registry.async_get_device(identifiers={(DOMAIN, f"member_{mock_config_entry.entry_id}_2")})
    assert not await async_remove_config_entry_device(hass, mock_config_entry, family)
    assert not await async_remove_config_entry_device(hass, mock_config_entry, elena)
    mock_config_entry.runtime_data.family_members[:] = [FAMILY[0]]
    assert await async_remove_config_entry_device(hass, mock_config_entry, elena)


async def test_issue_for_children_without_parents_and_none_without_children(
        hass, mock_config_entry, mock_client) -> None:
    issues = ir.async_get(hass)
    mock_client.async_get_family_members.return_value = [FAMILY[0]]
    await setup_entry(hass, mock_config_entry)
    assert not issues.issues, "une famille sans enfant n'a rien à régler"

    mock_client.async_get_family_members.return_value = FAMILY
    await mock_config_entry.runtime_data.coordinator.async_refresh()
    issue = issues.async_get_issue(DOMAIN, f"no_parents_{mock_config_entry.entry_id}")
    assert issue is not None and issue.translation_placeholders == {"children": "2"}

    user = await hass.auth.async_create_user("Nico")
    hass.config_entries.async_update_entry(
        mock_config_entry, data={**mock_config_entry.data, CONF_PARENT_USERS: [user.id]})
    await hass.async_block_till_done()
    assert issues.async_get_issue(DOMAIN, f"no_parents_{mock_config_entry.entry_id}") is None


async def test_removing_the_entry_removes_its_issue(hass, mock_config_entry, mock_client) -> None:
    mock_client.async_get_family_members.return_value = FAMILY
    await setup_entry(hass, mock_config_entry)
    await hass.config_entries.async_remove(mock_config_entry.entry_id)
    assert not ir.async_get(hass).issues


async def test_the_diagnostics_hide_secrets_and_names(hass, hass_client, mock_config_entry, mock_client) -> None:
    mock_client.async_get_family_members.return_value = FAMILY
    mock_client.async_get_tasks.return_value = [make_task()]
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(mock_config_entry, data={
        **mock_config_entry.data, "member_users": {"1": "ha-user-id-secret"}})
    await setup_entry(hass, mock_config_entry)
    report = await get_diagnostics_for_config_entry(hass, hass_client, mock_config_entry)
    assert report["entry"]["data"]["member_users"] == REDACTED
    assert "ha-user-id-secret" not in str(report)
    assert report["entry"]["data"]["token"] == REDACTED
    assert report["entry"]["data"]["url"] == REDACTED
    assert report["counts"]["tasks"] == 1
    assert len(report["members"]) == 3
    text = str(report)
    assert "Elena" not in text and "secret-token" not in text and "example.test" not in text
