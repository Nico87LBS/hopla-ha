"""A task that waits for lack of available people is hidden, whoever is away."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest

SPEC = importlib.util.spec_from_file_location(
    "presence", Path(__file__).parent.parent / "custom_components" / "hopla" / "presence.py")
presence = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(presence)


class WaitingTest(unittest.TestCase):
    def test_waiting_task_is_hidden(self):
        task = SimpleNamespace(members_now=[4, 5, 6], waiting=True)
        self.assertTrue(presence.waits_for_absent(task, set()))

    def test_without_waiting_keeps_old_rule(self):
        task = SimpleNamespace(members_now=[4, 5, 6], waiting=False)
        self.assertFalse(presence.waits_for_absent(task, {5, 6}))
        self.assertTrue(presence.waits_for_absent(task, {4, 5, 6}))


if __name__ == "__main__":
    unittest.main()
