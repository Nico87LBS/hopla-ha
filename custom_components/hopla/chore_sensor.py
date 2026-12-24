"""Hopla chore sensor entities."""
import logging
from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .approval import STATUS_PENDING_APPROVAL, slot_attributes
from .games import chrono_attributes
from .const import DOMAIN
from .coordinator import HoplaCoordinator
from .data import HoplaConfigEntry
from .entity import HoplaEntity
from .icons import TASK_DEFAULT, resolve_icon
from .model import HoplaTask

_LOGGER = logging.getLogger(__name__)


async def async_setup_chore_sensors(
    hass: HomeAssistant,
    config_entry: HoplaConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Hopla chore sensor entities."""
    coordinator = config_entry.runtime_data.coordinator
    _rename_old_unique_ids(hass, config_entry)

    entities = []
    if _all_tasks(coordinator):
        for task in _all_tasks(coordinator):
            if task.is_active:
                entities.append(HoplaChoreSensor(coordinator, config_entry, task.id))

    _LOGGER.debug("Creating %d chore sensor entities", len(entities))
    if entities:
        async_add_entities(entities)

    # Listen for coordinator updates to add/remove sensors as chores change
    _track_new_chores(hass, coordinator, config_entry, async_add_entities)


UNIQUE_ID_PREFIX = "hopla_chore_"
# The prefix of the sensors made before 0.25.0.
_OLD_UNIQUE_ID_PREFIX = "dt_chore_"


def chore_unique_id(config_entry: HoplaConfigEntry, task_id: int) -> str:
    """The unique id of the sensor of a task."""
    return f"{UNIQUE_ID_PREFIX}{config_entry.entry_id}_{task_id}"


def _rename_old_unique_ids(hass: HomeAssistant, config_entry: HoplaConfigEntry) -> None:
    """Give the task sensors made before 0.25.0 their unique id of today.

    The entity ids stay, and with them the sensors' history and the
    dashboards that show them.
    """
    registry = er.async_get(hass)
    for entry in er.async_entries_for_config_entry(registry, config_entry.entry_id):
        if entry.domain == "sensor" and entry.unique_id.startswith(_OLD_UNIQUE_ID_PREFIX):
            new_id = UNIQUE_ID_PREFIX + entry.unique_id[len(_OLD_UNIQUE_ID_PREFIX):]
            if registry.async_get_entity_id("sensor", DOMAIN, new_id) is None:
                registry.async_update_entity(entry.entity_id, new_unique_id=new_id)


def _all_tasks(coordinator: HoplaCoordinator) -> list[HoplaTask]:
    """Every task, with those of a child who is away (the cards hide them)."""
    return coordinator.all_tasks or coordinator.data or []


def _track_new_chores(
    hass: HomeAssistant,
    coordinator: HoplaCoordinator,
    config_entry: HoplaConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Track coordinator updates and add sensors for new chores."""
    known_ids: set[int] = set()
    if _all_tasks(coordinator):
        known_ids = {task.id for task in _all_tasks(coordinator) if task.is_active}

    @callback
    def _on_coordinator_update() -> None:
        nonlocal known_ids
        if not _all_tasks(coordinator):
            return

        current_ids = {task.id for task in _all_tasks(coordinator) if task.is_active}
        new_ids = current_ids - known_ids
        removed_ids = known_ids - current_ids

        if new_ids:
            new_entities = [
                HoplaChoreSensor(coordinator, config_entry, task_id)
                for task_id in new_ids
            ]
            async_add_entities(new_entities)

        if removed_ids:
            registry = er.async_get(hass)
            for task_id in removed_ids:
                unique_id = chore_unique_id(config_entry, task_id)
                entity_id = registry.async_get_entity_id("sensor", DOMAIN, unique_id)
                if entity_id:
                    _LOGGER.debug("Removing sensor for inactive chore %s", task_id)
                    registry.async_remove(entity_id)

        known_ids = current_ids

    coordinator.async_add_listener(_on_coordinator_update)


class HoplaChoreSensor(HoplaEntity, SensorEntity):
    """Sensor entity for a single Hopla chore."""

    # Le nom est celui de la tâche, tel quel : l'identifiant d'entité ne porte pas le nom de l'appareil.
    _attr_has_entity_name = False

    def __init__(
        self,
        coordinator: HoplaCoordinator,
        config_entry: HoplaConfigEntry,
        task_id: int,
    ) -> None:
        """Initialize the chore sensor."""
        super().__init__(coordinator)
        self._task_id = task_id
        self._config_entry = config_entry
        self._attr_unique_id = chore_unique_id(config_entry, task_id)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"chores_{config_entry.entry_id}")},
            name="Hopla Chores",
            manufacturer="Hopla",
            model="Chores",
            via_device=(DOMAIN, f"family_{config_entry.entry_id}"),
        )

    @property
    def _task(self) -> HoplaTask | None:
        """Find this sensor's task in the coordinator data."""
        # Every task, with those of a child who is away (the cards hide them).
        for task in self.coordinator.all_tasks or self.coordinator.data or []:
            if task.id == self._task_id:
                return task
        return None

    @property
    def available(self) -> bool:
        """Return True if the task still exists."""
        return self._task is not None and super().available

    @property
    def name(self) -> str:
        """Return the chore name."""
        task = self._task
        return task.name if task else f"Chore {self._task_id}"

    @property
    def native_value(self) -> str | None:
        """Return the chore name as the sensor state."""
        task = self._task
        return task.name if task else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose chore metadata as attributes."""
        task = self._task
        if not task:
            return {}

        attrs = {
            "task_id": task.id,
            "assigned_to": self._resolve_user_name(task.assigned_to),
            "assigned_to_user_id": task.assigned_to,
            "next_due_date": task.next_due_date.isoformat() if task.next_due_date else None,
            "frequency_type": task.frequency_type,
            "icon": resolve_icon(task.icon, TASK_DEFAULT),
            "frequency": task.frequency,
            "interval_type": task.interval_type,
            "points": task.points,
            "points_pending": task.points_pending,
            "labels": task.labels,
            "is_active": task.is_active,
            "description": task.description,
            "status": task.status,
            "pending_approval": task.status == STATUS_PENDING_APPROVAL
            or any(slot.get("state") == "pending" for slot in task.slots_today or []),
            "assignee_ids": task.assignee_ids or [],
            "assign_strategy": task.assign_strategy,
            "copy_group": task.copy_group,
            "today_state": task.today_state,
            "today_reason": task.today_reason,
            "slots_today": slot_attributes(task.slots_today),
            "chrono": chrono_attributes(task.flash),
            "deadline": task.deadline.isoformat() if task.deadline else None,
            "learn_games": task.learn_games,
            "learn_theme": task.learn_theme,
            "recre_minutes": task.recre_minutes,
        }
        return attrs

    def _resolve_user_name(self, user_id: int | None) -> str | None:
        """Resolve a user ID to a display name using family members."""
        if user_id is None:
            return None
        for member in self.coordinator.family_members:
            if member.user_id == user_id:
                return member.display_name or member.username
        return str(user_id)

