"""Le rapport de diagnostic de Hopla : tout ce qu'il faut pour comprendre un problème, rien de privé."""
from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import CONF_MEMBER_USERS, CONF_PARENT_PIN_HASH, CONF_PARENT_PIN_SALT, CONF_PARENT_USERS, CONF_TOKEN, CONF_URL
from .data import HoplaConfigEntry

# L'adresse, le jeton, les empreintes du code parent, les comptes des parents et les comptes reliés aux personnes
# ne sortent jamais.
TO_REDACT = {CONF_TOKEN, CONF_URL, CONF_PARENT_PIN_HASH, CONF_PARENT_PIN_SALT, CONF_PARENT_USERS, CONF_MEMBER_USERS,
             "unique_id", "title"}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: HoplaConfigEntry) -> dict[str, Any]:
    """Un résumé de l'état de l'intégration : décomptes et réglages, sans noms ni photos."""
    data = entry.runtime_data
    coordinator = data.coordinator
    tasks = coordinator.all_tasks
    return {
        "entry": async_redact_data(entry.as_dict(), TO_REDACT),
        "coordinator": {
            "last_update_success": coordinator.last_update_success,
            "update_interval_seconds": (
                coordinator.update_interval.total_seconds() if coordinator.update_interval else None),
            "live_connected": coordinator.live_connected,
            "holds_steps": coordinator.holds_steps,
            "family_timezone": (coordinator.family_timezone or {}).get("timezone"),
        },
        "counts": {
            "tasks": len(tasks),
            "active_tasks": sum(1 for task in tasks if task.is_active),
            "pending_approvals": len(coordinator.pending_approvals),
            "pending_rewards": len(coordinator.pending_rewards),
            "rewards": len(coordinator.rewards or []),
            "challenges": len(coordinator.challenge_board),
        },
        "members": [
            {"user_id": member.user_id, "role": member.role, "is_active": member.is_active, "away": member.away,
             "points": member.points, "points_redeemed": member.points_redeemed}
            for member in data.family_members
        ],
        "parental": {
            "enabled": data.parental.enabled,
            "has_pin": data.parental.has_pin,
            "parents": len(data.parental.parent_users),
            "unlocked": data.parental.unlocked,
        },
    }
