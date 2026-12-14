"""Le blueprint « flux direct perdu » et le capteur qu'il surveille, sans Home Assistant ni PyYAML."""
import json
import re
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
BLUEPRINT = (RACINE / "blueprints/automation/hopla/live_lost.yaml").read_text(encoding="utf-8")
COMPOSANT = RACINE / "custom_components/hopla"


class BlueprintFluxPerduTests(unittest.TestCase):
    def test_chaque_champ_utilise_est_declare(self):
        declares = set(re.findall(r"^    (\w+):\n      name:", BLUEPRINT, re.M))
        utilises = set(re.findall(r"!input (\w+)", BLUEPRINT))
        self.assertTrue(utilises)
        self.assertEqual(utilises - declares, set())
        # Un champ déclaré mais jamais lu serait sans effet pour l'utilisateur.
        self.assertEqual(declares - utilises, set())

    def test_previent_apres_la_duree_choisie_puis_au_retour(self):
        self.assertRegex(BLUEPRINT, r'to: "off"\n    for: !input delay\n    id: lost')
        self.assertRegex(BLUEPRINT, r'from: "off"\n    to: "on"\n    id: back')

    def test_le_retour_ne_previent_qu_apres_une_coupure_deja_annoncee(self):
        self.assertIn("trigger.from_state.last_changed", BLUEPRINT)
        self.assertIn(">= (delay_seconds | int(0))", BLUEPRINT)

    def test_la_duree_par_defaut_est_d_une_minute(self):
        self.assertRegex(BLUEPRINT, r"default:\n        hours: 0\n        minutes: 1\n        seconds: 0")


class CapteurFluxDirectTests(unittest.TestCase):
    def test_le_capteur_est_traduit_en_francais_et_en_anglais(self):
        for fichier, nom in (("strings.json", "Live updates"), ("translations/en.json", "Live updates"),
                             ("translations/fr.json", "Flux direct")):
            data = json.loads((COMPOSANT / fichier).read_text(encoding="utf-8"))
            self.assertEqual(data["entity"]["binary_sensor"]["live_stream"]["name"], nom, fichier)

    def test_le_capteur_suit_l_etat_du_flux_et_n_est_jamais_indisponible(self):
        source = (COMPOSANT / "binary_sensor.py").read_text(encoding="utf-8")
        self.assertIn('getattr(self.coordinator, "live_connected", False)', source)
        self.assertRegex(source, r"def available\(self\) -> bool:\n(?:.*\n)*?\s+return True")

    def test_un_changement_du_flux_reecrit_l_etat_du_capteur(self):
        source = (COMPOSANT / "__init__.py").read_text(encoding="utf-8")
        self.assertRegex(source, r"coordinator\.live_connected = connected\n\s+refresh_interval\(\)\n(?:\s+#.*\n)?\s+coordinator\.async_update_listeners\(\)")


if __name__ == "__main__":
    unittest.main()
