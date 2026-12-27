"""L'intégration Hopla : tâches, points et récompenses d'une famille dans Home Assistant."""
from __future__ import annotations

import logging
from typing import Any

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.device_registry import DeviceEntry
from homeassistant.helpers.typing import ConfigType

from .api import HoplaApiClient
from .approval import member_name
from .briefing import EVENT_DAILY_BRIEFING, parse_time
from .blueprints import async_install_blueprints
from .const import CONF_BRIEFING_TIME, CONF_PARENT_PIN_HASH, CONF_PARENT_PIN_SALT, CONF_PARENT_USERS, CONF_TOKEN, CONF_URL, DOMAIN
from .config_flow import server_id
from .coordinator import HoplaCoordinator
from .data import HoplaConfigEntry, HoplaData
from .devices import async_device_is_stale, async_prune_member_devices, async_register_family_device
from .issues import async_remove_issues, async_update_issues
from .frontend import async_setup_frontend
from .icons import async_load_catalogue
from .parental import ParentGuard
from .people import linked_parent_users
from .realtime import RealtimeListener
from .services import EVENT_TASK_COMPLETED, async_register_services

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.TODO, Platform.SENSOR, Platform.CALENDAR, Platform.BINARY_SENSOR, Platform.SWITCH]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Enregistre les actions : elles existent même quand aucune entrée n'est chargée."""
    async_register_services(hass)
    return True


@callback
def _remove_thing_entities(hass: HomeAssistant, entry: HoplaConfigEntry) -> None:
    """Retire les entités des objets (« things ») de Hopla, qui n'existent plus."""
    registry = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if (entity.unique_id or "").startswith("hopla_thing_"):
            registry.async_remove(entity.entity_id)


async def async_setup_entry(hass: HomeAssistant, entry: HoplaConfigEntry) -> bool:
    """Met en place Hopla à partir d'une entrée de configuration."""
    _remove_thing_entities(hass, entry)
    if entry.unique_id is None:
        # Les entrées d'avant 0.54 n'ont pas d'identifiant : elles prennent celui de leur serveur.
        hass.config_entries.async_update_entry(entry, unique_id=server_id(entry.data[CONF_URL]))
    await async_setup_frontend(hass)
    try:
        # Les blueprints suivent l'intégration : posés s'ils manquent, mis à jour s'ils n'ont pas été modifiés.
        await async_install_blueprints(hass)
    except OSError as err:
        _LOGGER.warning("Could not install the Hopla blueprints: %s", err)
    # Le fichier des icônes est lu ici, hors de la boucle d'événements, pas à la première lecture.
    await async_load_catalogue(hass)

    session = async_get_clientsession(hass)
    client = HoplaApiClient(entry.data[CONF_URL], entry.data[CONF_TOKEN], session)
    family_members: list[Any] = []
    coordinator = HoplaCoordinator(hass, entry, client, family_members)

    @callback
    def parent_mode_changed() -> None:
        # Les entités lisent le mode parent dans la garde : leur dire d'écrire leur état.
        coordinator.async_update_listeners()

    attempts_store: Store[dict[str, Any]] = Store(hass, 1, f"hopla_parent_attempts_{entry.entry_id}")

    @callback
    def save_attempts(state: dict[str, Any]) -> None:
        attempts_store.async_delay_save(lambda: state, 0)

    parental = ParentGuard(entry.data.get(CONF_PARENT_USERS, []), entry.data.get(CONF_PARENT_PIN_HASH),
                           entry.data.get(CONF_PARENT_PIN_SALT), on_change=parent_mode_changed,
                           on_attempt=save_attempts,
                           attempts=await attempts_store.async_load())
    entry.async_on_unload(parental.lock)

    await coordinator.async_config_entry_first_refresh()

    # Le point du matin : un événement par jour, seulement s'il y a quelque chose à dire.
    briefing_at = parse_time(entry.data.get(CONF_BRIEFING_TIME))
    if briefing_at:
        @callback
        def fire_briefing(_now: Any) -> None:
            briefing = coordinator.compute_briefing()
            coordinator.briefing = briefing
            coordinator.async_update_listeners()
            if briefing["count"]:
                hass.bus.async_fire(EVENT_DAILY_BRIEFING, {**briefing, "config_entry_id": entry.entry_id})
        entry.async_on_unload(
            async_track_time_change(hass, fire_briefing, hour=briefing_at[0], minute=briefing_at[1], second=0))

    @callback
    def live_status_changed(connected: bool) -> None:
        coordinator.live_connected = connected
        coordinator.refresh_interval()
        # Le capteur du flux direct écrit de nouveau son état.
        coordinator.async_update_listeners()

    @callback
    def task_completed(details: dict[str, Any]) -> None:
        hass.bus.async_fire(EVENT_TASK_COMPLETED, {
            **details,
            "completed_by_name": member_name(family_members, details["completed_by"]),
            "config_entry_id": entry.entry_id,
        })

    listener = RealtimeListener(
        session, entry.data[CONF_URL], entry.data[CONF_TOKEN],
        coordinator.async_request_refresh, live_status_changed, task_completed,
    )
    # Annulée toute seule quand l'entrée se décharge.
    entry.async_create_background_task(hass, listener.run(), f"{DOMAIN}_live_updates")

    entry.runtime_data = HoplaData(client=client, coordinator=coordinator, family_members=family_members,
                                   listener=listener, parental=parental)
    @callback
    def sync_family() -> None:
        """À chaque lecture : les signalements et les appareils suivent la famille."""
        parental.linked_parents = linked_parent_users(entry.data, family_members)
        async_update_issues(hass, coordinator, parental)
        async_prune_member_devices(hass, entry.entry_id, family_members)

    coordinator.family_device_id = async_register_family_device(hass, entry.entry_id, client.base_url)
    sync_family()
    entry.async_on_unload(coordinator.async_add_listener(sync_family))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HoplaConfigEntry) -> bool:
    """Décharge une entrée de configuration."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_reload_entry(hass: HomeAssistant, entry: HoplaConfigEntry) -> None:
    """Recharge l'entrée quand ses réglages changent."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: HoplaConfigEntry, device_entry: DeviceEntry
) -> bool:
    """Laisse supprimer l'appareil d'une personne qui n'est plus dans la famille ; jamais les appareils de la famille."""
    data = getattr(entry, "runtime_data", None)
    return data is not None and async_device_is_stale(entry.entry_id, data.family_members, device_entry)


async def async_remove_entry(hass: HomeAssistant, entry: HoplaConfigEntry) -> None:
    """Retire les signalements et les essais de code d'une entrée supprimée."""
    async_remove_issues(hass, entry.entry_id)
    await Store(hass, 1, f"hopla_parent_attempts_{entry.entry_id}").async_remove()
