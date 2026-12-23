"""Fixtures des tests d'intégration : Home Assistant réel, serveur Hopla simulé."""
from __future__ import annotations

from collections.abc import Generator
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hopla.const import CONF_TOKEN, CONF_URL, DOMAIN
from helpers import TOKEN, URL

pytest_plugins = "pytest_homeassistant_custom_component"



@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Autorise le chargement de custom_components/hopla dans tous les tests."""


@pytest.fixture(autouse=True)
def own_config_dir(hass: Any, tmp_path: Any) -> None:
    """Chaque test écrit dans son propre dossier de configuration, jamais dans celui des tests partagés."""
    hass.config.config_dir = str(tmp_path)


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """Une entrée de configuration Hopla."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Hopla",
        unique_id="hopla.example.test",
        data={CONF_URL: URL, CONF_TOKEN: TOKEN},
    )


@pytest.fixture
def mock_client() -> Generator[AsyncMock, Any, None]:
    """Remplace le client d'API : le serveur répond « rien du tout »."""
    with patch("custom_components.hopla.HoplaApiClient", autospec=True) as cls, \
            patch("custom_components.hopla.config_flow.HoplaApiClient", cls):
        client = cls.return_value
        client.base_url = URL
        client.async_get_tasks.return_value = []
        client.async_get_task_history.return_value = []
        client.async_get_family_members.return_value = []
        client.async_get_rewards.return_value = None
        client.async_get_redemptions.return_value = []
        client.async_get_points_presets.return_value = None
        client.async_get_points_history.return_value = []
        client.async_get_family_timezone.return_value = None
        client.async_get_games_today.return_value = None
        client.async_get_challenge_board.return_value = None
        client.async_get_agenda_week.return_value = None
        yield client


@pytest.fixture(autouse=True)
def no_live_stream() -> Generator[None, Any, None]:
    """Pas de flux temps réel vers un vrai serveur."""
    async def idle(self: Any) -> None:
        import asyncio
        await asyncio.Event().wait()
    with patch("custom_components.hopla.RealtimeListener.run", idle):
        yield

