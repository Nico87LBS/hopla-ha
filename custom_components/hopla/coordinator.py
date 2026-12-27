"""Le coordinateur de Hopla : lit le serveur et tient à jour tout ce que les entités affichent."""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta, tzinfo
import logging
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import aiohttp
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import HoplaApiClient
from .approval import ApprovalTracker, held_hops, pending_approvals
from .briefing import briefing_tasks
from .chrono import ChronoTracker
from .completion_history import async_completed_occurrences
from .const import (
    CONF_BRIEFING_MEMBERS,
    DOMAIN,
    HELD_REFRESH_INTERVAL,
    LIVE_REFRESH_INTERVAL,
    OFFLINE_REFRESH_INTERVAL,
)
from .games import (
    ChallengeResultTracker,
    GamesTracker,
    NextChangeRefresh,
    PointsLedgerTracker,
    games_today,
    history_page,
    pending_results,
    presets as points_presets,
    rated_challenges,
)
from .icons import with_icons
from .model import HoplaMember, HoplaReward, HoplaTask
from .parental import RewardRequestTracker, pending_rewards
from .presence import present_tasks
from .reminders import ReminderScheduler

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

_LOGGER = logging.getLogger(__name__)


class HoplaCoordinator(DataUpdateCoordinator[list[HoplaTask]]):
    """Lit Hopla, et garde ce que les cartes et les entités affichent."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: HoplaApiClient,
        family_members: list[HoplaMember],
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_chores",
            update_interval=timedelta(seconds=OFFLINE_REFRESH_INTERVAL),
        )
        self.client = client
        # Mise à jour en place : les entités qui tiennent cette liste voient changer points et photos.
        self.family_members = family_members
        # L'appareil de la famille dans le registre, auquel les autres appareils sont reliés.
        self.family_device_id: str | None = None
        self.rewards: list[HoplaReward] | None = None
        self.pending_approvals: list[dict[str, Any]] = []
        self.held_hops: dict[int, int] = {}
        self.pending_rewards: list[dict[str, Any]] = []
        self.points_presets: list[dict[str, Any]] | None = None
        self.points_history: list[dict[str, Any]] = []
        self.games_today: dict[str, Any] | None = None
        self.challenge_board: list[dict[str, Any]] = []
        self.agenda_days: list[dict[str, Any]] = []
        self.agenda_available = False
        self.pending_challenge_results: list[dict[str, Any]] = []
        self.family_timezone: dict[str, Any] | None = None
        self.all_tasks: list[HoplaTask] = []
        self.present_tasks: list[HoplaTask] = []
        self.completed_tasks: list[dict[str, Any]] = []
        self.briefing: dict[str, Any] | None = None
        self.live_connected = False
        self.holds_steps = False

        fire = hass.bus.async_fire
        self.approvals = ApprovalTracker(fire)
        self.challenge_results = ChallengeResultTracker(fire)
        self.reward_requests = RewardRequestTracker(fire)
        self.ledger = PointsLedgerTracker(fire)
        self.games = GamesTracker(fire)
        self.reminders = ReminderScheduler(self._schedule, fire)
        self.chronos = ChronoTracker(self._schedule, fire)
        self.next_change = NextChangeRefresh(
            self._schedule, lambda: hass.async_create_task(self.async_request_refresh())
        )
        entry.async_on_unload(self.reminders.cancel_all)
        entry.async_on_unload(self.chronos.cancel_all)
        entry.async_on_unload(self.next_change.cancel)

    def _schedule(self, when: datetime, action: Callable[..., Any]) -> Callable[[], None]:
        return async_track_point_in_utc_time(self.hass, callback(action), when)

    @property
    def entry(self) -> ConfigEntry:
        """L'entrée de configuration, jamais vide une fois l'intégration chargée."""
        assert self.config_entry is not None
        return self.config_entry

    def family_tz(self) -> tzinfo:
        """Le fuseau de la famille, à défaut celui de Home Assistant."""
        zone = (self.family_timezone or {}).get("timezone")
        try:
            return ZoneInfo(zone) if zone else dt_util.get_default_time_zone()
        except (ZoneInfoNotFoundError, ValueError):
            return dt_util.get_default_time_zone()

    def compute_briefing(self) -> dict[str, Any]:
        """Les tâches du jour sans heure, dans le fuseau de la famille et pour les personnes choisies."""
        tz = self.family_tz()
        names = {member.user_id: member.display_name or member.username for member in self.family_members}
        return briefing_tasks(
            self.present_tasks, names, datetime.now(tz).date(), tz, self.entry.data.get(CONF_BRIEFING_MEMBERS, [])
        )

    def refresh_interval(self, holds_steps: bool | None = None) -> None:
        """Règle la fréquence de lecture : rare en direct, souvent tant qu'une routine retient des étapes."""
        if holds_steps is not None:
            self.holds_steps = holds_steps
        seconds = LIVE_REFRESH_INTERVAL if self.live_connected else OFFLINE_REFRESH_INTERVAL
        if self.holds_steps:
            seconds = min(seconds, HELD_REFRESH_INTERVAL)
        self.update_interval = timedelta(seconds=seconds)

    async def _async_update_data(self) -> list[HoplaTask]:
        """Lit Hopla ; ce qui manque sur un vieux serveur est simplement laissé de côté."""
        entry_id = self.entry.entry_id
        try:
            all_tasks = await self.client.async_get_tasks()
            history = await self.client.async_get_task_history(days=7)
        except aiohttp.ClientResponseError as err:
            if err.status in (401, 403):
                raise ConfigEntryAuthFailed("Hopla refuse le jeton d'accès") from err
            raise UpdateFailed(f"Hopla répond {err.status}") from err
        except (aiohttp.ClientError, TimeoutError) as err:
            raise UpdateFailed(f"Hopla est injoignable : {err}") from err
        self.completed_tasks = await async_completed_occurrences(self.client, all_tasks, history)
        members = self.family_members
        try:
            members[:] = await self.client.async_get_family_members()
        except Exception as err:  # noqa: BLE001 - une personne manquante ne doit pas tout arrêter
            _LOGGER.debug("Failed to refresh family members: %s", err)
        # Les tâches d'une enfant absente l'attendent : ni liste, ni carte, ni calendrier, ni rappel.
        tasks = present_tasks(all_tasks, members)
        # Les capteurs de tâches restent, pour que les cartes les montrent à son retour.
        self.all_tasks = all_tasks
        await self._async_read_extras(all_tasks, history, entry_id)
        self.pending_approvals = pending_approvals(all_tasks, history, members)
        self.approvals.update(self.pending_approvals, entry_id)
        self.held_hops = held_hops(all_tasks, history)
        self.reminders.update(
            tasks, members, entry_id, self.family_tz(), (self.games_today or {}).get("routines") or []
        )
        self.chronos.update(tasks, members, entry_id)
        self.present_tasks = tasks
        self.briefing = self.compute_briefing()
        # Une étape retenue par une routine revient quand un moment s'ouvre : lue chaque minute d'ici là.
        self.refresh_interval(any(task.today_state == "held" for task in all_tasks))
        return tasks

    async def _async_read_extras(self, all_tasks: list[HoplaTask], history: list[Any], entry_id: str) -> None:
        """Récompenses, points, jeux et défis : chaque lecture peut manquer sans gêner les autres."""
        members = self.family_members
        client = self.client

        async def rewards() -> None:
            self.rewards = await client.async_get_rewards()

        async def reward_requests() -> None:
            if self.rewards is not None:
                self.pending_rewards = pending_rewards(await client.async_get_redemptions("pending"), members)
                self.reward_requests.update(self.pending_rewards, entry_id)

        async def presets() -> None:
            self.points_presets = points_presets(await client.async_get_points_presets())

        async def points_ledger() -> None:
            if self.points_presets is not None:
                # Nommé comme la fenêtre d'historique des cartes : la raison, sinon la tâche ou la récompense.
                rows = await client.async_get_points_history()
                self.points_history = history_page(rows, members, len(rows or []), all_tasks, self.rewards)["entries"]
                self.ledger.update(self.points_history, entry_id)

        async def timezone() -> None:
            self.family_timezone = await client.async_get_family_timezone()

        async def games() -> None:
            self.games_today = games_today(await client.async_get_games_today())
            with_icons(self.games_today, None)
            if self.games_today is not None:
                self.games.update(self.games_today, entry_id, members)
            self.next_change.update(self.games_today)

        async def challenges() -> None:
            board = await client.async_get_challenge_board()
            self.challenge_board = rated_challenges(board)
            with_icons(None, self.challenge_board)
            self.pending_challenge_results = pending_results(board, members)
            self.challenge_results.update(self.pending_challenge_results, entry_id)

        async def agenda() -> None:
            today = datetime.now(self.family_tz()).date()
            days = await client.async_get_agenda_week(today.isoformat())
            self.agenda_available = days is not None
            self.agenda_days = days or []

        steps = {"rewards": rewards, "agenda": agenda, "reward requests": reward_requests, "points presets": presets,
                 "points history": points_ledger, "time zone": timezone, "today's games": games,
                 "rated challenges": challenges}
        for name, step in steps.items():
            try:
                await step()
            except Exception as err:  # noqa: BLE001 - une lecture facultative ne doit rien arrêter
                _LOGGER.debug("Failed to refresh %s: %s", name, err)
