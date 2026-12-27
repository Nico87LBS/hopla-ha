"""Hopla models."""
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Optional, List


_LOGGER = logging.getLogger(__name__)


def _parse_datetime(value: Any) -> Optional[datetime]:
    """Parse a Hopla timestamp, returning None for empty or invalid values."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    if not isinstance(value, str) or not value:
        return None

    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        _LOGGER.debug("Unable to parse Hopla datetime: %s", value)
        return None

@dataclass
class HoplaMember:
    """Hopla family member model."""
    id: int
    user_id: int
    family_id: int
    role: str
    is_active: bool
    username: str
    display_name: str
    image: Optional[str] = None
    points: int = 0
    points_redeemed: int = 0
    # Away, such as at the other parent's home: the member's tasks wait.
    away: bool = False
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "HoplaMember":
        """Create a HoplaMember from JSON data."""
        return cls(
            id=data["id"],
            user_id=data["userId"],
            family_id=data["familyId"],
            role=data["role"],
            is_active=data["isActive"],
            username=data["username"],
            display_name=data["displayName"],
            image=data.get("image"),
            points=data.get("points", 0),
            points_redeemed=data.get("pointsRedeemed", 0),
            away=bool(data.get("away", False)),
            created_at=data.get("createdAt"),
            updated_at=data.get("updatedAt")
        )
    
    @classmethod
    def from_json_list(cls, data: List[dict[str, Any]]) -> List["HoplaMember"]:
        """Create a list of HoplaMembers from JSON data."""
        return [cls.from_json(member) for member in data]

@dataclass
class HoplaReward:
    """Hopla reward catalog item."""
    id: int
    name: str
    points_cost: int
    description: Optional[str] = None
    is_active: bool = True
    # Redemptions allowed per member per calendar period; 0 means no limit.
    quota_count: int = 0
    quota_period: Optional[str] = None
    quota_used: dict[int, int] = field(default_factory=dict)
    quota_resets_at: Optional[datetime] = None
    # Id of the reward's icon in the Hopla catalogue.
    icon: Optional[str] = None

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "HoplaReward":
        """Create a HoplaReward from JSON data."""
        return cls(
            id=data["id"],
            name=data["name"],
            points_cost=data.get("pointsCost", 0),
            description=data.get("description") or None,
            is_active=data.get("isActive", True),
            quota_count=data.get("quotaCount") or 0,
            quota_period=data.get("quotaPeriod") or None,
            quota_used={int(user): used for user, used in (data.get("quotaUsed") or {}).items()},
            quota_resets_at=_parse_datetime(data.get("quotaResetsAt")),
            icon=data.get("icon") or None,
        )


@dataclass
class HoplaRedemption:
    """A member's request to spend points on a reward."""
    id: int
    reward_id: int
    user_id: int
    reward_name: str
    points_cost: int
    status: int  # 0 pending, 1 approved, 2 rejected
    requested_at: Optional[datetime] = None

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "HoplaRedemption":
        """Create a HoplaRedemption from JSON data."""
        return cls(
            id=data["id"],
            reward_id=data.get("rewardId") or 0,
            user_id=data.get("userId") or 0,
            reward_name=data.get("rewardName", ""),
            points_cost=data.get("pointsCost", 0),
            status=data.get("status", 0),
            requested_at=_parse_datetime(data.get("requestedAt")),
        )


@dataclass
class HoplaAssignee:
    """Hopla assignee model."""
    user_id: int

@dataclass
class HoplaTask:
    """Hopla task model."""
    id: int
    name: str
    next_due_date: Optional[datetime]
    status: int
    priority: int
    labels: Optional[Any]
    is_active: bool
    is_rolling: bool
    frequency_type: str
    frequency: int
    frequency_metadata: Optional[Any]
    assigned_to: Optional[int] = None
    description: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    last_completed_date: Optional[datetime] = None
    last_completed_by: Optional[int] = None
    duration: Optional[int] = None
    start_time: Optional[datetime] = None
    timer_updated_at: Optional[datetime] = None
    assignee_ids: Optional[List[int]] = None
    points: Optional[int] = None
    notification: bool = False
    # Reminder offsets from the due date: [{"value": -30, "unit": "m"}, ...]
    reminder_templates: Optional[List[dict[str, Any]]] = None
    # For a task done several times a day: today's slots and their state.
    slots_today: Optional[List[dict[str, Any]]] = None
    # "together": the task is for each of its assignees at once.
    assign_strategy: Optional[str] = None
    # The speed bonus open now: {"points", "endsAt", "liveId" when a parent launched it}.
    flash: Optional[dict[str, Any]] = None
    # Minutes after the due time the task is missed.
    deadline_minutes: Optional[int] = None
    # Games of Apprendre that tick the task, and the minutes of récré it gives
    # (None: what the person's settings give).
    learn_games: Optional[int] = None
    learn_theme: Optional[str] = None
    recre_minutes: Optional[int] = None
    # Id of the task's icon in the Hopla catalogue.
    icon: Optional[str] = None
    # The hops a child chose for this task wait for a parent to approve them.
    points_pending: bool = False
    # Group of the copies of a task (one per child): they are one task.
    copy_group: str = ""
    # The task has fewer available people than its minimum (away or kept by the agenda).
    waiting: bool = False
    # What the server decided for this copy today (`today` of the task): "visible",
    # "in_routine", "held" (waits its turn in a routine) or "away" (waits for its
    # people), with the reason. Empty from a server that does not send it.
    today_state: str = ""
    today_reason: str = ""
    # The goal of an "always" task and where it stands in its period:
    # {"done", "target", "period", "bonus", "ends_at"}. None without a goal.
    goal: Optional[dict[str, Any]] = None

    @staticmethod
    def goal_from(progress: Any) -> Optional[dict[str, Any]]:
        """Return the progress of a task's goal (`goalProgress`), None when missing or malformed."""
        if not isinstance(progress, dict):
            return None
        done, target, period = progress.get("done"), progress.get("target"), progress.get("period")
        if (not isinstance(done, int) or not isinstance(target, int) or target < 1
                or period not in ("day", "week", "month")):
            return None
        return {"done": done, "target": target, "period": period,
                "bonus": progress.get("bonus") or 0, "ends_at": progress.get("endsAt")}

    @staticmethod
    def today_from(today: Any) -> tuple[str, str]:
        """Return the state and the reason of the server's decision for today."""
        if not isinstance(today, dict):
            return "", ""
        state, reason = today.get("state"), today.get("reason")
        return state if isinstance(state, str) else "", reason if isinstance(reason, str) else ""

    @property
    def copy_key(self) -> str:
        """Return what the copies of this task share: its group, else itself."""
        return f"g:{self.copy_group}" if self.copy_group else f"c:{self.id}"

    @property
    def together(self) -> bool:
        """Return True when the task is for all its assignees at once."""
        return self.assign_strategy == "together"

    @property
    def members_now(self) -> List[int]:
        """Return who the task is for now: its assignee, or all of them together."""
        if self.together:
            return list(self.assignee_ids or [])
        return [self.assigned_to] if self.assigned_to is not None else []

    @property
    def deadline(self) -> Optional[datetime]:
        """Return when the task's current passage is missed, if it has a deadline."""
        if (not self.next_due_date or not isinstance(self.deadline_minutes, int) or self.deadline_minutes <= 0
                or self.frequency_type in ("always", "trigger", "adaptive")
                or (isinstance(self.frequency_metadata, dict) and self.frequency_metadata.get("slots"))):
            return None
        return self.next_due_date + timedelta(minutes=self.deadline_minutes)

    @property
    def interval_type(self) -> Optional[str]:
        """Return the interval unit, when this task uses interval recurrence."""
        if self.frequency_type != "interval" or not isinstance(self.frequency_metadata, dict):
            return None
        unit = self.frequency_metadata.get("unit")
        return unit if isinstance(unit, str) and unit else None
    
    @staticmethod
    def reminder_templates_from(metadata: Any) -> List[dict[str, Any]]:
        """Return a task's reminder offsets, ignoring malformed metadata."""
        templates = metadata.get("templates") if isinstance(metadata, dict) else None
        return [template for template in templates or [] if isinstance(template, dict)]

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "HoplaTask":
        """Create a HoplaTask from JSON data."""
        # Handle assignedTo field - could be in different formats
        assigned_to = None
        if data.get("assignedTo"):
            if isinstance(data["assignedTo"], int):
                assigned_to = data["assignedTo"]
          
        return cls(
            id=data["id"],
            name=data["name"],
            next_due_date=_parse_datetime(data.get("nextDueDate")),
            status=data.get("status", 0),
            priority=data.get("priority", 0),
            labels=data.get("labelsV2") if data.get("labelsV2") is not None else data.get("labels"),
            is_active=data.get("isActive", True),
            is_rolling=data.get("isRolling", False),
            frequency_type=data.get("frequencyType", "once"),
            frequency=data.get("frequency") or 1,
            frequency_metadata=data.get("frequencyMetadata"),
            assigned_to=assigned_to,
            assignee_ids=[assignee["userId"] for assignee in (data.get("assignees") or [])
                          if isinstance(assignee, dict) and isinstance(assignee.get("userId"), int)],
            description=data.get("description"),
            created_at=_parse_datetime(data.get("createdAt")),
            updated_at=_parse_datetime(data.get("updatedAt")),
            last_completed_date=_parse_datetime(data.get("lastCompletedDate")),
            last_completed_by=data.get("lastCompletedBy"),
            duration=data.get("duration"),
            start_time=_parse_datetime(data.get("startTime")),
            timer_updated_at=_parse_datetime(data.get("timerUpdatedAt")),
            points=data.get("points"),
            notification=bool(data.get("notification")),
            reminder_templates=cls.reminder_templates_from(data.get("notificationMetadata")),
            slots_today=[slot for slot in data.get("slotsToday") or [] if isinstance(slot, dict)],
            assign_strategy=data.get("assignStrategy"),
            flash=data.get("flash") if isinstance(data.get("flash"), dict) else None,
            deadline_minutes=data.get("deadlineMinutes") if isinstance(data.get("deadlineMinutes"), int) else None,
            learn_games=data.get("learnGames") if isinstance(data.get("learnGames"), int) else None,
            learn_theme=data.get("learnTheme") if isinstance(data.get("learnTheme"), str) and data.get("learnTheme") else None,
            recre_minutes=data.get("recreMinutes") if isinstance(data.get("recreMinutes"), int) else None,
            icon=data.get("icon") or None,
            points_pending=data.get("pointsPending") is True,
            copy_group=str(data.get("copyGroup")) if isinstance(data.get("copyGroup"), str) else "",
            waiting=data.get("waiting") is True,
            today_state=cls.today_from(data.get("today"))[0],
            today_reason=cls.today_from(data.get("today"))[1],
            goal=cls.goal_from(data.get("goalProgress")),
        )
    
    @classmethod
    def from_json_list(cls, data: List[dict[str, Any]]) -> List["HoplaTask"]:
        """Create a list of HoplaTasks from JSON data."""
        return [cls.from_json(task) for task in data]


@dataclass
class HoplaChoreHistory:
    """Hopla chore history model."""
    id: int
    chore_id: int
    performed_at: Optional[datetime]
    completed_by: Optional[int]
    assigned_to: Optional[int]
    due_date: Optional[datetime]
    status: int
    notes: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    duration: Optional[int] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    timer_updated_at: Optional[datetime] = None
    points_held: bool = False

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "HoplaChoreHistory":
        """Create a HoplaChoreHistory from JSON data."""
        return cls(
            id=data["id"],
            chore_id=data["choreId"],
            performed_at=_parse_datetime(data.get("performedAt")),
            completed_by=data.get("completedBy"),
            assigned_to=data.get("assignedTo"),
            due_date=_parse_datetime(data.get("dueDate")),
            status=data.get("status", 0),
            notes=data.get("notes"),
            created_at=_parse_datetime(data.get("createdAt")),
            updated_at=_parse_datetime(data.get("updatedAt")),
            duration=data.get("duration"),
            start_time=_parse_datetime(data.get("startTime")),
            end_time=_parse_datetime(data.get("endTime")),
            timer_updated_at=_parse_datetime(data.get("timerUpdatedAt")),
            points_held=data.get("pointsHeld") is True,
        )

    @classmethod
    def from_json_list(cls, data: List[dict[str, Any]]) -> List["HoplaChoreHistory"]:
        """Create a list of HoplaChoreHistory objects from JSON data."""
        return [cls.from_json(history) for history in data]
