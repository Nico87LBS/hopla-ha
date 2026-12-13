"""The large todo attributes stay out of the recorder (16384-byte limit)."""
import ast
from pathlib import Path
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "custom_components/hopla/todo.py"


class TodoUnrecordedTests(unittest.TestCase):
    def test_large_attributes_are_unrecorded_and_the_small_ones_are_not(self):
        tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
        base = next(n for n in tree.body if getattr(n, "name", None) == "HoplaTodoListBase")
        value = next(n.value for n in base.body
                     if isinstance(n, ast.Assign) and n.targets[0].id == "_unrecorded_attributes")
        names = {c.value for c in ast.walk(value) if isinstance(c, ast.Constant)}
        self.assertEqual(names, {"family_members", "tasks", "anyone_tasks", "completed_tasks"})
