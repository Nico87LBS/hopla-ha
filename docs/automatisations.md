# Recettes d'automatisations

Des automatisations complètes, à copier et adapter. Les identifiants (`task_id`,
`user_id`, noms d'entités) sont des exemples : remplace-les par les tiens (voir
[entites.md](entites.md)). Pour les annonces à voix haute, voir
[annonces-vocales-sonos.md](annonces-vocales-sonos.md).

| Je veux… | Recette |
| --- | --- |
| Être prévenu quand une tâche attend ma validation | Blueprint [`approval_notification`](blueprints.md) |
| Rappeler à un enfant ses tâches, avec les boutons Fait et Plus tard sur son téléphone | Blueprint [`task_reminder`](blueprints.md) |
| Envoyer le matin les tâches du jour sur le téléphone | Blueprint [`morning_briefing`](blueprints.md) |
| Mettre les tâches en pause les semaines de garde | Blueprint [`custody_calendar`](blueprints.md), ou la recette « Enfant absent » ci-dessous |
| Annoncer un rappel, une période bonus, la tâche surprise, un chrono | [annonces-vocales-sonos.md](annonces-vocales-sonos.md) |
| Créer la tâche à faire quand un état change | Recette « Rendre une tâche à faire » dans [services.md](services.md) |

## Terminer une tâche automatiquement

La tâche « Sortir les poubelles » (12) est faite quand la porte du garage s'ouvre
après 19 h le mardi, pour Elena (2) :

```yaml
alias: Hopla - poubelles sorties
triggers:
  - trigger: state
    entity_id: binary_sensor.porte_garage
    to: "on"
conditions:
  - condition: time
    after: "19:00:00"
    weekday: [tue]
actions:
  - action: hopla.complete_task
    data:
      task_id: 12
      completed_by: 2
```

## Valider une course enregistrée par une montre

La tâche « Courir » (42), de type **Toujours** avec un objectif de 4 fois par
semaine, est faite à chaque course de Garmin Connect. `external_id` évite de
compter deux fois la même course, `performed_at` la compte le jour où elle a eu
lieu (Hopla 1.289.0) :

```yaml
alias: Hopla - course Garmin
triggers:
  - trigger: state
    entity_id: sensor.garmin_connect_last_activity
conditions:
  - condition: template
    value_template: >-
      {{ 'running' in (state_attr('sensor.garmin_connect_last_activity', 'activityType') or '') }}
actions:
  - action: hopla.complete_task
    data:
      task_id: 42
      completed_by: 2
      external_id: "garmin-{{ state_attr('sensor.garmin_connect_last_activity', 'activityId') }}"
      performed_at: "{{ state_attr('sensor.garmin_connect_last_activity', 'startTime') }}"
```

## Rendre une tâche à faire quand un état change

Voir [services.md](services.md#rendre-une-tâche-à-faire-quand-un-état-change) :
une tâche « déclenchée de l'extérieur » reste cachée jusqu'à ce qu'une
automatisation lui donne une échéance avec `hopla.update_task`.

## Enfant absent : un interrupteur à la main

Mettre en pause les tâches d'Anna avec un bouton du tableau de bord (l'interrupteur
existe pour chaque enfant) :

```yaml
type: button
entity: switch.hopla_anna_a_la_maison
name: Anna est à la maison
tap_action:
  action: toggle
```

## Un bonus automatique pour un bon geste

Quand un parent appuie sur un bouton « bravo » d'un tableau de bord :

```yaml
alias: Hopla - bonus bravo pour Anna
triggers:
  - trigger: state
    entity_id: input_button.bravo_anna
actions:
  - action: hopla.adjust_points
    data:
      user_id: 3
      points: 5
      reason: Bravo !
```

## Annoncer le gain d'un rang à toute la famille

Voir l'exemple `hopla_rank_up` dans [evenements.md](evenements.md).
