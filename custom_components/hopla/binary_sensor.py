"""Hopla binary sensors: parent mode, live stream, school day and day off."""
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .agenda import day_on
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
        HoplaSchoolDaySensor(config.coordinator, config_entry),
        HoplaDayOffSensor(config.coordinator, config_entry),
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


class _HoplaAgendaSensor(HoplaEntity, BinarySensorEntity):
    """Un état du jour dans l'agenda de la famille ; indisponible si le serveur n'a pas d'agenda."""

    def __init__(self, coordinator: HoplaCoordinator, config_entry: ConfigEntry, key: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"hopla_{key}_{config_entry.entry_id}"

    def _day(self, offset: int = 0) -> dict[str, Any] | None:
        today = datetime.now(self.coordinator.family_tz()).date()
        return day_on(self.coordinator.agenda_days, today + timedelta(days=offset))

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.agenda_available and self._day() is not None


class HoplaSchoolDaySensor(_HoplaAgendaSensor):
    """On when today is a school day of the family (not a holiday, nor a public holiday)."""

    _attr_translation_key = "school_day"

    def __init__(self, coordinator: HoplaCoordinator, config_entry: ConfigEntry) -> None:
        super().__init__(coordinator, config_entry, "school_day")

    @property
    def is_on(self) -> bool | None:
        day = self._day()
        return None if day is None else bool(day.get("school"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        tomorrow = self._day(1)
        return {"tomorrow_school_day": None if tomorrow is None else bool(tomorrow.get("school"))}


class HoplaDayOffSensor(_HoplaAgendaSensor):
    """On during a school holiday or on a public holiday; its attributes name which."""

    _attr_translation_key = "day_off"

    def __init__(self, coordinator: HoplaCoordinator, config_entry: ConfigEntry) -> None:
        super().__init__(coordinator, config_entry, "day_off")

    @property
    def is_on(self) -> bool | None:
        day = self._day()
        return None if day is None else bool(day.get("holiday") or day.get("public"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        day = self._day() or {}
        tomorrow = self._day(1) or {}
        return {"holiday": day.get("holiday") or None, "public_holiday": day.get("public") or None,
                "tomorrow_day_off": bool(tomorrow.get("holiday") or tomorrow.get("public"))}
