"""Les actions (services) de Hopla : enregistrées une fois pour toutes, sans attendre qu'une entrée soit chargée."""
from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import voluptuous as vol
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util

from .approval import STATUS_PENDING_APPROVAL
from .api import TaskAlreadyDone
from .blueprints import async_install_blueprints
from .const import DOMAIN
from .data import HoplaConfigEntry, HoplaData
from .games import journal_page
from .people import member_for_user
from .parental import PARENT_MODE_DURATION, ParentModeError

_LOGGER = logging.getLogger(__name__)

EVENT_TASK_COMPLETED = "hopla_task_completed"

SERVICE_COMPLETE_TASK = "complete_task"
SERVICE_CREATE_TASK = "create_task"
SERVICE_UPDATE_TASK = "update_task"
SERVICE_DELETE_TASK = "delete_task"
SERVICE_SKIP_TASK = "skip_task"
SERVICE_COMPLETE_ASSIGNED_TASK = "complete_assigned_task"
SERVICE_POSTPONE_TASK = "postpone_task"
SERVICE_APPROVE_TASK = "approve_task"
SERVICE_REJECT_TASK = "reject_task"
SERVICE_REDEEM_REWARD = "redeem_reward"
SERVICE_APPROVE_REWARD = "approve_reward"
SERVICE_REJECT_REWARD = "reject_reward"
SERVICE_UNLOCK_PARENT_MODE = "unlock_parent_mode"
SERVICE_LOCK_PARENT_MODE = "lock_parent_mode"
SERVICE_ADJUST_POINTS = "adjust_points"
SERVICE_CATCH_UP_SLOT = "catch_up_slot"
SERVICE_VALIDATE_MISSED = "validate_missed"
SERVICE_GET_POINTS_HISTORY = "get_points_history"
SERVICE_SET_FAMILY_TIMEZONE = "set_family_timezone"
SERVICE_START_CHRONO = "start_chrono"
SERVICE_STOP_CHRONO = "stop_chrono"
SERVICE_OPEN_GAMES = "open_games"
SERVICE_START_ROUTINE = "start_routine"
SERVICE_SUBMIT_CHALLENGE_RESULT = "submit_challenge_result"
SERVICE_APPROVE_CHALLENGE_RESULT = "approve_challenge_result"
SERVICE_REJECT_CHALLENGE_RESULT = "reject_challenge_result"
SERVICE_INSTALL_BLUEPRINTS = "install_blueprints"
SERVICE_VALIDATE_POINTS = "validate_points"
SERVICE_UNDO_TASK = "undo_task"
SERVICES = [SERVICE_COMPLETE_TASK, SERVICE_CREATE_TASK, SERVICE_UPDATE_TASK, SERVICE_DELETE_TASK, SERVICE_SKIP_TASK,
            SERVICE_COMPLETE_ASSIGNED_TASK, SERVICE_POSTPONE_TASK, SERVICE_APPROVE_TASK, SERVICE_REJECT_TASK,
            SERVICE_REDEEM_REWARD, SERVICE_APPROVE_REWARD, SERVICE_REJECT_REWARD,
            SERVICE_UNLOCK_PARENT_MODE, SERVICE_LOCK_PARENT_MODE, SERVICE_ADJUST_POINTS, SERVICE_CATCH_UP_SLOT, SERVICE_VALIDATE_MISSED,
            SERVICE_GET_POINTS_HISTORY, SERVICE_SET_FAMILY_TIMEZONE, SERVICE_START_CHRONO, SERVICE_STOP_CHRONO,
            SERVICE_OPEN_GAMES, SERVICE_START_ROUTINE, SERVICE_SUBMIT_CHALLENGE_RESULT, SERVICE_APPROVE_CHALLENGE_RESULT,
            SERVICE_REJECT_CHALLENGE_RESULT]

COMPLETE_TASK_SCHEMA = vol.Schema({
    vol.Required("task_id"): vol.Coerce(int),
    vol.Optional("completed_by"): vol.Coerce(int),
    vol.Optional("early", default=False): cv.boolean,
    vol.Optional("performed_at"): cv.datetime,
    vol.Optional("external_id"): vol.All(cv.string, vol.Length(min=1, max=120)),
    vol.Optional("config_entry_id"): cv.string,
})

CREATE_TASK_SCHEMA = vol.Schema({
    vol.Required("name"): cv.string,
    vol.Optional("description"): cv.string,
    vol.Optional("due_date"): cv.string,
    vol.Optional("created_by"): vol.Coerce(int),
    vol.Optional("config_entry_id"): cv.string,
})

UPDATE_TASK_SCHEMA = vol.Schema({
    vol.Required("task_id"): vol.Coerce(int),
    vol.Optional("name"): cv.string,
    vol.Optional("description"): cv.string,
    vol.Optional("due_date"): cv.string,
    vol.Optional("force_unarchive", default=False): cv.boolean,
    vol.Optional("assigned_to"): vol.Any(None, vol.All(vol.Coerce(int), vol.Range(min=1))),
    vol.Optional("config_entry_id"): cv.string,
})

DELETE_TASK_SCHEMA = vol.Schema({
    vol.Required("task_id"): vol.Coerce(int),
    vol.Optional("config_entry_id"): cv.string,
})

SKIP_TASK_SCHEMA = vol.Schema({
    vol.Required("task_id"): vol.Coerce(int),
    vol.Optional("completed_by"): vol.Coerce(int),
    vol.Optional("config_entry_id"): cv.string,
})

ASSIGNED_TASK_SCHEMA = vol.Schema({
    vol.Required("task_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
    vol.Optional("config_entry_id"): cv.string,
    # For a task for everyone together: which of them did it.
    vol.Optional("completed_by"): vol.All(vol.Coerce(int), vol.Range(min=1)),
})
POSTPONE_TASK_SCHEMA = ASSIGNED_TASK_SCHEMA

APPROVE_TASK_SCHEMA = vol.Schema({
    vol.Required("task_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
    # For a task done several times a day: the slot of today, from 0.
    vol.Optional("slot"): vol.All(vol.Coerce(int), vol.Range(min=0)),
    vol.Optional("config_entry_id"): cv.string,
})

CATCH_UP_SLOT_SCHEMA = vol.Schema({
    vol.Required("task_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
    vol.Required("slot"): vol.All(vol.Coerce(int), vol.Range(min=0)),
    vol.Optional("completed_by"): vol.All(vol.Coerce(int), vol.Range(min=1)),
    vol.Optional("config_entry_id"): cv.string,
})

VALIDATE_MISSED_SCHEMA = vol.Schema({
    vol.Required("task_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
    vol.Required("history_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
    vol.Optional("config_entry_id"): cv.string,
})

START_ROUTINE_SCHEMA = vol.Schema({
    vol.Required("routine_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
    vol.Optional("user_id"): vol.All(cv.ensure_list, [vol.All(vol.Coerce(int), vol.Range(min=1))]),
    vol.Optional("config_entry_id"): cv.string,
})

REJECT_TASK_SCHEMA = APPROVE_TASK_SCHEMA.extend({
    vol.Optional("note"): cv.string,
})

REDEEM_REWARD_SCHEMA = vol.Schema({
    vol.Required("reward_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
    vol.Optional("user_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
    vol.Optional("config_entry_id"): cv.string,
})

SUBMIT_CHALLENGE_RESULT_SCHEMA = vol.Schema({
    vol.Required("challenge_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
    vol.Required("user_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
    # A level of the scale, or a number: exactly one of the two.
    vol.Optional("level_key"): cv.string,
    vol.Optional("value"): vol.Coerce(float),
    vol.Optional("config_entry_id"): cv.string,
})

CHALLENGE_RESULT_SCHEMA = vol.Schema({
    vol.Required("result_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
    vol.Optional("config_entry_id"): cv.string,
})

REWARD_REQUEST_SCHEMA = vol.Schema({
    vol.Required("redemption_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
    vol.Optional("config_entry_id"): cv.string,
})

UNLOCK_PARENT_MODE_SCHEMA = vol.Schema({
    vol.Required("pin"): cv.string,
    vol.Optional("config_entry_id"): cv.string,
})

LOCK_PARENT_MODE_SCHEMA = vol.Schema({
    vol.Optional("config_entry_id"): cv.string,
})

MAX_ADJUSTMENT = 1000

UNDO_TASK_SCHEMA = vol.Schema({
    vol.Required("task_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
    vol.Optional("config_entry_id"): cv.string,
})

VALIDATE_POINTS_SCHEMA = vol.Schema({
    vol.Required("task_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
    vol.Optional("points"): vol.All(vol.Coerce(int), vol.Range(min=0, max=MAX_ADJUSTMENT)),
    vol.Optional("flash_points"): vol.All(vol.Coerce(int), vol.Range(min=0, max=MAX_ADJUSTMENT)),
    vol.Optional("config_entry_id"): cv.string,
})

INSTALL_BLUEPRINTS_SCHEMA = vol.Schema({
    vol.Optional("overwrite", default=False): cv.boolean,
    vol.Optional("config_entry_id"): cv.string,
})

SET_FAMILY_TIMEZONE_SCHEMA = vol.Schema({
    vol.Required("timezone"): cv.time_zone,
    vol.Optional("config_entry_id"): cv.string,
})


# Either an amount (positive for a bonus, negative for a penalty) or a preset.
ADJUST_POINTS_SCHEMA = vol.All(vol.Schema({
    vol.Required("user_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
    vol.Exclusive("points", "amount"): vol.All(vol.Coerce(int), vol.Range(min=-MAX_ADJUSTMENT, max=MAX_ADJUSTMENT),
                                               vol.NotIn([0])),
    vol.Exclusive("preset_id", "amount"): vol.All(vol.Coerce(int), vol.Range(min=1)),
    vol.Optional("reason"): vol.All(cv.string, vol.Length(max=200)),
    vol.Optional("config_entry_id"): cv.string,
}), cv.has_at_least_one_key("points", "preset_id"))

MAX_CHRONO_MINUTES = 720

START_CHRONO_SCHEMA = vol.Schema({
    vol.Required("task_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
    vol.Optional("points", default=5): vol.All(vol.Coerce(int), vol.Range(min=1, max=MAX_ADJUSTMENT)),
    vol.Optional("minutes", default=15): vol.All(vol.Coerce(int), vol.Range(min=1, max=MAX_CHRONO_MINUTES)),
    vol.Optional("config_entry_id"): cv.string,
})

STOP_CHRONO_SCHEMA = vol.Schema({
    vol.Required("task_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
    vol.Optional("config_entry_id"): cv.string,
})

OPEN_GAMES_SCHEMA = vol.Schema({
    vol.Required("user_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
    vol.Optional("config_entry_id"): cv.string,
})

GET_POINTS_HISTORY_SCHEMA = vol.Schema({
    vol.Required("user_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
    vol.Optional("limit", default=20): vol.All(vol.Coerce(int), vol.Range(min=1, max=100)),
    vol.Optional("before"): vol.All(vol.Coerce(int), vol.Range(min=1)),
    vol.Optional("config_entry_id"): cv.string,
})




def _parent_error(err: ParentModeError) -> ServiceValidationError:
    """Explique, dans la langue de l'utilisateur, pourquoi une action de parent est refusée."""
    placeholders = {"attempts_left": str(err.details.get("attempts_left", "")), "minutes": ""}
    if until := err.details.get("until"):
        placeholders["minutes"] = str(max(1, round((until - dt_util.utcnow()).total_seconds() / 60)))
    return ServiceValidationError(translation_domain=DOMAIN, translation_key=err.reason,
                                  translation_placeholders=placeholders)


def _failed(err: Exception) -> HomeAssistantError:
    """L'échec d'une action côté Hopla, avec le message du serveur."""
    return HomeAssistantError(translation_domain=DOMAIN, translation_key="action_failed",
                              translation_placeholders={"error": str(err)})


@asynccontextmanager
async def _acting(config: HoplaData) -> AsyncIterator[None]:
    """Autour d'une action côté Hopla : son échec devient une erreur lisible, et la famille est relue."""
    try:
        yield
    except Exception as err:
        raise _failed(err) from err
    finally:
        await config.coordinator.async_refresh()


def require_parent(config: HoplaData, call: ServiceCall) -> None:
    """Refuse une action de parent à tout autre, comme la tablette de la famille."""
    try:
        config.parental.require_parent(call.context.user_id)
    except ParentModeError as err:
        raise _parent_error(err) from err


def _get_entry(hass: HomeAssistant, selector: str | None = None) -> HoplaConfigEntry:
    """L'entrée Hopla visée : celle nommée (ou celle d'une liste de tâches), sinon la première chargée."""
    entry = None
    if selector:
        entry = hass.config_entries.async_get_entry(selector)
        if entry is None and selector.startswith("todo."):
            if (entity := er.async_get(hass).async_get(selector)) and entity.config_entry_id:
                entry = hass.config_entries.async_get_entry(entity.config_entry_id)
        if entry is None or entry.domain != DOMAIN:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="entry_not_found",
                                         translation_placeholders={"entry": selector})
    else:
        entries = hass.config_entries.async_entries(DOMAIN)
        if not entries:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_entry")
        entry = next((e for e in entries if getattr(e, "runtime_data", None) is not None), entries[0])
    if getattr(entry, "runtime_data", None) is None:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="entry_not_loaded")
    return entry


def _caller_member_id(entry: HoplaConfigEntry, call: ServiceCall) -> int | None:
    """La personne de Hopla reliée au compte qui appelle l'action, s'il y en a une."""
    member = member_for_user(entry.data, entry.runtime_data.family_members, call.context.user_id)
    return None if member is None else int(member.user_id)


def _acting_member_id(entry: HoplaConfigEntry, call: ServiceCall, requested: int | None) -> int | None:
    """La personne pour qui l'action est faite : celle demandée, sinon celle reliée au compte.

    Le téléphone d'une personne reliée n'agit que pour elle-même : agir pour une autre (un frère, un parent)
    demande d'être parent, comme une tablette partagée qui, elle, n'est reliée à personne et choisit librement.
    Sans cela, tout compte relié à un enfant pourrait valider les tâches, dépenser les hops ou répondre aux
    défis de n'importe qui, car l'intégration parle à Hopla avec la clé d'un parent.
    """
    own = _caller_member_id(entry, call)
    if requested is not None and own is not None and requested != own:
        require_parent(entry.runtime_data, call)
    return requested if requested is not None else own


def _get_config(hass: HomeAssistant, call: ServiceCall) -> HoplaData:
    return _get_entry(hass, call.data.get("config_entry_id")).runtime_data

async def async_set_family_timezone_service(hass: HomeAssistant, call: ServiceCall) -> None:
    """Move the family to another time zone, for a parent: the tablet offers
    it when it is on the local time of somewhere else."""
    entry = _get_entry(hass, call.data.get("config_entry_id"))
    config = entry.runtime_data
    require_parent(config, call)
    coordinator = config.coordinator
    try:
        coordinator.family_timezone = await config.client.async_set_family_timezone(call.data["timezone"])
    except Exception as err:
        raise _failed(err) from err
    await coordinator.async_request_refresh()


async def async_complete_task_service(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    """Handle the complete_task service call.

    A task that requires approval is only submitted: it waits for an admin and
    the response says so with pending_approval.
    """
    task_id = call.data["task_id"]
    config_entry_id = call.data.get("config_entry_id")

    entry = _get_entry(hass, config_entry_id)
    # Sur son téléphone, une personne reliée à son compte n'a pas à se nommer.
    completed_by = _acting_member_id(entry, call, call.data.get("completed_by"))

    # Get API client and coordinator
    config = entry.runtime_data
    client = config.client
    coordinator = config.coordinator

    try:
        result = await client.async_complete_task(task_id, completed_by, call.data["early"], **_external(call))
    except TaskAlreadyDone:
        # Rien à faire : un deuxième tap ne doit ni échouer ni recréditer des points.
        await coordinator.async_refresh()
        return {"task_id": task_id, "pending_approval": False, "already_done": True}
    except Exception as e:
        _LOGGER.error("Failed to complete task %d: %s", task_id, e)
        raise _failed(e) from e

    # A task done several times a day ticks the slot open now; that slot may
    # wait for a parent while the task itself never does.
    pending = result.status == STATUS_PENDING_APPROVAL or any(
        slot.get("state") == "pending" and _slot_open(slot) for slot in result.slots_today or [])
    _LOGGER.info("Task %d %s by user %s", task_id,
                 "submitted for approval" if pending else "completed", completed_by or "default")
    # Refresh now rather than debounced, so a dashboard tap shows its result at once.
    await coordinator.async_refresh()
    return {"task_id": task_id, "pending_approval": pending, "already_done": False}


def _external(call: ServiceCall) -> dict[str, Any]:
    """Return when the task was really done and its id in another service, when given."""
    external: dict[str, Any] = {}
    if performed_at := call.data.get("performed_at"):
        # Sans fuseau, l'heure est celle de Home Assistant.
        external["performed_at"] = performed_at if performed_at.tzinfo else performed_at.replace(
            tzinfo=dt_util.get_default_time_zone())
    if external_id := call.data.get("external_id"):
        external["external_id"] = external_id
    return external


def _slot_open(slot: dict[str, Any]) -> bool:
    """Return True while a slot of today is the one to do now."""
    opens = dt_util.parse_datetime(slot.get("opensAt") or "")
    closes = dt_util.parse_datetime(slot.get("closesAt") or "")
    return opens is not None and closes is not None and opens <= dt_util.now() < closes


async def async_resolve_approval_service(hass: HomeAssistant, call: ServiceCall, *, approve: bool) -> None:
    """Approve or reject a task completion waiting for approval.

    With a slot, only that slot of today of a task done several times a day.
    """
    task_id = call.data["task_id"]
    slot = call.data.get("slot")
    entry = _get_entry(hass, call.data.get("config_entry_id"))
    config = entry.runtime_data
    require_parent(config, call)
    async with _acting(config):
        if slot is not None:
            note = call.data.get("note")
            await config.client.async_slot_action(task_id, slot, "approve" if approve else "reject",
                                                     {"note": note} if note and not approve else None)
        elif approve:
            await config.client.async_approve_task(task_id)
        else:
            await config.client.async_reject_task(task_id, call.data.get("note"))


async def async_catch_up_slot_service(hass: HomeAssistant, call: ServiceCall) -> None:
    """Tick, as a parent, a slot of today that a child did: open now, or missed."""
    entry = _get_entry(hass, call.data.get("config_entry_id"))
    config = entry.runtime_data
    require_parent(config, call)
    completed_by = call.data.get("completed_by")
    async with _acting(config):
        await config.client.async_slot_action(call.data["task_id"], call.data["slot"], "catchup",
                                                 {"completedBy": completed_by} if completed_by else None)


async def async_validate_missed_service(hass: HomeAssistant, call: ServiceCall) -> None:
    """Count as done, as a parent, a task missed in the last 7 days.

    The child gets the hops (no speed bonus), and the routine of that day,
    the quests and the challenges follow, as when it is validated on the web.
    """
    entry = _get_entry(hass, call.data.get("config_entry_id"))
    config = entry.runtime_data
    require_parent(config, call)
    async with _acting(config):
        await config.client.async_validate_missed(call.data["task_id"], call.data["history_id"])


async def async_redeem_reward_service(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    """Spend a member's points on a reward.

    From a parent it is approved at once. From anyone else, such as the family
    tablet, it becomes a request that a parent approves.
    """
    entry = _get_entry(hass, call.data.get("config_entry_id"))
    config = entry.runtime_data
    request = not config.parental.is_parent(call.context.user_id)
    member_id = _acting_member_id(entry, call, call.data.get("user_id"))
    async with _acting(config):
        redemption = await config.client.async_redeem_reward(call.data["reward_id"], member_id, request=request)
    return {"redemption_id": redemption.id, "approved": redemption.status == 1,
            "pending": redemption.status == 0, "points_cost": redemption.points_cost}


async def async_resolve_reward_service(hass: HomeAssistant, call: ServiceCall, *, approve: bool) -> None:
    """Approve or reject a reward request."""
    config = _get_config(hass, call)
    require_parent(config, call)
    async with _acting(config):
        await config.client.async_resolve_redemption(call.data["redemption_id"], approve)


async def async_submit_challenge_result_service(hass: HomeAssistant, call: ServiceCall) -> None:
    """Give a member's result in a rated challenge: a level of its scale or a number.

    Anyone may give it, such as a child on the family tablet: a parent then
    validates it, in Hopla or from the notification.
    """
    entry = _get_entry(hass, call.data.get("config_entry_id"))
    config = entry.runtime_data
    _acting_member_id(entry, call, call.data["user_id"])
    level_key = call.data.get("level_key")
    value = call.data.get("value")
    if bool(level_key) == (value is not None):
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="level_or_number")
    challenge = next((c for c in config.coordinator.challenge_board
                      if c["id"] == call.data["challenge_id"]), None)
    if challenge is None:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="challenge_not_running")
    if challenge["kind"] == "levels" and not level_key:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="challenge_expects_level")
    if challenge["kind"] == "value" and value is None:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="challenge_expects_number")
    async with _acting(config):
        await config.client.async_submit_challenge_result(
            challenge["occurrence_id"], challenge["goal_id"], call.data["user_id"], level_key, value)


async def async_review_challenge_result_service(hass: HomeAssistant, call: ServiceCall, *, approve: bool) -> None:
    """Validate or refuse a result waiting for a parent."""
    config = _get_config(hass, call)
    require_parent(config, call)
    async with _acting(config):
        await config.client.async_review_challenge_result(call.data["result_id"], approve)


async def async_adjust_points_service(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    """Give a bonus or a penalty; a penalty never takes the balance below zero."""
    config = _get_config(hass, call)
    require_parent(config, call)
    async with _acting(config):
        result = await config.client.async_adjust_points(
            call.data["user_id"], call.data.get("points"), call.data.get("preset_id"), call.data.get("reason"))
    return {key: result.get(key) for key in ("action", "points", "delta", "reason")}


async def async_start_chrono_service(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    """Start a speed bonus on a task, and its copies: extra points for whoever does it in time."""
    config = _get_config(hass, call)
    require_parent(config, call)
    async with _acting(config):
        result = await config.client.async_start_chrono(call.data["task_id"], call.data["points"], call.data["minutes"])
    return {"task_id": call.data["task_id"], "points": result.get("points"), "ends_at": result.get("endsAt")}


async def async_start_routine_service(hass: HomeAssistant, call: ServiceCall) -> None:
    """Start a routine set to start on a signal, for each child asked (the caller without one)."""
    config = _get_config(hass, call)
    require_parent(config, call)
    members = call.data.get("user_id") or [None]
    async with _acting(config):
        for user_id in members:
            await config.client.async_start_routine(call.data["routine_id"], user_id)


async def async_stop_chrono_service(hass: HomeAssistant, call: ServiceCall) -> None:
    """End the speed bonus a parent started on a task, before its time."""
    config = _get_config(hass, call)
    require_parent(config, call)
    coordinator = config.coordinator
    task = next((task for task in coordinator.all_tasks or coordinator.data or []
                 if task.id == call.data["task_id"]), None)
    live_id = (task.flash or {}).get("liveId") if task else None
    if not live_id:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_chrono")
    async with _acting(config):
        await config.client.async_stop_chrono(live_id)


async def async_open_games_service(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    """The address of a member's learning games, good once and for a minute.

    No parent code: playing is for the children, and the link can only play.
    """
    config = _get_config(hass, call)
    client = config.client
    try:
        link = await client.async_new_play_link(call.data["user_id"])
    except Exception as err:
        raise _failed(err) from err
    return {"url": games_url(client.base_url, link.get("path", "")), "expires_at": link.get("expiresAt")}


def games_url(base_url: str, path: str) -> str:
    """Join Hopla's address and the path of a play link."""
    return base_url.rstrip("/") + "/" + path.lstrip("/")


async def async_get_points_history_service(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    """A page of a member's points history, newest first; anyone may read it."""
    config = _get_config(hass, call)
    coordinator = config.coordinator
    limit = call.data.get("limit", 20)
    try:
        page = await config.client.async_get_points_journal(
            limit, call.data["user_id"], call.data.get("before"))
    except Exception as err:
        raise _failed(err) from err
    return journal_page(page, config.family_members,
                        coordinator.all_tasks, coordinator.rewards)


async def async_unlock_parent_mode_service(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    """Open parent mode with the parent code; it closes again by itself."""
    config = _get_config(hass, call)
    parental = config.parental
    try:
        until = parental.unlock(call.data["pin"])
    except ParentModeError as err:
        raise _parent_error(err) from err
    async_call_later(hass, PARENT_MODE_DURATION.total_seconds() + 1, lambda _now: parental.expire())
    return {"unlocked_until": until.isoformat()}


async def async_create_task_service(hass: HomeAssistant, call: ServiceCall) -> None:
    """Handle the create_task service call."""
    name = call.data["name"]
    description = call.data.get("description")
    due_date = call.data.get("due_date")
    created_by = call.data.get("created_by")
    entry = _get_entry(hass, call.data.get("config_entry_id"))
    config = entry.runtime_data
    require_parent(config, call)
    client = config.client
    coordinator = config.coordinator

    try:
        result = await client.async_create_task(name, description, due_date, created_by)
        _LOGGER.info("Task '%s' created successfully with ID %d", name, result.id)
        await coordinator.async_request_refresh()

    except Exception as e:
        raise _failed(e) from e

async def async_update_task_service(hass: HomeAssistant, call: ServiceCall) -> None:
    """Handle the update_task service call."""
    task_id = call.data["task_id"]
    name = call.data.get("name")
    description = call.data.get("description")
    due_date = call.data.get("due_date")
    force_unarchive = call.data.get("force_unarchive", False)
    assigned_to = call.data.get("assigned_to")

    if not any(field in call.data for field in ("name", "description", "due_date", "assigned_to")) and not force_unarchive:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="nothing_to_update")
    entry = _get_entry(hass, call.data.get("config_entry_id"))
    config = entry.runtime_data
    require_parent(config, call)
    client = config.client
    coordinator = config.coordinator

    try:
        result = None
        if force_unarchive or any(field in call.data for field in ("name", "description", "due_date")):
            result = await client.async_update_task(task_id, name, description, due_date, force_unarchive)
        if "assigned_to" in call.data:
            await client.async_assign_task(task_id, assigned_to)
        _LOGGER.info("Task %d updated successfully", task_id)
        await coordinator.async_request_refresh()

    except Exception as e:
        raise _failed(e) from e

    if result is not None and not result.is_active:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="task_archived",
                                     translation_placeholders={"task_id": str(task_id)})

async def async_delete_task_service(hass: HomeAssistant, call: ServiceCall) -> None:
    """Handle the delete_task service call."""
    task_id = call.data["task_id"]
    entry = _get_entry(hass, call.data.get("config_entry_id"))
    config = entry.runtime_data
    require_parent(config, call)
    client = config.client
    coordinator = config.coordinator

    try:
        success = await client.async_delete_task(task_id)
    except Exception as e:  # noqa: BLE001
        raise _failed(e) from e
    if not success:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="task_not_deleted")
    _LOGGER.info("Task %d deleted successfully", task_id)
    await coordinator.async_request_refresh()

async def async_skip_task_service(hass: HomeAssistant, call: ServiceCall) -> None:
    """Handle the skip_task service call."""
    task_id = call.data["task_id"]
    completed_by = call.data.get("completed_by")
    config_entry_id = call.data.get("config_entry_id")

    entry = _get_entry(hass, config_entry_id)

    config = entry.runtime_data
    require_parent(config, call)
    client = config.client
    coordinator = config.coordinator

    try:
        await client.async_skip_task(task_id, completed_by)
        _LOGGER.info("Task %d skipped successfully", task_id)
        await coordinator.async_request_refresh()

    except Exception as e:
        raise _failed(e) from e

async def async_task_row_action(hass: HomeAssistant, call: ServiceCall, *, complete: bool) -> None:
    """Resolve the current server assignment/date before a dashboard action."""
    entry = _get_entry(hass, call.data.get("config_entry_id"))
    config = entry.runtime_data
    if not complete:
        require_parent(config, call)
    client = config.client
    try:
        tasks = await client.async_get_tasks()
        task = next((task for task in tasks if task.id == call.data["task_id"] and task.is_active), None)
        if task is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="task_gone")
        if complete:
            # None leaves attribution to Hopla's authenticated API token owner.
            completed_by = task.assigned_to
            who = _acting_member_id(entry, call, call.data.get("completed_by"))
            if task.together and who in task.members_now:
                completed_by = who
            try:
                await client.async_complete_task(task.id, completed_by=completed_by)
            except TaskAlreadyDone:
                _LOGGER.debug("Task %d was already done", task.id)
        else:
            if task.frequency_type in ("once", "no_repeat", "trigger", "always"):
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_next_occurrence")
            await client.async_reschedule_task(task.id)

    except HomeAssistantError:
        raise
    except Exception as err:
        raise _failed(err) from err
    finally:
        await config.coordinator.async_request_refresh()



async def async_lock_parent_mode_service(hass: HomeAssistant, call: ServiceCall) -> None:
    """Referme tout de suite le mode parent."""
    _get_config(hass, call).parental.lock()


async def async_undo_task_service(hass: HomeAssistant, call: ServiceCall) -> None:
    """Annule la dernière réalisation d'une tâche (ses hops sont repris) ; seulement pour un parent."""
    config = _get_config(hass, call)
    require_parent(config, call)
    async with _acting(config):
        await config.client.async_undo_task(call.data["task_id"])


async def async_validate_points_service(hass: HomeAssistant, call: ServiceCall) -> None:
    """Confirme ou corrige les hops qu'un enfant a choisis pour sa tâche ; seulement pour un parent."""
    config = _get_config(hass, call)
    require_parent(config, call)
    async with _acting(config):
        await config.client.async_validate_points(
            call.data["task_id"], call.data.get("points"), call.data.get("flash_points"))


async def async_install_blueprints_service(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    """Pose (ou remet à jour) les blueprints de Hopla ; seulement pour un parent."""
    config = _get_config(hass, call)
    require_parent(config, call)
    return dict(await async_install_blueprints(hass, call.data["overwrite"]))


def _handler(function: Any, **kwargs: Any) -> Any:
    async def handle(call: ServiceCall) -> ServiceResponse:
        response: ServiceResponse = await function(call.hass, call, **kwargs)
        return response
    return handle


# nom de l'action : (fonction, schéma, réponse, arguments)
_ACTIONS: dict[str, tuple[Any, Any, SupportsResponse, dict[str, Any]]] = {
    SERVICE_COMPLETE_TASK: (async_complete_task_service, COMPLETE_TASK_SCHEMA, SupportsResponse.OPTIONAL, {}),
    SERVICE_CREATE_TASK: (async_create_task_service, CREATE_TASK_SCHEMA, SupportsResponse.NONE, {}),
    SERVICE_UPDATE_TASK: (async_update_task_service, UPDATE_TASK_SCHEMA, SupportsResponse.NONE, {}),
    SERVICE_DELETE_TASK: (async_delete_task_service, DELETE_TASK_SCHEMA, SupportsResponse.NONE, {}),
    SERVICE_SKIP_TASK: (async_skip_task_service, SKIP_TASK_SCHEMA, SupportsResponse.NONE, {}),
    SERVICE_COMPLETE_ASSIGNED_TASK: (async_task_row_action, ASSIGNED_TASK_SCHEMA, SupportsResponse.NONE,
                                     {"complete": True}),
    SERVICE_POSTPONE_TASK: (async_task_row_action, POSTPONE_TASK_SCHEMA, SupportsResponse.NONE, {"complete": False}),
    SERVICE_APPROVE_TASK: (async_resolve_approval_service, APPROVE_TASK_SCHEMA, SupportsResponse.NONE,
                           {"approve": True}),
    SERVICE_REJECT_TASK: (async_resolve_approval_service, REJECT_TASK_SCHEMA, SupportsResponse.NONE,
                          {"approve": False}),
    SERVICE_CATCH_UP_SLOT: (async_catch_up_slot_service, CATCH_UP_SLOT_SCHEMA, SupportsResponse.NONE, {}),
    SERVICE_VALIDATE_MISSED: (async_validate_missed_service, VALIDATE_MISSED_SCHEMA, SupportsResponse.NONE, {}),
    SERVICE_REDEEM_REWARD: (async_redeem_reward_service, REDEEM_REWARD_SCHEMA, SupportsResponse.OPTIONAL, {}),
    SERVICE_APPROVE_REWARD: (async_resolve_reward_service, REWARD_REQUEST_SCHEMA, SupportsResponse.NONE,
                             {"approve": True}),
    SERVICE_REJECT_REWARD: (async_resolve_reward_service, REWARD_REQUEST_SCHEMA, SupportsResponse.NONE,
                            {"approve": False}),
    SERVICE_SUBMIT_CHALLENGE_RESULT: (async_submit_challenge_result_service, SUBMIT_CHALLENGE_RESULT_SCHEMA,
                                      SupportsResponse.NONE, {}),
    SERVICE_APPROVE_CHALLENGE_RESULT: (async_review_challenge_result_service, CHALLENGE_RESULT_SCHEMA,
                                       SupportsResponse.NONE, {"approve": True}),
    SERVICE_REJECT_CHALLENGE_RESULT: (async_review_challenge_result_service, CHALLENGE_RESULT_SCHEMA,
                                      SupportsResponse.NONE, {"approve": False}),
    SERVICE_UNLOCK_PARENT_MODE: (async_unlock_parent_mode_service, UNLOCK_PARENT_MODE_SCHEMA,
                                 SupportsResponse.OPTIONAL, {}),
    SERVICE_LOCK_PARENT_MODE: (async_lock_parent_mode_service, LOCK_PARENT_MODE_SCHEMA, SupportsResponse.NONE, {}),
    SERVICE_ADJUST_POINTS: (async_adjust_points_service, ADJUST_POINTS_SCHEMA, SupportsResponse.OPTIONAL, {}),
    SERVICE_START_ROUTINE: (async_start_routine_service, START_ROUTINE_SCHEMA, SupportsResponse.NONE, {}),
    SERVICE_START_CHRONO: (async_start_chrono_service, START_CHRONO_SCHEMA, SupportsResponse.OPTIONAL, {}),
    SERVICE_STOP_CHRONO: (async_stop_chrono_service, STOP_CHRONO_SCHEMA, SupportsResponse.NONE, {}),
    SERVICE_GET_POINTS_HISTORY: (async_get_points_history_service, GET_POINTS_HISTORY_SCHEMA,
                                 SupportsResponse.ONLY, {}),
    SERVICE_OPEN_GAMES: (async_open_games_service, OPEN_GAMES_SCHEMA, SupportsResponse.ONLY, {}),
    SERVICE_UNDO_TASK: (async_undo_task_service, UNDO_TASK_SCHEMA, SupportsResponse.NONE, {}),
    SERVICE_VALIDATE_POINTS: (async_validate_points_service, VALIDATE_POINTS_SCHEMA, SupportsResponse.NONE, {}),
    SERVICE_INSTALL_BLUEPRINTS: (async_install_blueprints_service, INSTALL_BLUEPRINTS_SCHEMA,
                                 SupportsResponse.OPTIONAL, {}),
    SERVICE_SET_FAMILY_TIMEZONE: (async_set_family_timezone_service, SET_FAMILY_TIMEZONE_SCHEMA,
                                  SupportsResponse.NONE, {}),
}


@callback
def async_register_services(hass: HomeAssistant) -> None:
    """Enregistre toutes les actions, une fois, au démarrage de l'intégration."""
    for name, (function, schema, response, kwargs) in _ACTIONS.items():
        hass.services.async_register(DOMAIN, name, _handler(function, **kwargs), schema=schema,
                                     supports_response=response)
