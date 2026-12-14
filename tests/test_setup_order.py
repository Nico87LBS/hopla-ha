"""L'entrée doit pouvoir démarrer : le premier rafraîchissement n'appelle que des fonctions déjà définies.

Régression 0.52.0 : `refresh_interval` était définie après `async_config_entry_first_refresh()`
alors que la mise à jour des tâches l'appelait, d'où « cannot access free variable
'refresh_interval' where it is not associated with a value in enclosing scope ».
Sans installation de Home Assistant, on le vérifie sur le code source.
"""
import ast
from pathlib import Path
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "custom_components/hopla/__init__.py"


class SetupOrderTests(unittest.TestCase):
    def test_nothing_used_by_the_first_refresh_is_defined_after_it(self):
        tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
        setup = next(node for node in ast.walk(tree)
                     if isinstance(node, ast.AsyncFunctionDef) and node.name == "async_setup_entry")
        first_refresh = next(node.lineno for node in ast.walk(setup)
                             if isinstance(node, ast.Attribute) and node.attr == "async_config_entry_first_refresh")
        nested = [node for node in setup.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
        before = [node for node in nested if node.lineno < first_refresh]
        after = {node.name for node in nested if node.lineno > first_refresh}
        self.assertTrue(before, "async_update_tasks doit être définie avant le premier rafraîchissement")
        for function in before:
            used = {node.id for node in ast.walk(function) if isinstance(node, ast.Name)}
            self.assertFalse(used & after,
                             f"{function.name} utilise {sorted(used & after)}, définie(s) après le premier rafraîchissement")


if __name__ == "__main__":
    unittest.main()
