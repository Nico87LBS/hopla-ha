"""Installation des blueprints dans la configuration de Home Assistant."""
from __future__ import annotations

from pathlib import Path

import pytest
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import ServiceValidationError

from custom_components.hopla import blueprints
from custom_components.hopla.const import CONF_PARENT_USERS, DOMAIN

from helpers import setup_entry

NAMES = sorted(path.name for path in blueprints.SOURCE.glob("*.yaml"))


def test_the_shipped_blueprints_exist_and_point_to_their_own_file() -> None:
    assert {"task_reminder.yaml", "approval_notification.yaml", "custody_calendar.yaml",
            "live_lost.yaml", "morning_briefing.yaml"} <= set(NAMES)
    for path in blueprints.SOURCE.glob("*.yaml"):
        assert f"custom_components/hopla/blueprints/automation/hopla/{path.name}" in path.read_text("utf-8")


def test_sync_installs_updates_keeps_and_overwrites(tmp_path: Path) -> None:
    result, digests = blueprints.sync_blueprints(tmp_path, {})
    assert set(result.values()) == {blueprints.INSTALLED}
    target = tmp_path / "blueprints/automation/hopla"
    assert sorted(p.name for p in target.iterdir()) == NAMES
    assert set(blueprints.sync_blueprints(tmp_path, digests)[0].values()) == {blueprints.UNCHANGED}

    mine = target / NAMES[0]
    mine.write_text("# modifié à la main\n")
    result, digests = blueprints.sync_blueprints(tmp_path, digests)
    assert result[NAMES[0]] == blueprints.KEPT and mine.read_text() == "# modifié à la main\n"
    result, _ = blueprints.sync_blueprints(tmp_path, digests, overwrite=True)
    assert result[NAMES[0]] == blueprints.UPDATED and "blueprint:" in mine.read_text()


def test_a_blueprint_the_user_deleted_does_not_come_back(tmp_path: Path) -> None:
    _, digests = blueprints.sync_blueprints(tmp_path, {})
    target = tmp_path / "blueprints/automation/hopla"
    (target / NAMES[0]).unlink()
    result, digests = blueprints.sync_blueprints(tmp_path, digests)
    assert result[NAMES[0]] == blueprints.REMOVED and not (target / NAMES[0]).exists()
    assert NAMES[0] in digests  # on se souvient qu'il a été posé
    result, _ = blueprints.sync_blueprints(tmp_path, digests, overwrite=True)
    assert result[NAMES[0]] == blueprints.INSTALLED and (target / NAMES[0]).exists()


def test_an_untouched_old_version_is_updated(tmp_path: Path) -> None:
    target = tmp_path / "blueprints/automation/hopla"
    target.mkdir(parents=True)
    old = target / NAMES[0]
    old.write_text("# ancienne version\n")
    known = {NAMES[0]: blueprints._digest(old)}
    result, _ = blueprints.sync_blueprints(tmp_path, known)
    assert result[NAMES[0]] == blueprints.UPDATED


async def test_setup_installs_blueprints_and_the_action_reinstalls(hass: HomeAssistant, mock_config_entry,
                                                                   mock_client) -> None:
    user = await hass.auth.async_create_user("parent", group_ids=["system-admin"])
    other = await hass.auth.async_create_user("tablette", group_ids=["system-admin"])
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(mock_config_entry, data={**mock_config_entry.data,
                                                                    CONF_PARENT_USERS: [user.id]})
    await setup_entry(hass, mock_config_entry)
    target = Path(hass.config.config_dir) / "blueprints/automation/hopla"
    assert sorted(p.name for p in target.iterdir()) == NAMES
    (target / NAMES[0]).write_text("# modifié\n")
    answer = await hass.services.async_call(DOMAIN, "install_blueprints", {}, blocking=True, return_response=True,
                                            context=Context(user_id=user.id))
    assert answer[NAMES[0]] == "kept"
    answer = await hass.services.async_call(DOMAIN, "install_blueprints", {"overwrite": True}, blocking=True,
                                            return_response=True, context=Context(user_id=user.id))
    assert answer[NAMES[0]] == "updated"
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "install_blueprints", {}, blocking=True, return_response=True,
                                       context=Context(user_id=other.id))


async def test_a_disk_error_does_not_stop_the_setup(hass: HomeAssistant, mock_config_entry, mock_client,
                                                    monkeypatch) -> None:
    def broken(*args: object) -> None:
        raise OSError("disque plein")
    monkeypatch.setattr(blueprints, "sync_blueprints", broken)
    await setup_entry(hass, mock_config_entry)
    assert mock_config_entry.state.value == "loaded"


async def test_every_blueprint_is_valid_for_home_assistant(hass: HomeAssistant) -> None:
    from homeassistant.components.blueprint import models
    from homeassistant.components.blueprint.schemas import BLUEPRINT_SCHEMA
    from homeassistant.util.yaml import load_yaml
    for path in blueprints.SOURCE.glob("*.yaml"):
        blueprint = models.Blueprint(load_yaml(str(path)), expected_domain="automation", schema=BLUEPRINT_SCHEMA)
        assert "Hopla" in blueprint.name, path.name


async def test_the_celebration_blueprint_thanks_the_right_person(hass: HomeAssistant, mock_config_entry,
                                                                 mock_client) -> None:
    from homeassistant.setup import async_setup_component
    from pytest_homeassistant_custom_component.common import async_mock_service
    from helpers import make_member
    mock_client.async_get_family_members.return_value = [make_member(2, "Elena"), make_member(3, "Anna")]
    mock_config_entry.add_to_hass(hass)
    await setup_entry(hass, mock_config_entry)
    points = next(s.entity_id for s in hass.states.async_all("sensor") if s.attributes.get("hopla_member_id") == 2)
    notified = async_mock_service(hass, "notify", "elena")
    spoken = async_mock_service(hass, "script", "annonce")
    assert await async_setup_component(hass, "automation", {"automation": {
        "alias": "Bravo Elena", "use_blueprint": {"path": "hopla/celebration.yaml", "input": {
            "member": points, "notify_service": "notify.elena", "on_task": True,
            "extra_actions": [{"action": "script.annonce", "data": {"message": "{{ message }}"}}]}}}})
    await hass.async_block_till_done()
    hass.bus.async_fire("hopla_rank_up", {"user_id": 3, "user_name": "Anna", "name": "Grand Hop"})
    hass.bus.async_fire("hopla_rank_up", {"user_id": 2, "user_name": "Elena", "name": "Grand Hop", "new_star": True})
    hass.bus.async_fire("hopla_task_completed", {"task_name": "Ranger", "completed_by": 2, "completed_by_name": "Elena"})
    hass.bus.async_fire("hopla_quest_completed", {"user_id": 2, "user_name": "Elena", "name": "Trois tâches"})
    hass.bus.async_fire("hopla_challenge_won", {"user_id": 2, "user_name": "Elena", "name": "Course"})
    await hass.async_block_till_done()
    messages = [call.data["message"] for call in notified]
    assert len(messages) == 4
    assert "Elena devient « Grand Hop » et gagne une étoile" in messages[0]
    assert "a terminé « Ranger »" in messages[1] and "quête" in messages[2] and "défi" in messages[3]
    assert len(spoken) == 4 and spoken[0].data["message"] == messages[0]
