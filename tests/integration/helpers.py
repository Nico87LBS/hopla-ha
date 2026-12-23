"""Aides communes aux tests d'intégration."""
from __future__ import annotations

from typing import Any

from pytest_homeassistant_custom_component.common import MockConfigEntry

URL = "https://hopla.example.test"
TOKEN = "secret-token"


def make_task(**fields: Any) -> Any:
    """Une tâche comme Hopla la renvoie."""
    from custom_components.hopla.model import HoplaTask
    return HoplaTask.from_json({"id": 1, "name": "Ranger sa chambre", "isActive": True, **fields})


def make_member(user_id: int, name: str, role: str = "member", **fields: Any) -> Any:
    """Une personne de la famille comme Hopla la renvoie."""
    from custom_components.hopla.model import HoplaMember
    return HoplaMember.from_json({
        "id": user_id, "userId": user_id, "familyId": 1, "role": role, "isActive": True,
        "username": name.lower(), "displayName": name, **fields})


async def setup_entry(hass: Any, entry: MockConfigEntry) -> MockConfigEntry:
    """Charge l'entrée et laisse tout se mettre en place."""
    if entry.entry_id not in hass.config_entries._entries:
        entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry

