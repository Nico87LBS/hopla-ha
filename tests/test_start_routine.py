"""Service hopla.start_routine : un signal lance la routine pour chaque enfant."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest

COMPONENT = Path(__file__).resolve().parents[1] / "custom_components" / "hopla"


class Failure(Exception):
    """Remplace HomeAssistantError."""


class Client:
    def __init__(self):
        self.calls = []

    async def async_start_routine(self, routine_id, user_id=None):
        self.calls.append((routine_id, user_id))


class Coordinator:
    refreshed = 0

    async def async_refresh(self):
        self.refreshed += 1


class StartRoutineTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tree = ast.parse((COMPONENT / "__init__.py").read_text(encoding="utf-8"))
        functions = [n for n in tree.body if isinstance(n, ast.AsyncFunctionDef)
                     and n.name == "async_start_routine_service"]
        self.client, self.coordinator = Client(), Coordinator()
        self.denied = False

        async def get_config(hass, call):
            return {"client": self.client, "coordinator": self.coordinator}

        def require_parent(config, call):
            if self.denied:
                raise Failure("parent_required")

        namespace = {"HomeAssistant": object, "ServiceCall": object, "HomeAssistantError": Failure,
                     "_get_config": get_config, "require_parent": require_parent}
        exec(compile(ast.Module(body=functions, type_ignores=[]), "start_routine", "exec"), namespace)
        self.start = namespace["async_start_routine_service"]

    async def test_it_starts_the_routine_for_each_child(self):
        await self.start(None, SimpleNamespace(data={"routine_id": 4, "user_id": [2, 3]}))
        self.assertEqual(self.client.calls, [(4, 2), (4, 3)])
        self.assertEqual(self.coordinator.refreshed, 1)

    async def test_without_a_child_the_routine_starts_for_the_account(self):
        await self.start(None, SimpleNamespace(data={"routine_id": 4}))
        self.assertEqual(self.client.calls, [(4, None)])

    async def test_a_non_parent_is_refused_and_nothing_starts(self):
        self.denied = True
        with self.assertRaises(Failure):
            await self.start(None, SimpleNamespace(data={"routine_id": 4}))
        self.assertEqual(self.client.calls, [])

    async def test_the_server_refusal_reaches_the_automation(self):
        async def refuse(routine_id, user_id=None):
            raise RuntimeError("routine fermée")
        self.client.async_start_routine = refuse
        with self.assertRaises(Failure):
            await self.start(None, SimpleNamespace(data={"routine_id": 4, "user_id": [2]}))
        self.assertEqual(self.coordinator.refreshed, 1)


if __name__ == "__main__":
    unittest.main()
