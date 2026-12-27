"""Le client de l'API Hopla : chemins, charges utiles et erreurs."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import aiohttp
import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.hopla.api import HoplaApiClient
from helpers import TOKEN, URL

TASK = {"id": 7, "name": "Ranger", "isActive": True}
MEMBER = {"id": 1, "userId": 1, "familyId": 1, "role": "member", "isActive": True,
          "username": "a", "displayName": "A"}
REWARD = {"id": 3, "name": "Cinéma", "pointsCost": 10}
REDEMPTION = {"id": 4, "rewardId": 3, "userId": 1, "rewardName": "Cinéma", "pointsCost": 10, "status": 0}


@pytest.fixture
async def client(hass: HomeAssistant, aioclient_mock: Any) -> HoplaApiClient:
    return HoplaApiClient(URL + "/", TOKEN, async_get_clientsession(hass))


async def test_base_url_and_headers(client: HoplaApiClient, aioclient_mock: Any) -> None:
    aioclient_mock.get(f"{URL}/eapi/v1/chore", json=[TASK])
    assert client.base_url == URL
    assert [task.id for task in await client.async_get_tasks()] == [7]
    assert aioclient_mock.mock_calls[0][3]["secretkey"] == TOKEN


async def test_lists_ignore_unexpected_shapes(client: HoplaApiClient, aioclient_mock: Any) -> None:
    aioclient_mock.get(f"{URL}/eapi/v1/chore", json={"oops": 1})
    aioclient_mock.get(f"{URL}/eapi/v1/family/members", json={"oops": 1})
    assert await client.async_get_tasks() == []
    assert await client.async_get_family_members() == []


async def test_lists_ignore_malformed_rows(client: HoplaApiClient, aioclient_mock: Any) -> None:
    aioclient_mock.get(f"{URL}/eapi/v1/chore", json=[{"nope": 1}])
    aioclient_mock.get(f"{URL}/eapi/v1/family/members", json=[{"nope": 1}])
    assert await client.async_get_tasks() == []
    assert await client.async_get_family_members() == []


async def test_lists_raise_on_server_error(client: HoplaApiClient, aioclient_mock: Any) -> None:
    aioclient_mock.get(f"{URL}/eapi/v1/chore", status=500)
    aioclient_mock.get(f"{URL}/eapi/v1/family/members", status=401)
    with pytest.raises(aiohttp.ClientError):
        await client.async_get_tasks()
    with pytest.raises(aiohttp.ClientError):
        await client.async_get_family_members()


async def test_family_members(client: HoplaApiClient, aioclient_mock: Any) -> None:
    aioclient_mock.get(f"{URL}/eapi/v1/family/members", json=[MEMBER])
    assert (await client.async_get_family_members())[0].display_name == "A"


async def test_complete_task(client: HoplaApiClient, aioclient_mock: Any) -> None:
    aioclient_mock.post(f"{URL}/eapi/v1/chore/7/complete", json=TASK)
    assert (await client.async_complete_task(7, completed_by=2)).id == 7
    assert aioclient_mock.mock_calls[0][1].query["completedBy"] == "2"
    await client.async_complete_task(7)


async def test_complete_task_early_and_already_done(client: HoplaApiClient, aioclient_mock: Any) -> None:
    from custom_components.hopla.api import TaskAlreadyDone
    aioclient_mock.post(f"{URL}/eapi/v1/chore/7/complete", json=TASK)
    await client.async_complete_task(7, early=True)
    assert aioclient_mock.mock_calls[0][1].query["early"] == "true"
    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{URL}/eapi/v1/chore/7/complete", status=409, json={"error": "déjà faite"})
    with pytest.raises(TaskAlreadyDone):
        await client.async_complete_task(7)


async def test_complete_task_from_another_service(client: HoplaApiClient, aioclient_mock: Any) -> None:
    from custom_components.hopla.api import TaskAlreadyDone
    path = f"{URL}/eapi/v1/chore/7/complete"
    at = datetime(2026, 12, 27, 8, 30, tzinfo=timezone(timedelta(hours=1)))
    aioclient_mock.post(path, json=TASK)
    await client.async_complete_task(7, performed_at=at, external_id="garmin-1")
    query = aioclient_mock.mock_calls[0][1].query
    assert query["performedAt"] == "2026-12-27T08:30:00+01:00"
    assert query["externalId"] == "garmin-1"
    aioclient_mock.clear_requests()
    aioclient_mock.post(path, status=409, json={"error": "déjà", "code": "already_recorded"})
    with pytest.raises(TaskAlreadyDone):
        await client.async_complete_task(7, external_id="garmin-1")
    # Pas enregistrée : ce n'est pas « déjà fait », l'automatisation doit le voir.
    aioclient_mock.clear_requests()
    aioclient_mock.post(path, status=409, json={"error": "attend un parent", "code": "awaiting_approval"})
    with pytest.raises(ValueError, match="attend un parent") as refused:
        await client.async_complete_task(7, external_id="garmin-2")
    assert not isinstance(refused.value, TaskAlreadyDone)


async def test_complete_task_errors(client: HoplaApiClient, aioclient_mock: Any) -> None:
    aioclient_mock.post(f"{URL}/eapi/v1/chore/7/complete", status=400, json={"error": "déjà faite"})
    aioclient_mock.post(f"{URL}/eapi/v1/chore/8/complete", status=400, text="pas du json")
    aioclient_mock.post(f"{URL}/eapi/v1/chore/9/complete", json={"nope": 1})
    with pytest.raises(ValueError, match="déjà faite"):
        await client.async_complete_task(7)
    with pytest.raises(aiohttp.ClientError):
        await client.async_complete_task(8)
    with pytest.raises(KeyError):
        await client.async_complete_task(9)


@pytest.mark.parametrize(("method", "args", "path", "verb"), [
    ("async_set_member_away", (1, True), "/eapi/v1/family/members/1/away", "put"),
    ("async_reject_task", (7, "non"), "/eapi/v1/chore/7/reject", "post"),
    ("async_resolve_redemption", (4, True), "/eapi/v1/rewards/redemptions/4/approve", "post"),
    ("async_resolve_redemption", (4, False), "/eapi/v1/rewards/redemptions/4/reject", "post"),
    ("async_submit_challenge_result", (1, 2, 3, "or", 4.0), "/eapi/v1/games/challenges/results", "post"),
    ("async_review_challenge_result", (5, True), "/eapi/v1/games/challenges/results/5/review", "post"),
    ("async_validate_points", (7, 5, 2), "/eapi/v1/chore/7/points/validate", "post"),
    ("async_undo_task", (7,), "/api/v1/chores/7/undo", "post"),
    ("async_start_routine", (6, 2), "/eapi/v1/games/routines/6/occurrences", "post"),
    ("async_stop_chrono", (9,), "/eapi/v1/games/flashes/9", "delete"),
])
async def test_simple_actions(client: HoplaApiClient, aioclient_mock: Any, method: str, args: tuple[Any, ...],
                              path: str, verb: str) -> None:
    getattr(aioclient_mock, verb)(URL + path, json={"res": {}})
    await getattr(client, method)(*args)
    assert aioclient_mock.mock_calls[-1][1].path == path
    assert aioclient_mock.mock_calls[-1][0].lower() == verb


async def test_action_errors(client: HoplaApiClient, aioclient_mock: Any) -> None:
    aioclient_mock.post(f"{URL}/eapi/v1/chore/7/reject", status=404, json={})
    aioclient_mock.post(f"{URL}/eapi/v1/chore/8/reject", status=403, json={"error": "Réservé aux parents"})
    aioclient_mock.post(f"{URL}/eapi/v1/chore/9/reject", status=500)
    with pytest.raises(ValueError, match="does not support"):
        await client.async_reject_task(7)
    with pytest.raises(ValueError, match="Réservé aux parents"):
        await client.async_reject_task(8)
    with pytest.raises(aiohttp.ClientError):
        await client.async_reject_task(9)


async def test_approve_and_slots(client: HoplaApiClient, aioclient_mock: Any) -> None:
    aioclient_mock.post(f"{URL}/eapi/v1/chore/7/approve", json={"res": TASK})
    aioclient_mock.post(f"{URL}/eapi/v1/chore/7/slots/2/catchup", json={"res": TASK})
    assert (await client.async_approve_task(7)).id == 7
    assert (await client.async_slot_action(7, 2, "catchup", {"x": 1})).id == 7


async def test_validate_missed(client: HoplaApiClient, aioclient_mock: Any) -> None:
    aioclient_mock.post(f"{URL}/eapi/v1/chore/7/history/9/validate", json={"res": TASK})
    assert (await client.async_validate_missed(7, 9)).id == 7


async def test_rewards(client: HoplaApiClient, aioclient_mock: Any) -> None:
    aioclient_mock.get(f"{URL}/eapi/v1/rewards", json=[REWARD])
    aioclient_mock.get(f"{URL}/eapi/v1/rewards/redemptions", json=[REDEMPTION])
    aioclient_mock.post(f"{URL}/eapi/v1/rewards/3/redeem", json={"res": REDEMPTION})
    assert (await client.async_get_rewards() or [])[0].name == "Cinéma"
    assert (await client.async_get_redemptions("pending"))[0].reward_id == 3
    assert aioclient_mock.mock_calls[-1][1].query["status"] == "pending"
    assert (await client.async_redeem_reward(3, user_id=1, request=True)).id == 4
    assert (await client.async_redeem_reward(3)).id == 4


@pytest.mark.parametrize(("method", "path"), [
    ("async_get_rewards", "/eapi/v1/rewards"),
    ("async_get_points_presets", "/eapi/v1/points/presets"),
    ("async_get_family_timezone", "/eapi/v1/family/timezone"),
    ("async_get_games_today", "/eapi/v1/games/today"),
    ("async_get_challenge_board", "/eapi/v1/games/challenges/board"),
])
@pytest.mark.parametrize("status", [403, 404])
async def test_optional_endpoints_are_none_when_absent(client: HoplaApiClient, aioclient_mock: Any, method: str,
                                                       path: str, status: int) -> None:
    aioclient_mock.get(URL + path, status=status)
    assert await getattr(client, method)() is None


@pytest.mark.parametrize(("method", "path"), [
    ("async_get_points_presets", "/eapi/v1/points/presets"),
    ("async_get_family_timezone", "/eapi/v1/family/timezone"),
    ("async_get_games_today", "/eapi/v1/games/today"),
    ("async_get_challenge_board", "/eapi/v1/games/challenges/board"),
])
async def test_optional_endpoints_return_their_content(client: HoplaApiClient, aioclient_mock: Any, method: str,
                                                       path: str) -> None:
    aioclient_mock.get(URL + path, json={"res": [1] if "presets" in path else {"a": 1}})
    assert await getattr(client, method)()


async def test_points_history_and_journal(client: HoplaApiClient, aioclient_mock: Any) -> None:
    aioclient_mock.get(f"{URL}/eapi/v1/points/history", json={"res": [{"id": 1}]})
    aioclient_mock.get(f"{URL}/eapi/v1/points/journal", json={"res": [{"id": 2}], "next": "abc"})
    assert await client.async_get_points_history(5, user_id=2, before=9) == [{"id": 1}]
    query = aioclient_mock.mock_calls[-1][1].query
    assert (query["limit"], query["userId"], query["before"]) == ("5", "2", "9")
    assert await client.async_get_points_journal(5, user_id=2, before="x") == {"rows": [{"id": 2}], "next": "abc"}
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/eapi/v1/points/history", json={})
    aioclient_mock.get(f"{URL}/eapi/v1/points/journal", json={})
    assert await client.async_get_points_history() == []
    assert await client.async_get_points_journal() == {"rows": [], "next": None}


async def test_timezone_points_chrono_and_links(client: HoplaApiClient, aioclient_mock: Any) -> None:
    aioclient_mock.put(f"{URL}/eapi/v1/family/timezone", json={"res": {"timezone": "Europe/Paris"}})
    aioclient_mock.post(f"{URL}/eapi/v1/points/adjust", json={"res": {"points": 5}})
    aioclient_mock.post(f"{URL}/eapi/v1/learn/play-links", json={"res": {"url": "https://x"}})
    aioclient_mock.post(f"{URL}/eapi/v1/games/flashes", json={"res": {"id": 1}})
    assert await client.async_set_family_timezone("Europe/Paris") == {"timezone": "Europe/Paris"}
    assert await client.async_adjust_points(1, points=5, reason="bravo") == {"points": 5}
    assert await client.async_new_play_link(1) == {"url": "https://x"}
    assert await client.async_start_chrono(7, 5, 10) == {"id": 1}


async def test_play_link_without_result(client: HoplaApiClient, aioclient_mock: Any) -> None:
    aioclient_mock.post(f"{URL}/eapi/v1/learn/play-links", json={})
    assert await client.async_new_play_link(1) == {}


async def test_create_task(client: HoplaApiClient, aioclient_mock: Any) -> None:
    aioclient_mock.post(f"{URL}/api/v1/chores/", json={"res": 7})
    aioclient_mock.get(f"{URL}/api/v1/chores/7/details", json={"res": TASK})
    task = await client.async_create_task("Ranger", "vite", "2026-12-24", created_by=2)
    assert task.id == 7
    body = aioclient_mock.mock_calls[0][2]
    assert body["dueDate"] == "2026-12-24" and body["createdBy"] == 2 and body["description"] == "vite"


async def test_create_task_not_readable(client: HoplaApiClient, aioclient_mock: Any) -> None:
    aioclient_mock.post(f"{URL}/api/v1/chores/", json={"res": 7})
    aioclient_mock.get(f"{URL}/api/v1/chores/7/details", status=404)
    with pytest.raises(ValueError, match="did not return"):
        await client.async_create_task("Ranger")
    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{URL}/api/v1/chores/", status=500)
    with pytest.raises(aiohttp.ClientError):
        await client.async_create_task("Ranger")


async def test_update_task(client: HoplaApiClient, aioclient_mock: Any) -> None:
    due = "2026-12-24T10:00:00Z"
    aioclient_mock.put(f"{URL}/eapi/v1/chore/7",
                       json={**TASK, "nextDueDate": due})
    assert (await client.async_update_task(7, name="N", description="", due_date=due)).id == 7
    aioclient_mock.clear_requests()
    aioclient_mock.put(f"{URL}/eapi/v1/chore/7", json={**TASK, "nextDueDate": "2026-12-24T00:00:00Z"})
    await client.async_update_task(7, due_date="2026-12-24")


async def test_update_task_refusals(client: HoplaApiClient, aioclient_mock: Any) -> None:
    with pytest.raises(ValueError, match="At least one field"):
        await client.async_update_task(7)
    aioclient_mock.put(f"{URL}/eapi/v1/chore/7", json=TASK)
    with pytest.raises(ValueError, match="due date"):
        await client.async_update_task(7, due_date="2026-12-24")
    aioclient_mock.clear_requests()
    aioclient_mock.put(f"{URL}/eapi/v1/chore/7", json={**TASK, "isActive": False})
    with pytest.raises(ValueError, match="reactivate"):
        await client.async_update_task(7, force_unarchive=True)


async def test_update_forbidden_messages(client: HoplaApiClient, aioclient_mock: Any) -> None:
    aioclient_mock.put(f"{URL}/eapi/v1/chore/7", status=403, json={"error": "You can only update your own chores"})
    aioclient_mock.put(f"{URL}/eapi/v1/chore/8", status=403, json={"error": "autre"})
    aioclient_mock.put(f"{URL}/eapi/v1/chore/9", status=403, text="html")
    with pytest.raises(ValueError, match="denied"):
        await client.async_update_task(7, name="x")
    with pytest.raises(aiohttp.ClientError):
        await client.async_update_task(8, name="x")
    with pytest.raises(aiohttp.ClientError):
        await client.async_update_task(9, name="x")


async def test_skip_and_reschedule_and_delete(client: HoplaApiClient, aioclient_mock: Any) -> None:
    aioclient_mock.post(f"{URL}/eapi/v1/chore/7/skip", json=TASK)
    aioclient_mock.post(f"{URL}/api/v1/chores/7/skip", json={"res": TASK})
    aioclient_mock.delete(f"{URL}/eapi/v1/chore/7", status=204)
    assert (await client.async_skip_task(7, completed_by=2)).id == 7
    assert (await client.async_reschedule_task(7)).id == 7
    assert await client.async_delete_task(7) is True


async def test_skip_and_delete_errors(client: HoplaApiClient, aioclient_mock: Any) -> None:
    aioclient_mock.post(f"{URL}/eapi/v1/chore/7/skip", status=500)
    aioclient_mock.delete(f"{URL}/eapi/v1/chore/7", status=403, json={"error": "Only the chore creator or a family admin/manager can delete this chore"})
    with pytest.raises(aiohttp.ClientError):
        await client.async_skip_task(7)
    with pytest.raises(ValueError, match="denied"):
        await client.async_delete_task(7)


async def test_assign_task_paths(client: HoplaApiClient, aioclient_mock: Any) -> None:
    full = {"id": 7, "assignStrategy": "no_assignee", "assignees": [], "updatedAt": "2026-12-20T00:00:00Z",
            "labelsV2": [{"id": 1, "name": "x"}]}
    aioclient_mock.get(f"{URL}/api/v1/chores/7", json={"res": full})
    aioclient_mock.put(f"{URL}/api/v1/chores/", json={})
    await client.async_assign_task(7, 2)
    sent = aioclient_mock.mock_calls[-1][2]
    assert sent["assignStrategy"] == "keep_last_assigned" and sent["assignees"] == [{"userId": 2}]
    assert sent["labelsV2"] == [{"id": 1}]
    await client.async_assign_task(7, None)
    assert aioclient_mock.mock_calls[-1][2]["assignStrategy"] == "no_assignee"


async def test_assign_task_keeps_existing_assignees(client: HoplaApiClient, aioclient_mock: Any) -> None:
    full = {"id": 7, "assignStrategy": "least_completed", "assignees": [{"userId": 1}], "updatedAt": "x"}
    aioclient_mock.get(f"{URL}/api/v1/chores/7", json={"res": full})
    aioclient_mock.put(f"{URL}/api/v1/chores/7/assignee", json={})
    await client.async_assign_task(7, 2)
    assert aioclient_mock.mock_calls[-1][2]["assignee"] == 2
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/api/v1/chores/7", json={"res": full})
    aioclient_mock.put(f"{URL}/api/v1/chores/7/assignee", status=500)
    with pytest.raises(aiohttp.ClientError):
        await client.async_assign_task(7, 2)


async def test_assign_task_refusals(client: HoplaApiClient, aioclient_mock: Any) -> None:
    aioclient_mock.get(f"{URL}/api/v1/chores/7", json={"res": {"id": 99}})
    aioclient_mock.get(f"{URL}/api/v1/chores/8", json={"res": {"id": 8, "assignees": []}})
    with pytest.raises(ValueError, match="fetch"):
        await client.async_assign_task(7, 2)
    with pytest.raises(ValueError, match="timestamp"):
        await client.async_assign_task(8, 2)


async def test_task_detail_and_history(client: HoplaApiClient, aioclient_mock: Any) -> None:
    aioclient_mock.get(f"{URL}/api/v1/chores/7/details", json={"res": TASK})
    aioclient_mock.get(f"{URL}/api/v1/chores/8/details", json=["x"])
    aioclient_mock.get(f"{URL}/api/v1/chores/9/details", json={"res": {"nope": 1}})
    aioclient_mock.get(f"{URL}/api/v1/chores/10/details", status=500)
    detail = await client.async_get_task_detail(7)
    assert detail is not None and detail.id == 7
    assert await client.async_get_task_detail(8) is None
    assert await client.async_get_task_detail(9) is None
    assert await client.async_get_task_detail(10) is None


async def test_history(client: HoplaApiClient, aioclient_mock: Any) -> None:
    row = {"id": 1, "choreId": 7, "performedAt": "2026-12-20T10:00:00Z", "completedBy": 1}
    aioclient_mock.get(f"{URL}/api/v1/chores/history", json={"res": [row]})
    assert len(await client.async_get_task_history(7, include_members=False)) == 1
    assert aioclient_mock.mock_calls[-1][1].query["members"] == "false"
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/api/v1/chores/history", json={"res": "x"})
    assert await client.async_get_task_history() == []
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/api/v1/chores/history", status=404)
    assert await client.async_get_task_history() == []
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/api/v1/chores/history", status=500)
    assert await client.async_get_task_history() == []
