"""Le socle commun des entités Hopla : même appareil, mêmes noms, même coordinateur."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import HoplaCoordinator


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
