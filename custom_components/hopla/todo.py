"""Todo for Hopla integration."""
import logging
from typing import Any

from datetime import datetime, timedelta, timezone

from homeassistant.components.todo import TodoItem, TodoListEntity
from homeassistant.components.todo.const import TodoItemStatus, TodoListEntityFeature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from .const import DOMAIN, CONF_URL, CONF_SHOW_DUE_IN, CONF_SHOW_NO_DUE_DATE, CONF_CREATE_UNIFIED_LIST, CONF_CREATE_ASSIGNEE_LISTS
from .api import HoplaApiClient, TaskAlreadyDone
from .coordinator import HoplaCoordinator
from .data import HoplaConfigEntry
from .entity import HoplaEntity, member_device_info
from .family_sensor import member_picture
from .games import chrono_attributes
from .model import HoplaMember, HoplaTask

_LOGGER = logging.getLogger(__name__)

PARALLEL_UPDATES = 1

async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: HoplaConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Met en place les listes : une pour tous, et une par personne si c'est demandé (même pour les nouvelles)."""
    coordinator = config_entry.runtime_data.coordinator
    members = coordinator.family_members

    # Les réglages sont dans `data` (voir le parcours d'options) ; `options` passe d'abord s'il existe.
    def setting(key: str, default: Any) -> Any:
        return config_entry.options.get(key, config_entry.data.get(key, default))

    if setting(CONF_CREATE_UNIFIED_LIST, True):
        async_add_entities([HoplaAllTasksList(coordinator, config_entry)])

    # Les anciennes listes par projet n'existent plus : les oublier, pour qu'elles ne restent pas indisponibles.
    registry = er.async_get(hass)
    prefix = f"dt_{config_entry.entry_id}_project_"
    for entry in er.async_entries_for_config_entry(registry, config_entry.entry_id):
        if entry.domain == "todo" and entry.unique_id.startswith(prefix):
            registry.async_remove(entry.entity_id)

    if not setting(CONF_CREATE_ASSIGNEE_LISTS, False):
        return
    known: set[int] = set()

    @callback
    def _add_new_lists() -> None:
        new = [HoplaAssigneeTasksList(coordinator, config_entry, member) for member in members
               if member.is_active and member.user_id not in known]
        known.update(entity.user_id for entity in new)
        if new:
            async_add_entities(new)

    _add_new_lists()
    config_entry.async_on_unload(coordinator.async_add_listener(_add_new_lists))


# Remove old assignee detection function since we now use family members

class HoplaTodoListBase(HoplaEntity, TodoListEntity):
    """Base class for Hopla Todo List entities."""
    
    # The cards and automations read these lists from the state, but the recorder
    # must not store them: they exceed its 16384-byte limit (the completed tasks
    # alone reach tens of KB) and the other attributes were then lost too.
    _unrecorded_attributes = frozenset({
        "family_members", "tasks", "anyone_tasks", "completed_tasks",
    })

    _attr_supported_features = (
        TodoListEntityFeature.CREATE_TODO_ITEM | 
        TodoListEntityFeature.UPDATE_TODO_ITEM |
        TodoListEntityFeature.DELETE_TODO_ITEM |
        TodoListEntityFeature.SET_DESCRIPTION_ON_ITEM |
        TodoListEntityFeature.SET_DUE_DATE_ON_ITEM |
        TodoListEntityFeature.SET_DUE_DATETIME_ON_ITEM
    )

    def __init__(self, coordinator: HoplaCoordinator, config_entry: HoplaConfigEntry) -> None:
        """Initialize the Todo List."""
        super().__init__(coordinator)
        self._config_entry = config_entry

    def _filter_tasks(self, tasks: list[HoplaTask]) -> list[HoplaTask]:
        """Filter tasks based on entity type. Override in subclasses."""
        return tasks

    def _apply_due_window(self, tasks: list[HoplaTask]) -> list[HoplaTask]:
        """Apply the configured upcoming task window to filtered tasks."""
        show_no_due_date = self._config_entry.data.get(CONF_SHOW_NO_DUE_DATE, True)
        show_due_in = self._config_entry.data.get(CONF_SHOW_DUE_IN, 7)
        if show_due_in in (None, 0):
            if show_no_due_date:
                return tasks
            else:
                return [ task for task in tasks if task.next_due_date is not None ]

        cutoff = datetime.now(timezone.utc) + timedelta(days=show_due_in)
        return [
            task for task in tasks
            if (show_no_due_date and (task.next_due_date is None or task.next_due_date <= cutoff)) or
                (not show_no_due_date and task.next_due_date is not None and task.next_due_date <= cutoff)
        ]

    @property
    def todo_items(self) -> list[TodoItem] | None: 
        """Return a list of todo items."""
        if self.coordinator.data is None:
            return None
        _LOGGER.debug("Generating todo items for entity %s (start with %d)", self.entity_id, len(self.coordinator.data))
        filtered_tasks = self._filter_tasks(self.coordinator.data)
        _LOGGER.debug("Generating todo items for entity %s (after filtering to: %d)", self.entity_id, len(filtered_tasks))
        filtered_tasks = self._apply_due_window(filtered_tasks)
        _LOGGER.debug("Generating todo items for entity %s (after applying due window: %d)", self.entity_id, len(filtered_tasks))
        pending = [
            TodoItem(
                summary=task.name,
                uid="%s--%s" % (task.id, task.next_due_date),
                status=self.get_status(task.next_due_date, task.is_active),
                due=task.next_due_date,
                description=task.description or ""
            ) for task in filtered_tasks if task.is_active
        ]
        today = dt_util.now().date()
        completed = [
            TodoItem(summary=task["name"], uid=task["uid"],
                     status=TodoItemStatus.COMPLETED,
                     description=task["description"] or "")
            for task in self._completed_tasks()
            if dt_util.as_local(datetime.fromisoformat(task["completed_at"])).date() == today
        ]
        return pending + completed

    def _completed_tasks(self) -> list[dict[str, Any]]:
        """Filter history by the performer, not today's assignment."""
        tasks = self.coordinator.completed_tasks
        if hasattr(self, "_member"):
            tasks = [task for task in tasks if task["completed_by"] == self._member.user_id]
        return tasks

    def get_status(self, due_date: datetime | None, is_active: bool) -> TodoItemStatus:
        """Return the status of the task."""
        if not is_active:
            return TodoItemStatus.COMPLETED
        return TodoItemStatus.NEEDS_ACTION
    
    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return additional state attributes for custom cards."""
        attributes = {
            "config_entry_id": self._config_entry.entry_id,
            "hopla_url": self._config_entry.data[CONF_URL],
        }
        
        # Add family members data for custom card user selection
        attributes["family_members"] = [
            {
                "user_id": member.user_id,
                "display_name": member.display_name,
                "username": member.username,
                "picture": member_picture(self._config_entry.data[CONF_URL], member.image),
            }
            for member in self.coordinator.family_members
        ]
        
        tasks = self._apply_due_window(self._filter_tasks(self.coordinator.data or []))
        task_groups = {"tasks": tasks}
        if hasattr(self, "_member"):
            task_groups["anyone_tasks"] = self._apply_due_window([
                task for task in self.coordinator.data or []
                if task.is_active and task.assigned_to is None and not task.together
            ])
        for attribute, tasks in task_groups.items():
            attributes[attribute] = [
                {"task_id": task.id, "name": task.name, "assigned_to": task.assigned_to,
                 "assignee_ids": task.assignee_ids or [],
                 "assign_strategy": task.assign_strategy,
                 "copy_group": task.copy_group,
                 "today_state": task.today_state,
                 "description": task.description,
                 "labels": task.labels or [],
                 "points": task.points,
                 "chrono": chrono_attributes(task.flash),
                 "deadline": task.deadline.isoformat() if task.deadline else None,
                 "frequency_type": task.frequency_type,
                 "frequency": task.frequency,
                 "interval_type": task.interval_type,
                 "next_due_date": task.next_due_date.isoformat() if task.next_due_date else None,
                 "is_recurring": bool(task.frequency_type) and task.frequency_type not in ("once", "no_repeat"),
                 "can_postpone": task.frequency_type not in ("once", "no_repeat", "trigger", "always")}
                for task in tasks if task.is_active
            ]
        if hasattr(self, "_member"):
            attributes["hopla_user_id"] = self._member.user_id
        attributes["completed_tasks"] = getattr(self, "_completed_tasks", lambda: [])()
        return attributes

    def _require_parent(self) -> None:
        """Keep adding, editing and deleting tasks for parents, as for the services."""
        guard = self._config_entry.runtime_data.parental
        user_id = self._context.user_id if self._context else None
        if guard is not None and not guard.is_parent(user_id):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="parent_required")

    async def async_create_todo_item(self, item: TodoItem) -> None:
        """Create a todo item."""
        self._require_parent()
        client = self._config_entry.runtime_data.client
        try:
            # Determine the created_by user for assignee lists
            created_by = None
            if hasattr(self, '_member'):
                created_by = self._member.user_id
            
            _LOGGER.debug("Creating task '%s' by user %s", item.summary, created_by)

            # Convert due date to RFC3339 format if provided
            due_date = None
            if item.due:
                due_date = item.due.isoformat()
            
            result = await client.async_create_task(
                name=item.summary or "",
                description=item.description,
                due_date=due_date,
                created_by=created_by,
            )
            _LOGGER.info("Created task '%s' with ID %d", item.summary, result.id)
            
        except Exception as e:
            _LOGGER.error("Failed to create task '%s': %s", item.summary, e)
            raise
        
        await self.coordinator.async_refresh()

    async def async_update_todo_item(self, item: TodoItem, context: Any = None) -> None:
        """Update a todo item."""
        if item.uid and item.uid.startswith("history--"):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="history_read_only")
        _LOGGER.debug("Update todo item: %s %s", item.uid, item.status)
        if not self.coordinator.data:
            return None
        
        client = self._config_entry.runtime_data.client
        task_id = int((item.uid or "").split("--")[0])
        
        try:
            if item.status == TodoItemStatus.COMPLETED:
                # Complete the task
                _LOGGER.debug("Completing task %s", item.uid)
                # Determine who should complete this task using smart logic
                completed_by = await self._get_completion_user_id(client, item, context)
                _LOGGER.debug("Completing task %s as user %s", item.uid, completed_by)
                
                try:
                    res = await client.async_complete_task(task_id, completed_by)
                except TaskAlreadyDone:
                    # Déjà faite : l'état de la liste est relu plus bas, sans erreur ni points en double.
                    await self.coordinator.async_refresh()
                    return None
                if res.frequency_type != "once":
                    _LOGGER.debug("Task %s is recurring, updating next due date", res.name)
                    item.status = TodoItemStatus.NEEDS_ACTION
                    item.due = res.next_due_date
            else:
                # Update task properties (summary, description, due date)
                self._require_parent()
                _LOGGER.debug("Updating task %d properties", task_id)
                
                # Convert due date to RFC3339 format if provided
                due_date = None
                if item.due:
                    due_date = item.due.isoformat()
                
                await client.async_update_task(
                    task_id=task_id,
                    name=item.summary,
                    description=item.description,
                    due_date=due_date,
                )
                _LOGGER.info("Updated task %d", task_id)
                
        except Exception as e:
            _LOGGER.error("Error updating task %d: %s", task_id, e)
            raise
        
        await self.coordinator.async_refresh()

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        """Delete todo items."""
        if any(uid.startswith("history--") for uid in uids):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="history_read_only")
        self._require_parent()
        client = self._config_entry.runtime_data.client
        for uid in uids:
            try:
                task_id = int(uid.split("--")[0])
                success = await client.async_delete_task(task_id)
                if not success:
                    raise HomeAssistantError(translation_domain=DOMAIN, translation_key="task_not_deleted")
                _LOGGER.info("Deleted task %d", task_id)

            except Exception as e:
                _LOGGER.error("Error deleting task %s: %s", uid, e)
                raise
        
        await self.coordinator.async_refresh()
    
    async def _get_completion_user_id(
        self, client: HoplaApiClient, item: TodoItem, context: Any = None
    ) -> int | None:
        """Determine who should complete this task using smart logic."""
        task_id = int((item.uid or "").split("--")[0])
        tasks = await client.async_get_tasks()
        task = next((task for task in tasks if task.id == task_id and task.is_active), None)
        if task is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="task_gone")
        # For Anyone tasks, omit completedBy so Hopla uses the API token owner.
        assigned: int | None = task.assigned_to
        return assigned


class HoplaAllTasksList(HoplaTodoListBase):
    """Hopla All Tasks List entity."""

    def __init__(self, coordinator: HoplaCoordinator, config_entry: HoplaConfigEntry) -> None:
        """Initialize the All Tasks List."""
        super().__init__(coordinator, config_entry)
        self._attr_unique_id = f"dt_{config_entry.entry_id}_all_tasks"
        self._attr_translation_key = "all_tasks"

    def _filter_tasks(self, tasks: list[HoplaTask]) -> list[HoplaTask]:
        """Return all active tasks."""
        return [task for task in tasks if task.is_active]

class HoplaAssigneeTasksList(HoplaTodoListBase):
    """Hopla Assignee-specific Tasks List entity."""

    def __init__(self, coordinator: HoplaCoordinator, config_entry: HoplaConfigEntry, member: HoplaMember) -> None:
        """Initialize the Assignee Tasks List."""
        super().__init__(coordinator, config_entry)
        self.user_id = member.user_id
        self._member = member
        self._attr_unique_id = f"dt_{config_entry.entry_id}_{member.user_id}_tasks"
        self._attr_translation_key = "member_tasks"
        self._attr_device_info = member_device_info(config_entry.entry_id, member, coordinator.client.base_url)

    def _filter_tasks(self, tasks: list[HoplaTask]) -> list[HoplaTask]:
        """Return tasks assigned to this member."""
        return [task for task in tasks if task.is_active and self._member.user_id in task.members_now]

    async def _get_completion_user_id(
        self, client: HoplaApiClient, item: TodoItem, context: Any = None
    ) -> int | None:
        """A task for everyone together is completed by this member."""
        user_id = await super()._get_completion_user_id(client, item, context)
        if user_id is None:
            task_id = int((item.uid or "").split("--")[0])
            tasks = await client.async_get_tasks()
            task = next((task for task in tasks if task.id == task_id), None)
            if task is not None and task.together and self._member.user_id in task.members_now:
                return self._member.user_id
        return user_id

# Keep the old class for backward compatibility
class HoplaTodoListEntity(HoplaAllTasksList):
    """Hopla Todo List entity."""
    
    """Legacy Hopla Todo List entity for backward compatibility."""
    
    def __init__(self, coordinator: HoplaCoordinator, config_entry: HoplaConfigEntry) -> None:
        """Initialize the Todo List."""
        super().__init__(coordinator, config_entry)
        self._attr_unique_id = f"dt_{config_entry.entry_id}"

