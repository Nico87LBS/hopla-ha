"""Le parcours de configuration : connexion, clé refusée, doublon, nouvelle clé, nouvelle adresse, réglages."""
from __future__ import annotations

from unittest.mock import patch

import aiohttp
import pytest
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hopla.const import (
    CONF_BRIEFING_TIME, CONF_PARENT_PIN, CONF_PARENT_PIN_HASH, CONF_PARENT_USERS, CONF_TOKEN, CONF_URL, DOMAIN)

from helpers import TOKEN, URL, setup_entry


def refused(status: int) -> aiohttp.ClientResponseError:
    return aiohttp.ClientResponseError(None, (), status=status)  # type: ignore[arg-type]


async def start(hass: HomeAssistant, url: str = URL, token: str = TOKEN):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    return await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: url, CONF_TOKEN: token})


async def test_user_flow_creates_the_entry(hass: HomeAssistant, mock_client) -> None:
    result = await start(hass, "  hopla.example.test/ ")
    assert result["step_id"] == "options"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"show_due_in": 3})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_URL] == "https://hopla.example.test"
    assert result["data"]["show_due_in"] == 3
    assert result["result"].unique_id == "hopla.example.test"


@pytest.mark.parametrize("error,key", [
    (refused(401), "invalid_auth"), (refused(403), "invalid_auth"), (refused(500), "cannot_connect"),
    (aiohttp.ClientConnectionError(), "cannot_connect"), (TimeoutError(), "cannot_connect"),
    (RuntimeError("boom"), "unknown")])
async def test_user_flow_errors_then_recovers(hass: HomeAssistant, mock_client, error, key) -> None:
    mock_client.async_get_tasks.side_effect = error
    result = await start(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": key}
    mock_client.async_get_tasks.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: URL, CONF_TOKEN: TOKEN})
    assert result["step_id"] == "options"


async def test_user_flow_refuses_a_bad_address(hass: HomeAssistant, mock_client) -> None:
    result = await start(hass, "http://")
    assert result["errors"] == {"base": "invalid_url"}


async def test_user_flow_refuses_the_same_server_twice(hass, mock_config_entry, mock_client) -> None:
    mock_config_entry.add_to_hass(hass)
    result = await start(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_a_refused_key_starts_reauthentication_and_a_new_key_fixes_it(
        hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_client) -> None:
    mock_client.async_get_tasks.side_effect = refused(401)
    await setup_entry(hass, mock_config_entry) if False else None
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [f["context"]["source"] for f in flows] == ["reauth"]

    mock_client.async_get_tasks.side_effect = refused(401)
    result = await hass.config_entries.flow.async_configure(flows[0]["flow_id"], {CONF_TOKEN: "bad"})
    assert result["errors"] == {"base": "invalid_auth"}

    mock_client.async_get_tasks.side_effect = None
    mock_client.async_get_tasks.return_value = []
    result = await hass.config_entries.flow.async_configure(flows[0]["flow_id"], {CONF_TOKEN: "good"})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    await hass.async_block_till_done()
    assert mock_config_entry.data[CONF_TOKEN] == "good"
    assert mock_config_entry.state is ConfigEntryState.LOADED


async def test_reconfigure_changes_the_address(hass, mock_config_entry, mock_client) -> None:
    await setup_entry(hass, mock_config_entry)
    result = await mock_config_entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    mock_client.async_get_tasks.side_effect = aiohttp.ClientConnectionError()
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: "https://new.example.test"})
    assert result["errors"] == {"base": "cannot_connect"}
    mock_client.async_get_tasks.side_effect = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: "https://new.example.test"})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert mock_config_entry.data[CONF_URL] == "https://new.example.test"
    assert mock_config_entry.unique_id == "new.example.test"


async def test_reconfigure_cannot_take_another_entrys_server(hass, mock_config_entry, mock_client) -> None:
    await setup_entry(hass, mock_config_entry)
    other = MockConfigEntry(domain=DOMAIN, unique_id="other.example.test",
                            data={CONF_URL: "https://other.example.test", CONF_TOKEN: "x"})
    other.add_to_hass(hass)
    result = await mock_config_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: "https://other.example.test"})
    assert result["reason"] == "already_configured"


async def test_options_keep_the_pin_hashed_and_a_blank_pin_keeps_it(hass, mock_config_entry, mock_client) -> None:
    await setup_entry(hass, mock_config_entry)
    parent = await hass.auth.async_create_user("Nico", group_ids=["system-admin"])
    result = await hass.config_entries.options.async_init(mock_config_entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {CONF_PARENT_PIN: "12ab"})
    assert result["errors"] == {CONF_PARENT_PIN: "invalid_pin"}
    with patch("homeassistant.config_entries.ConfigEntries.async_reload") as reload:
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {CONF_PARENT_PIN: "1234", CONF_PARENT_USERS: [parent.id], CONF_BRIEFING_TIME: " 07:30 "})
        await hass.async_block_till_done()
        assert reload.call_count == 1
    first = mock_config_entry.data[CONF_PARENT_PIN_HASH]
    assert first and "1234" not in str(mock_config_entry.data)
    assert mock_config_entry.data[CONF_BRIEFING_TIME] == "07:30"
    result = await hass.config_entries.options.async_init(mock_config_entry.entry_id)
    await hass.config_entries.options.async_configure(result["flow_id"], {})
    assert mock_config_entry.data[CONF_PARENT_PIN_HASH] == first
    assert mock_config_entry.data[CONF_PARENT_USERS] == [parent.id]


async def test_an_entry_without_identifier_gets_its_servers(hass, mock_client) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_URL: URL, CONF_TOKEN: TOKEN})
    await setup_entry(hass, entry)
    assert entry.unique_id == "hopla.example.test"
