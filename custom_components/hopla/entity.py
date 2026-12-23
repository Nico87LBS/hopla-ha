"""Le socle commun des entités Hopla : même appareil, mêmes noms, même coordinateur."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, PARENT_ROLES
from .coordinator import HoplaCoordinator
from .model import HoplaMember


def family_device_info(entry_id: str, url: str | None = None) -> DeviceInfo:
    """L'appareil « Hopla » de la famille : celui qui porte toutes les entités."""
    return DeviceInfo(
        identifiers={(DOMAIN, f"family_{entry_id}")},
        name="Hopla",
        manufacturer="Hopla",
        model="Points and rewards",
        configuration_url=url,
    )


class HoplaEntity(CoordinatorEntity[HoplaCoordinator]):
    """Une entité du coordinateur de Hopla, sur l'appareil de la famille."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: HoplaCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_device_info = family_device_info(coordinator.entry.entry_id, coordinator.client.base_url)


def member_device_id(entry_id: str, user_id: int) -> str:
    """L'identifiant de l'appareil d'une personne de la famille."""
    return f"member_{entry_id}_{user_id}"


def member_device_info(entry_id: str, member: HoplaMember, url: str | None = None) -> DeviceInfo:
    """Un appareil par personne : ses points, sa présence et sa liste de tâches s'y retrouvent."""
    return DeviceInfo(
        identifiers={(DOMAIN, member_device_id(entry_id, member.user_id))},
        name=member.display_name or member.username,
        manufacturer="Hopla",
        model="Parent" if member.role in PARENT_ROLES else "Child",
        via_device=(DOMAIN, f"family_{entry_id}"),
        configuration_url=url,
    )


class HoplaMemberEntity(HoplaEntity):
    """Une entité qui appartient à une personne, sur l'appareil de cette personne."""

    def __init__(self, coordinator: HoplaCoordinator, member: HoplaMember) -> None:
        super().__init__(coordinator)
        self.user_id = member.user_id
        self._attr_device_info = member_device_info(coordinator.entry.entry_id, member, coordinator.client.base_url)

    @property
    def _member(self) -> HoplaMember | None:
        return next((m for m in self.coordinator.family_members if m.user_id == self.user_id), None)
