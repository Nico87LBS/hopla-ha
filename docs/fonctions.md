# Ce que Hopla fait, et où le retrouver dans Home Assistant

Cette page met face à face les fonctions de Hopla et ce que l'intégration en
montre ou permet de faire. Elle sert à voir d'un coup d'œil ce qui est couvert, et
ce qui reste volontairement dans Hopla.

| Fonction de Hopla | Dans Home Assistant | Page |
| --- | --- | --- |
| Tâches (liste, créneaux, échéances, assignation) | Listes de tâches, capteur par tâche, calendrier des échéances, cartes, actions `complete_task`, `create_task`, `update_task`, `delete_task`, `skip_task`, `postpone_task`, `undo_task` | [entites.md](entites.md), [services.md](services.md) |
| Validation par un parent (tâches, créneaux, hops d'un enfant) | Actions `approve_task`, `reject_task`, `catch_up_slot`, `validate_missed` (tâche manquée, 7 jours), `validate_points` ; événements ; blueprint « Demandes à valider » | [services.md](services.md), [blueprints.md](blueprints.md) |
| Routines et moments | Rappels (`hopla_routine_reminder`), action `start_routine`, état du jour dans la carte | [evenements.md](evenements.md) |
| Projets | Avancement dans la carte famille | [cartes.md](cartes.md) |
| Agenda de la famille (école, vacances, jours fériés, activités, calendriers suivis) | Capteurs « Jour d'école » et « Jour de congé », calendrier « Agenda de la famille » | [entites.md](entites.md) |
| Points, bonus et pénalités, historique | Capteur de points par personne, `adjust_points`, `get_points_history`, journal dans la carte | [entites.md](entites.md), [services.md](services.md) |
| Récompenses et demandes | Capteur des récompenses, `redeem_reward`, `approve_reward`, `reject_reward`, événements | [services.md](services.md) |
| Rangs, quêtes, séries, défis, bonus chrono, période bonus, tâche surprise | Attributs, événements (`hopla_rank_up`, `hopla_quest_completed`…), `start_chrono`, `stop_chrono`, `submit_challenge_result` ; blueprint « Félicitations » | [evenements.md](evenements.md), [blueprints.md](blueprints.md) |
| Apprendre (jeux et exercices) | Action `open_games` : le lien de jeu d'un enfant | [services.md](services.md) |
| Présence (« Pas là ») | Un interrupteur « À la maison » par personne | [entites.md](entites.md) |
| Fuseau horaire de la famille | Action `set_family_timezone`, tous les horaires suivent | [tablette.md](tablette.md) |
| Rôles et mode parent | Parents choisis, code parent, comptes de la famille reliés aux personnes | [reglages.md](reglages.md), [tablette.md](tablette.md) |
| Temps réel | Flux direct (capteur de connexion) | [evenements.md](evenements.md) |

## Ce qui reste dans Hopla

Ces fonctions se font dans Hopla (Gérer), pas depuis Home Assistant, parce
qu'elles se règlent rarement et demandent un vrai formulaire : création des
routines, quêtes, défis et projets ; choix des rangs et des règles des jeux ;
paquets et niveaux d'Apprendre (progrès, tests de placement, signalements) ;
sauvegardes et restauration ; comptes, mots de passe et double authentification.

## Familles avec et sans enfants

- **Sans enfants** : rien n'est obligatoire. Les points, tâches, récompenses et
  rappels marchent pour les adultes, et le blueprint « Félicitations » aussi.
  Aucun signalement « aucun parent » ne s'affiche.
- **Avec enfants** : choisis les parents et le code parent (voir
  [tablette.md](tablette.md)), puis relie chaque personne à son compte (voir
  [reglages.md](reglages.md)) pour que son téléphone agisse pour elle.
