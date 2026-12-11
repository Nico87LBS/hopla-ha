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

## `hopla_time_notice` : début et fin d'une routine, d'un moment ou d'une tâche

Il part avant, et pile au début ou à la fin :

- d'une **routine** qui a des horaires (ouverture, fermeture) ;
- d'un **moment** d'une tâche faite plusieurs fois par jour (le matin, le soir…) ;
- d'une **tâche avec délai** : le début est son heure, la fin est la fin du délai.

Une routine que tous les enfants ont finie, un moment déjà coché et des horaires
passés ne déclenchent rien. Les tâches sans délai restent gérées par leurs propres
rappels (`hopla_task_reminder`). Les minutes « avant » se règlent dans les options
de l'intégration (voir [reglages.md](reglages.md)) ; par défaut `10,5`.

| Champ | Valeurs | Explication |
| --- | --- | --- |
| `item_type` | `routine`, `moment`, `task` | Ce qui commence ou finit |
| `item_id`, `item_name` | | Identifiant et nom |
| `item_ids` | liste | Seulement pour une tâche ou un moment : toutes les copies (une par enfant) regroupées dans la même annonce |
| `edge` | `start`, `end` | Début ou fin |
| `kind` | `before`, `now` | `before` : plusieurs minutes avant ; `now` : pile à l'heure |
| `offset_minutes` | `10`, `5`, `0`… | Minutes avant l'heure ; `0` pile à l'heure |
| `at` | date ISO | L'heure du début ou de la fin |
| `member_ids`, `member_names` | listes | Les enfants concernés (ceux qui n'ont pas fini, pour une routine) |
| `slot_id`, `slot_name` | | Pour un moment : son identifiant et son nom (« matin ») |
| `points` | nombre | Points de la tâche (absent pour une routine) |
| `config_entry_id` | | Identifiant de l'intégration |

« Dépassé » s'écrit `edge: end` avec `kind: now`. Une tâche « chacune la sienne »
(même nom, même heure) est annoncée **une seule fois**, avec tous les prénoms
dans `member_names`.

Exemple de données pour la routine « Matin » qui se termine dans 5 minutes :

```yaml
item_type: routine
item_name: Matin
edge: end
kind: before
offset_minutes: 5
member_names: [Elena, Anna]
at: "2026-12-12T07:45:00+00:00"
```

Automatisation (annonce sur une enceinte, voir
[annonces-vocales-sonos.md](annonces-vocales-sonos.md) pour le script) :

```yaml
alias: Hopla - annonce des horaires
mode: queued
triggers:
  - trigger: event
    event_type: hopla_time_notice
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
        {% set quoi = ('la routine ' ~ e.item_name) if e.item_type == 'routine'
                      else (e.item_name ~ (' du ' ~ e.slot_name if e.slot_name else '')) %}
        {% if e.edge == 'start' and e.kind == 'before' %}
          {{ qui }}{{ quoi }} commence dans {{ e.offset_minutes }} minutes.
        {% elif e.edge == 'start' %}
          {{ qui }}c'est l'heure : {{ quoi }}.
        {% elif e.kind == 'before' %}
          {{ qui }}{{ quoi }} se termine dans {{ e.offset_minutes }} minutes.
        {% else %}
          {{ qui }}le temps est dépassé pour {{ quoi }}.
        {% endif %}
```

Exemple dit à voix haute : « Elena et Anna, la routine Matin se termine dans
5 minutes. »

## `hopla_daily_briefing` : le briefing du matin

Envoyé une fois par jour à l'heure réglée (voir [reglages.md](reglages.md)),
**seulement s'il y a au moins une tâche**. Il liste les tâches du jour **sans
aucune heure** (ni moment, ni délai, ni rappel), celles que ni
`hopla_task_reminder` ni `hopla_time_notice` n'annoncent jamais. Les tâches en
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
