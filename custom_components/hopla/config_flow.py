"""Le parcours de configuration de Hopla : connexion, réglages, nouvelle clé d'accès et nouvelle adresse."""
from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any
from urllib.parse import urlparse

import aiohttp
import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import HoplaApiClient
from .briefing import NOBODY
from .people import linked_users
from .const import CONF_MEMBER_USERS
from .const import (
    CONF_BRIEFING_MEMBERS,
    CONF_BRIEFING_TIME,
    CONF_CREATE_ASSIGNEE_LISTS,
    CONF_CREATE_UNIFIED_LIST,
    CONF_PARENT_PIN,
    CONF_PARENT_PIN_HASH,
    CONF_PARENT_PIN_SALT,
    CONF_PARENT_USERS,
    CONF_SHOW_DUE_IN,
    CONF_SHOW_NO_DUE_DATE,
    CONF_TOKEN,
    CONF_URL,
    DOMAIN,
)
from .parental import hash_pin, valid_pin

_LOGGER = logging.getLogger(__name__)

USER_SCHEMA = vol.Schema({
    vol.Required(CONF_URL): TextSelector(TextSelectorConfig(type=TextSelectorType.URL)),
    vol.Required(CONF_TOKEN): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
})
TOKEN_SCHEMA = vol.Schema({
    vol.Required(CONF_TOKEN): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
})
RECONFIGURE_SCHEMA = vol.Schema({
    vol.Required(CONF_URL): TextSelector(TextSelectorConfig(type=TextSelectorType.URL)),
})


def normalize_url(url: str) -> str:
    """L'adresse du serveur, sans espace ni barre finale, avec https par défaut."""
    url = url.strip()
    if "://" not in url:
        url = f"https://{url}"
    return url.rstrip("/")


def server_id(url: str) -> str:
    """L'identifiant d'un serveur Hopla : son adresse (hôte et port), qui ne change pas avec la clé."""
    parsed = urlparse(url)
    return (parsed.netloc or parsed.path).lower()


async def async_check_server(hass: Any, url: str, token: str) -> str | None:
    """Essaie de lire les tâches ; renvoie la clé d'erreur à afficher, ou None si tout va bien."""
    if urlparse(url).scheme not in ("http", "https") or not urlparse(url).hostname:
        return "invalid_url"
    client = HoplaApiClient(url, token, async_get_clientsession(hass))
    try:
        await client.async_get_tasks()
    except aiohttp.ClientResponseError as err:
        return "invalid_auth" if err.status in (401, 403) else "cannot_connect"
    except (aiohttp.ClientError, TimeoutError):
        return "cannot_connect"
    except Exception:  # noqa: BLE001 - tout le reste est affiché comme inconnu, jamais une page blanche
        _LOGGER.exception("Unexpected error while connecting to Hopla")
        return "unknown"
    return None


class HoplaConfigFlow(ConfigFlow, domain=DOMAIN):
    """Configure Hopla depuis l'interface."""

    VERSION = 1

    def __init__(self) -> None:
        self._server_data: dict[str, Any] = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Première étape : l'adresse du serveur et la clé d'accès."""
        errors: dict[str, str] = {}
        if user_input is not None:
            url = normalize_url(user_input[CONF_URL])
            await self.async_set_unique_id(server_id(url))
            self._abort_if_unique_id_configured()
            if error := await async_check_server(self.hass, url, user_input[CONF_TOKEN]):
                errors["base"] = error
            else:
                self._server_data = {CONF_URL: url, CONF_TOKEN: user_input[CONF_TOKEN]}
                return await self.async_step_options()
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_options(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Deuxième étape : comment ranger les listes de tâches."""
        if user_input is not None:
            return self.async_create_entry(
                title="Hopla",
                data={
                    **self._server_data,
                    CONF_SHOW_DUE_IN: user_input.get(CONF_SHOW_DUE_IN, 7),
                    CONF_SHOW_NO_DUE_DATE: user_input.get(CONF_SHOW_NO_DUE_DATE, True),
                    CONF_CREATE_UNIFIED_LIST: user_input.get(CONF_CREATE_UNIFIED_LIST, True),
                    CONF_CREATE_ASSIGNEE_LISTS: user_input.get(CONF_CREATE_ASSIGNEE_LISTS, False),
                },
            )
        return self.async_show_form(
            step_id="options",
            data_schema=vol.Schema({
                vol.Optional(CONF_SHOW_DUE_IN, default=7): vol.All(vol.Coerce(int), vol.Range(min=0, max=365)),
                vol.Optional(CONF_SHOW_NO_DUE_DATE, default=True): bool,
                vol.Optional(CONF_CREATE_UNIFIED_LIST, default=True): bool,
                vol.Optional(CONF_CREATE_ASSIGNEE_LISTS, default=False): bool,
            }),
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Hopla a refusé la clé d'accès : en demander une nouvelle."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Contrôle la nouvelle clé d'accès puis recharge l'intégration."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            if error := await async_check_server(self.hass, entry.data[CONF_URL], user_input[CONF_TOKEN]):
                errors["base"] = error
            else:
                return self.async_update_reload_and_abort(entry, data_updates={CONF_TOKEN: user_input[CONF_TOKEN]})
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=TOKEN_SCHEMA,
            description_placeholders={"url": entry.data[CONF_URL]},
            errors=errors,
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Change l'adresse du serveur (même serveur, nouveau nom ou nouveau port)."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            url = normalize_url(user_input[CONF_URL])
            if error := await async_check_server(self.hass, url, entry.data[CONF_TOKEN]):
                errors["base"] = error
            else:
                if any(other.unique_id == server_id(url) and other.entry_id != entry.entry_id
                       for other in self._async_current_entries(include_ignore=False)):
                    return self.async_abort(reason="already_configured")
                return self.async_update_reload_and_abort(
                    entry, unique_id=server_id(url), data_updates={CONF_URL: url})
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(RECONFIGURE_SCHEMA, {CONF_URL: entry.data[CONF_URL]}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> HoplaOptionsFlowHandler:
        """Les réglages qu'on peut changer après coup."""
        return HoplaOptionsFlowHandler()


class HoplaOptionsFlowHandler(OptionsFlow):
    """Parents, code parent, listes de tâches, point du matin et comptes des personnes."""

    _data: dict[str, Any]

    async def async_step_people(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Relie chaque personne de Hopla à un compte Home Assistant (facultatif)."""
        entry = self.config_entry
        members = [m for m in entry.runtime_data.family_members if m.is_active]
        current = linked_users(entry.data)
        # Les champs sont nommés d'après la personne (un nom en double reçoit son identifiant).
        names = [m.display_name or m.username for m in members]
        labels = {m.user_id: name if names.count(name) == 1 else f"{name} ({m.user_id})"
                  for m, name in zip(members, names)}
        if user_input is not None:
            # Un compte ne sert qu'à une personne : le premier trouvé garde la place.
            links: dict[str, str] = {}
            for member in members:
                user = user_input.get(labels[member.user_id])
                if user and user not in links.values():
                    links[str(member.user_id)] = user
            self.hass.config_entries.async_update_entry(entry, data={**self._data, CONF_MEMBER_USERS: links})
            return self.async_create_entry(title="", data={})
        users = [user for user in await self.hass.auth.async_get_users()
                 if user.is_active and not user.system_generated]
        options = [SelectOptionDict(value=user.id, label=user.name or user.id) for user in users]
        schema: dict[Any, Any] = {}
        for member in members:
            key = vol.Optional(labels[member.user_id],
                               description={"suggested_value": current.get(member.user_id)})
            schema[key] = SelectSelector(SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN))
        return self.async_show_form(
            step_id="people", data_schema=vol.Schema(schema),
            description_placeholders={"people": ", ".join(labels.values())})

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Les réglages de l'intégration."""
        entry = self.config_entry
        errors: dict[str, str] = {}
        pin = (user_input or {}).get(CONF_PARENT_PIN) or ""
        if pin and not valid_pin(pin):
            errors[CONF_PARENT_PIN] = "invalid_pin"
        if user_input is not None and not errors:
            # Un code vide garde l'actuel ; seule son empreinte est gardée.
            pin_hash, pin_salt = hash_pin(pin) if pin else (
                entry.data.get(CONF_PARENT_PIN_HASH), entry.data.get(CONF_PARENT_PIN_SALT))
            data = {
                CONF_PARENT_USERS: user_input.get(CONF_PARENT_USERS, []),
                CONF_PARENT_PIN_HASH: pin_hash,
                CONF_PARENT_PIN_SALT: pin_salt,
                CONF_URL: entry.data.get(CONF_URL),
                CONF_TOKEN: entry.data.get(CONF_TOKEN),
                CONF_SHOW_DUE_IN: user_input.get(CONF_SHOW_DUE_IN, 7),
                CONF_SHOW_NO_DUE_DATE: user_input.get(CONF_SHOW_NO_DUE_DATE, True),
                CONF_CREATE_UNIFIED_LIST: user_input.get(CONF_CREATE_UNIFIED_LIST, True),
                CONF_CREATE_ASSIGNEE_LISTS: user_input.get(CONF_CREATE_ASSIGNEE_LISTS, False),
                CONF_BRIEFING_TIME: (user_input.get(CONF_BRIEFING_TIME) or "").strip(),
                CONF_BRIEFING_MEMBERS: user_input.get(CONF_BRIEFING_MEMBERS, []),
            }
            data[CONF_MEMBER_USERS] = entry.data.get(CONF_MEMBER_USERS, {})
            # Les réglages restent dans `data` pour que le parcours d'installation et celui-ci partagent
            # les mêmes clés ; l'écouteur de mise à jour recharge l'intégration (une seule fois, à la fin).
            self._data = data
            if getattr(entry, "runtime_data", None) and entry.runtime_data.family_members:
                return await self.async_step_people()
            self.hass.config_entries.async_update_entry(entry, data=data)
            return self.async_create_entry(title="", data={})

        users = [user for user in await self.hass.auth.async_get_users()
                 if user.is_active and not user.system_generated]
        user_options = [SelectOptionDict(value=user.id, label=user.name or user.id) for user in users]
        # Les tâches de qui le point du matin liste : chaque personne, et les tâches de personne.
        members = entry.runtime_data.family_members if getattr(entry, "runtime_data", None) else []
        nobody = "Tâches sans personne" if self.hass.config.language.startswith("fr") else "Tasks for nobody"
        briefing_options = [SelectOptionDict(value=str(m.user_id), label=m.display_name or m.username)
                            for m in members if m.is_active] + [SelectOptionDict(value=NOBODY, label=nobody)]

        return self.async_show_form(
            step_id="init",
            errors=errors,
            data_schema=vol.Schema({
                vol.Optional(CONF_PARENT_USERS, default=entry.data.get(CONF_PARENT_USERS, [])): SelectSelector(
                    SelectSelectorConfig(options=user_options, multiple=True, mode=SelectSelectorMode.LIST)),
                vol.Optional(CONF_PARENT_PIN): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
                vol.Optional(CONF_SHOW_DUE_IN, default=entry.data.get(CONF_SHOW_DUE_IN, 7)): vol.All(
                    vol.Coerce(int), vol.Range(min=0, max=365)),
                vol.Optional(CONF_SHOW_NO_DUE_DATE, default=entry.data.get(CONF_SHOW_NO_DUE_DATE, True)): bool,
                vol.Optional(CONF_CREATE_UNIFIED_LIST, default=entry.data.get(CONF_CREATE_UNIFIED_LIST, True)): bool,
                vol.Optional(CONF_CREATE_ASSIGNEE_LISTS,
                             default=entry.data.get(CONF_CREATE_ASSIGNEE_LISTS, False)): bool,
                vol.Optional(CONF_BRIEFING_TIME, default=entry.data.get(CONF_BRIEFING_TIME, "")): str,
                vol.Optional(CONF_BRIEFING_MEMBERS,
                             default=[str(v) for v in entry.data.get(CONF_BRIEFING_MEMBERS, [])]): SelectSelector(
                    SelectSelectorConfig(options=briefing_options, multiple=True, mode=SelectSelectorMode.LIST)),
            }),
        )
