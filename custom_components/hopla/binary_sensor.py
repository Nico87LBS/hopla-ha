"""Hopla binary sensors: parent mode, and whether the live update stream is connected."""
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import HoplaCoordinator
from .data import HoplaConfigEntry
from .entity import HoplaEntity
from .parental import ParentGuard

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: HoplaConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the parent mode and live stream sensors."""
    config = config_entry.runtime_data
    async_add_entities([
        HoplaParentModeSensor(config.coordinator, config_entry, config.parental),
        HoplaLiveStreamSensor(config.coordinator, config_entry),
    ])


class HoplaParentModeSensor(HoplaEntity, BinarySensorEntity):
    """On while parent mode is open. Cards read who the parents are from it."""

    _attr_translation_key = "parent_mode"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: HoplaCoordinator, config_entry: ConfigEntry, parental: ParentGuard) -> None:
        super().__init__(coordinator)
        self._config_entry = config_entry
        self._parental = parental
        self._attr_unique_id = f"hopla_parent_mode_{config_entry.entry_id}"

    @property
    def is_on(self) -> bool:
        return self._parental.unlocked

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        until = self._parental.unlocked_until if self._parental.unlocked else None
        return {
            "hopla_parent_mode": True,
            "config_entry_id": self._config_entry.entry_id,
            "enabled": self._parental.enabled,
            "parent_users": self._parental.parent_users,
            "has_pin": self._parental.has_pin,
            "unlocked_until": until.isoformat() if until else None,
            "locked_out_until": locked.isoformat() if (locked := self._parental.locked_out_until) else None,
        }


class HoplaLiveStreamSensor(HoplaEntity, BinarySensorEntity):
    """On while Home Assistant receives Hopla's changes live.

    Off, Home Assistant only reads Hopla every few minutes, so the cards can be
    late. An automation can warn when it stays off (see the live_lost blueprint).
    """

    _attr_translation_key = "live_stream"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: HoplaCoordinator, config_entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._config_entry = config_entry
        self._attr_unique_id = f"hopla_live_stream_{config_entry.entry_id}"

    @property
    def available(self) -> bool:
        # A Hopla that cannot be reached is exactly a lost stream: off, not unavailable.
        return True

    @property
    def is_on(self) -> bool:
        return self.coordinator.live_connected
