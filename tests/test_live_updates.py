"""Live update stream parsing and task reminders, without a Home Assistant installation."""
import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
import unittest
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1] / "custom_components/hopla"


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sse = load("sse")
reminders = load("reminders")

NOW = datetime(2026, 10, 21, 8, 0, tzinfo=timezone.utc)


def task(id=1, due=NOW + timedelta(hours=2), templates=({"value": -30, "unit": "m"},),
         notification=True, active=True, name="Vider le lave-vaisselle", assigned_to=2, slots=None, deadline=None, copy_group=""):
    return SimpleNamespace(id=id, name=name, copy_group=copy_group,
                           copy_key=f"g:{copy_group}" if copy_group else f"c:{id}", next_due_date=due, is_active=active,
                           notification=notification, reminder_templates=list(templates),
                           assigned_to=assigned_to, assignee_ids=[2, 3], points=5,
                           slots_today=slots, deadline=deadline)


MEMBERS = [SimpleNamespace(user_id=2, display_name="Elena", username="elena"),
           SimpleNamespace(user_id=3, display_name="", username="anna")]


class SSEParserTests(unittest.TestCase):
    def feed(self, *lines):
        parser = sse.SSEParser()
        return [event for line in lines if (event := parser.feed_line(line)) is not None]

    def test_events_end_at_blank_lines(self):
        events = self.feed('data: {"type": "chore.updated"}\n', "\n",
                           ": keep-alive\n", 'data: {"type": "heartbeat"}\r\n', "\r\n")
        self.assertEqual([event["type"] for event in events], ["chore.updated", "heartbeat"])

    def test_multi_line_and_malformed_data(self):
        events = self.feed('data: {"type":\n', 'data: "rewards.updated"}\n', "\n",
                           "data: not json\n", "\n", "\n", "data: [1]\n", "\n")
        self.assertEqual(events, [{"type": "rewards.updated"}])

    def test_only_heartbeats_skip_the_refresh(self):
        self.assertFalse(sse.needs_refresh({"type": "heartbeat"}))
        for kind in ("connection.established", "chore.completed", "rewards.updated", "family.updated"):
            self.assertTrue(sse.needs_refresh({"type": kind}))

    def test_reconnect_backs_off_up_to_five_minutes(self):
        self.assertEqual([sse.reconnect_delay(n) for n in range(8)], [5, 10, 20, 40, 80, 160, 300, 300])

    def test_completion_details(self):
        event = {"type": "chore.completed", "data": {
            "chore": {"id": 7, "name": "Ranger", "points": 3},
            "user": {"id": 1}, "history": {"status": 1, "completedBy": 2, "points": 4}}}
        self.assertEqual(sse.completion_details(event),
                         {"task_id": 7, "task_name": "Ranger", "points": 4, "completed_by": 2})
        event["data"]["history"]["status"] = 3  # waiting for approval
        self.assertIsNone(sse.completion_details(event))
        self.assertIsNone(sse.completion_details({"type": "chore.updated", "data": {}}))


class ReminderTests(unittest.TestCase):
    def test_offsets_follow_the_due_date(self):
        due = NOW + timedelta(days=1)
        times = reminders.task_reminders(task(due=due, templates=[
            {"value": -1, "unit": "d"}, {"value": 0, "unit": "m"}, {"value": 3, "unit": "h"},
            {"value": 2, "unit": "w"}, {"value": "x", "unit": "m"}]))
        self.assertEqual(times, [(NOW, -1440), (due, 0), (due + timedelta(hours=3), 180)])
        self.assertEqual([reminders.reminder_kind(m) for _, m in times], ["before", "due", "after"])

    def moment(self, due):
        return [{"slotId": "m1", "name": "Matin", "at": due.isoformat(),
                 "opensAt": (due - timedelta(hours=1)).isoformat(),
                 "closesAt": (due + timedelta(hours=1, minutes=30)).isoformat()}]

    def test_reminders_counted_from_the_opening_and_the_end_of_the_moment(self):
        due = NOW + timedelta(hours=3)
        plans = reminders.reminder_plan(task(due=due, slots=self.moment(due), templates=[
            {"value": 0, "unit": "m", "ref": "opens"},
            {"value": -15, "unit": "m", "ref": "closes"},
            {"value": 10, "unit": "m"}]))
        self.assertEqual([(p["ref"], p["when"], p["offset"], p["ref_offset"]) for p in plans], [
            ("opens", due - timedelta(hours=1), -60, 0),
            ("closes", due + timedelta(hours=1, minutes=15), 75, -15),
            ("at", due + timedelta(minutes=10), 10, 10)])
        self.assertEqual(plans[0]["slot"]["name"], "Matin")
        self.assertEqual(plans[1]["closes"], due + timedelta(hours=1, minutes=30))

    def test_the_end_of_a_task_without_moment_is_its_deadline(self):
        due = NOW + timedelta(hours=3)
        deadline = due + timedelta(hours=2)
        plans = reminders.reminder_plan(task(due=due, deadline=deadline, templates=[
            {"value": -30, "unit": "m", "ref": "closes"},
            {"value": 0, "unit": "m", "ref": "opens"}]))
        self.assertEqual([(p["ref"], p["when"]) for p in plans], [("closes", deadline - timedelta(minutes=30))])

    def test_a_reference_not_known_yet_gives_no_reminder(self):
        # The moment is not among today's: its opening is unknown.
        self.assertEqual(reminders.reminder_plan(task(templates=[{"value": 0, "unit": "m", "ref": "opens"}])), [])

    def test_a_set_time_is_read_in_the_family_zone_on_the_day_of_the_passage(self):
        brussels = ZoneInfo("Europe/Brussels")
        due = datetime(2026, 12, 4, 22, 59, tzinfo=timezone.utc)  # 23:59 in Brussels: a moment all day
        plans = reminders.reminder_plan(task(due=due, templates=[
            {"ref": "clock", "clock": "17:00"}, {"ref": "clock", "clock": "nope"}]), brussels)
        self.assertEqual(len(plans), 1)
        self.assertEqual(plans[0]["when"], datetime(2026, 12, 4, 16, 0, tzinfo=timezone.utc))
        self.assertEqual(plans[0]["offset"], -419)

    def test_the_event_names_the_moment_and_its_end(self):
        due = NOW + timedelta(hours=3)
        scheduler = self.make_scheduler()
        scheduler.update([task(due=due, slots=self.moment(due), templates=[
            {"value": -15, "unit": "m", "ref": "closes"}])], MEMBERS, "entry")
        (action,) = self.timers.values()
        action()
        data = self.fired[0][1]
        self.assertEqual((data["ref"], data["ref_offset_minutes"], data["slot_name"]), ("closes", -15, "Matin"))
        self.assertEqual(data["closes_at"], (due + timedelta(hours=1, minutes=30)).isoformat())

    def test_no_reminders_without_due_date_or_when_turned_off(self):
        self.assertEqual(reminders.task_reminders(task(due=None)), [])
        self.assertEqual(reminders.task_reminders(task(notification=False)), [])
        self.assertEqual(reminders.task_reminders(task(active=False)), [])

    def test_naive_due_dates_are_utc(self):
        naive = (NOW + timedelta(hours=2)).replace(tzinfo=None)
        self.assertEqual(reminders.task_reminders(task(due=naive))[0][0], NOW + timedelta(hours=1, minutes=30))

    def make_scheduler(self):
        self.timers, self.fired, self.cancelled = {}, [], []

        def schedule(when, action):
            self.timers[when] = action
            return lambda: self.cancelled.append(when)

        return reminders.ReminderScheduler(schedule, lambda event, data: self.fired.append((event, data)),
                                           now=lambda: NOW)

    def test_scheduler_fires_the_latest_details(self):
        scheduler = self.make_scheduler()
        scheduler.update([task(templates=[{"value": -30, "unit": "m"}, {"value": -3, "unit": "h"}])],
                         MEMBERS, "entry")
        when = NOW + timedelta(hours=1, minutes=30)
        self.assertEqual(list(self.timers), [when])  # the 3-hour reminder is already past
        scheduler.update([task(name="Vider et ranger", assigned_to=3)], MEMBERS, "entry")
        self.assertEqual(self.cancelled, [])
        self.timers[when](NOW)
        event, data = self.fired[0]
        self.assertEqual(event, reminders.EVENT_TASK_REMINDER)
        self.assertEqual((data["task_name"], data["assigned_to"], data["assigned_to_name"], data["kind"]),
                         ("Vider et ranger", 3, "anna", "before"))
        self.assertEqual(data["offset_minutes"], -30)
        self.assertEqual(data["config_entry_id"], "entry")

    def test_each_childs_copy_is_one_reminder_naming_everyone(self):
        scheduler = self.make_scheduler()
        scheduler.update([task(id=1, assigned_to=2, copy_group="g"), task(id=2, assigned_to=3, copy_group="g")],
                         MEMBERS, "entry")
        self.assertEqual(len(self.timers), 1)
        for action in self.timers.values():
            action(NOW)
        self.assertEqual(len(self.fired), 1)
        data = self.fired[0][1]
        self.assertEqual((data["task_ids"], data["member_ids"], data["member_names"]), ([1, 2], [2, 3], ["Elena", "anna"]))
        self.assertEqual(data["assigned_to_name"], "Elena")

    def test_scheduler_cancels_reminders_that_no_longer_apply(self):
        scheduler = self.make_scheduler()
        scheduler.update([task()], MEMBERS, "entry")
        old = next(iter(self.timers))
        scheduler.update([task(due=NOW + timedelta(days=1))], MEMBERS, "entry")  # completed: next due date
        self.assertEqual(self.cancelled, [old])
        self.timers[old](NOW)  # a timer that already ran out does not fire stale details
        self.assertEqual(self.fired, [])
        scheduler.cancel_all()
        self.assertEqual(len(self.cancelled), 2)


def routine(opens=60, closes=150, reminders=(), members=((2, False), (3, False)), id=1):
    return {"id": id, "name": "Matin", "opens_at": (NOW + timedelta(minutes=opens)).isoformat(),
            "closes_at": (NOW + timedelta(minutes=closes)).isoformat(), "reminders": list(reminders),
            "members": [{"user_id": uid, "total": 3, "finished": done} for uid, done in members]}


class RoutineReminderTests(unittest.TestCase):
    def make_scheduler(self):
        self.timers, self.fired, self.cancelled = {}, [], []

        def schedule(when, action):
            self.timers[when] = action
            return lambda: self.cancelled.append(when)

        return reminders.ReminderScheduler(schedule, lambda event, data: self.fired.append((event, data)),
                                           now=lambda: NOW)

    def fire_all(self):
        for when in sorted(self.timers):
            self.timers[when](when)
        return [data for _, data in self.fired]

    def test_opening_and_ten_minutes_before_the_end_only(self):
        scheduler = self.make_scheduler()
        scheduler.update([], MEMBERS, "entry", routines=[routine(reminders=[
            {"value": 0, "unit": "m", "ref": "opens"}, {"value": -10, "unit": "m", "ref": "closes"}])])
        self.assertEqual(sorted(self.timers), [NOW + timedelta(minutes=60), NOW + timedelta(minutes=140)])
        first, second = self.fire_all()
        self.assertEqual({event for event, _ in self.fired}, {reminders.EVENT_ROUTINE_REMINDER})
        self.assertEqual((first["ref"], first["kind"], first["offset_minutes"]), ("opens", "due", 0))
        self.assertEqual((second["ref"], second["kind"], second["offset_minutes"]), ("closes", "before", -10))
        self.assertEqual((first["routine_id"], first["routine_name"], first["member_names"]),
                         (1, "Matin", ["Elena", "anna"]))
        self.assertEqual(second["closes_at"], (NOW + timedelta(minutes=150)).isoformat())
        self.assertEqual(second["config_entry_id"], "entry")

    def test_before_the_opening_before_the_end_then_at_the_end(self):
        scheduler = self.make_scheduler()
        scheduler.update([], MEMBERS, "entry", routines=[routine(reminders=[
            {"value": -5, "unit": "m", "ref": "opens"}, {"value": -10, "unit": "m", "ref": "closes"},
            {"value": 0, "unit": "m", "ref": "closes"}])])
        self.assertEqual([(d["ref"], d["kind"]) for d in self.fire_all()],
                         [("opens", "before"), ("closes", "before"), ("closes", "due")])

    def test_nothing_without_reminders_and_nothing_for_hours_already_past(self):
        scheduler = self.make_scheduler()
        scheduler.update([], MEMBERS, "entry", routines=[routine(), routine(id=2, opens=-30, closes=30, reminders=[
            {"value": -5, "unit": "m", "ref": "opens"}, {"value": 0, "unit": "m", "ref": "opens"}])])
        self.assertEqual(self.timers, {})

    def test_a_time_of_the_day_is_in_the_family_time_zone(self):
        scheduler = self.make_scheduler()
        brussels = ZoneInfo("Europe/Brussels")
        scheduler.update([], MEMBERS, "entry", brussels, routines=[routine(reminders=[{"ref": "clock", "clock": "10:15"}])])
        (data,) = self.fire_all()
        self.assertEqual(data["reminder_at"], datetime(2026, 10, 21, 8, 15, tzinfo=timezone.utc).isoformat())
        self.assertEqual(data["kind"], "clock")

    def test_those_who_finished_are_not_named_and_a_finished_routine_is_cancelled(self):
        scheduler = self.make_scheduler()
        asked = [{"value": 0, "unit": "m", "ref": "closes"}]
        scheduler.update([], MEMBERS, "entry", routines=[routine(reminders=asked, members=((2, True), (3, False)))])
        self.assertEqual(self.fire_all()[0]["member_ids"], [3])
        scheduler = self.make_scheduler()
        scheduler.update([], MEMBERS, "entry", routines=[routine(reminders=asked)])
        scheduler.update([], MEMBERS, "entry", routines=[routine(reminders=asked, members=((2, True), (3, True)))])
        self.assertEqual(len(self.cancelled), 1)

    def test_a_routine_nobody_has_a_step_in_today_announces_nothing(self):
        scheduler = self.make_scheduler()
        scheduler.update([], MEMBERS, "entry", routines=[routine(
            reminders=[{"value": 0, "unit": "m", "ref": "opens"}], members=())])
        self.assertEqual(self.timers, {})

    def test_a_routine_without_hours_ignores_reminders_counted_from_them(self):
        scheduler = self.make_scheduler()
        bare = {**routine(reminders=[{"value": -5, "unit": "m", "ref": "opens"}]), "opens_at": None, "closes_at": None}
        scheduler.update([], MEMBERS, "entry", routines=[bare])
        self.assertEqual(self.timers, {})


if __name__ == "__main__":
    unittest.main()
