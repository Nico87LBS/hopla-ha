"""Les blueprints du téléphone : boutons Fait et Plus tard du rappel, tâches du jour du matin, sans Home Assistant."""
import re
import unittest
from pathlib import Path

DOSSIER = Path(__file__).resolve().parents[1] / "custom_components/hopla/blueprints/automation/hopla"
RAPPEL = (DOSSIER / "task_reminder.yaml").read_text(encoding="utf-8")
MATIN = (DOSSIER / "morning_briefing.yaml").read_text(encoding="utf-8")


def champs(texte):
    declares = set(re.findall(r"^    (\w+):\n      name:", texte, re.M))
    utilises = set(re.findall(r"!input (\w+)", texte))
    return declares, utilises


class RappelBoutonsTests(unittest.TestCase):
    def test_chaque_champ_est_declare_et_utilise(self):
        declares, utilises = champs(RAPPEL)
        self.assertEqual(utilises - declares, set())
        self.assertEqual(declares - utilises, set())

    def test_les_boutons_sont_reserves_a_la_personne_et_a_la_tache(self):
        self.assertIn('done_id: "HOPLA_DONE_{{ member_id }}_{{ trigger.event.data.task_id }}"', RAPPEL)
        self.assertIn('later_id: "HOPLA_LATER_{{ member_id }}_{{ trigger.event.data.task_id }}"', RAPPEL)

    def test_fait_termine_la_tache_au_nom_de_la_personne(self):
        self.assertRegex(RAPPEL, r"action: hopla\.complete_task\n\s+data:\n\s+task_id: .*\n\s+completed_by: \"\{\{ member_id")

    def test_la_notification_disparait_quand_la_tache_est_faite_ailleurs(self):
        self.assertIn("event_type: hopla_task_completed", RAPPEL)
        self.assertIn("message: clear_notification", RAPPEL)

    def test_plus_tard_revient_trois_fois_au_plus(self):
        self.assertRegex(RAPPEL, r"repeat:\n\s+count: 3")
        self.assertIn("timeout: !input snooze", RAPPEL)

    def test_plusieurs_rappels_peuvent_attendre_en_meme_temps(self):
        self.assertRegex(RAPPEL, r"\nmode: parallel\nmax: 50\n")

    def test_les_autres_actions_partent_avant_l_attente(self):
        self.assertLess(RAPPEL.index("default: !input extra_actions"), RAPPEL.index("repeat:"))

    def test_sans_les_boutons_la_notification_reste_simple(self):
        self.assertIn("notify_service | trim != '' and not done_buttons", RAPPEL)


class TachesDuMatinTests(unittest.TestCase):
    def test_chaque_champ_est_declare_et_utilise(self):
        declares, utilises = champs(MATIN)
        self.assertEqual(utilises - declares, set())
        self.assertEqual(declares - utilises, set())

    def test_part_a_l_evenement_du_briefing_seulement_s_il_y_a_des_taches(self):
        self.assertIn("event_type: hopla_daily_briefing", MATIN)
        self.assertIn("count | int(0) > 0", MATIN)

    def test_pointe_vers_son_propre_fichier(self):
        self.assertIn("custom_components/hopla/blueprints/automation/hopla/morning_briefing.yaml", MATIN)


class PageAuClicTests(unittest.TestCase):
    NOTIFIENT = ("task_reminder", "morning_briefing", "approval_notification", "live_lost", "celebration")

    def test_chaque_notification_ouvre_la_page_choisie(self):
        for nom in self.NOTIFIENT:
            with self.subTest(nom):
                texte = (DOSSIER / f"{nom}.yaml").read_text(encoding="utf-8")
                declares, _ = champs(texte)
                self.assertIn("click_url", declares)
                # Une notification affichée a un titre ; celle qui efface n'en a pas.
                affichees = len(re.findall(r"^ +title: .*\n +message:", texte, re.M))
                self.assertGreater(affichees, 0)
                self.assertEqual(texte.count("clickAction: !input click_url"), affichees)
                self.assertEqual(texte.count(" url: !input click_url"), affichees)


if __name__ == "__main__":
    unittest.main()
