"""The Apprendre settings of a task (games to tick it, theme, récré minutes)."""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1] / "custom_components/hopla"
spec = importlib.util.spec_from_file_location("model", ROOT / "model.py")
model = importlib.util.module_from_spec(spec)
spec.loader.exec_module(model)


class TaskLearnTests(unittest.TestCase):
    def test_a_task_reads_its_apprendre_settings(self):
        task = model.HoplaTask.from_json({"id": 1, "name": "Ranger", "learnGames": 3,
                                          "learnTheme": "chambre", "recreMinutes": 5})
        self.assertEqual((task.learn_games, task.learn_theme, task.recre_minutes), (3, "chambre", 5))

    def test_a_plain_task_has_none(self):
        task = model.HoplaTask.from_json({"id": 2, "name": "Ranger", "learnTheme": ""})
        self.assertEqual((task.learn_games, task.learn_theme, task.recre_minutes), (None, None, None))


if __name__ == "__main__":
    unittest.main()
