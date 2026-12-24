"""Bonuses, penalties and the points ledger events."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1] / "custom_components/hopla"
spec = importlib.util.spec_from_file_location("hopla_games", ROOT / "games.py")
games = importlib.util.module_from_spec(spec)
spec.loader.exec_module(games)

MEMBERS = [SimpleNamespace(user_id=1, display_name="Nico", username="nico"),
           SimpleNamespace(user_id=2, display_name="", username="elena")]


def row(id, action="bonus", points=5, delta=5, user=2, **extra):
    return {"id": id, "userId": user, "action": action, "points": points, "delta": delta,
            "createdBy": 1, "createdAt": "2026-10-21T08:00:00Z", **extra}


class ChronoTests(unittest.TestCase):
    def test_a_speed_bonus_is_shown_with_who_started_it(self):
        self.assertEqual(games.chrono_attributes({"points": 5, "endsAt": "2026-10-24T16:20:00Z", "liveId": 3}),
                         {"points": 5, "ends_at": "2026-10-24T16:20:00Z", "live_id": 3})
        self.assertEqual(games.chrono_attributes({"points": 5, "endsAt": "2026-10-24T16:20:00Z"})["live_id"], None)
        self.assertIsNone(games.chrono_attributes(None))


class LedgerTests(unittest.TestCase):
    def test_entries_carry_member_names(self):
        entry = games.ledger_entries([row(4, reason="Chambre rangée")], MEMBERS)[0]
        self.assertEqual(entry["user_name"], "elena")
        self.assertEqual(entry["created_by_name"], "Nico")
        self.assertEqual(entry["reason"], "Chambre rangée")
        self.assertEqual(games.ledger_entries(None, MEMBERS), [])

    def test_a_history_page_names_each_row_and_tells_if_older_rows_remain(self):
        rows = [row(9, reason="Aide spontanée"), row(8, action="task", choreId=3),
                row(7, action="redeem", delta=-30, rewardId=5), row(6, action="undo", choreId=99)]
        tasks = [SimpleNamespace(id=3, name="Ranger sa chambre")]
        rewards = [SimpleNamespace(id=5, name="30 min de tablette")]
        page = games.history_page(rows, MEMBERS, 3, tasks, rewards)
        self.assertEqual([e["name"] for e in page["entries"]], ["Aide spontanée", "Ranger sa chambre", "30 min de tablette"])
        self.assertTrue(page["more"])
        last = games.history_page(rows[3:], MEMBERS, 3)
        self.assertEqual(last["entries"][0]["name"], "")
        self.assertFalse(last["more"])

    def test_a_journal_page_keeps_missed_tasks_and_the_cursor(self):
        rows = [row(9, action="missed", reason="Ranger sa chambre"), row(8, reason="Aide spontanée")]
        page = games.journal_page({"rows": rows, "next": "2026-11-05T10:00:00Z"}, MEMBERS)
        self.assertEqual([e["action"] for e in page["entries"]], ["missed", "bonus"])
        self.assertEqual(page["entries"][0]["name"], "Ranger sa chambre")
        self.assertTrue(page["more"])
        self.assertEqual(page["next"], "2026-11-05T10:00:00Z")
        last = games.journal_page({"rows": [], "next": None}, MEMBERS)
        self.assertFalse(last["more"])

    def test_presets_keep_their_sign(self):
        self.assertEqual(games.presets([{"id": 1, "name": "Dispute", "points": -3, "familyId": 1}]),
                         [{"id": 1, "name": "Dispute", "points": -3}])

    def test_first_refresh_is_quiet_then_new_rows_fire_oldest_first(self):
        fired = []
        tracker = games.PointsLedgerTracker(lambda event, data: fired.append((event, data)))
        tracker.update(games.ledger_entries([row(3), row(2)], MEMBERS), "entry")
        self.assertEqual(fired, [])
        rows = [row(6, "penalty", 3, -3), row(5), row(3), row(2)]
        tracker.update(games.ledger_entries(rows, MEMBERS), "entry")
        self.assertEqual([data["id"] for _, data in fired], [5, 6])
        self.assertEqual(fired[1][0], games.EVENT_POINTS_CHANGED)
        self.assertEqual(fired[1][1]["delta"], -3)
        self.assertEqual(fired[1][1]["config_entry_id"], "entry")
        tracker.update(games.ledger_entries(rows, MEMBERS), "entry")
        self.assertEqual(len(fired), 2, "nothing new, nothing fired")

    def test_an_empty_ledger_then_a_first_row(self):
        fired = []
        tracker = games.PointsLedgerTracker(lambda event, data: fired.append(data))
        tracker.update([], "entry")
        tracker.update(games.ledger_entries([row(1)], MEMBERS), "entry")
        self.assertEqual([data["id"] for data in fired], [1])


TODAY = {
    "rules": {"streakEvery": 7, "streakBonus": 10},
    "surprise": {"choreId": 12, "name": "Dents", "points": 5, "day": "2026-10-21"},
    "period": {"id": 1, "name": "Week-end double", "multiplier": 2,
               "startsAt": "2026-10-21T00:00:00Z", "endsAt": "2026-10-23T00:00:00Z"},
    "streaks": [{"userId": 2, "current": 4, "best": 9, "doneToday": True}],
}


class GamesTodayTests(unittest.TestCase):
    def test_shape(self):
        today = games.games_today(TODAY)
        self.assertEqual(today["surprise"], {"task_id": 12, "task_ids": [12], "task_name": "Dents", "points": 5,
                                             "day": "2026-10-21"})
        self.assertEqual(today["bonus_period"]["multiplier"], 2)
        self.assertEqual(today["streaks"][2], {"current": 4, "best": 9, "done_today": True, "jokers": 0})
        self.assertEqual(today["streak_every"], 7)
        self.assertIsNone(games.games_today(None))
        quiet = games.games_today({"surprise": None, "period": None, "streaks": None})
        self.assertIsNone(quiet["surprise"])
        self.assertEqual(quiet["streaks"], {})
        self.assertEqual(quiet["routines"], [])

    def test_projects_carry_their_tasks_and_what_waits(self):
        today = games.games_today({"projects": [{"id": 4, "name": "Cabane", "bonus": 10, "dueOn": "2026-11-20",
                                                 "late": False, "done": 1, "total": 3, "tasks": [
            {"choreId": 1, "name": "Poncer", "assigneeIds": [2], "done": True, "locked": False},
            {"choreId": 2, "name": "Peindre", "assigneeIds": [2, 3], "done": False, "locked": False},
            {"choreId": 3, "name": "Toit", "done": False, "locked": True}]}]})
        project = today["projects"][0]
        self.assertEqual((project["name"], project["due_on"], project["done"], project["total"]),
                         ("Cabane", "2026-11-20", 1, 3))
        self.assertEqual([(t["name"], t["done"], t["locked"]) for t in project["tasks"]],
                         [("Poncer", True, False), ("Peindre", False, False), ("Toit", False, True)])
        self.assertEqual(project["tasks"][2]["assignee_ids"], [])
        self.assertEqual(games.games_today({"surprise": None})["projects"], [])

    def test_routines_carry_each_child_step(self):
        today = games.games_today({"routines": [{"id": 3, "name": "Matin", "bonus": 5, "choreIds": [1, 2],
                                                 "taskIds": [1, 2, 4],
                                                 "members": [{"userId": 2, "current": 2, "step": 2, "done": 1,
                                                              "total": 2, "finished": False}]}]})
        self.assertEqual(today["routines"], [{"id": 3, "name": "Matin", "icon": None, "bonus": 5, "task_ids": [1, 2, 4], "step_slots": {},
                                              "chore_ids": [1, 2], "window": "", "opens_at": None, "closes_at": None, "reminders": [],
                                              "members": [
            {"user_id": 2, "current": 2, "available": [], "step": 2, "done": 1, "total": 2, "finished": False,
             "waiting": "", "ends_at": None, "next": None, "missed": [], "steps": []}]}])

    def test_routines_say_why_a_child_waits(self):
        today = games.games_today({"routines": [{"id": 3, "name": "Retour", "taskIds": [1, 2],
                                                 "members": [{"userId": 2, "step": 1, "total": 2, "waiting": "approval"}]}]})
        self.assertEqual(today["routines"][0]["members"][0]["waiting"], "approval")

    def test_a_routine_says_which_moment_of_its_tasks_is_its_own(self):
        today = games.games_today({"routines": [{"id": 4, "name": "Soir", "taskIds": [7, 8], "stepSlots": {"7": "soir", "8": "soir"}, "members": []}]})
        self.assertEqual(today["routines"][0]["step_slots"], {"7": "soir", "8": "soir"})

    def test_routines_carry_their_hours_and_the_steps_missed(self):
        today = games.games_today({"routines": [{"id": 3, "name": "Matin", "taskIds": [1, 2], "window": "over",
                                                 "opensAt": "2026-11-06T06:00:00Z", "closesAt": "2026-11-06T07:30:00Z",
                                                 "members": [{"userId": 2, "missed": [1], "occurrence": {"items": [
                                                     {"position": 1, "choreId": 2, "choreName": "Cartable", "status": "pending"},
                                                     {"position": 0, "choreId": 1, "choreName": "Dents", "slotId": "matin",
                                                      "status": "pending", "missed": True}]}}]}]})
        routine = today["routines"][0]
        self.assertEqual((routine["window"], routine["opens_at"], routine["closes_at"]),
                         ("over", "2026-11-06T06:00:00Z", "2026-11-06T07:30:00Z"))
        member = routine["members"][0]
        self.assertEqual(member["missed"], [1])
        self.assertEqual(member["steps"][0], {"step_id": None, "chore_id": 1, "done_by": None, "slot_id": "matin", "name": "Dents", "position": 0, "missed": True, "status": "pending"})
        self.assertEqual(member["next"], "Cartable", "a missed step is not the next one")

    def test_routines_carry_the_steps_to_do_now_the_end_and_the_next_step(self):
        today = games.games_today({"routines": [{"id": 3, "name": "Matin", "taskIds": [1, 2, 3], "members": [{
            "userId": 2, "current": 1, "available": [1, 2], "step": 1, "done": 0, "total": 3,
            "occurrence": {"expiresAt": "2026-11-06T07:30:00Z", "items": [
                {"position": 2, "choreId": 3, "choreName": "Cartable", "status": "pending"},
                {"position": 0, "choreId": 1, "choreName": "Habiller", "status": "pending"},
                {"position": 1, "choreId": 2, "choreName": "Dents", "status": "pending"}]}}]}]})
        member = today["routines"][0]["members"][0]
        self.assertEqual(member["available"], [1, 2])
        self.assertEqual(member["ends_at"], "2026-11-06T07:30:00Z")
        self.assertEqual(member["next"], "Cartable")

    def test_events_for_a_new_surprise_and_periods_starting_and_ending(self):
        fired = []
        tracker = games.GamesTracker(lambda event, data: fired.append((event, data)))
        tracker.update(games.games_today(TODAY), "entry")
        self.assertEqual(fired, [], "the first refresh only records")
        tracker.update(games.games_today(TODAY), "entry")
        self.assertEqual(fired, [])
        tomorrow = {**TODAY, "surprise": {**TODAY["surprise"], "day": "2026-10-22", "choreId": 11}, "period": None}
        tracker.update(games.games_today(tomorrow), "entry")
        self.assertEqual([event for event, _ in fired], [games.EVENT_SURPRISE_TASK, games.EVENT_BONUS_PERIOD_ENDED])
        self.assertEqual(fired[0][1]["task_id"], 11)
        self.assertEqual(fired[1][1]["name"], "Week-end double")
        fired.clear()
        tracker.update(games.games_today({**tomorrow, "period": {**TODAY["period"], "id": 2}}), "entry")
        self.assertEqual([event for event, _ in fired], [games.EVENT_BONUS_PERIOD_STARTED])
        self.assertEqual(fired[0][1]["config_entry_id"], "entry")


def progress(level=1, quest_done=False, solo_winners=(), goal_done=False, total=20):
    rank = [{"name": "Petit Hop", "minPoints": 0}, {"name": "Hop Hop", "minPoints": 100},
            {"name": "Super Hop", "minPoints": 300}]
    return {**TODAY,
            "ranks": [rank[2], rank[0], rank[1]],
            "members": [{"userId": 2, "earned": 120 if level == 2 else 40, "level": level, "rank": rank[level - 1],
                         "next": rank[level], "quests": [
                             {"id": 7, "name": "Mettre la table", "kind": "tasks", "choreId": 11, "period": "week",
                              "target": 5, "progress": 5 if quest_done else 3, "reward": 8,
                              "completedAt": "2026-10-21T08:00:00Z" if quest_done else None,
                              "endsAt": "2026-10-26T00:00:00+02:00"}]}],
            "challenges": [
                {"id": 1, "name": "Piscine", "kind": "points", "target": 200, "shared": True, "members": [1, 2],
                 "progress": {"1": 5, "2": total - 5}, "total": total, "reward": 0, "rewardText": "Sortie piscine",
                 "startsAt": "2026-10-20T00:00:00Z", "endsAt": "2026-10-30T00:00:00Z",
                 "completedAt": "2026-10-22T00:00:00Z" if goal_done else None, "winners": [1, 2] if goal_done else []},
                {"id": 2, "name": "Chambre", "kind": "tasks", "choreId": 10, "target": 3, "shared": False,
                 "members": [2], "progress": {"2": 1}, "total": 1, "reward": 5, "rewardText": "",
                 "targets": {"2": 2}, "daysAway": {"2": 3},
                 "startsAt": "2026-10-20T00:00:00Z", "endsAt": "2026-10-30T00:00:00Z", "completedAt": None,
                 "winners": list(solo_winners)},
            ]}


class ProgressionTests(unittest.TestCase):
    def test_shape(self):
        today = games.games_today(progress())
        self.assertEqual(today["ranks"][2], {"level": 1, "name": "Petit Hop", "image": None, "earned": 40, "min_points": 0,
                                             "next_name": "Hop Hop", "next_image": None,
                                             "next_points": 100,
                                             "stars": 0, "round_points": 40, "star_at": None, "perk": None, "next_perk": None})
        quest = today["quests"][2][0]
        self.assertEqual((quest["task_id"], quest["progress"], quest["target"], quest["done"]), (11, 3, 5, False))
        goal, solo = today["challenges"]
        self.assertEqual(goal["progress"], {1: 5, 2: 15})
        self.assertEqual(goal["reward_text"], "Sortie piscine")
        self.assertFalse(goal["done"])
        self.assertIsNone(solo["reward_text"])
        self.assertEqual((solo["targets"], solo["days_away"]), ({2: 2}, {2: 3}), "away 3 days: a lower target")
        self.assertEqual((goal["targets"], goal["days_away"]), ({}, {}))
        self.assertEqual([(rank["name"], rank["min_points"]) for rank in today["rank_ladder"]],
                         [("Petit Hop", 0), ("Hop Hop", 100), ("Super Hop", 300)])
        self.assertEqual(today["rank_ladder"][0], {"name": "Petit Hop", "image": None, "min_points": 0, "perk": None})
        quiet = games.games_today({"rules": {}})
        self.assertEqual((quiet["ranks"], quiet["quests"], quiet["challenges"], quiet["rank_ladder"]), ({}, {}, [], []))

    def test_events(self):
        fired = []
        tracker = games.GamesTracker(lambda event, data: fired.append((event, data)))
        tracker.update(games.games_today(progress()), "entry", MEMBERS)
        tracker.update(games.games_today(progress(level=2, quest_done=True, solo_winners=[2], goal_done=True, total=200)),
                       "entry", MEMBERS)
        events = {event: data for event, data in fired}
        self.assertEqual(list(events), [games.EVENT_RANK_UP, games.EVENT_QUEST_COMPLETED, games.EVENT_CHALLENGE_WON,
                                        games.EVENT_GOAL_REACHED])
        self.assertEqual(events[games.EVENT_RANK_UP]["name"], "Hop Hop")
        self.assertEqual(events[games.EVENT_RANK_UP]["user_name"], "elena")
        self.assertEqual(events[games.EVENT_QUEST_COMPLETED]["reward"], 8)
        self.assertEqual(events[games.EVENT_CHALLENGE_WON]["name"], "Chambre")
        self.assertEqual(events[games.EVENT_GOAL_REACHED]["member_names"], ["Nico", "elena"])
        self.assertEqual(events[games.EVENT_GOAL_REACHED]["config_entry_id"], "entry")
        fired.clear()
        tracker.update(games.games_today(progress(level=2, quest_done=True, solo_winners=[2], goal_done=True, total=200)),
                       "entry", MEMBERS)
        self.assertEqual(fired, [], "each event fires once")
        self.assertFalse(events[games.EVENT_RANK_UP]["new_star"])

    def test_a_prestige_star_is_a_rank_up(self):
        fired = []
        tracker = games.GamesTracker(lambda event, data: fired.append((event, data)))
        before = progress(level=2)
        tracker.update(games.games_today(before), "entry", MEMBERS)
        after = progress()
        after["members"][0]["stars"] = 1
        tracker.update(games.games_today(after), "entry", MEMBERS)
        rank_up = [data for event, data in fired if event == games.EVENT_RANK_UP]
        self.assertEqual(len(rank_up), 1, "back to the first rank with a star is a step up")
        self.assertTrue(rank_up[0]["new_star"])
        self.assertEqual((rank_up[0]["stars"], rank_up[0]["name"]), (1, "Petit Hop"))

    def test_the_first_refresh_only_records(self):
        fired = []
        tracker = games.GamesTracker(lambda event, data: fired.append(event))
        tracker.update(games.games_today(progress(level=2, quest_done=True, goal_done=True)), "entry", MEMBERS)
        self.assertEqual(fired, [])


def badge(code, **extra):
    return {"code": code, "icon": "flame", "color": "orange", "metric": "bestStreak", "threshold": 7,
            "awardedAt": "2026-12-23T10:00:00Z", "isNew": True, **extra}


def with_badges_and_tribe(codes=(), reached=0):
    tiers = [{"target": 100, "reward": "Dessin animé"}, {"target": 200, "reward": "Gaufres"}]
    for index, tier in enumerate(tiers):
        tier["reached"] = index < reached
    return {**progress(), "household": "adults",
            "members": [{**progress()["members"][0], "badges": {
                "obtained": len(codes), "total": 15, "newCount": len(codes), "codes": list(codes),
                "recent": [badge(code) for code in codes]}}],
            "tribe": {"enabled": True, "kind": "points", "period": "week", "startsAt": "2026-12-21T00:00:00Z",
                      "endsAt": "2026-12-28T00:00:00Z", "value": 120, "nextTarget": 200, "tiers": tiers}}


class BadgesAndTribeTests(unittest.TestCase):
    def test_badges_and_the_shared_goal_are_shown_for_the_cards(self):
        today = games.games_today(with_badges_and_tribe(["auto.streak_7"], reached=1))
        summary = today["badges"][2]
        self.assertEqual((summary["obtained"], summary["total"], summary["new_count"]), (1, 15, 1))
        self.assertEqual(summary["recent"][0]["metric"], "bestStreak")
        self.assertEqual(summary["recent"][0]["threshold"], 7)
        self.assertIsNone(summary["recent"][0]["name"])
        self.assertEqual(today["household"], "adults")
        self.assertEqual((today["tribe"]["value"], today["tribe"]["next_target"]), (120, 200))
        self.assertEqual([tier["reached"] for tier in today["tribe"]["tiers"]], [True, False])

    def test_a_goal_that_is_off_or_without_tiers_is_not_shown(self):
        self.assertIsNone(games.games_today({**progress(), "tribe": {"enabled": False, "tiers": []}})["tribe"])
        self.assertIsNone(games.games_today({**progress(), "tribe": {"enabled": True, "tiers": []}})["tribe"])
        self.assertEqual(games.games_today(progress())["household"], "family")

    def test_a_new_badge_and_a_new_tier_fire_once_and_the_first_refresh_only_records(self):
        fired = []
        tracker = games.GamesTracker(lambda event, data: fired.append((event, data)))
        tracker.update(games.games_today(with_badges_and_tribe(["auto.tasks_1"], reached=0)), "entry", MEMBERS)
        self.assertEqual(fired, [])
        after = games.games_today(with_badges_and_tribe(["auto.tasks_1", "auto.streak_7"], reached=1))
        tracker.update(after, "entry", MEMBERS)
        tracker.update(after, "entry", MEMBERS)
        events = {event: data for event, data in fired}
        self.assertEqual(len(fired), 2)
        self.assertEqual(events[games.EVENT_BADGE_EARNED]["code"], "auto.streak_7")
        self.assertEqual(events[games.EVENT_BADGE_EARNED]["user_name"], "elena")
        self.assertEqual((events[games.EVENT_TRIBE_TIER_REACHED]["target"], events[games.EVENT_TRIBE_TIER_REACHED]["reward"]),
                         (100, "Dessin animé"))
        self.assertEqual(events[games.EVENT_TRIBE_TIER_REACHED]["household"], "adults")


class NextChangeRefreshTests(unittest.TestCase):
    def setUp(self):
        self.timers = []
        self.refreshes = 0

        def schedule(when, action):
            timer = {"when": when, "action": action, "live": True}
            self.timers.append(timer)

            def cancel():
                timer["live"] = False
            return cancel

        def refresh():
            self.refreshes += 1

        self.next = games.NextChangeRefresh(schedule, refresh)

    def live(self):
        return [t for t in self.timers if t["live"]]

    def test_refreshes_a_second_after_the_next_change(self):
        self.next.update({"next_change_at": "2026-10-30T23:00:00Z"})
        self.assertEqual(len(self.live()), 1)
        self.assertEqual(self.live()[0]["when"].isoformat(), "2026-10-30T23:00:01+00:00")
        self.live()[0]["action"]()
        self.assertEqual(self.refreshes, 1)

    def test_the_same_time_is_scheduled_once_and_a_new_one_replaces_it(self):
        self.next.update({"next_change_at": "2026-10-30T23:00:00Z"})
        self.next.update({"next_change_at": "2026-10-30T23:00:00Z"})
        self.assertEqual(len(self.live()), 1)
        self.next.update({"next_change_at": "2026-10-30T15:00:00Z"})
        self.assertEqual(len(self.live()), 1)
        self.assertEqual(self.live()[0]["when"].hour, 15)

    def test_refreshes_when_a_routine_opens_and_closes(self):
        from datetime import datetime, timezone
        now = datetime(2026, 12, 11, 6, 50, tzinfo=timezone.utc)
        refreshed = games.NextChangeRefresh(self.timers_schedule(), lambda: None, lambda: now)
        today = {"next_change_at": "2026-12-11T23:00:00Z",
                 "routines": [{"opens_at": "2026-12-11T07:00:00Z", "closes_at": "2026-12-11T08:30:00Z"},
                              {"opens_at": "2026-12-11T06:00:00Z", "closes_at": "2026-12-11T06:30:00Z"}]}
        refreshed.update(today)
        # The hours already past are left out: the next one is 07:00, one second late.
        self.assertEqual(self.live()[-1]["when"].isoformat(), "2026-12-11T07:00:01+00:00")
        now = datetime(2026, 12, 11, 7, 10, tzinfo=timezone.utc)
        refreshed._now = lambda: now
        refreshed.update(today)
        self.assertEqual(self.live()[-1]["when"].isoformat(), "2026-12-11T08:30:01+00:00")

    def timers_schedule(self):
        def schedule(when, action):
            timer = {"when": when, "action": action, "live": True}
            self.timers.append(timer)

            def cancel():
                timer["live"] = False
            return cancel
        return schedule

    def test_nothing_is_scheduled_without_a_time(self):
        self.next.update(None)
        self.next.update({"next_change_at": None})
        # An older Hopla sends Go's zero time.
        self.next.update({"next_change_at": "0001-01-01T00:00:00Z"})
        self.assertEqual(self.live(), [])

    def test_cancel_stops_the_timer(self):
        self.next.update({"next_change_at": "2026-10-30T23:00:00Z"})
        self.next.cancel()
        self.assertEqual(self.live(), [])

    def test_games_today_carries_the_next_change(self):
        self.assertEqual(games.games_today({"nextChangeAt": "2026-10-30T23:00:00Z"})["next_change_at"],
                         "2026-10-30T23:00:00Z")

    def test_games_today_carries_the_currency_hops_by_default(self):
        self.assertEqual(games.games_today({"currency": "carrots"})["currency"], "carrots")
        self.assertEqual(games.games_today({"surprise": None})["currency"], "hops")


if __name__ == "__main__":
    unittest.main()


class JokersAndPerksTests(unittest.TestCase):
    def test_jokers_and_perks_are_kept(self):
        today = games.games_today({
            "members": [{"userId": 1, "rank": {"name": "Chef", "perk": "Film du samedi"}, "next": {"name": "Roi", "perk": "Dessert"}}],
            "streaks": [{"userId": 1, "current": 3, "best": 3, "jokers": 2}],
            "ranks": [{"name": "Chef", "minPoints": 0, "perk": "Film du samedi"}, {"name": "Roi", "minPoints": 10}],
        })
        self.assertEqual(today["streaks"][1]["jokers"], 2)
        self.assertEqual(today["ranks"][1]["perk"], "Film du samedi")
        self.assertEqual(today["ranks"][1]["next_perk"], "Dessert")
        self.assertEqual(today["rank_ladder"][0]["perk"], "Film du samedi")
        self.assertIsNone(today["rank_ladder"][1]["perk"])


class RoutineStreaksTests(unittest.TestCase):
    def test_routine_streaks_are_grouped_and_sorted(self):
        today = games.games_today({
            "routineStreaks": [
                {"userId": 1, "routineId": 1, "name": "Matin", "current": 2, "best": 4, "doneToday": True, "jokers": 1},
                {"userId": 1, "routineId": 2, "name": "Soir", "current": 5, "best": 5},
            ],
        })
        streaks = today["routine_streaks"][1]
        self.assertEqual([s["name"] for s in streaks], ["Soir", "Matin"])
        self.assertTrue(streaks[1]["done_today"])
        self.assertEqual(streaks[0]["jokers"], 0)


class RecreTests(unittest.TestCase):
    def test_the_free_play_time_of_each_member_is_shown_for_the_cards(self):
        data = {**progress(), "members": [{**progress()["members"][0],
                "recre": {"bank": 750, "on": True, "taskMinutes": 1, "taskCap": 15}}]}
        today = games.games_today(data)
        self.assertEqual(today["recre"][2], {"bank": 750, "on": True, "task_minutes": 1, "task_cap": 15})

    def test_a_member_without_recre_has_none_left(self):
        today = games.games_today(progress())
        self.assertEqual(today["recre"][2]["bank"], 0)


class GardenTests(unittest.TestCase):
    def test_the_garden_of_the_week_is_read_for_the_cards(self):
        data = {**progress(), "garden": {"plants": [{"kind": "carrot", "grown": True}, {"kind": "tulip"}],
                                         "tasks": 2, "games": 1, "grown": 1, "kinds": ["carrot"]}}
        garden = games.games_today(data)["garden"]
        self.assertEqual(garden["plants"], [{"kind": "carrot", "grown": True}, {"kind": "tulip", "grown": False}])
        self.assertEqual((garden["tasks"], garden["games"], garden["grown"]), (2, 1, 1))

    def test_an_older_hopla_has_an_empty_garden(self):
        garden = games.games_today(progress())["garden"]
        self.assertEqual((garden["plants"], garden["tasks"]), ([], 0))


class WordChallengeTests(unittest.TestCase):
    def test_the_challenges_to_take_and_to_check_are_read(self):
        data = {**progress(), "pendingWordChallenges": 2,
                "members": [{**progress()["members"][0], "wordChallenges": 1}]}
        today = games.games_today(data)
        self.assertEqual(today["word_challenges"][2], 1)
        self.assertEqual(today["pending_word_challenges"], 2)

    def test_an_older_hopla_has_no_challenge(self):
        today = games.games_today(progress())
        self.assertEqual(today["word_challenges"][2], 0)
        self.assertEqual(today["pending_word_challenges"], 0)


class BadgeBestTests(unittest.TestCase):
    def test_best_medal_of_each_series_is_kept(self):
        summary = games._badges({"obtained": 2, "best": [
            {"code": "auto.streak_14", "icon": "flame", "color": "orange", "metric": "bestStreak", "threshold": 14}]})
        self.assertEqual(summary["best"][0]["threshold"], 14)
        self.assertEqual(games._badges(None)["best"], [])
