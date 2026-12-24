# Entités

Ce que l'intégration crée dans Home Assistant, avec tous les attributs lisibles
dans les automatisations et les modèles (`state_attr(...)`).

Les noms d'entités ci-dessous sont ceux d'un Home Assistant en français : Home
Assistant les fabrique dans sa langue au moment de l'installation. Tu peux les
renommer ensuite ; les cartes Hopla retrouvent leurs capteurs sans dépendre du nom.
Pour connaître l'identifiant exact de chacune : **Outils de développement** →
**États**, filtre « hopla ».

## Les entités

| Entité | État | À quoi elle sert |
| --- | --- | --- |
| `todo.hopla_toutes_les_taches` | Nombre de tâches à faire | Liste de toutes les tâches : on peut y créer, modifier, terminer et supprimer des tâches. Les tâches terminées aujourd'hui y restent visibles, en lecture seule |
| `todo.hopla_taches_de_elena` | Idem | Une liste par membre, si l'option est cochée |
| `calendar.hopla_echeances` | Calendrier | Les échéances à venir, récurrences comprises |
| `calendar.hopla_historique` | Calendrier | Les tâches faites, à leur date |
| `sensor.<nom de la tâche>` | Nom de la tâche | Un capteur par tâche (détails plus bas) |
| `sensor.hopla_points_elena` | Points encore disponibles | Un capteur par membre, avec son rang, sa série et ses quêtes |
| `sensor.hopla_validations_en_attente` | Nombre de tâches à valider | Ce qui attend un parent |
| `sensor.hopla_recompenses` | Nombre de récompenses actives | Les récompenses et les demandes en attente |
| `sensor.hopla_bonus_et_penalites` | Nombre de préréglages | Les bonus et pénalités tout prêts, et les derniers mouvements de points |
| `sensor.hopla_jeux_du_jour` | Nom de la tâche surprise du jour | La période bonus en cours et les défis |
| `binary_sensor.hopla_mode_parent` | Allumé si le mode parent est ouvert | La sécurité de la tablette (voir plus bas) |
| `binary_sensor.hopla_flux_direct` | Allumé si Home Assistant reçoit les changements de Hopla en direct | Éteint, Home Assistant ne relit Hopla que toutes les 5 minutes (voir « Flux direct » plus bas) |
| `switch.hopla_elena_a_la_maison` | Allumé si l'enfant est à la maison | Un interrupteur par enfant. Éteint, ses tâches sont en pause (voir « Enfant pas là » plus bas) |

## Appareils

L'intégration crée **un appareil par personne de la famille** (« Elena », « Anna »…,
modèle « Enfant » ou « Parent ») et un appareil « Hopla » pour la famille entière.
Chaque personne porte ses entités : son capteur de points, son interrupteur « À la
maison » et sa liste de tâches (si l'option est cochée). On peut donc ranger la
tablette d'Elena dans une pièce, ou cibler « tout ce qui concerne Anna » dans une
automatisation.

- Une personne ajoutée dans Hopla reçoit son appareil toute seule, à la lecture suivante.
- Une personne retirée ou désactivée dans Hopla voit son appareil disparaître ; tu peux
  aussi le supprimer à la main (**Supprimer l'appareil**), ce que Home Assistant refuse
  tant que la personne est active.
- Les capteurs de tâches sont sur l'appareil « Hopla Chores ».

## Réparations

Si le serveur compte des **enfants** mais qu'aucun **parent** n'est choisi dans les
options, Home Assistant affiche dans **Paramètres › Réparations** : « N'importe qui
peut valider et dépenser des points ». Choisis les parents (et un code pour la
tablette) et l'avertissement disparaît. Une famille **sans enfant** n'en reçoit jamais.

## Agenda de la famille

L'agenda de Hopla (Gérer › Agenda : jours d'école, vacances, jours fériés,
activités, calendriers suivis) arrive dans Home Assistant :

| Entité | Contenu |
| --- | --- |
| `binary_sensor.hopla_school_day` (« Jour d'école ») | Allumé quand aujourd'hui est un jour d'école de la famille. Attribut `tomorrow_school_day` |
| `binary_sensor.hopla_day_off` (« Jour de congé ») | Allumé pendant les vacances ou un jour férié. Attributs `holiday` (nom des vacances), `public_holiday` (nom du jour férié) et `tomorrow_day_off` |
| `calendar.hopla_family_agenda` (« Agenda de la famille ») | Les événements de la famille (avec les personnes concernées), les vacances et les jours fériés ; jusqu'à treize semaines à la fois |

Ces entités sont **indisponibles** si le serveur Hopla n'a pas d'agenda. Elles
suivent le fuseau horaire de la famille.

Exemple : n'ouvrir le volet de la chambre qu'un jour d'école :

```yaml
conditions:
  - condition: state
    entity_id: binary_sensor.hopla_school_day
    state: "on"
```

## Capteur de points d'un membre

`sensor.hopla_points_elena` : l'état est le nombre de points qu'Elena peut encore
dépenser.

| Attribut | Contenu |
| --- | --- |
| `hopla_member_id`, `display_name`, `username`, `role` | Qui est ce membre |
| `total_points` | Points gagnés depuis le début, moins les pénalités (c'est ce qui fixe le rang) |
| `points_redeemed` | Points dépensés en récompenses |
| `rank`, `rank_level` | Rang actuel, par exemple `Petit bondisseur`, `2` |
| `rank_image`, `next_rank_image` | Badge dessiné du rang actuel et du suivant (`hopla-1` à `hopla-7`), vide si le rang n'en a pas. La carte famille l'affiche. Les rangs n'ont plus d'emoji |
| `rank_points`, `next_rank`, `next_rank_image`, `next_rank_points` | Points du rang actuel, et rang suivant avec les points qu'il demande (vide au dernier rang) |
| `rank_stars` | Étoiles de prestige ⭐ : une de plus à chaque tour complet des rangs |
| `badges` | Les badges de la personne : `obtained`, `total`, `new_count` (pas encore vus dans Hopla), `codes` (tous ses badges) et `best` (la meilleure médaille de chaque série, `code`, `icon`, `color`, `metric`, `threshold`) et `recent` (les trois derniers : `code`, `icon`, `color`, `metric` et `threshold` pour un badge de Hopla ou `name` pour un badge de parent, `awarded_at`, `is_new`) |
| `recre` | Le temps de récré de la personne : `bank` (temps de jeu libre qui lui reste, en secondes, venu des récompenses et des tâches faites), `on` (la récré d'Apprendre est active), `task_minutes` (minutes donnés par une tâche faite) et `task_cap` (le plus de minutes par jour que donnent les tâches). La carte famille montre « Récré : 12 min » sous les badges quand il reste du temps |
| `word_challenges` | Nombre de défis croisés (un mot de pendu préparé par une autre personne) que la personne n'a pas encore relevés. La carte famille l'affiche avec `show_goals` : « 2 défis à relever ». Vide avec un Hopla plus ancien que 1.280.0 |
| `pending_word_challenges` | Sur le capteur des jeux : le nombre de mots de défis qui attendent la validation d'un parent. La carte le montre aux parents (« 1 mot de défi à valider »), la validation se fait dans Apprendre sur le web |
| `garden` | Le jardin du lapin de la semaine, commun à la famille : `plants` (une par tâche faite, 24 au plus : `kind` carotte, tournesol, tulipe ou arbre, `grown` pour une plante poussée), `tasks` (tâches faites), `games` (parties d'Apprendre qui les arrosent), `grown` et `kinds` (les sortes ouvertes, une de plus toutes les 3 parties). La carte famille le montre sous l'objectif commun avec `show_goals`. Vide avec un Hopla plus ancien que 1.279.0 |
| `rank_round_points`, `next_star_points` | Points gagnés dans le tour en cours, et points du tour qui donnent l'étoile suivante |
| `streak`, `best_streak`, `streak_done_today`, `streak_jokers` | Série : jours d'affilée avec au moins une tâche faite, record, si aujourd'hui compte déjà, et jokers gardés (un jour manqué en consomme un au lieu de casser la série) |
| `routine_streaks` | Série par routine : liste de `{routine_id, name, current, best, done_today, jokers}`, la plus longue d'abord (les jours où la routine ne passe pas ne comptent pas) ; la carte l'affiche dans le détail du rang |
| `rank_perk`, `next_rank_perk` | Privilège écrit par les parents pour le rang atteint et pour le suivant (vides si aucun) ; c'est le parent qui l'accorde |
| `quests` | Quêtes en cours : `name`, `progress`, `target`, `reward`, `done`, `period` (`week` ou `month`), `ends_at` |
| `away` | `true` si l'enfant n'est pas là : ses tâches sont en pause |
| `recent_completions` | Tâches faites ces deux derniers jours : `task_id`, `name`, `points`, `completed_at` |
| `entity_picture` | Photo de profil Hopla |

## Capteur d'une tâche

L'état est le nom de la tâche.

| Attribut | Contenu |
| --- | --- |
| `task_id`, `description`, `labels`, `is_active` | La tâche |
| `points` | Points qu'elle rapporte |
| `next_due_date` | Prochaine échéance |
| `frequency_type`, `frequency`, `interval_type` | Récurrence ; `interval_type` vaut `hours`, `days`, `weeks`, `months` ou `years` |
| `assigned_to`, `assigned_to_user_id`, `assignee_ids` | À qui elle revient, et qui peut la faire |
| `copy_group` | Groupe des copies de la tâche (une par enfant pour « Chacun la sienne »), vide pour une tâche seule. Les cartes regroupent les copies d'un même groupe, plus celles qui portent le même nom. Exemple : `copy_group: 3f2a9c1e-77b0-4d0e-9a55-0c1d2e3f4a5b` |
| `learn_games` | Nombre de parties d'Apprendre qui cochent la tâche (« Tâche Apprendre » dans l'éditeur de Hopla), vide pour une tâche ordinaire. La tâche se coche depuis Hopla, avec le bouton « Jouer » de sa fiche. Exemple : `learn_games: 3` |
| `learn_theme` | Thème des mots de la tâche (« Thème des mots » dans l'éditeur de Hopla) : les jeux « Jouer avec mes mots » de la tâche ne reprennent que les mots des paquets qui en parlent. Vide sans thème. Exemple : `learn_theme: chambre` |
| `recre_minutes` | Minutes de récré que donne la tâche faite, vide quand elle suit le réglage de la personne (1 minute par défaut). Exemple : `recre_minutes: 5` |
| `today_state` | Décision du serveur pour cette copie aujourd'hui, la même que dans Hopla : `visible`, `in_routine` (étape à faire maintenant, cochée dans le bloc de sa routine), `held` (étape qui attend son tour dans une routine : les cartes la cachent) ou `away` (elle attend le retour de ses personnes). Vide avec un Hopla plus ancien que 1.247. Exemple : `today_state: held` |
| `today_reason` | Raison de la décision, pour comprendre pourquoi une tâche ne se montre pas : `routine_turn`, `away`, `not_enough`, `slot_over`, `other_slot`, `routine_skipped`, `later`, `routine_closed`, `step_now`. Exemple : `today_reason: routine_turn` |
| `status`, `pending_approval` | État, et `true` si elle attend la validation d'un parent |

## Capteurs de la famille

| Capteur | Attribut | Contenu |
| --- | --- | --- |
| `sensor.hopla_validations_en_attente` | `tasks` | Chaque tâche à valider : `task_id`, `task_name`, `points`, `completed_by`, `completed_by_name` |
| `sensor.hopla_recompenses` | `rewards` | Chaque récompense : `id`, `name`, `points_cost`, `description`, et sa limite (`quota_count`, `quota_period`, `quota_used`, `quota_resets_at`) |
| | `requests` | Demandes en attente : `redemption_id`, `reward_name`, `points_cost`, `user_id`, `user_name`, `requested_at` |
| `sensor.hopla_bonus_et_penalites` | `points_presets` | Préréglages : `id`, `name`, `points` (négatif pour une pénalité) |
| | `recent` | Derniers mouvements de points : `user_name`, `action`, `points`, `delta`, `reason`, `created_at` |
| `sensor.hopla_jeux_du_jour` | `surprise` | Tâche surprise du jour : `task_id`, `task_name`, `points` en plus, et `task_ids`, les copies de la tâche (son groupe, une par enfant), qui rapportent toutes le bonus |
| | `bonus_period` | Période bonus en cours : `name`, `multiplier`, `starts_at`, `ends_at` |
| | `streak_every`, `streak_bonus` | Le bonus de série : tous les combien de jours, et combien de points |
| | `challenges` | Défis en cours : `name`, `shared` (défi en famille), `members`, `progress` par membre, `total`, `target`, `reward`, `reward_text`, `done`, `winners`, `ends_at` |
| | `rated_challenges` | Défis notés en cours : `id`, `name`, `kind` (`levels` ou `value`), `unit`, `ends_at`, `levels` (`key`, `name`, `color`, `position`) et `members` : `id`, `state` (`todo`, `pending` quand un résultat attend un parent, `done` objectif atteint), `best` (position du niveau atteint, ou meilleur nombre), `result_id` et `result_text` du résultat en attente |
| | `routines` | Routines (tâches à faire dans l'ordre) : `id`, `name`, `bonus`, `task_ids` (toutes les tâches de la routine, copies de chaque enfant comprises), `step_slots` (pour les étapes qui visent un seul moment d'une tâche : identifiant de la tâche → moment ; une routine du soir ne retient que le moment du soir : les autres moments à faire, comme Midi à venir ou celui du matin, restent dans la liste) et `members`, où en est chaque enfant aujourd'hui : `user_id`, `current` (la tâche de l'étape à faire, ou rien), `step`, `done`, `total`, `finished`, et `steps` (les étapes de sa course du jour : `step_id`, `chore_id`, `slot_id`, `name`, `position`, `missed`, `done_by` (qui a fait une tâche « Premier arrivé » à sa place), `status` : `pending`, `completed` ou `not_applicable`). Les cartes ne montrent que l'étape à faire ; une étape `not_applicable` (par exemple un moment à 7 h 45 dans une routine qui finit à 7 h 40) n'est pas retenue : sa tâche reste dans la liste comme une tâche ordinaire |
| | `family_currency` | Ce que la famille gagne, choisi dans Hopla : `hops`, `points`, `stars`, `carrots`, `coins` ou `tokens`. Les cartes l'utilisent dans tous leurs textes |
| | `tribe` | L'objectif de la tribu en cours (vide tant qu'il n'est pas réglé) : `kind` (`points` ou `tasks`), `period` (`week` ou `month`), `starts_at`, `ends_at`, `value`, `next_target` et `tiers` (`target`, `reward`, `reached`, `reached_at`) |
| | `household` | `family` (avec des enfants) ou `adults` (adultes seulement), réglé dans Hopla ; les cartes adaptent leurs mots |

Les jeux se règlent dans Hopla, menu Gérer : Missions (quêtes, défis, périodes
bonus) et Rangs et règles (rangs, séries, tâche surprise).

## Autres entités

| Entité | État | À quoi elle sert |
| --- | --- | --- |
| `sensor.hopla_taches_du_jour_sans_heure` | Nombre de tâches | Les tâches du jour (et en retard) sans aucune heure : celles du briefing du matin. Voir [evenements.md](evenements.md#hopla_daily_briefing-le-briefing-du-matin) |
| `update.hopla_update` | Mise à jour disponible ou non | Créée par HACS : version installée et dernière version. Voir [installation.md](installation.md#mettre-à-jour) |

### Capteur « Tâches du jour sans heure »

Son état est le nombre de tâches. Ses attributs ont la même forme que
l'événement `hopla_daily_briefing`, avec le même choix de personnes (réglage
« Tâches du briefing : de qui ? »).

| Attribut | Contenu |
| --- | --- |
| `tasks` | Chaque tâche : `task_id`, `name`, `points`, `member_ids`, `member_names`, `late` (échéance d'un jour passé) |
| `members` | Par personne : `user_id`, `name`, `tasks` (les noms) et `count` |
| `unassigned` | Les noms des tâches attribuées à personne |

Il se met à jour avec Hopla toute la journée : pratique pour choisir ton heure
dans une automatisation (un horaire différent le week-end, par exemple).

## Exemples de modèles

Points disponibles d'Elena :

```yaml
{{ states('sensor.hopla_points_elena') }}
```

Son rang et le prochain :

```yaml
{{ state_attr('sensor.hopla_points_elena', 'rank') }}
→ prochain : {{ state_attr('sensor.hopla_points_elena', 'next_rank') }}
  dans {{ state_attr('sensor.hopla_points_elena', 'next_rank_points')
          - state_attr('sensor.hopla_points_elena', 'total_points') }} points
```

Nombre de tâches qui attendent un parent :

```yaml
{{ states('sensor.hopla_validations_en_attente') | int(0) }}
```

Noms des récompenses qu'Anna peut s'offrir tout de suite :

```yaml
{% set pts = states('sensor.hopla_points_anna') | int(0) %}
{{ state_attr('sensor.hopla_recompenses', 'rewards')
   | selectattr('points_cost', 'le', pts) | map(attribute='name') | list }}
```

La tâche surprise du jour :

```yaml
{{ (state_attr('sensor.hopla_jeux_du_jour', 'surprise') or {}).get('task_name', 'aucune') }}
```

Une carte « entités » standard avec le podium en texte :

```yaml
type: entities
title: Points
entities:
  - sensor.hopla_points_elena
  - sensor.hopla_points_anna
```

---

## Enfant pas là (garde partagée)

Quand l'interrupteur `switch.hopla_<enfant>_a_la_maison` est éteint, les tâches
de l'enfant sont en pause :

- elles disparaissent des listes, des cartes, du calendrier et des rappels ; une
  tâche « Premier arrivé » reste tant qu'un autre enfant est là, ou, si son
  réglage « Elle est due quand… » (au moins N personnes disponibles) est fixé
  dans Hopla, tant qu'il y a assez de personnes disponibles, en comptant ensemble
  les « Pas là » et les activités de l'agenda (champ `waiting` de l'API) ; c'est Hopla qui décide, l'intégration lit `today_state` ;
- elles ne passent pas en retard : à son retour, celles qui tombaient pendant
  l'absence sont à faire le jour même ;
- un jour d'absence ne casse pas sa série (et ne la fait pas avancer) ;
- ses quêtes de la semaine et du mois baissent au prorata des jours d'absence,
  et ne sont tirées qu'à son retour ;
- la tâche surprise est tirée parmi les tâches des enfants présents ;
- ce qu'elle a fait avant de partir peut toujours être validé.

La carte famille montre sa tête en gris avec une petite valise. Dans Hopla, le
même bouton existe sur la page Famille (« À la maison » / « Pas là »).

Pour le piloter avec un agenda, importe le blueprint
[`custody_calendar.yaml`](../custom_components/hopla/blueprints/automation/hopla/custody_calendar.yaml) :
les enfants sont à la maison pendant les événements dont le titre contient un
mot (« filles » par défaut).


---

## Qui décide si une copie se montre

Hopla (version 1.247 ou plus) décide une seule fois, pour chaque copie de tâche, si elle se montre aujourd'hui, si c'est l'étape à faire de sa routine, si elle attend son tour ou si elle attend le retour de ses personnes. L'intégration et les cartes lisent cette décision (`today_state`, `today_reason` sur chaque capteur de tâche) et ne recalculent rien : la tablette et l'application web montrent donc toujours la même chose. Tant qu'une routine retient une étape, l'intégration relit les tâches chaque minute pour qu'elle revienne dès que son moment s'ouvre.

## Flux direct (`binary_sensor.hopla_flux_direct`)

Hopla prévient Home Assistant dès que quelque chose change (tâche cochée, routine
qui s'ouvre ou se termine…). Ce capteur dit si ce lien est établi :

| État | Sens |
| --- | --- |
| Allumé | Le lien est établi : la carte se met à jour tout de suite |
| Éteint | Le lien est coupé (Hopla redémarre, réseau ou proxy coupé, Hopla injoignable). Home Assistant relit Hopla toutes les 5 minutes en attendant, puis relit tout dès que le lien revient |

Il n'est jamais « indisponible » : un Hopla injoignable est justement un lien
éteint. Au démarrage de Home Assistant, il est éteint jusqu'à la connexion.

Pour être prévenu d'une coupure, utilise le blueprint « Hopla - flux direct perdu »
(voir [blueprints.md](blueprints.md)). Exemple d'automatisation écrite à la main :

```yaml
triggers:
  - trigger: state
    entity_id: binary_sensor.hopla_flux_direct
    to: "off"
    for: "00:01:00"
actions:
  - action: notify.mobile_app_telephone_de_nico
    data:
      title: "⚠️ Hopla : flux direct perdu"
      message: "La carte famille peut être en retard."
```
