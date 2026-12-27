"""Le socle commun des entités Hopla : même appareil, mêmes noms, même coordinateur."""
from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, PARENT_ROLES
from .coordinator import HoplaCoordinator
from .model import HoplaMember


# Home Assistant relie deux appareils par leur identifiant de registre (`via_device_id`) et
# n'acceptera plus `via_device` en 2027.8 ; les versions plus anciennes ne connaissent que lui.
_LINKS_BY_ID = "via_device_id" in DeviceInfo.__annotations__


def linked_device_info(coordinator: HoplaCoordinator, **fields: Any) -> DeviceInfo:
    """Un appareil relié à celui de la famille, dans la forme que cette version attend."""
    if _LINKS_BY_ID:
        fields["via_device_id"] = coordinator.family_device_id
    else:
        fields["via_device"] = (DOMAIN, f"family_{coordinator.entry.entry_id}")
    return _device_info(fields)


def family_device_fields(entry_id: str, url: str | None = None) -> dict[str, Any]:
    """L'appareil « Hopla » de la famille : celui qui porte toutes les entités.

    Un simple dictionnaire : déplier un DeviceInfo avec ** n'ira plus en 2027.12.
    """
    return {
        "identifiers": {(DOMAIN, f"family_{entry_id}")},
        "name": "Hopla",
        "manufacturer": "Hopla",
        "model": "Points and rewards",
        "configuration_url": url,
    }


def _device_info(fields: dict[str, Any]) -> DeviceInfo:
    make: Any = DeviceInfo
    info: DeviceInfo = make(**fields)
    return info


class HoplaEntity(CoordinatorEntity[HoplaCoordinator]):
    """Une entité du coordinateur de Hopla, sur l'appareil de la famille."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: HoplaCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_device_info = _device_info(
            family_device_fields(coordinator.entry.entry_id, coordinator.client.base_url))


def member_device_id(entry_id: str, user_id: int) -> str:
    """L'identifiant de l'appareil d'une personne de la famille."""
    return f"member_{entry_id}_{user_id}"


def member_device_info(coordinator: HoplaCoordinator, member: HoplaMember) -> DeviceInfo:
    """Un appareil par personne : ses points, sa présence et sa liste de tâches s'y retrouvent."""
    return linked_device_info(
        coordinator,
        identifiers={(DOMAIN, member_device_id(coordinator.entry.entry_id, member.user_id))},
        name=member.display_name or member.username,
        manufacturer="Hopla",
        model="Parent" if member.role in PARENT_ROLES else "Child",
        configuration_url=coordinator.client.base_url,
    )


class HoplaMemberEntity(HoplaEntity):
    """Une entité qui appartient à une personne, sur l'appareil de cette personne."""

    def __init__(self, coordinator: HoplaCoordinator, member: HoplaMember) -> None:
        super().__init__(coordinator)
        self.user_id = member.user_id
        self._attr_device_info = member_device_info(coordinator, member)

    @property
    def _member(self) -> HoplaMember | None:
        return next((m for m in self.coordinator.family_members if m.user_id == self.user_id), None)
