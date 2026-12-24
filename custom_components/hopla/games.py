"""Bonuses, penalties and the points ledger kept by Hopla."""
from __future__ import annotations
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta, timezone
from typing import Any

Fire = Callable[[str, dict[str, Any]], Any]

EVENT_POINTS_CHANGED = "hopla_points_changed"
EVENT_CHALLENGE_RESULT_PENDING = "hopla_challenge_result_pending"
EVENT_CHALLENGE_RESULT_RESOLVED = "hopla_challenge_result_resolved"

# How many ledger rows the sensor shows, newest first.
RECENT_LIMIT = 10


def member_name(members: Iterable[Any], user_id: int | None) -> str | None:
    """Return a member's display name, or None when unknown."""
    for member in members:
        if member.user_id == user_id:
            return str(member.display_name or member.username)
    return None


def ledger_entries(rows: Iterable[dict[str, Any]] | None, members: Iterable[Any]) -> list[dict[str, Any]]:
    """Ledger rows from Hopla, with the member names automations want."""
    return [{
        "id": row["id"],
        "user_id": row["userId"],
        "user_name": member_name(members, row["userId"]),
        "action": row["action"],
        "points": row["points"],
        "delta": row["delta"],
        "reason": row.get("reason"),
        "task_id": row.get("choreId"),
        "reward_id": row.get("rewardId"),
        "created_by": row.get("createdBy"),
        "created_by_name": member_name(members, row.get("createdBy")),
        "created_at": row.get("createdAt"),
    } for row in rows or []]


def history_page(rows: list[dict[str, Any]] | None, members: Iterable[Any], limit: int, tasks: Iterable[Any] | None = (), rewards: Iterable[Any] | None = ()) -> dict[str, Any]:
    """One page of a member's ledger for the cards, newest first.

    `rows` holds up to one row more than `limit`, which only tells whether
    older rows remain. Each entry gets a name to show: the reason Hopla wrote,
    else the task or reward it is about.
    """
    task_names = {task.id: task.name for task in tasks or []}
    reward_names = {reward.id: reward.name for reward in rewards or []}
    entries = ledger_entries((rows or [])[:limit], members)
    for entry in entries:
        entry["name"] = (entry["reason"] or task_names.get(entry["task_id"])
                         or reward_names.get(entry["reward_id"]) or "")
    return {"entries": entries, "more": len(rows or []) > limit}


def journal_page(page: dict[str, Any] | None, members: Iterable[Any], tasks: Iterable[Any] | None = (), rewards: Iterable[Any] | None = ()) -> dict[str, Any]:
    """One page of a member's journal for the cards, newest first: the ledger
    plus the tasks done for nothing and the tasks missed. `page` is what the
    server gave: its rows and the cursor `next` of the older ones, if any."""
    page = page or {}
    names = history_page(page.get("rows"), members, len(page.get("rows") or []), tasks, rewards)["entries"]
    return {"entries": names, "more": bool(page.get("next")), "next": page.get("next")}


def presets(rows: Iterable[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Ready-made bonuses (points > 0) and penalties (points < 0)."""
    return [{"id": row["id"], "name": row["name"], "points": row["points"]} for row in rows or []]


class PointsLedgerTracker:
    """Fire an event for each new ledger row: task, undo, redeem, game, bonus or penalty.

    Like approvals, the first refresh only records where the ledger stands.
    """

    def __init__(self, fire: Fire) -> None:
        self._fire = fire
        self._last_id: int | None = None

    def update(self, entries: list[dict[str, Any]], entry_id: str) -> None:
        newest = max((entry["id"] for entry in entries), default=0)
        if self._last_id is not None:
            for entry in sorted(entries, key=lambda item: item["id"]):
                if entry["id"] > self._last_id:
                    self._fire(EVENT_POINTS_CHANGED, {**entry, "config_entry_id": entry_id})
        self._last_id = max(newest, self._last_id or 0)


EVENT_SURPRISE_TASK = "hopla_surprise_task"
EVENT_BONUS_PERIOD_STARTED = "hopla_bonus_period_started"
EVENT_BONUS_PERIOD_ENDED = "hopla_bonus_period_ended"
EVENT_RANK_UP = "hopla_rank_up"
EVENT_QUEST_COMPLETED = "hopla_quest_completed"
EVENT_CHALLENGE_WON = "hopla_challenge_won"
EVENT_GOAL_REACHED = "hopla_goal_reached"
EVENT_BADGE_EARNED = "hopla_badge_earned"
EVENT_TRIBE_TIER_REACHED = "hopla_tribe_tier_reached"


def _rank(item: dict[str, Any]) -> dict[str, Any]:
    rank = item.get("rank") or {}
    following = item.get("next")
    return {
        "level": item.get("level", 1),
        "name": rank.get("name"),
        "image": rank.get("image") or None,
        "earned": item.get("earned", 0),
        "min_points": rank.get("minPoints", 0),
        "next_name": following.get("name") if following else None,
        "next_image": (following.get("image") or None) if following else None,
        "next_points": following.get("minPoints") if following else None,
        "stars": item.get("stars", 0),
        "round_points": item.get("points", item.get("earned", 0)),
        "star_at": item.get("starAt") or None,
        # What the rank unlocks, written by the parents; the parent grants it.
        "perk": rank.get("perk") or None,
        "next_perk": (following.get("perk") or None) if following else None,
    }


def chrono_attributes(flash: Any) -> dict[str, Any] | None:
    """The speed bonus open on a task, for its sensor: extra points until ends_at.

    live_id is set when a parent started it on the spot, None for the task's own.
    """
    if not isinstance(flash, dict) or not flash.get("endsAt"):
        return None
    return {"points": flash.get("points", 0), "ends_at": flash["endsAt"], "live_id": flash.get("liveId") or None}


def _quest(quest: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": quest["id"],
        "name": quest["name"],
        "kind": quest["kind"],
        "task_id": quest.get("choreId"),
        "period": quest.get("period"),
        "target": quest["target"],
        "progress": quest.get("progress", 0),
        "reward": quest.get("reward", 0),
        "done": bool(quest.get("completedAt")),
        "ends_at": quest.get("endsAt"),
    }


def _challenge(challenge: dict[str, Any]) -> dict[str, Any]:
    shared = challenge.get("shared", False)
    winners = challenge.get("winners") or []
    return {
        "id": challenge["id"],
        "name": challenge["name"],
        "icon": challenge.get("icon"),
        "kind": challenge["kind"],
        "task_id": challenge.get("choreId"),
        "target": challenge["target"],
        "shared": shared,
        "members": challenge.get("members") or [],
        # JSON object keys are strings; member ids are ints everywhere else.
        "progress": {int(user_id): value for user_id, value in (challenge.get("progress") or {}).items()},
        # A member who was away has a lower target in a challenge that isn't shared.
        "targets": {int(user_id): value for user_id, value in (challenge.get("targets") or {}).items()},
        "days_away": {int(user_id): value for user_id, value in (challenge.get("daysAway") or {}).items()},
        "total": challenge.get("total", 0),
        "reward": challenge.get("reward", 0),
        "reward_text": challenge.get("rewardText") or None,
        "starts_at": challenge.get("startsAt"),
        "ends_at": challenge.get("endsAt"),
        "done": bool(challenge.get("completedAt")) if shared else bool(winners),
        "winners": winners,
    }


def _next_step(item: dict[str, Any]) -> dict[str, Any] | None:
    """The step after the ones to do now, by name, from the child's run of
    the routine; None without a run or after the last step."""
    run = item.get("occurrence") or {}
    now = set(item.get("available") or [])
    if item.get("current") is not None:
        now.add(item["current"])
    for step in sorted(run.get("items") or [], key=lambda step: step.get("position", 0)):
        if step.get("status") == "pending" and not step.get("missed") and step.get("choreId") not in now:
            return step.get("choreName") or None
    return None


def _steps(item: dict[str, Any]) -> list[dict[str, Any]]:
    """The steps of the child's run of the routine: which moment of its task
    each one is about, whether it was missed, and its status (a step the run
    left out is "not_applicable")."""
    run = item.get("occurrence") or {}
    return [{
        "step_id": step.get("stepId"),
        "chore_id": step.get("choreId"),
        "done_by": step.get("doneBy"),
        "slot_id": step.get("slotId") or "",
        "name": step.get("choreName") or "",
        "position": step.get("position", 0),
        "missed": bool(step.get("missed")),
        "status": step.get("status") or "",
    } for step in sorted(run.get("items") or [], key=lambda step: step.get("position", 0))]


def _routine(routine: dict[str, Any]) -> dict[str, Any]:
    """A routine, its tasks (each child's copy included) and where each
    member stands today: the steps to do now, until when, what comes next,
    and the steps missed. A routine with hours says where it stands today
    (window: upcoming, open, over) and its hours."""
    return {
        "id": routine["id"],
        "name": routine.get("name"),
        "icon": routine.get("icon"),
        "bonus": routine.get("bonus", 0),
        "task_ids": routine.get("taskIds") or [],
        "step_slots": {str(task): slot for task, slot in (routine.get("stepSlots") or {}).items()},
        "chore_ids": routine.get("choreIds") or [],
        "window": routine.get("window") or "",
        "opens_at": routine.get("opensAt"),
        "closes_at": routine.get("closesAt"),
        "reminders": routine.get("reminders") or [],
        "members": [{
            "user_id": item["userId"],
            "current": item.get("current"),
            "available": item.get("available") or [],
            "step": item.get("step", 0),
            "done": item.get("done", 0),
            "total": item.get("total", 0),
            "finished": item.get("finished", False),
            "waiting": item.get("waiting") or "",
            "ends_at": (item.get("occurrence") or {}).get("expiresAt"),
            "next": _next_step(item),
            "missed": item.get("missed") or [],
            "steps": _steps(item),
        } for item in routine.get("members") or []],
    }


def _project(project: dict[str, Any]) -> dict[str, Any]:
    """A project under way: how far it got, its deadline, and each task with
    whether it is done or still waits for others."""
    return {
        "id": project["id"],
        "name": project.get("name"),
        "icon": project.get("icon"),
        "bonus": project.get("bonus", 0),
        "due_on": project.get("dueOn") or None,
        "late": bool(project.get("late")),
        "done": project.get("done", 0),
        "total": project.get("total", 0),
        "tasks": [{
            "chore_id": task.get("choreId"),
            "name": task.get("name") or "",
            "assignee_ids": task.get("assigneeIds") or [],
            "done": bool(task.get("done")),
            "locked": bool(task.get("locked")),
        } for task in project.get("tasks") or []],
    }


def _recre(summary: dict[str, Any] | None) -> dict[str, Any]:
    """The récré of a member: the free play time left, in seconds, whether the
    récré of Apprendre is on, and what the tasks done give (minutes each, and
    the most minutes a day)."""
    summary = summary or {}
    return {
        "bank": summary.get("bank", 0),
        "on": summary.get("on", True) is True,
        "task_minutes": summary.get("taskMinutes", 0),
        "task_cap": summary.get("taskCap", 0),
    }


def _garden(garden: dict[str, Any] | None) -> dict[str, Any]:
    """The rabbit's garden of the week, shared by the family: a plant per task
    done, grown by the games of Apprendre played (Hopla 1.279.0 or later)."""
    garden = garden or {}
    return {
        "plants": [{"kind": plant.get("kind"), "grown": plant.get("grown") is True}
                   for plant in garden.get("plants") or []],
        "tasks": garden.get("tasks", 0),
        "games": garden.get("games", 0),
        "grown": garden.get("grown", 0),
        "kinds": garden.get("kinds") or [],
    }


def _badges(summary: dict[str, Any] | None) -> dict[str, Any]:
    """The badges of a member: how many, how many are new, and the latest.

    A badge of Hopla has no text of its own: the cards name it from its
    `metric` and `threshold`; a badge made by a parent has a `name`.
    """
    summary = summary or {}
    return {
        "obtained": summary.get("obtained", 0),
        "total": summary.get("total", 0),
        "new_count": summary.get("newCount", 0),
        "codes": summary.get("codes") or [],
        "recent": [{
            "code": badge["code"],
            "icon": badge.get("icon"),
            "color": badge.get("color"),
            "metric": badge.get("metric") or None,
            "threshold": badge.get("threshold") or None,
            "name": badge.get("name") or None,
            "awarded_at": badge.get("awardedAt"),
            "is_new": bool(badge.get("isNew")),
        } for badge in summary.get("recent") or []],
        # The best medal of each series (a flame, a carrot, a book): one
        # different icon per series, for the podium.
        "best": [{
            "code": badge["code"],
            "icon": badge.get("icon"),
            "color": badge.get("color"),
            "metric": badge.get("metric") or None,
            "threshold": badge.get("threshold") or None,
        } for badge in summary.get("best") or []],
    }


def _tribe(goal: dict[str, Any] | None) -> dict[str, Any] | None:
    """The shared goal of the period, None until a parent has turned it on."""
    if not goal or not goal.get("enabled") or not goal.get("tiers"):
        return None
    return {
        "kind": goal.get("kind"),
        "period": goal.get("period"),
        "starts_at": goal.get("startsAt"),
        "ends_at": goal.get("endsAt"),
        "value": goal.get("value", 0),
        "next_target": goal.get("nextTarget") or None,
        "tiers": [{
            "target": tier["target"],
            "reward": tier.get("reward") or "",
            "reached": bool(tier.get("reached")),
            "reached_at": tier.get("reachedAt"),
        } for tier in goal["tiers"]],
    }


def _routine_streaks(items: list[dict[str, Any]] | None) -> dict[Any, list[dict[str, Any]]]:
    """The routine streaks of each member, the longest first."""
    result: dict[Any, list[dict[str, Any]]] = {}
    for item in items or []:
        result.setdefault(item["userId"], []).append({
            "routine_id": item.get("routineId"),
            "name": item.get("name"),
            "current": item.get("current", 0),
            "best": item.get("best", 0),
            "done_today": item.get("doneToday", False),
            "jokers": item.get("jokers", 0),
        })
    for streaks in result.values():
        streaks.sort(key=lambda streak: -streak["current"])
    return result


def games_today(data: dict[str, Any] | None) -> dict[str, Any] | None:
    """Today's games from Hopla, in the shape the sensors and events use."""
    if not data:
        return None
    surprise = data.get("surprise")
    period = data.get("period")
    rules = data.get("rules") or {}
    return {
        "surprise": {
            "task_id": surprise["choreId"],
            "task_ids": surprise.get("choreIds") or [surprise["choreId"]],
            "task_name": surprise.get("name"),
            "points": surprise["points"],
            "day": surprise.get("day"),
        } if surprise else None,
        "bonus_period": {
            "id": period["id"],
            "name": period["name"],
            "multiplier": period["multiplier"],
            "starts_at": period["startsAt"],
            "ends_at": period["endsAt"],
        } if period else None,
        "streaks": {
            item["userId"]: {
                "current": item["current"],
                "best": item["best"],
                "done_today": item.get("doneToday", False),
                "jokers": item.get("jokers", 0),
            } for item in data.get("streaks") or []
        },
        # The runs of finished passages, routine by routine, per member.
        "routine_streaks": _routine_streaks(data.get("routineStreaks")),
        "streak_every": rules.get("streakEvery", 0),
        "streak_bonus": rules.get("streakBonus", 0),
        "ranks": {item["userId"]: _rank(item) for item in data.get("members") or []},
        # Every rank of the family, lowest first, for the card's rank details.
        "rank_ladder": [{
            "name": rank.get("name"),
            "image": rank.get("image") or None,
            "min_points": rank.get("minPoints", 0),
            "perk": rank.get("perk") or None,
        } for rank in sorted(data.get("ranks") or [], key=lambda rank: rank.get("minPoints", 0))],
        "quests": {item["userId"]: [_quest(q) for q in item.get("quests") or []] for item in data.get("members") or []},
        "badges": {item["userId"]: _badges(item.get("badges")) for item in data.get("members") or []},
        "recre": {item["userId"]: _recre(item.get("recre")) for item in data.get("members") or []},
        # The crossed challenges (a hangman word one prepares for another):
        # those each member has to take, and the words waiting for a parent.
        "word_challenges": {item["userId"]: int(item.get("wordChallenges") or 0) for item in data.get("members") or []},
        "pending_word_challenges": int(data.get("pendingWordChallenges") or 0),
        # The goal everyone fills together, and whether the home has children.
        "tribe": _tribe(data.get("tribe")),
        "garden": _garden(data.get("garden")),
        "household": data.get("household") or "family",
        "challenges": [_challenge(c) for c in data.get("challenges") or []],
        # Whether the parents stand on the podium with the children.
        "parents_on_podium": data.get("parentsOnPodium", False),
        # What the family earns: hops, points, stars, carrots, coins or tokens.
        "currency": data.get("currency") or "hops",
        # When the games change on their own: midnight, a bonus period edge.
        "next_change_at": data.get("nextChangeAt"),
        # Tasks chained in order: each child sees the step to do now.
        "routines": [_routine(r) for r in data.get("routines") or []],
        # One-time tasks over several days, some waiting for others.
        "projects": [_project(p) for p in data.get("projects") or []],
    }


class NextChangeRefresh:
    """Refresh right after the games change on their own (midnight, a bonus
    period starting or ending, a routine opening or closing): no task changes
    then, so no live event comes.

    schedule(when, action) runs action at when and returns a cancel callback.
    """

    def __init__(
        self,
        schedule: Callable[[datetime, Callable[..., Any]], Callable[[], None]],
        refresh: Callable[[], Any],
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        self._schedule = schedule
        self._refresh = refresh
        self._now = now
        self._when: datetime | None = None
        self._cancel: Callable[[], None] | None = None

    def update(self, today: dict[str, Any] | None) -> None:
        today = today or {}
        # A routine with hours opens and closes on its own: its window (coming,
        # open, over) is only right after a refresh at those hours.
        edges = [_parse_time(today.get("next_change_at"))]
        for routine in today.get("routines") or []:
            edges += [_parse_time(routine.get("opens_at")), _parse_time(routine.get("closes_at"))]
        now = self._now()
        later = [edge for edge in edges if edge is not None and (edge > now or edge is edges[0])]
        when = min(later) if later else None
        if when == self._when:
            return
        self.cancel()
        self._when = when
        if when is not None:
            # A second late, so Hopla's clock is past the change too.
            self._cancel = self._schedule(when + timedelta(seconds=1), self._fire)

    def _fire(self, *_args: Any) -> None:
        self._cancel = None
        self._when = None
        self._refresh()

    def cancel(self) -> None:
        if self._cancel:
            self._cancel()
        self._cancel = None
        self._when = None


def _parse_time(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        when = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    # Go's zero time means Hopla is too old to say.
    return when if when.year > 1 and when.tzinfo else None


class GamesTracker:
    """Fire events for the games: the surprise task drawn, a bonus period
    starting or ending, a rank reached, a quest completed, a challenge won and
    a family goal reached.

    Like the other trackers, the first refresh only records the current state.
    """

    def __init__(self, fire: Fire) -> None:
        self._fire = fire
        self._seen = False
        self._surprise: Any = None
        self._period: Any = None
        self._levels: dict[Any, Any] = {}
        self._quests: set[Any] = set()
        self._wins: set[Any] = set()
        self._goals: set[Any] = set()
        self._badges: dict[Any, set[str]] = {}
        self._tiers: set[Any] = set()

    def update(self, today: dict[str, Any], entry_id: str, members: Iterable[Any] = ()) -> None:
        today = today or {}
        surprise = today.get("surprise")
        period = today.get("bonus_period")
        surprise_key = (surprise["day"], surprise["task_id"]) if surprise else None
        # A prestige star restarts the ranks, so a level is compared with its stars.
        levels = {user_id: (rank.get("stars", 0), rank["level"])
                  for user_id, rank in (today.get("ranks") or {}).items()}
        quests = {(user_id, quest["id"]) for user_id, items in (today.get("quests") or {}).items()
                  for quest in items if quest["done"]}
        challenges = today.get("challenges") or []
        wins = {(c["id"], user_id) for c in challenges if not c["shared"] for user_id in c["winners"]}
        goals = {c["id"] for c in challenges if c["shared"] and c["done"]}
        badges = {user_id: set(item["codes"]) for user_id, item in (today.get("badges") or {}).items()}
        tribe = today.get("tribe")
        tiers = {(tribe["starts_at"], tier["target"]) for tier in tribe["tiers"] if tier["reached"]} if tribe else set()

        def fire(event: str, data: dict[str, Any], user_id: int | None = None) -> None:
            extra = {"user_id": user_id, "user_name": member_name(members, user_id)} if user_id is not None else {}
            self._fire(event, {**data, **extra, "config_entry_id": entry_id})

        if self._seen:
            if surprise_key and surprise_key != self._surprise:
                fire(EVENT_SURPRISE_TASK, surprise or {})
            if self._period and (not period or period["id"] != self._period["id"]):
                fire(EVENT_BONUS_PERIOD_ENDED, self._period)
            if period and (not self._period or period["id"] != self._period["id"]):
                fire(EVENT_BONUS_PERIOD_STARTED, period)
            for user_id, level in levels.items():
                if user_id in self._levels and level > self._levels[user_id]:
                    new_star = level[0] > self._levels[user_id][0]
                    fire(EVENT_RANK_UP, {**today["ranks"][user_id], "new_star": new_star}, user_id)
            for user_id, quest_id in sorted(quests - self._quests):
                quest = next(q for q in today["quests"][user_id] if q["id"] == quest_id)
                fire(EVENT_QUEST_COMPLETED, quest, user_id)
            by_id = {c["id"]: c for c in challenges}
            for challenge_id, user_id in sorted(wins - self._wins):
                fire(EVENT_CHALLENGE_WON, by_id[challenge_id], user_id)
            for challenge_id in sorted(goals - self._goals):
                challenge = by_id[challenge_id]
                fire(EVENT_GOAL_REACHED, {**challenge, "member_names": [
                    member_name(members, user_id) for user_id in challenge["members"]]})
            for user_id, codes in sorted(badges.items()):
                if user_id not in self._badges:
                    continue
                for code in sorted(codes - self._badges[user_id]):
                    badge = next((b for b in today["badges"][user_id]["recent"] if b["code"] == code), {"code": code})
                    fire(EVENT_BADGE_EARNED, badge, user_id)
            for start, target in sorted(tiers - self._tiers):
                if not tribe:
                    break
                tier = next(t for t in tribe["tiers"] if t["target"] == target)
                fire(EVENT_TRIBE_TIER_REACHED, {"kind": tribe["kind"], "period": tribe["period"], "value": tribe["value"],
                                                "household": today.get("household", "family"), **tier})
        self._seen = True
        self._surprise = surprise_key
        self._period = period
        # A member missing from one refresh keeps their level.
        self._levels.update(levels)
        self._quests |= quests
        self._wins |= wins
        self._goals |= goals
        for user_id, codes in badges.items():
            self._badges.setdefault(user_id, set()).update(codes)
        self._tiers |= tiers


def _result_text(challenge: dict[str, Any], result: dict[str, Any]) -> str:
    """What a result says: the name of its level, or its number with the unit."""
    goal = challenge.get("goal") or {}
    if goal.get("type") == "levels":
        for level in challenge.get("levels") or []:
            if level.get("key") == result.get("levelKey"):
                return str(level.get("name") or result.get("levelKey") or "")
        return str(result.get("levelKey") or "")
    value = result.get("value")
    if value is None:
        return ""
    number = int(value) if float(value).is_integer() else value
    return " ".join(str(part) for part in (number, goal.get("unit")) if part)


def _rated_member(challenge: dict[str, Any], member: dict[str, Any]) -> dict[str, Any]:
    """Where a member stands in a rated challenge: the level or number reached,
    and whether they wait for a parent (pending) or reached the goal (done)."""
    results = member.get("results") or []
    levels = challenge.get("levels") or []
    position = {level["key"]: level["position"] for level in levels}
    approved = [r for r in results if r.get("status") == "approved"]
    pending = next((r for r in results if r.get("status") == "pending"), None)
    milestones = challenge.get("milestones") or []
    awarded = set(member.get("awardedMilestoneIds") or [])
    if milestones and milestones[-1].get("id") in awarded:
        state = "done"
    elif pending:
        state = "pending"
    else:
        state = "todo"
    if (challenge.get("goal") or {}).get("type") == "levels":
        best = max((position.get(r.get("levelKey"), -1) for r in approved), default=-1)
    else:
        values = [r["value"] for r in approved if r.get("value") is not None]
        best = max(values) if values else None
    return {
        "id": member["userId"],
        "state": state,
        "best": best,
        "hops": member.get("hops", 0),
        "result_id": pending["id"] if pending else None,
        "result_text": _result_text(challenge, pending) if pending else None,
    }


def rated_challenges(board: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The rated challenges running now, as the sensors and the card use them."""
    challenges = []
    for challenge in (board or {}).get("challenges") or []:
        if challenge.get("status") != "running" or not challenge.get("occurrence"):
            continue
        goal = challenge.get("goal") or {}
        challenges.append({
            "id": challenge["id"],
            "name": challenge["name"],
            "icon": challenge.get("icon"),
            "kind": "levels" if goal.get("type") == "levels" else "value",
            "unit": goal.get("unit") or "",
            "target": goal.get("targetValue"),
            "goal_id": goal.get("id"),
            "occurrence_id": challenge["occurrence"]["id"],
            "ends_at": challenge.get("endsAt"),
            "levels": [{"key": level["key"], "name": level["name"], "color": level.get("color"),
                        "position": level["position"]} for level in challenge.get("levels") or []],
            "members": [_rated_member(challenge, member) for member in challenge.get("members") or []],
        })
    return challenges


def pending_results(board: dict[str, Any] | None, members: Iterable[Any]) -> list[dict[str, Any]]:
    """The results a parent has to look at, with the child's name and what they said."""
    by_id = {c["id"]: c for c in (board or {}).get("challenges") or []}
    pending = []
    for result in (board or {}).get("pending") or []:
        challenge = by_id.get(result.get("challengeId")) or {}
        pending.append({
            "result_id": result["id"],
            "challenge_id": result.get("challengeId"),
            "challenge_name": result.get("challengeName"),
            "user_id": result["userId"],
            "user_name": member_name(members, result["userId"]),
            "text": _result_text(challenge, result),
        })
    return pending


class ChallengeResultTracker:
    """Fire an event when a result starts waiting for a parent and one when it is answered.

    The first refresh only records what already waits, so a restart does not
    notify again.
    """

    def __init__(self, fire: Fire) -> None:
        self._fire = fire
        self._known: dict[Any, dict[str, Any]] | None = None

    def update(self, pending: list[dict[str, Any]], entry_id: str) -> None:
        current = {item["result_id"]: item for item in pending}
        if self._known is not None:
            for key, item in current.items():
                if key not in self._known:
                    self._fire(EVENT_CHALLENGE_RESULT_PENDING, {**item, "config_entry_id": entry_id})
            for key, item in self._known.items():
                if key not in current:
                    self._fire(EVENT_CHALLENGE_RESULT_RESOLVED, {
                        "result_id": key,
                        "challenge_name": item["challenge_name"],
                        "user_id": item["user_id"],
                        "config_entry_id": entry_id,
                    })
        self._known = current
