# Événements

L'intégration envoie des événements Home Assistant que tu peux utiliser comme
déclencheur d'automatisation (`trigger: event`). Tous sont lus dans
`trigger.event.data`. Pour les voir en vrai : **Outils de développement** →
**Événements** → « Écouter les événements », avec le nom de l'événement.

Un événement envoyé par Hopla arrive en quelques secondes, quel que soit
l'endroit où le changement a eu lieu (appli Hopla, tablette, automatisation).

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
| `hopla_badge_earned` | Un membre gagne un badge (série, tâches faites, chapitres d'Apprendre, ou badge donné par un parent) | `user_id`, `user_name`, `code` (`auto.streak_7`, `custom.3`…), `icon`, `color`, `metric` et `threshold` (badge de Hopla) ou `name` (badge de parent) |
| `hopla_tribe_tier_reached` | La jauge commune de la semaine ou du mois atteint un palier | `target`, `reward` (ce que tous gagnent), `value`, `kind` (`points` ou `tasks`), `period` (`week` ou `month`), `household` (`family` ou `adults`) |
| `hopla_task_reminder` | À chaque rappel réglé sur une tâche dans Hopla | voir ci-dessous |
| `hopla_routine_reminder` | À chaque rappel réglé sur une routine dans Hopla (avant, pile ou après son ouverture ou sa fin, ou à une heure fixe) | `routine_id`, `routine_name`, `member_names`, `ref`, `kind`, `offset_minutes`, `reminder_at` : voir [`hopla_routine_reminder`](#hopla_routine_reminder-les-rappels-dune-routine) |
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

## `hopla_routine_reminder` : les rappels d'une routine

Il part à chaque rappel réglé dans l'éditeur de la routine, comme `hopla_task_reminder`
pour une tâche. Chaque rappel est compté **avant, pile ou après** l'**ouverture** de
la routine, sa **fin**, ou à une **heure fixe** de la journée. Exemples :

| Ce que tu veux | Rappels à ajouter dans la routine |
| --- | --- |
| Annoncer l'ouverture et 10 minutes avant la fin | « pile à l'ouverture » et « 10 min avant la fin » |
| 5 min avant l'ouverture, 10 min avant la fin, puis à la fin | « 5 min avant l'ouverture », « 10 min avant la fin », « pile à la fin » |
| Rien d'automatique | aucun rappel |
| Prévenir à 7 h 15 même sans horaires | « heure fixe » 07:15 |

L'ouverture et la fin demandent que la routine ait ses deux heures. Une routine qui
n'est pas au programme du jour, ou que tous les enfants ont finie, n'envoie rien ;
un rappel dont l'heure est passée non plus. Seuls les enfants qui n'ont pas fini
sont nommés. Une routine sans rappel n'annonce rien.

| Champ | Valeurs | Explication |
| --- | --- | --- |
| `routine_id`, `routine_name` | | Identifiant et nom de la routine |
| `ref` | `opens`, `closes`, `clock` | Ce dont le rappel est compté : ouverture, fin, heure fixe |
| `kind` | `before`, `due`, `after`, `clock` | Avant, pile ou après la référence ; `clock` pour une heure fixe |
| `offset_minutes` | `-10`, `0`, `5`… | Écart en minutes avec la référence (négatif avant) ; `0` pour une heure fixe |
| `reminder_at` | date ISO | L'heure à laquelle le rappel part |
| `opens_at`, `closes_at` | date ISO ou vide | Les heures du jour de la routine |
| `member_ids`, `member_names` | listes | Les enfants qui n'ont pas fini |
| `config_entry_id` | | Identifiant de l'intégration |

```yaml
alias: Hopla - annonce des routines
mode: queued
triggers:
  - trigger: event
    event_type: hopla_routine_reminder
conditions:
  - condition: time
    after: "07:00:00"
    before: "21:00:00"
actions:
  - action: script.annonce_hopla
    data:
      message: >-
        {% set e = trigger.event.data %}
        {% set qui = (e.member_names | select | join(' et ')) ~ ', ' if e.member_names else '' %}
        {% if e.ref == 'opens' and e.kind == 'before' %}
          {{ qui }}la routine {{ e.routine_name }} commence dans {{ -e.offset_minutes }} minutes.
        {% elif e.ref == 'opens' %}
          {{ qui }}c'est l'heure : {{ e.routine_name }}.
        {% elif e.ref == 'closes' and e.kind == 'before' %}
          {{ qui }}la routine {{ e.routine_name }} se termine dans {{ -e.offset_minutes }} minutes.
        {% elif e.ref == 'closes' %}
          {{ qui }}le temps est dépassé pour la routine {{ e.routine_name }}.
        {% else %}
          {{ qui }}n'oubliez pas la routine {{ e.routine_name }}.
        {% endif %}
```

Exemple dit à voix haute : « Elena et Anna, la routine Matin se termine dans
10 minutes. » Pour annoncer aussi le début ou la fin d'un moment ou d'une tâche,
ajoute-leur des rappels comptés depuis « l'ouverture » ou « la fin » : ils partent
dans `hopla_task_reminder` (champs `ref`, `slot_name`, `closes_at`).

## `hopla_daily_briefing` : le briefing du matin

Envoyé une fois par jour à l'heure réglée (voir [reglages.md](reglages.md)),
**seulement s'il y a au moins une tâche**. Il liste les tâches du jour **sans
aucune heure** (ni moment, ni délai, ni rappel), celles que ni
`hopla_task_reminder` ni `hopla_routine_reminder` n'annoncent jamais. Les tâches en
retard (échéance d'un jour passé) en font partie.

| Champ | Contenu |
| --- | --- |
| `count` | Nombre de tâches |
| `tasks` | Chaque tâche : `task_id`, `name`, `points`, `member_ids`, `member_names`, `late` |
| `members` | Par personne : `user_id`, `name`, `tasks` (les noms), `count` |
| `unassigned` | Les noms des tâches attribuées à personne |
| `config_entry_id` | Identifiant de l'intégration |

Une tâche partagée est citée pour chacune de ses personnes (dans `members`). Pour
la dire une seule fois, lis plutôt `tasks`.

```yaml
alias: Hopla - briefing du matin
mode: single
triggers:
  - trigger: event
    event_type: hopla_daily_briefing
actions:
  - action: script.annonce_hopla
    data:
      message: >-
        Bonjour la famille !
        {% for m in trigger.event.data.members %}
          {{ m.name }}, aujourd'hui : {{ m.tasks | join(', ') }}.
        {% endfor %}
        {% if trigger.event.data.unassigned %}
          Pour tout le monde : {{ trigger.event.data.unassigned | join(', ') }}.
        {% endif %}
```

Exemple dit : « Bonjour la famille ! Elena, aujourd'hui : ranger ta chambre, vider
le lave-vaisselle. Anna, aujourd'hui : mettre la table. Pour tout le monde : sortir
les poubelles. »

## Exemples d'automatisations avec ces événements

Notification quand un enfant gagne un rang :

```yaml
alias: Hopla - nouveau rang
triggers:
  - trigger: event
    event_type: hopla_rank_up
actions:
  - action: notify.mobile_app_ton_telephone
    data:
      title: "Bravo {{ trigger.event.data.user_name }} !"
      message: >-
        Nouveau rang : {{ trigger.event.data.name }}
        {% if trigger.event.data.new_star %}(et une étoile de plus !){% endif %}
```

Annoncer un palier de l'objectif de la tribu et ce que tous ont gagné :

```yaml
alias: Hopla - palier de la tribu
triggers:
  - trigger: event
    event_type: hopla_tribe_tier_reached
actions:
  - action: notify.mobile_app_ton_telephone
    data:
      title: "Palier atteint : {{ trigger.event.data.target }}"
      message: "{{ trigger.event.data.reward or 'Bravo à tous !' }}"
```

Féliciter un enfant qui gagne un badge :

```yaml
alias: Hopla - nouveau badge
triggers:
  - trigger: event
    event_type: hopla_badge_earned
actions:
  - action: notify.mobile_app_ton_telephone
    data:
      title: "Bravo {{ trigger.event.data.user_name }} !"
      message: "Nouveau badge : {{ trigger.event.data.name or trigger.event.data.code }}"
```

Allumer une lumière quand la famille atteint un défi commun :

```yaml
alias: Hopla - défi commun atteint
triggers:
  - trigger: event
    event_type: hopla_goal_reached
actions:
  - action: light.turn_on
    target:
      entity_id: light.salon
    data:
      color_name: gold
      flash: long
  - action: notify.mobile_app_ton_telephone
    data:
      message: "Défi « {{ trigger.event.data.name }} » atteint : {{ trigger.event.data.reward_text }}"
```

Prévenir un parent quand une demande de récompense arrive (sans le blueprint) :

```yaml
alias: Hopla - récompense demandée
triggers:
  - trigger: event
    event_type: hopla_reward_requested
actions:
  - action: notify.mobile_app_ton_telephone
    data:
      message: >-
        {{ trigger.event.data.user_name }} demande
        « {{ trigger.event.data.reward_name }} » ({{ trigger.event.data.points_cost }} points).
```

Plus d'exemples à la voix : [annonces-vocales-sonos.md](annonces-vocales-sonos.md).
Pour une notification avec boutons Valider et Refuser, utilise le blueprint
[`approval_notification`](blueprints.md).
