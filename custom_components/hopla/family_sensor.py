"""Hopla points, pending approval and reward sensors."""
import logging
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import CONF_URL
from .coordinator import HoplaCoordinator
from .data import HoplaConfigEntry
from .entity import HoplaEntity, HoplaMemberEntity
from .games import RECENT_LIMIT
from .icons import REWARD_DEFAULT, resolve_icon
from .model import HoplaMember, HoplaReward

_LOGGER = logging.getLogger(__name__)


def member_picture(base_url: str, image: str | None) -> str | None:
    """Return a browser URL for a member photo stored by Hopla."""
    if not image:
        return None
    if image.startswith(("http://", "https://")):
        return image
    # Locally stored profile photos are public assets served by Hopla.
    return f"{base_url.rstrip('/')}/api/v1/assets/{image.lstrip('/')}"


def recent_completions(
    completed: list[dict[str, Any]], user_id: int, now: datetime | None = None, limit: int = 30
) -> list[dict[str, Any]]:
    """Tasks a member completed in the last two days, newest first.

    The card keeps the ones done today in the viewer's timezone.
    """
    since = (now or dt_util.utcnow()) - timedelta(days=2)
    recent = []
    for item in completed:
        if item.get("completed_by") != user_id:
            continue
        completed_at = dt_util.parse_datetime(item.get("completed_at") or "")
        if completed_at is None or completed_at < since:
            continue
        recent.append({key: item.get(key) for key in ("task_id", "copy_group", "name", "points", "labels", "completed_at")})
    return recent[:limit]


async def async_setup_family_sensors(
    hass: HomeAssistant,
    config_entry: HoplaConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up one points sensor per member, and the approvals, rewards, bonus and games sensors."""
    coordinator = config_entry.runtime_data.coordinator

    async_add_entities([HoplaPendingApprovalSensor(coordinator, config_entry), HoplaBriefingSensor(coordinator, config_entry)])

    known: set[int] = set()
    # The rewards, bonus and games sensors appear once Hopla first answers for
    # them, which may be after setup if the server was unreachable or still
    # starting then.
    optional = {
        "rewards": HoplaRewardsSensor,
        "points_presets": HoplaBonusSensor,
        "games_today": HoplaGamesSensor,
    }

    @callback
    def _add_new_sensors() -> None:
        new: list[SensorEntity] = [HoplaPointsSensor(coordinator, config_entry, member)
                                   for member in coordinator.family_members if member.is_active and member.user_id not in known]
        known.update(sensor.user_id for sensor in new if isinstance(sensor, HoplaPointsSensor))
        for attribute, sensor_class in list(optional.items()):
            if getattr(coordinator, attribute) is not None:
                new.append(sensor_class(coordinator, config_entry))
                del optional[attribute]
        if new:
            async_add_entities(new)

    _add_new_sensors()
    config_entry.async_on_unload(coordinator.async_add_listener(_add_new_sensors))


class _FamilySensor(HoplaEntity, SensorEntity):
    """Shared device and naming for the family sensors."""

    def __init__(self, coordinator: HoplaCoordinator, config_entry: HoplaConfigEntry) -> None:
        super().__init__(coordinator)
        self._config_entry = config_entry

    @property
    def _members(self) -> list[HoplaMember]:
        return self.coordinator.family_members


class HoplaPointsSensor(HoplaMemberEntity, SensorEntity):
    """Points a member can still spend, with their photo."""

    _attr_native_unit_of_measurement = "points"
    _attr_state_class = SensorStateClass.MEASUREMENT

    _attr_translation_key = "points"

    def __init__(self, coordinator: HoplaCoordinator, config_entry: HoplaConfigEntry, member: HoplaMember) -> None:
        super().__init__(coordinator, member)
        self._config_entry = config_entry
        self._attr_unique_id = f"dt_points_{config_entry.entry_id}_{member.user_id}"

    @property
    def available(self) -> bool:
        return self._member is not None and super().available

    @property
    def native_value(self) -> int | None:
        member = self._member
        return member.points - member.points_redeemed if member else None

    @property
    def entity_picture(self) -> str | None:
        member = self._member
        return member_picture(self._config_entry.data[CONF_URL], member.image) if member else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        member = self._member
        if not member:
            return {}
        return {
            "hopla_member_id": member.user_id,
            "display_name": member.display_name or member.username,
            "username": member.username,
            "role": member.role,
            "total_points": member.points,
            "points_redeemed": member.points_redeemed,
            "away": member.away,
            "hops_pending": (self.coordinator.held_hops or {}).get(member.user_id, 0),
            "recent_completions": recent_completions(
                self.coordinator.completed_tasks, member.user_id),
            **self._streak(member.user_id),
            **self._progress(member.user_id),
            # The cards installed now: an open dashboard with older ones reloads.
            "frontend_version": (self.hass.data.get("hopla_frontend") or {}).get("version"),
            **self._timezone(),
        }

    def _timezone(self) -> dict[str, Any]:
        # The cards count the days in the family's zone, whatever the device's.
        family = self.coordinator.family_timezone
        if not family or not family.get("timezone"):
            return {}
        return {"family_timezone": family["timezone"], "home_timezone": family.get("server") or None,
                "config_entry_id": self._config_entry.entry_id}

    def _streak(self, user_id: int) -> dict[str, Any]:
        today = self.coordinator.games_today
        if not today:
            return {}
        streak = today["streaks"].get(user_id, {"current": 0, "best": 0, "done_today": False})
        return {"streak": streak["current"], "best_streak": streak["best"], "streak_done_today": streak["done_today"],
                "streak_jokers": streak.get("jokers", 0),
                "routine_streaks": today.get("routine_streaks", {}).get(user_id, [])}

    def _progress(self, user_id: int) -> dict[str, Any]:
        today = self.coordinator.games_today
        rank = (today or {}).get("ranks", {}).get(user_id)
        if not rank:
            return {}
        return {
            "rank": rank["name"],
            "rank_image": rank.get("image"),
            "rank_level": rank["level"],
            "rank_points": rank["min_points"],
            "next_rank": rank["next_name"],
            "next_rank_image": rank.get("next_image"),
            "next_rank_points": rank["next_points"],
            "rank_perk": rank.get("perk"),
            "next_rank_perk": rank.get("next_perk"),
            "rank_stars": rank.get("stars", 0),
            "rank_round_points": rank.get("round_points", rank["earned"]),
            "next_star_points": rank.get("star_at"),
            "quests": (today or {}).get("quests", {}).get(user_id, []),
            "badges": (today or {}).get("badges", {}).get(user_id),
            "recre": (today or {}).get("recre", {}).get(user_id),
            "word_challenges": (today or {}).get("word_challenges", {}).get(user_id, 0),
        }


class HoplaPendingApprovalSensor(_FamilySensor):
    """Number of task completions waiting for an admin, with the details."""

    _attr_translation_key = "pending_approvals"

    def __init__(self, coordinator: HoplaCoordinator, config_entry: HoplaConfigEntry) -> None:
        super().__init__(coordinator, config_entry)
        self._attr_unique_id = f"dt_pending_approvals_{config_entry.entry_id}"

    @property
    def native_value(self) -> int:
        return len(self.coordinator.pending_approvals)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"tasks": self.coordinator.pending_approvals}


class HoplaBriefingSensor(_FamilySensor):
    """Today's open tasks that no reminder announces, for the briefing's people."""

    _attr_translation_key = "briefing"

    def __init__(self, coordinator: HoplaCoordinator, config_entry: HoplaConfigEntry) -> None:
        super().__init__(coordinator, config_entry)
        self._attr_unique_id = f"dt_briefing_{config_entry.entry_id}"

    @property
    def _briefing(self) -> dict[str, Any]:
        return self.coordinator.briefing or {"count": 0, "tasks": [], "members": [], "unassigned": []}

    @property
    def native_value(self) -> int:
        return int(self._briefing["count"])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        briefing = self._briefing
        return {"tasks": briefing["tasks"], "members": briefing["members"], "unassigned": briefing["unassigned"]}


class HoplaRewardsSensor(_FamilySensor):
    """Active rewards members can spend their points on."""

    _attr_translation_key = "rewards"

    def __init__(self, coordinator: HoplaCoordinator, config_entry: HoplaConfigEntry) -> None:
        super().__init__(coordinator, config_entry)
        self._attr_unique_id = f"dt_rewards_{config_entry.entry_id}"

    @property
    def _rewards(self) -> list[HoplaReward]:
        return sorted((r for r in self.coordinator.rewards or [] if r.is_active),
                      key=lambda reward: (reward.points_cost, reward.name))

    @property
    def native_value(self) -> int:
        return len(self._rewards)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"rewards": [
            {
                "id": r.id,
                "name": r.name,
                "points_cost": r.points_cost,
                "icon": resolve_icon(r.icon, REWARD_DEFAULT),
                "description": r.description,
                "quota_count": r.quota_count,
                "quota_period": r.quota_period,
                "quota_used": r.quota_used,
                "quota_resets_at": r.quota_resets_at.isoformat() if r.quota_resets_at else None,
            }
            for r in self._rewards
        ], "requests": self.coordinator.pending_rewards}


class HoplaBonusSensor(_FamilySensor):
    """Bonus and penalty presets, and the newest points changes."""

    _attr_translation_key = "bonus_penalties"

    def __init__(self, coordinator: HoplaCoordinator, config_entry: HoplaConfigEntry) -> None:
        super().__init__(coordinator, config_entry)
        self._attr_unique_id = f"hopla_bonus_penalties_{config_entry.entry_id}"

    @property
    def native_value(self) -> int:
        return len(self.coordinator.points_presets or [])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "points_presets": self.coordinator.points_presets or [],
            "recent": self.coordinator.points_history[:RECENT_LIMIT],
            "config_entry_id": self._config_entry.entry_id,
        }


class HoplaGamesSensor(_FamilySensor):
    """Today's surprise task, as the state, the bonus period running now and
    the challenges."""

    _attr_translation_key = "games_today"

    def __init__(self, coordinator: HoplaCoordinator, config_entry: HoplaConfigEntry) -> None:
        super().__init__(coordinator, config_entry)
        self._attr_unique_id = f"hopla_games_today_{config_entry.entry_id}"

    @property
    def _today(self) -> dict[str, Any]:
        return self.coordinator.games_today or {}

    @property
    def native_value(self) -> str | None:
        surprise = self._today.get("surprise")
        return surprise["task_name"] if surprise else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        today = self._today
        return {
            "hopla_games": True,
            "surprise": today.get("surprise"),
            "bonus_period": today.get("bonus_period"),
            "streak_every": today.get("streak_every", 0),
            "streak_bonus": today.get("streak_bonus", 0),
            "challenges": today.get("challenges", []),
            "rated_challenges": self.coordinator.challenge_board or [],
            "ranks": today.get("rank_ladder", []),
            "parents_on_podium": today.get("parents_on_podium", False),
            # The cards name what the family earns with it.
            "family_currency": today.get("currency", "hops"),
            "routines": today.get("routines", []),
            "projects": today.get("projects", []),
            "tribe": today.get("tribe"),
            "garden": today.get("garden"),
            "pending_word_challenges": today.get("pending_word_challenges", 0),
            "household": today.get("household", "family"),
            "config_entry_id": self._config_entry.entry_id,
        }
