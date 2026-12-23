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
            "live_lost.yaml"} <= set(NAMES)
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
