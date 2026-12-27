"""Les capteurs : tâches, points, apparition tardive et anciens identifiants."""
from __future__ import annotations

from homeassistant.helpers import entity_registry as er

from custom_components.hopla.const import DOMAIN

from helpers import make_member, make_task, setup_entry

SLOTS = [
    {"index": 0, "name": "Matin", "time": "07:30", "at": "2026-10-23T07:30:00+02:00",
     "opensAt": "2026-10-23T06:30:00+02:00", "closesAt": "2026-10-23T11:30:00+02:00",
     "state": "done", "historyId": 4, "completedBy": 2},
    {"index": 1, "name": "Soir", "time": "19:30", "at": "2026-10-23T19:30:00+02:00",
     "opensAt": "2026-10-23T18:30:00+02:00", "closesAt": "2026-10-24T00:00:00+02:00",
     "state": "pending", "completedBy": 2},
]


async def attributes(hass, entry, client, **fields):
    client.async_get_tasks.return_value = [make_task(**fields)]
    await setup_entry(hass, entry)
    state = hass.states.get("sensor.ranger_sa_chambre")
    assert state is not None
    return state.attributes


async def test_chore_sensor_keeps_its_plain_entity_id_and_device(hass, mock_config_entry, mock_client) -> None:
    await attributes(hass, mock_config_entry, mock_client)
    registry = er.async_get(hass)
    entity = registry.async_get("sensor.ranger_sa_chambre")
    assert entity.unique_id == f"hopla_chore_{mock_config_entry.entry_id}_1"


async def test_points_keep_zero_and_unset(hass, mock_config_entry, mock_client) -> None:
    assert (await attributes(hass, mock_config_entry, mock_client, points=0))["points"] == 0
    await hass.config_entries.async_unload(mock_config_entry.entry_id)
    mock_client.async_get_tasks.return_value = [make_task()]
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.ranger_sa_chambre").attributes["points"] is None


async def test_together_tasks_and_approval(hass, mock_config_entry, mock_client) -> None:
    attrs = await attributes(hass, mock_config_entry, mock_client, assignStrategy="together", status=3,
                             assignees=[{"userId": 2}, {"userId": 3}])
    assert attrs["assign_strategy"] == "together"
    assert attrs["pending_approval"] is True
    assert attrs["assignee_ids"] == [2, 3]


async def test_interval_unit_only_for_interval_schedules(hass, mock_config_entry, mock_client) -> None:
    attrs = await attributes(hass, mock_config_entry, mock_client, frequencyType="interval", frequency=6,
                             frequencyMetadata={"unit": "weeks"})
    assert (attrs["interval_type"], attrs["frequency"]) == ("weeks", 6)


async def test_slots_of_today_are_listed_and_a_pending_slot_waits_for_a_parent(
        hass, mock_config_entry, mock_client) -> None:
    attrs = await attributes(hass, mock_config_entry, mock_client, frequencyType="daily", slotsToday=SLOTS,
                             frequencyMetadata={"slots": [{"name": "Matin", "time": "07:30"}]})
    assert [(s["name"], s["state"], s["completed_by"]) for s in attrs["slots_today"]] == [
        ("Matin", "done", 2), ("Soir", "pending", 2)]
    assert attrs["pending_approval"] is True


async def test_old_unique_ids_are_renamed_and_keep_their_entity_id(hass, mock_config_entry, mock_client) -> None:
    mock_config_entry.add_to_hass(hass)
    registry = er.async_get(hass)
    old = registry.async_get_or_create(
        "sensor", DOMAIN, "dt_chore_e_7", suggested_object_id="ranger", config_entry=mock_config_entry)
    await setup_entry(hass, mock_config_entry)
    assert registry.async_get(old.entity_id).unique_id == "hopla_chore_e_7"


async def test_games_sensor_appears_once_games_arrive(hass, mock_config_entry, mock_client) -> None:
    mock_client.async_get_family_members.return_value = [make_member(2, "Elena")]
    mock_client.async_get_rewards.return_value = []
    await setup_entry(hass, mock_config_entry)
    assert hass.states.get("sensor.hopla_today_s_games") is None
    assert hass.states.get("sensor.hopla_pending_approvals") is not None
    mock_client.async_get_games_today.return_value = {"streaks": {}}
    await mock_config_entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    games = [s for s in hass.states.async_all("sensor") if "games" in s.entity_id]
    assert len(games) == 1


def test_task_assignee_candidates_and_labels_are_read_from_hopla() -> None:
    task = make_task(assignedTo=1, assignees=[{"userId": 1}, {"userId": 2}, {"userId": None}, None])
    assert (task.assigned_to, task.assignee_ids) == (1, [1, 2])
    assert make_task(id=2).assignee_ids == []
    labels = [{"id": 7, "name": "maintenance"}]
    assert make_task(labels="old-label", labelsV2=labels).labels == labels
    assert make_task(labels="maintenance,technical").labels == "maintenance,technical"
    assert make_task(labels="old-label", labelsV2=[]).labels == []


async def test_goal_of_an_always_task(hass, mock_config_entry, mock_client) -> None:
    attrs = await attributes(hass, mock_config_entry, mock_client, frequencyType="always", goalProgress={
        "done": 2, "target": 4, "period": "week", "bonus": 5, "endsAt": "2026-12-27T23:00:00Z"})
    goal = {"done": 2, "target": 4, "period": "week", "bonus": 5, "ends_at": "2026-12-27T23:00:00Z"}
    assert attrs["goal"] == goal
    listed = [task for state in hass.states.async_all("todo") for task in state.attributes.get("tasks") or []]
    assert listed and all(task["goal"] == goal for task in listed)


def test_a_missing_or_malformed_goal_is_ignored() -> None:
    assert make_task().goal is None
    for progress in ("x", {"done": 1}, {"done": 1, "target": 0, "period": "week"}, {"done": 1, "target": 2, "period": "year"}):
        assert make_task(goalProgress=progress).goal is None
    assert make_task(goalProgress={"done": 0, "target": 1, "period": "day"}).goal["bonus"] == 0
