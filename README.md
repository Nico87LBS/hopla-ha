<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="custom_components/hopla/brand/dark_logo@2x.png"/>
    <img src="custom_components/hopla/brand/logo@2x.png" alt="Hopla" width="320"/>
  </picture>
</p>

# Hopla pour Home Assistant

> **Dépôt de distribution HACS.** Ce dépôt GitHub est un miroir en lecture
> seule, mis à jour automatiquement depuis le dépôt de développement de Hopla.
> Il sert uniquement à installer et mettre à jour l'intégration avec HACS. Les
> pull requests et les contributions directes faites ici ne sont pas traitées,
> et toute modification directe serait écrasée par la copie suivante.

Intégration Home Assistant (HACS) pour Hopla :
listes de tâches, capteurs de points et de récompenses, validations, jeux et
cartes de tableau de bord. C'est elle qui envoie les notifications, le
serveur Hopla n'en envoie aucune.

## Installation

Il faut un serveur Hopla 1.29.0 ou plus et Home Assistant 2024.2 ou plus. Le
fonctionnement de Hopla lui-même (tâches, jeux, Apprendre, API) est décrit dans
sa propre documentation, fournie avec le serveur.

### Avec HACS

1. Ouvre HACS dans Home Assistant.
2. Menu « ⋮ » → **Dépôts personnalisés**.
3. Ajoute `https://github.com/Nico87LBS/hopla-ha`, catégorie **Intégration**.
4. Cherche « Hopla », installe-la, puis redémarre Home Assistant.

### Configuration

**Paramètres** → **Appareils et services** → **Ajouter une intégration** → **Hopla**.

- **Adresse du serveur Hopla** : par exemple `http://ton-serveur:2021`.
- **Jeton d'API** : à créer dans Hopla, Gérer › Avancé › Jetons d'accès, avec un
  compte de parent pour pouvoir valider et donner des bonus depuis la tablette.
- **Nombre de jours de tâches à venir** (7 par défaut, 0 pour toutes).
- **Liste « Toutes les tâches »** et **une liste par personne**.

Les options de l'intégration ajoutent la sécurité de la tablette (voir plus bas).

## Ce que l'intégration crée

Les noms d'entités ci-dessous sont ceux d'un Home Assistant en français : Home
Assistant les fabrique dans sa langue au moment de l'installation. Tu peux les
renommer ensuite ; les cartes Hopla retrouvent leurs capteurs sans dépendre du nom.

### Les entités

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
| `switch.hopla_elena_a_la_maison` | Allumé si l'enfant est à la maison | Un interrupteur par enfant. Éteint, ses tâches sont en pause (voir « Enfant pas là » plus bas) |

### Capteur de points d'un membre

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
| `rank_round_points`, `next_star_points` | Points gagnés dans le tour en cours, et points du tour qui donnent l'étoile suivante |
| `streak`, `best_streak`, `streak_done_today` | Série : jours d'affilée avec au moins une tâche faite, record, et si aujourd'hui compte déjà |
| `quests` | Quêtes en cours : `name`, `progress`, `target`, `reward`, `done`, `period` (`week` ou `month`), `ends_at` |
| `away` | `true` si l'enfant n'est pas là : ses tâches sont en pause |
| `recent_completions` | Tâches faites ces deux derniers jours : `task_id`, `name`, `points`, `completed_at` |
| `entity_picture` | Photo de profil Hopla |

### Capteur d'une tâche

L'état est le nom de la tâche.

| Attribut | Contenu |
| --- | --- |
| `task_id`, `description`, `labels`, `is_active` | La tâche |
| `points` | Points qu'elle rapporte |
| `next_due_date` | Prochaine échéance |
| `frequency_type`, `frequency`, `interval_type` | Récurrence ; `interval_type` vaut `hours`, `days`, `weeks`, `months` ou `years` |
| `assigned_to`, `assigned_to_user_id`, `assignee_ids` | À qui elle revient, et qui peut la faire |
| `status`, `pending_approval` | État, et `true` si elle attend la validation d'un parent |

### Capteurs de la famille

| Capteur | Attribut | Contenu |
| --- | --- | --- |
| `sensor.hopla_validations_en_attente` | `tasks` | Chaque tâche à valider : `task_id`, `task_name`, `points`, `completed_by`, `completed_by_name` |
| `sensor.hopla_recompenses` | `rewards` | Chaque récompense : `id`, `name`, `points_cost`, `description`, et sa limite (`quota_count`, `quota_period`, `quota_used`, `quota_resets_at`) |
| | `requests` | Demandes en attente : `redemption_id`, `reward_name`, `points_cost`, `user_id`, `user_name`, `requested_at` |
| `sensor.hopla_bonus_et_penalites` | `points_presets` | Préréglages : `id`, `name`, `points` (négatif pour une pénalité) |
| | `recent` | Derniers mouvements de points : `user_name`, `action`, `points`, `delta`, `reason`, `created_at` |
| `sensor.hopla_jeux_du_jour` | `surprise` | Tâche surprise du jour : `task_id`, `task_name`, `points` en plus, et `task_ids`, les copies de la tâche au même nom (une par enfant), qui rapportent toutes le bonus |
| | `bonus_period` | Période bonus en cours : `name`, `multiplier`, `starts_at`, `ends_at` |
| | `streak_every`, `streak_bonus` | Le bonus de série : tous les combien de jours, et combien de points |
| | `challenges` | Défis en cours : `name`, `shared` (défi en famille), `members`, `progress` par membre, `total`, `target`, `reward`, `reward_text`, `done`, `winners`, `ends_at` |
| | `rated_challenges` | Défis notés en cours : `id`, `name`, `kind` (`levels` ou `value`), `unit`, `ends_at`, `levels` (`key`, `name`, `color`, `position`) et `members` : `id`, `state` (`todo`, `pending` quand un résultat attend un parent, `done` objectif atteint), `best` (position du niveau atteint, ou meilleur nombre), `result_id` et `result_text` du résultat en attente |
| | `routines` | Routines (tâches à faire dans l'ordre) : `id`, `name`, `bonus`, `task_ids` (toutes les tâches de la routine, copies de chaque enfant comprises) et `members`, où en est chaque enfant aujourd'hui : `user_id`, `current` (la tâche de l'étape à faire, ou rien), `step`, `done`, `total`, `finished`. Les cartes ne montrent que l'étape à faire |
| | `family_currency` | Ce que la famille gagne, choisi dans Hopla : `hops`, `points`, `stars`, `carrots`, `coins` ou `tokens`. Les cartes l'utilisent dans tous leurs textes |

Les jeux se règlent dans Hopla, menu Gérer : Missions (quêtes, défis, périodes
bonus) et Rangs et règles (rangs, séries, tâche surprise).

## Enfant pas là (garde partagée)

Quand l'interrupteur `switch.hopla_<enfant>_a_la_maison` est éteint, les tâches
de l'enfant sont en pause :

- elles disparaissent des listes, des cartes, du calendrier et des rappels ; une
  tâche « Premier arrivé » reste tant qu'un autre enfant est là ;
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
[`custody_calendar.yaml`](blueprints/automation/hopla/custody_calendar.yaml) :
les enfants sont à la maison pendant les événements dont le titre contient un
mot (« filles » par défaut).

## Synchro en temps réel

L'intégration garde une connexion ouverte avec le flux d'événements de Hopla,
avec le même jeton d'API. Chaque changement fait dans Hopla (tâche créée,
terminée, validée ou modifiée, récompense, membre) arrive dans Home
Assistant en quelques secondes. Il n'y a pas d'intervalle à régler : tant que la
connexion tient, une mise à jour complète passe quand même toutes les 30 minutes
par sécurité, et toutes les 5 minutes quand elle est coupée. La connexion revient
toute seule, en attendant un peu plus après chaque échec (jusqu'à 5 minutes).

## Événements pour les automatisations

| Événement | Quand | Données |
| --- | --- | --- |
| `hopla_task_completed` | Une tâche est terminée, dans Hopla ou ici | `task_id`, `task_name`, `points`, `completed_by`, `completed_by_name` |
| `hopla_task_pending_approval` | Une tâche attend la validation d'un parent (une fois par créneau pour une tâche à créneaux) | `task_id`, `task_name`, `points`, `completed_by`, `completed_by_name`, et `slot`, `slot_name` pour un créneau |
| `hopla_task_approval_resolved` | Elle a été validée ou refusée, ici ou dans Hopla | `task_id`, `task_name`, et `slot` pour un créneau |
| `hopla_reward_requested` | Un enfant demande une récompense depuis la tablette | `redemption_id`, `reward_id`, `reward_name`, `points_cost`, `user_id`, `user_name` |
| `hopla_reward_request_resolved` | La demande a été validée ou refusée | `redemption_id`, `reward_name`, `user_id` |
| `hopla_points_changed` | Les points d'un membre bougent : tâche, tâche annulée, récompense, jeu (partie d'Apprendre, série, quête ou défi), bonus, pénalité ou remise à zéro | `user_id`, `user_name`, `action` (`task`, `undo`, `redeem`, `game`, `bonus`, `penalty` ou `reset`), `points`, `delta` (signé), `reason`, `created_by_name` |
| `hopla_surprise_task` | La tâche surprise du jour est tirée | `task_id`, `task_name`, `points`, `day` |
| `hopla_bonus_period_started` / `hopla_bonus_period_ended` | Une période bonus commence ou se termine | `name`, `multiplier`, `starts_at`, `ends_at` |
| `hopla_rank_up` | Un membre passe au rang suivant, ou gagne une étoile ⭐ et repart au premier rang | `user_id`, `user_name`, `name`, `icon`, `level`, `next_name`, `stars`, `new_star` |
| `hopla_quest_completed` | Un membre réussit une quête | `user_id`, `user_name`, `name`, `reward` |
| `hopla_challenge_won` | Un membre gagne un défi chacun pour soi | `user_id`, `user_name`, `name`, `reward`, `reward_text` |
| `hopla_challenge_result_pending` / `hopla_challenge_result_resolved` | Un enfant donne le résultat d'un défi noté et il attend un parent ; puis un parent le valide ou le refuse (dans Hopla, sur la carte ou depuis la notification) | `result_id`, `challenge_name`, `user_id`, `user_name`, `text` (le niveau ou le nombre) |
| `hopla_goal_reached` | La famille atteint un défi commun | `name`, `total`, `target`, `reward_text`, `member_names` |
| `hopla_task_reminder` | À chaque rappel réglé sur une tâche dans Hopla | voir ci-dessous |
| `hopla_chrono_started` | Un bonus chrono commence : un parent le lance, ou l'heure prévue d'une tâche qui a le sien arrive | `task_id`, `task_name`, `points` (en plus), `task_points`, `ends_at`, `minutes_left`, `launched` (lancé par un parent), `assigned_to_name`, `assignee_ids`, `assignee_names` |
| `hopla_chrono_ended` | Le temps d'un bonus chrono est écoulé sans que la tâche soit faite (rien si elle est faite ou si un parent l'arrête) | les mêmes, sans `minutes_left` |

### Rappels de tâches

Les rappels réglés sur une tâche dans Hopla (avant l'échéance, à l'échéance ou
après) deviennent un événement `hopla_task_reminder` au bon moment, avec
`task_id`, `task_name`, `due_date`, `reminder_at`, `offset_minutes` (négatif avant
l'échéance), `kind` (`before`, `due` ou `after`), `assigned_to`,
`assigned_to_name`, `assignee_ids`, `points`, `member_ids`, `member_names` et
`task_ids`. Une tâche « chacun la sienne » (une copie par enfant, même nom, même
heure) donne **un seul** rappel : `member_names` liste alors tous les prénoms et
`task_ids` toutes les copies. Terminer ou décaler la tâche annule ses rappels.

Un rappel se compte à partir d'une **référence** au choix, réglée dans Hopla :
l'heure du moment (ou l'échéance d'une tâche sans moment), l'**ouverture** du
moment, sa **fin** (ou l'heure limite d'une tâche) ou une **heure fixe** le jour
même. L'événement ajoute `ref` (`at`, `opens`, `closes` ou `clock`),
`ref_offset_minutes` (le décalage compté depuis cette référence), `slot_name` (le
moment) et `closes_at` (sa fin). `offset_minutes` et `kind` restent comptés depuis
l'échéance. L'ouverture et la fin ne sont connues que le jour du moment : un
rappel qui s'y réfère part ce jour-là, pas la veille. Pour un moment « toute la
journée », dont l'échéance est 23:59, une heure fixe est le moyen de prévenir à
17 h par exemple. Les rappels dont l'heure est passée pendant que Home
Assistant était arrêté ne sont pas envoyés après coup.

## Blueprints

Pour importer un blueprint : **Paramètres** → **Automatisations et scènes** →
**Blueprints** → **Importer un blueprint**, puis colle l'adresse GitHub du fichier.

- [`task_reminder.yaml`](blueprints/automation/hopla/task_reminder.yaml) : un
  rappel par personne. Choisis son capteur de points Hopla, puis un service de
  notification (son téléphone par exemple) et d'autres actions si tu veux, comme
  une annonce sur une enceinte.
- [`approval_notification.yaml`](blueprints/automation/hopla/approval_notification.yaml) :
  sur le téléphone d'un parent, une notification avec les boutons Valider et
  Refuser pour chaque tâche à valider, chaque demande de récompense et chaque
  résultat de défi donné par un enfant. Elle
  disparaît dès que la demande est traitée, où que ce soit.
- [`custody_calendar.yaml`](blueprints/automation/hopla/custody_calendar.yaml) :
  met les tâches des enfants en pause hors des événements d'un agenda (par
  exemple « filles » les jours de garde), voir « Enfant pas là ».

## Mises à jour

Chaque nouvelle version de l'intégration est publiée comme une *release* GitHub
de ce dépôt (étiquette `vX.Y.Z`, la même version que `manifest.json`).
HACS la voit et crée une entité de mise à jour, `update.hopla_update`. Home
Assistant l'affiche alors dans **Paramètres**, avec un badge, et on l'installe
d'une touche, puis on redémarre.

Pour être prévenu sur ton téléphone, une automatisation sur cette entité suffit :

```yaml
alias: Hopla - mise à jour disponible
triggers:
  - trigger: state
    entity_id: update.hopla_update
    to: "on"
actions:
  - action: notify.mobile_app_ton_telephone
    data:
      title: "Mise à jour de Hopla"
      message: >-
        La version {{ state_attr('update.hopla_update', 'latest_version') }} est disponible
        (installée : {{ state_attr('update.hopla_update', 'installed_version') }}).
```

L'icône et le logo de l'intégration (clair et sombre) sont fournis dans
`custom_components/hopla/brand/`.
Home Assistant les affiche à partir de la version 2026.3.

## Sécurité de la tablette

Pour une tablette que toute la famille utilise, crée dans Home Assistant un
utilisateur dédié qui n'est pas administrateur, par exemple « Tablette ». Puis,
dans les options de l'intégration Hopla :

- **Parents** : choisis les comptes Home Assistant des parents.
- **Code parent** : quatre chiffres. Seul un condensé du code est enregistré.

Ensuite :

- Tout le monde peut terminer des tâches et demander des récompenses.
- Valider ou refuser une tâche, créer, modifier, passer ou supprimer une tâche,
  et valider une demande de récompense sont réservés aux parents.
- Sur la tablette, le cadenas de la carte famille ouvre le mode parent avec le
  code parent, pour deux minutes. Il se referme tout seul, ou d'une touche.
- Une récompense échangée depuis la tablette devient une demande : les points ne
  sont dépensés qu'une fois qu'un parent l'a validée.
- Les bonus et pénalités sont réservés aux parents.
- Après cinq codes faux, il faut attendre cinq minutes.
- Les automatisations comptent comme des parents, puisque ce sont eux qui les
  écrivent.

Sans parent choisi, rien ne change : tout le monde garde tous les droits.

## Heure de la famille

Les cartes comptent les jours et affichent les heures à l'heure de la famille,
celle choisie dans Hopla, même sur un appareil réglé sur un autre fuseau. Si la
tablette est à l'heure d'ailleurs (en vacances, par exemple), la carte famille
propose de passer la famille à cette heure. Il faut un parent (ou le code
parent), et rien ne change tout seul. « Ignorer sur cette tablette » cache la
proposition tant que la tablette et la famille restent sur ces deux fuseaux.

## Services

| Service | Rôle | Réservé aux parents |
| --- | --- | --- |
| `hopla.complete_task` | Terminer une tâche, éventuellement pour un membre (`completed_by`). Une tâche à valider attend un parent, et la réponse contient `pending_approval: true` | |
| `hopla.complete_assigned_task` | Terminer une tâche pour son membre assigné | |
| `hopla.redeem_reward` | Échanger une récompense pour un membre (`user_id`). Venant d'un parent, c'est validé tout de suite ; sinon c'est une demande (`pending: true`) | |
| `hopla.approve_task` / `hopla.reject_task` | Valider ou refuser une tâche en attente. Pour une tâche à créneaux, `slot` (0 pour le premier) vise un seul créneau du jour ; sans `slot`, la validation couvre tous ceux en attente | ✓ |
| `hopla.catch_up_slot` | Cocher pour un enfant (`completed_by`) un créneau du jour (`slot`) : celui en cours, ou un créneau oublié jusqu'à minuit | ✓ |
| `hopla.approve_reward` / `hopla.reject_reward` | Valider ou refuser une demande de récompense (`redemption_id`) | ✓ |
| `hopla.submit_challenge_result` | Donner le résultat d'un membre (`user_id`) dans un défi noté en cours (`challenge_id`) : un niveau de l'échelle (`level_key`) ou un nombre (`value`). Un parent le valide ensuite. Une touche sur une tête sur la carte appelle ce service | |
| `hopla.approve_challenge_result` / `hopla.reject_challenge_result` | Valider ou refuser un résultat de défi en attente (`result_id`) | ✓ |
| `hopla.create_task`, `hopla.update_task`, `hopla.delete_task` | Créer, modifier, supprimer une tâche | ✓ |
| `hopla.skip_task`, `hopla.postpone_task` | Passer une tâche à sa prochaine occurrence | ✓ |
| `hopla.adjust_points` | Donner un bonus ou une pénalité à un membre (`user_id`), avec `points` (négatif pour une pénalité) ou un préréglage (`preset_id`), et une raison (`reason`) si tu veux. Une pénalité baisse les points gagnés, donc le rang et le podium, sans jamais faire passer le solde sous zéro | ✓ |
| `hopla.start_chrono` | Lancer un bonus chrono sur une tâche (`task_id`) : `points` en plus (5 par défaut) pour qui la fait, elle ou une de ses copies, dans les `minutes` qui viennent (15 par défaut), une fois par enfant. Le relancer remplace celui en cours. Répond `points` et `ends_at` | ✓ |
| `hopla.stop_chrono` | Arrêter avant l'heure le bonus chrono lancé sur une tâche (`task_id`) | ✓ |
| `hopla.get_points_history` | Lire l'historique des points d'un membre (`user_id`), du plus récent au plus ancien : `limit` lignes (20 par défaut), plus anciennes que la ligne `before` pour remonter. Répond `entries` et `more` | |
| `hopla.open_games` | Donner l'adresse des jeux Apprendre d'un membre (`user_id`), valable une fois et une minute, qui les ouvre sans compte et ne permet que de jouer. Répond `url` et `expires_at` | |
| `hopla.set_family_timezone` | Passer la famille à un autre fuseau horaire (`timezone`, par exemple `Europe/Lisbon`), pour les vacances : les tâches gardent leur heure | ✓ |
| `hopla.unlock_parent_mode` | Ouvrir le mode parent pour deux minutes avec le code (`pin`) | |
| `hopla.lock_parent_mode` | Refermer le mode parent | |

Pour réactiver une tâche archivée avec `hopla.update_task`, mets
`force_unarchive: true`. Pour l'assigner, donne `assigned_to` avec l'ID Hopla d'un
membre, ou `null` pour n'importe qui.

### Rendre une tâche à faire quand un état change

Prépare la tâche dans Hopla (points, personne, répétition « Déclenchée de
l'extérieur » si elle ne doit revenir que sur demande), puis donne-lui une
échéance depuis une automatisation :

```yaml
triggers:
  - trigger: state
    entity_id: binary_sensor.lave_vaisselle_termine
    to: "on"
actions:
  - action: hopla.update_task
    data:
      task_id: 42
      due_date: "{{ now().isoformat() }}"
```

## Cartes

Les deux cartes sont fournies avec l'intégration et chargées automatiquement :
rien à installer à part. Après une mise à jour et le redémarrage de Home
Assistant, un tableau de bord ouvert (navigateur, appli ou tablette) se recharge
tout seul une fois pour prendre les nouvelles cartes. Elles suivent la langue de Home Assistant, en français ou en anglais ; leurs textes
sont dans [`frontend/locales`](custom_components/hopla/frontend/locales), un
fichier par langue.

Une tâche montre la tête de la personne à qui elle est attribuée maintenant. Une
tâche avec la règle « Tous ensemble » montre la tête de chacune de ses personnes
et apparaît dans la liste de chacune : la première qui la fait la termine pour
tout le monde et gagne les points.

### Carte famille

`custom:hopla-family-card` est faite pour une tablette murale. Un podium classe
les membres par points gagnés depuis le début, pour qu'une récompense échangée ne
fasse pas reculer, avec une couronne pour le premier (les ex æquo partagent la
marche) ; les points gagnés s'affichent dans la marche. Une pastille ⭐ sur la
photo donne les points qui restent à dépenser. Sous le prénom, le badge du rang,
une barre vers le badge du rang suivant : les toucher
ouvre le détail du rang (où en est l'enfant, tous les rangs et leurs seuils),
sans code parent puisqu'on n'y valide rien. Chaque tâche du jour tient sur une ligne : son nom, ses points et une
photo par membre assigné ; toucher une photo termine la tâche pour ce membre. Une
tâche à valider reste affichée avec un sablier et la photo de qui l'a faite,
jusqu'à la réponse d'un parent. Les tâches déjà faites aujourd'hui suivent, avec
la photo de qui les a faites. Toute photo qu'on peut toucher a un anneau.

Une tâche sans date se fait n'importe quel jour : elle reste dans « À faire
aujourd'hui ». Une tâche « déclenchée de l'extérieur » sans date attend au
contraire que Home Assistant lui en donne une : elle n'apparaît ni sur la carte
famille ni sur la carte des tâches tant qu'elle n'a pas de date.

Le podium montre la série de chacun avec une flamme à côté du prénom, grisée tant que personne
n'a encore fait de tâche aujourd'hui pour la continuer. Pendant une période bonus,
un bandeau rappelle le multiplicateur et le temps restant, et la tâche surprise du
jour porte une étincelle avec ses points en plus.

Un bonus chrono donne des points en plus à qui fait une tâche vite. Il se règle
sur la tâche dans Hopla (bloc Récompense : « +5 si faite au plus tard 15 min
après l'heure prévue »), ou se lance sur le moment. Sous le nom de la tâche, une
pastille violette donne les points en plus et le temps qui reste (« +5 · 12 min »,
ou « +5 · avant 19:15 » quand il reste plus d'une heure). Un parent (ou le mode
parent sur la tablette) touche la pastille, ou le petit chrono sous une tâche qui
n'en a pas, pour en lancer un : points en plus, durée, Lancer, ou Arrêter le
chrono en cours. C'est l'heure où l'enfant coche qui compte, même si un parent
valide plus tard. L'attribut `chrono` du capteur de la tâche donne `points`,
`ends_at` et `live_id` (rempli quand un parent l'a lancé sur le moment). Pour en
lancer un depuis une automatisation, par exemple à 18 h avec une annonce :

```yaml
actions:
  - action: hopla.start_chrono
    data:
      task_id: 12
      points: 10
      minutes: 15
```

Pour l'annoncer, l'événement `hopla_chrono_started` part quand un bonus chrono
commence et `hopla_chrono_ended` quand son temps est écoulé. Un bonus gagné se
voit dans `hopla_points_changed`, dont la `reason` contient « chrono » :

```yaml
alias: Hopla - annonce du bonus chrono
mode: queued
triggers:
  - trigger: event
    event_type: hopla_chrono_started
    id: start
  - trigger: event
    event_type: hopla_chrono_ended
    id: end
  - trigger: event
    event_type: hopla_points_changed
    id: won
conditions:
  - condition: template
    value_template: >-
      {{ trigger.id != 'won' or (trigger.event.data.action == 'task'
         and 'chrono' in (trigger.event.data.reason or '')) }}
actions:
  - action: script.annonce_hopla
    data:
      message: >-
        {% set d = trigger.event.data %}
        {% if trigger.id == 'start' %}
          Chrono ! {{ d.task_name }} : {{ d.points }} hops en plus pour
          {{ d.assignee_names | select | join(' et ') }}, si c'est fait dans
          {{ d.minutes_left }} minutes.
        {% elif trigger.id == 'end' %}
          Le chrono de {{ d.task_name }} est terminé.
        {% else %}
          Bravo {{ d.user_name }}, chrono gagné !
        {% endif %}
```

Pour une tâche que chacun doit faire, comme faire son lit, crée-la dans Hopla une
fois par membre. La carte regroupe les tâches de même nom sur une ligne.

Une tâche faite plusieurs fois par jour, comme se brosser les dents, a des
créneaux (matin, midi, soir), réglés dans l'éditeur de tâche de Hopla. Sous son
nom, une pastille par créneau, en bleu celui en cours. L'anneau autour de la
photo est coupé en un morceau par créneau : bleu quand il est fait, ambre quand il
attend un parent (avec un sablier sur la photo), orange quand il est oublié, bleu
clair pour celui à faire maintenant et gris pour ceux à venir. Toucher la photo
coche le créneau en cours. Avec `show_approval`, quand un parent a des créneaux à
valider ou à rattraper, la ligne s'ouvre en grille enfants × créneaux : Valider et
Refuser dans une capsule pour chaque créneau en attente, Rattraper pour un créneau
oublié (jusqu'à minuit) et Tout valider en bas. L'attribut `slots_today` du
capteur de la tâche donne les créneaux du jour et leur état.

Les récompenses montrent une photo par membre : un cadeau quand il peut la
prendre, un cadenas avec les points qui manquent, une horloge avec le temps
restant quand la limite de la période est atteinte, ou un sablier quand une
demande attend un parent. Les limites se règlent sur la récompense dans Hopla.

Quand des parents sont choisis, un cadenas en haut à droite ouvre le pavé du code
parent. En mode parent, il affiche le temps restant et referme le mode d'une
touche. Les boutons Valider et Refuser n'apparaissent que pour un parent.

Sur le podium, la photo d'un enfant ouvre ses récompenses et la marche ouvre son
historique des points (tâches, bonus, pénalités, récompenses, jour par jour). En
cas d'égalité, la marche ouvre le premier enfant ; les têtes en haut de la
fenêtre passent d'un enfant à l'autre. Le rang ouvre toujours son détail.

Le bouton ± de l'historique donne un bonus ou une pénalité : un bonus préparé de
Hopla (Gérer › Récompenses › Bonus préparés) ou un autre montant, avec une raison si tu
veux. Sur la tablette, il demande le code parent. En mode parent, ou pour un
parent, la carte montre aussi une tuile par enfant avec ses boutons Bonus et
Pénalité.

La manette de la fenêtre d'un enfant ouvre ses jeux Apprendre en plein écran,
sans code parent : la tablette demande à Hopla un lien valable une fois et une
minute, qui ne permet que de jouer. La croix en haut à droite revient à la
carte. La tablette doit pouvoir ouvrir l'adresse de Hopla réglée dans
l'intégration (en `https` si Home Assistant l'est).

Les titres À faire, Déjà fait, Historique et Récompenses se replient d'une
touche ; les options choisissent s'ils sont dépliés au départ.

```yaml
type: custom:hopla-family-card
members: [2, 3]        # membres avec un bouton photo (par défaut : tout le monde)
labels: [enfants]      # seulement les tâches avec une de ces étiquettes
due: today             # today (du jour, en retard ou sans date) ou all
show_points: true      # le podium
show_todo: true        # les tâches à faire
todo_open: true        # À faire déplié au départ
show_done: true        # les tâches faites aujourd'hui
done_open: false       # Déjà fait replié au départ
show_history: false    # les derniers changements de points
history_open: false
show_rewards: true     # les récompenses
rewards_open: true
show_approval: false   # boutons Valider et Refuser, pour les parents
allow_redeem: false    # échanger des récompenses depuis la carte (deux touches)
show_bonus: true       # les bonus et pénalités, pour les parents
show_goals: true       # les quêtes et les défis
```

Chaque partie peut être masquée : la même carte peut n'afficher que les
récompenses sur une autre vue. Les photos viennent des profils Hopla ; un parent
règle celle d'un enfant dans Hopla, sous Réglages → Comptes gérés.

### Carte des tâches d'un membre

`custom:hopla-user-todo-card` affiche les tâches d'un membre (ou de tous) avec
une case pour terminer et des boutons pour passer une occurrence, changer
l'échéance et réassigner. Son éditeur visuel regroupe les réglages en sections :
Essentiel, Filtres des tâches, Tâches terminées, Détails des tâches, Actions
disponibles et Apparence.

```yaml
type: custom:hopla-user-todo-card
entity: todo.hopla_toutes_les_taches
user_id: all                    # un ID de membre, ou all
display_filters: [overdue, today, future]   # vide pour toutes ; undated pour sans date
upcoming_days: 7                # jours à l'avance pour « À venir » (0 : sans limite)
task_view: both                 # pending, completed ou both
completed_days: 1               # jours d'historique (1 à 7)
completed_filter: all           # matching : suivre le filtre de dates
labels: [maison]                # filtrer par étiquettes
label_match: any                # any (OU) ou all (ET)
sort_by: due_date               # due_date ou name
due_display: date               # date, relative ou both
show_points: true
show_recurrence: true
show_labels: false
include_anyone: false           # ajouter les tâches pour n'importe qui
```

Terminer une tâche la crédite au membre assigné, même si quelqu'un d'autre
touche le bouton ; une tâche pour n'importe qui est créditée au propriétaire du
jeton d'API. Les actions qui modifient une tâche (passer, changer l'échéance,
réassigner) demandent un parent quand la sécurité de la tablette est active.

## Publication d'une version

Pour le mainteneur. Le code est développé, vérifié et fusionné dans le dépôt de
développement (GitLab) ; ce dépôt GitHub n'en est que la copie.

1. Une merge request augmente `version` dans `custom_components/hopla/manifest.json`
   (0.41.1 pour une correction, 0.42.0 pour une nouveauté). Ses contrôles
   (règles, tests Python et des cartes, manifeste) doivent réussir pour qu'elle
   puisse être fusionnée.
2. Après la fusion, le pipeline de `main` repasse les contrôles, puis le job
   `publier-version` crée l'étiquette `vX.Y.Z` et la release du dépôt de
   développement. Une version déjà étiquetée ou inférieure à la plus haute
   n'est jamais republiée.
3. Le miroir copie `main` et l'étiquette ici ; le job attend qu'elle arrive,
   sur le même commit.
4. L'étiquette lance le workflow **Release**, qui publie la release GitHub avec
   les messages des commits depuis la version précédente, et la marque comme
   dernière version.
5. Le job attend que la release soit publiée et visible comme dernière version :
   HACS la propose alors dans Home Assistant (au plus tard à sa prochaine
   vérification, ou avec **Mettre à jour les informations** dans HACS).

En cas d'échec temporaire (GitHub indisponible, miroir en retard), rejouer le
job `publier-version` : il reprend là où il s'est arrêté. Le workflow
**Release** repasse aussi chaque jour et publie une release manquante ; il peut
être lancé à la main (Actions › Release › Run workflow). Les releases
existantes ne sont jamais supprimées ni recréées.

## Licence

Cette intégration est une version modifiée d'un logiciel libre distribué sous
licence GNU General Public License v3.0, et reste distribuée sous la même
licence : voir le fichier [LICENSE](LICENSE).
