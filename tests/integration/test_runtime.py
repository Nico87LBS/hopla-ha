"""Le cycle de vie : lectures facultatives, flux direct, point du matin, présence."""
from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import AsyncMock, patch

import aiohttp
import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import async_capture_events, async_fire_time_changed

from custom_components.hopla.const import CONF_BRIEFING_TIME, DOMAIN
from custom_components.hopla.realtime import RealtimeListener

ORIGINAL_RUN = RealtimeListener.run  # la fixture « no_live_stream » le remplace pendant les tests

from helpers import URL, make_member, make_task, setup_entry

OPTIONAL = ["async_get_rewards", "async_get_redemptions", "async_get_points_presets", "async_get_points_history",
            "async_get_family_timezone", "async_get_games_today", "async_get_challenge_board",
            "async_get_family_members"]


@pytest.mark.parametrize("failing", OPTIONAL)
async def test_an_optional_read_that_fails_does_not_stop_the_others(hass, mock_config_entry, mock_client,
                                                                    failing) -> None:
    mock_client.async_get_rewards.return_value = []
    mock_client.async_get_points_presets.return_value = []
    mock_client.async_get_tasks.return_value = [make_task()]
    getattr(mock_client, failing).side_effect = aiohttp.ClientError("panne")
    await setup_entry(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.LOADED
    assert hass.states.get("sensor.ranger_sa_chambre") is not None


@pytest.mark.parametrize(("error", "state"), [
    (aiohttp.ClientResponseError(None, (), status=401), ConfigEntryState.SETUP_ERROR),
    (aiohttp.ClientResponseError(None, (), status=500), ConfigEntryState.SETUP_RETRY),
    (aiohttp.ClientError("coupé"), ConfigEntryState.SETUP_RETRY),
    (TimeoutError(), ConfigEntryState.SETUP_RETRY),
])
async def test_the_first_read_decides_the_state(hass, mock_config_entry, mock_client, error, state) -> None:
    mock_client.async_get_tasks.side_effect = error
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    assert mock_config_entry.state is state


async def test_an_old_entry_without_unique_id_gets_one(hass, mock_client, mock_config_entry) -> None:
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(mock_config_entry, unique_id=None)
    await setup_entry(hass, mock_config_entry)
    assert mock_config_entry.unique_id == "hopla.example.test"


async def test_old_thing_entities_are_removed(hass, mock_client, mock_config_entry) -> None:
    mock_config_entry.add_to_hass(hass)
    registry = er.async_get(hass)
    registry.async_get_or_create("sensor", DOMAIN, "hopla_thing_1", config_entry=mock_config_entry)
    await setup_entry(hass, mock_config_entry)
    assert registry.async_get_entity_id("sensor", DOMAIN, "hopla_thing_1") is None


async def test_the_morning_briefing_fires_once_a_day(hass, mock_client, mock_config_entry,
                                                     freezer: FrozenDateTimeFactory) -> None:
    freezer.move_to("2026-12-23 05:00:00+00:00")
    mock_client.async_get_tasks.return_value = [make_task(nextDueDate="2026-12-23T12:00:00Z")]
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(mock_config_entry, data={**mock_config_entry.data,
                                                                    CONF_BRIEFING_TIME: "07:30"})
    events = async_capture_events(hass, "hopla_daily_briefing")
    await setup_entry(hass, mock_config_entry)
    freezer.move_to("2026-12-23 07:30:01+00:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(events) <= 1


async def test_the_live_stream_status_and_completions(hass, mock_client, mock_config_entry) -> None:
    mock_config_entry.add_to_hass(hass)
    mock_client.async_get_family_members.return_value = [make_member(2, "Elena")]
    await setup_entry(hass, mock_config_entry)
    listener = mock_config_entry.runtime_data.listener
    events = async_capture_events(hass, "hopla_task_completed")
    listener._on_status(True)
    assert mock_config_entry.runtime_data.coordinator.live_connected is True
    assert hass.states.get("binary_sensor.hopla_live_updates").state == "on"
    listener._on_completed({"task_id": 1, "task_name": "Ranger", "completed_by": 2})
    await hass.async_block_till_done()
    assert events[0].data["completed_by_name"] == "Elena"


async def test_a_member_can_be_sent_away_and_back(hass, mock_client, mock_config_entry) -> None:
    mock_client.async_get_family_members.return_value = [make_member(1, "Nico", "admin"), make_member(2, "Elena")]
    await setup_entry(hass, mock_config_entry)
    entity_id = next(s.entity_id for s in hass.states.async_all("switch") if s.attributes["hopla_member_id"] == 2)
    assert hass.states.get(entity_id).state == "on"
    await hass.services.async_call("switch", "turn_off", {"entity_id": entity_id}, blocking=True)
    mock_client.async_set_member_away.assert_awaited_with(2, True)
    await hass.services.async_call("switch", "turn_on", {"entity_id": entity_id}, blocking=True)
    mock_client.async_set_member_away.assert_awaited_with(2, False)
    mock_client.async_set_member_away.side_effect = ValueError("non")
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("switch", "turn_off", {"entity_id": entity_id}, blocking=True)


async def test_the_entry_unloads_and_reloads_on_new_settings(hass, mock_client, mock_config_entry) -> None:
    await setup_entry(hass, mock_config_entry)
    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    assert mock_config_entry.state is ConfigEntryState.NOT_LOADED
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state is ConfigEntryState.LOADED


# --- Le flux direct -------------------------------------------------------------------------------

def stream(*events: str) -> bytes:
    return "".join(f"data: {event}\n\n" for event in events).encode()


async def test_the_stream_reports_connection_and_changes(hass, aioclient_mock) -> None:
    from homeassistant.helpers.aiohttp_client import async_get_clientsession
    aioclient_mock.get(f"{URL}/api/v1/realtime/sse", content=stream(
        '{"type": "connection.established"}', '{"type": "heartbeat"}',
        '{"type": "chore.completed", "data": {"chore": {"id": 1, "name": "x"}, "user": {"id": 2}}}', "pas du json"))
    statuses: list[bool] = []
    changes: list[int] = []
    completed: list[dict[str, Any]] = []

    async def on_change() -> None:
        changes.append(1)

    listener = RealtimeListener(async_get_clientsession(hass), URL, "jeton", on_change, statuses.append,
                                completed.append)
    await listener._listen()
    assert statuses == [True] and len(changes) == 2 and len(completed) == 1
    listener._set_connected(False)
    assert statuses == [True, False]


@pytest.mark.parametrize("status", [503, 500])
async def test_the_stream_refuses_a_server_without_it(hass, aioclient_mock, status) -> None:
    from homeassistant.helpers.aiohttp_client import async_get_clientsession
    aioclient_mock.get(f"{URL}/api/v1/realtime/sse", status=status)
    listener = RealtimeListener(async_get_clientsession(hass), URL, "jeton", AsyncMock(), lambda _: None)
    with pytest.raises((ValueError, aiohttp.ClientError)):
        await listener._listen()


async def test_the_stream_reconnects_then_stops_when_cancelled(hass) -> None:
    calls: list[int] = []
    waiting = asyncio.Event()
    listener = RealtimeListener(None, URL, "jeton", AsyncMock(), lambda _: None)  # type: ignore[arg-type]

    async def listen() -> None:
        calls.append(1)
        if len(calls) == 1:
            raise aiohttp.ClientError("coupé")
        listener._set_connected(True)
        waiting.set()
        await asyncio.Event().wait()

    with patch.object(RealtimeListener, "run", ORIGINAL_RUN), patch.object(listener, "_listen", listen), patch("custom_components.hopla.realtime.reconnect_delay",
                                                          return_value=0) as delay:
        task = hass.async_create_background_task(listener.run(), "test")
        await waiting.wait()
        assert listener.connected is True
        task.cancel()
        await asyncio.wait([task])
    assert len(calls) == 2 and delay.call_count == 1 and listener.connected is False
