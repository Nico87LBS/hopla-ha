# Annonces vocales Hopla sur la Sonos Era 100

> Page d'exemples d'automatisations vocales. Les événements utilisés sont détaillés dans [evenements.md](evenements.md).

## Le choix : passer par Music Assistant

Les deux intégrations savent faire parler l'Era 100, mais Music Assistant est le meilleur choix pour ton besoin :

- **Le jingle est géré tout seul.** Music Assistant joue un petit son de « pré-annonce » juste avant le texte, et tu peux remplacer ce son par le tien. Avec l'intégration Sonos il faut enchaîner deux appels (jingle puis voix) avec une pause calculée au jugé, et le second coupe parfois le premier.
- **La musique reprend après l'annonce**, au même endroit, et le volume de l'annonce est indépendant du volume de la musique.
- Ça marche pareil le jour où tu ajoutes d'autres enceintes (groupes, autres marques).

Garde l'intégration Sonos installée : elle sert aux réglages propres à Sonos (égaliseur, alarmes, regroupement natif). Mais pour les annonces, vise l'entité Music Assistant.

> Repère la bonne entité : dans *Paramètres > Appareils et services > Music Assistant*, ouvre l'Era 100 et note son `media_player.…` (souvent `media_player.era_100_2` si l'intégration Sonos a déjà pris `media_player.era_100`). C'est celle-là qu'il faut mettre dans le script.

## Étape 1 : le jingle

1. Mets ton fichier son (MP3 court, 1 à 3 secondes) dans le dossier `config/www/` de Home Assistant, par exemple `config/www/sons/hopla-jingle.mp3`. Il devient accessible à l'adresse `http://IP_DE_HA:8123/local/sons/hopla-jingle.mp3` (si le dossier `www` vient d'être créé, redémarre HA une fois).
2. Dans l'interface Music Assistant : *Settings > Players > Era 100 > Announcements* (Annonces) :
   - active **Pre-announce** (jingle avant l'annonce) ;
   - dans **Custom pre-announcement URL**, colle l'adresse du fichier ci-dessus (avec l'IP locale, pas `homeassistant.local`, l'enceinte la résout mal) ;
   - règle le **volume d'annonce** (par exemple « relatif +10 % » ou une valeur fixe autour de 40 %).

Si tu ne mets pas de fichier perso, Music Assistant joue son carillon par défaut : ça marche aussi.

## Étape 2 : le script « Annonce Hopla »

*Paramètres > Automatisations et scènes > Scripts > Ajouter > menu ⋮ > Modifier en YAML*, colle ceci, puis remplace les deux entités.

```yaml
alias: Annonce Hopla
description: Jingle puis annonce vocale sur l'Era 100 (via Music Assistant)
mode: queued
fields:
  message:
    name: Message
    required: true
    selector:
      text:
icon: mdi:bullhorn
sequence:
  - action: tts.speak
    target:
      # Ton moteur de synthèse vocale (Google Translate, Piper, Nabu Casa...).
      # Liste dans Outils de développement > États, filtre "tts."
      entity_id: tts.google_translate_fr_fr
    data:
      # L'entité Music Assistant de l'Era 100, pas celle de l'intégration Sonos.
      media_player_entity_id: media_player.era_100_2
      message: "{{ message }}"
      language: fr
      cache: true
```

`tts.speak` envoie le texte comme une annonce : Music Assistant baisse la musique, joue le jingle, dit le texte, puis relance la musique. `mode: queued` met les annonces à la file si deux tâches tombent en même temps au lieu de les couper.

Test : *Outils de développement > Actions*, choisis `script.annonce_hopla` et mets `message: "Test, ceci est une annonce Hopla"`.

## Étape 3 : l'automatisation sur les rappels Hopla

L'intégration `hopla` émet l'événement `hopla_task_reminder` à chaque rappel réglé sur une tâche (par exemple 15 min avant l'échéance, à l'heure, et après si elle est en retard). L'événement contient `task_name`, `assigned_to_name`, `member_names` (tous les prénoms : une tâche « chacun la sienne » donne un seul rappel, pas un par enfant), `kind` (`before`, `due` ou `after`), `offset_minutes` et `points`. Pour une tâche à durée limitée, il suffit de lui mettre un rappel « avant » et un rappel « à l'heure » dans Hopla.

```yaml
alias: Hopla - annonce vocale des rappels
description: Annonce sur l'Era 100 les rappels des tâches Hopla
mode: queued
triggers:
  - trigger: event
    event_type: hopla_task_reminder
conditions:
  # Pas d'annonce la nuit ni très tôt.
  - condition: time
    after: "08:00:00"
    before: "21:00:00"
actions:
  - action: script.annonce_hopla
    data:
      message: >-
        {% set e = trigger.event.data %}
        {% set qui = (e.member_names | select | join(' et ')) ~ ', ' if e.member_names else '' %}
        {% set minutes = e.offset_minutes | abs %}
        {% set duree = (minutes // 60) ~ ' heure' ~ ('s' if minutes >= 120 else '')
                       if minutes >= 60 and minutes % 60 == 0
                       else minutes ~ ' minute' ~ ('s' if minutes > 1 else '') %}
        {% if e.kind == 'before' %}
          {{ qui }}il te reste {{ duree }} pour {{ e.task_name }}.
        {% elif e.kind == 'due' %}
          {{ qui }}c'est l'heure : {{ e.task_name }} doit être fini maintenant.
        {% else %}
          {{ qui }}{{ e.task_name }} est en retard de {{ duree }}.
        {% endif %}
        {% if e.points %}Ça rapporte {{ e.points }} hops.{% endif %}
```

Exemple de ce qui sera dit : « Elena, il te reste 15 minutes pour ranger ta chambre. Ça rapporte 10 hops. »

## Étape 4 : annoncer le début d'une période bonus

L'événement `hopla_bonus_period_started` part dès qu'une période bonus commence. Il contient `name`, `multiplier`, `starts_at` et `ends_at`.

```yaml
alias: Hopla - annonce du début de période bonus
description: Annonce sur l'Era 100 qu'une période bonus commence
mode: queued
triggers:
  - trigger: event
    event_type: hopla_bonus_period_started
conditions:
  - condition: time
    after: "08:00:00"
    before: "21:00:00"
actions:
  - action: script.annonce_hopla
    data:
      message: >-
        {% set e = trigger.event.data %}
        {% set fin = as_local(as_datetime(e.ends_at)) %}
        {% set minutes = ((fin - now()).total_seconds() // 60) | int %}
        Attention tout le monde, c'est la période bonus {{ e.name }} !
        Toutes les tâches rapportent {{ e.multiplier }} fois plus de hops
        jusqu'à {{ fin.hour }} heures{% if fin.minute %} {{ fin.minute }}{% endif %},
        {% if minutes >= 60 %}pendant environ {{ (minutes / 60) | round(0) | int }} heure{{ 's' if minutes >= 90 else '' }}{% else %}il reste {{ minutes }} minutes{% endif %}.
        Foncez !
```

Exemple : « Attention tout le monde, c'est la période bonus Coup de boost ! Toutes les tâches rapportent 2 fois plus de hops jusqu'à 18 heures 30, il reste 45 minutes. Foncez ! »

Si une période commence la nuit (hors 8 h-21 h), l'annonce est simplement sautée. Pour annoncer aussi la fin, copie l'automatisation avec `hopla_bonus_period_ended` et un message du genre « La période bonus {{ trigger.event.data.name }} est terminée. »

## Étape 5 : annoncer la tâche surprise du jour

Hopla tire la tâche surprise dès le premier passage de la journée, donc vers minuit : annoncer au moment du tirage tomberait en pleine nuit. L'automatisation ci-dessous annonce donc la surprise à 7 h 30, en lisant le capteur `sensor.hopla_jeux_du_jour` (son état est le nom de la tâche surprise, et l'attribut `surprise` donne les points). Elle garde aussi l'événement `hopla_surprise_task` pour le cas où la surprise est tirée plus tard dans la journée.

```yaml
alias: Hopla - annonce de la tâche surprise du jour
description: Annonce sur l'Era 100 la tâche surprise du jour
mode: single
triggers:
  - trigger: time
    at: "07:30:00"
    id: matin
  - trigger: event
    event_type: hopla_surprise_task
    id: tirage
conditions:
  - condition: time
    after: "07:29:00"
    before: "21:00:00"
  # Le matin, seulement s'il y a bien une surprise aujourd'hui.
  - condition: template
    value_template: >-
      {{ trigger.id == 'tirage'
         or state_attr('sensor.hopla_jeux_du_jour', 'surprise') is not none }}
actions:
  - action: script.annonce_hopla
    data:
      message: >-
        {% if trigger.id == 'tirage' %}
          {% set s = trigger.event.data %}
        {% else %}
          {% set s = state_attr('sensor.hopla_jeux_du_jour', 'surprise') %}
        {% endif %}
        Bonjour la famille ! La tâche surprise du jour, c'est : {{ s.task_name }}.
        Elle rapporte {{ s.points }} hops en plus. Qui va la faire en premier ?
```

Exemple : « Bonjour la famille ! La tâche surprise du jour, c'est : mettre la table. Elle rapporte 5 hops en plus. Qui va la faire en premier ? »

Change `07:30:00` (et `07:29:00` juste en dessous) pour l'heure qui vous va. Le week-end, tu peux ajouter une seconde condition `condition: time` avec `weekday: [sat, sun]` et une heure plus tardive dans une copie de l'automatisation.

## Étape 6 : annoncer les bonus et pénalités

Chaque mouvement de points dans Hopla déclenche l'événement `hopla_points_changed`. Il contient `user_name` (l'enfant), `action` (`bonus`, `penalty`, mais aussi `task`, `redeem`, `undo` ou `reset`), `delta` (les points, signés : négatif pour une pénalité), `reason` (le motif) et `created_by_name` (le parent qui l'a donné). L'automatisation ne garde que les bonus et les pénalités.

```yaml
alias: Hopla - annonce des bonus et pénalités
description: Annonce sur l'Era 100 chaque bonus ou pénalité, avec l'enfant, le motif et les points
mode: queued
triggers:
  - trigger: event
    event_type: hopla_points_changed
conditions:
  - condition: template
    value_template: "{{ trigger.event.data.action in ['bonus', 'penalty'] }}"
  - condition: time
    after: "08:00:00"
    before: "21:00:00"
actions:
  - action: script.annonce_hopla
    data:
      message: >-
        {% set e = trigger.event.data %}
        {% set n = e.delta | abs %}
        {% set hops = n ~ ' hop' ~ ('s' if n > 1 else '') %}
        {% set qui = e.user_name or "Quelqu'un" %}
        {% if e.action == 'bonus' %}
          Bravo {{ qui }} ! Tu gagnes un bonus de {{ hops }}{% if e.reason %} pour : {{ e.reason }}{% endif %}.
        {% else %}
          {{ qui }}, tu as une pénalité de {{ hops }}{% if e.reason %} pour : {{ e.reason }}{% endif %}.
        {% endif %}
```

Exemples : « Bravo Anna ! Tu gagnes un bonus de 10 hops pour : aidé à porter les courses. » et « Elena, tu as une pénalité de 5 hops pour : chambre pas rangée. »

Pour ajouter qui l'a donné, ajoute `{% if e.created_by_name %} De la part de {{ e.created_by_name }}.{% endif %}` à la fin de chaque phrase. Pour annoncer aussi les tâches validées ou les récompenses, ajoute `'task'` ou `'redeem'` dans la liste de la première condition, avec une phrase à elles dans le message.

### Variantes faciles

- **Annoncer aussi une tâche terminée** : ajoute un déclencheur `event_type: hopla_task_completed` dans une seconde automatisation, avec le message `"Bravo {{ trigger.event.data.completed_by_name }} !"`.
- **Volume différent selon l'heure** : règle plutôt le volume d'annonce dans Music Assistant (étape 1), c'est plus simple que de le changer dans le script.

## Étape 7 : annoncer le bonus chrono

À partir de l'intégration 0.16.0, `hopla_chrono_started` part quand un bonus chrono commence (un parent le lance, ou l'heure prévue d'une tâche qui a le sien arrive), et `hopla_chrono_ended` quand son temps est écoulé sans que la tâche soit faite. Un bonus gagné se voit dans `hopla_points_changed` : sa `reason` contient « chrono ».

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

Exemple : « Chrono ! Brosser les dents : 5 hops en plus pour Elena et Anna, si c'est fait dans 15 minutes. » Pour n'annoncer que les chronos lancés par un parent, ajoute la condition `{{ trigger.id != 'start' or trigger.event.data.launched }}`.

## Si un jour tu préfères l'intégration Sonos

Remplace l'action du script par deux appels sur l'entité Sonos (`media_player.era_100`) :

```yaml
  - action: media_player.play_media
    target:
      entity_id: media_player.era_100
    data:
      media_content_type: music
      media_content_id: http://IP_DE_HA:8123/local/sons/hopla-jingle.mp3
      announce: true
      extra:
        volume: 40
  - delay: "00:00:03"   # durée du jingle
  - action: tts.speak
    target:
      entity_id: tts.google_translate_fr_fr
    data:
      media_player_entity_id: media_player.era_100
      message: "{{ message }}"
      language: fr
```

Ça marche (Sonos superpose l'annonce à la musique), mais la pause est à ajuster à la main selon la durée du jingle.

## Étape 8 : annoncer le début et la fin d'une routine, d'un moment ou d'une tâche

À partir de l'intégration 0.36.0, `hopla_time_notice` part avant et pile au début ou à la fin :
- d'une **routine** qui a des horaires (ouverture, fermeture) ;
- d'un **moment** d'une tâche faite plusieurs fois par jour (le matin, le soir…) ;
- d'une **tâche avec délai** : le début est son heure, la fin est la fin du délai.

Une routine que tous les enfants ont finie, un moment déjà coché et des horaires passés ne déclenchent rien. Les tâches sans délai restent gérées par leurs propres rappels (étape 3).

Les minutes « avant » se règlent dans *Paramètres > Appareils et services > Hopla > Configurer* : « Annoncer avant un début ou une fin (minutes) », par défaut `10,5`. Vide, il ne reste que l'annonce pile au début ou à la fin.

Champs de l'événement : `item_type` (`routine`, `moment` ou `task`), `item_name`, `edge` (`start` ou `end`), `kind` (`before` ou `now`), `offset_minutes` (0 pile à l'heure), `at` (l'heure du début ou de la fin), `member_names` (les enfants concernés ; une tâche « chacune la sienne » est annoncée **une seule fois** avec tous les prénoms, et `item_ids` liste alors ses copies), `slot_name` (pour un moment) et `points`. « Dépassé » = `edge: end` avec `kind: now`.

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

Exemple : « Elena et Anna, la routine Matin se termine dans 5 minutes. »

## Étape 9 : le briefing du matin (tâches sans heure)

À partir de l'intégration 0.41.0, Hopla peut annoncer chaque matin les tâches du jour **qui n'ont aucune heure** : ni moment, ni délai, ni rappel. Ce sont justement celles que les étapes 3 et 8 n'annoncent jamais. Les tâches en retard (échéance d'un jour passé) en font partie et sont marquées `late: true`.

### Réglages

*Paramètres > Appareils et services > Hopla > Configurer* :
- **Heure du briefing du matin (HH:MM)**, par exemple `07:30`. Vide : l'événement n'est pas envoyé (le capteur reste disponible).
- **Tâches du briefing : de qui ?** Coche une personne, plusieurs, et/ou « Tâches sans personne ». Tout décoché = tout le monde. Exemples : seulement Elena ; Elena et Anna ; seulement les tâches de personne ; Anna + les tâches de personne.

### L'événement `hopla_daily_briefing`

Envoyé à l'heure réglée, **seulement s'il y a au moins une tâche**. Champs : `count`, `tasks` (chaque tâche : `task_id`, `name`, `points`, `member_ids`, `member_names`, `late`), `members` (par personne : `name`, `tasks` = noms, `count`) et `unassigned` (noms des tâches de personne).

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

Exemple : « Bonjour la famille ! Elena, aujourd'hui : ranger ta chambre, vider le lave-vaisselle. Anna, aujourd'hui : mettre la table. Pour tout le monde : sortir les poubelles. »

Une tâche partagée est citée pour chacune de ses personnes. Pour dire une seule fois une tâche commune, lis plutôt `tasks` : `{{ trigger.event.data.tasks | map(attribute='name') | join(', ') }}`.

### Le capteur « Tâches du jour sans heure »

`sensor.hopla_taches_du_jour_sans_heure` (vérifie l'identifiant exact dans *Outils de développement > États*) : son état est le nombre de tâches, ses attributs `tasks`, `members` et `unassigned` ont la même forme que l'événement, avec le même choix de personnes. Il se met à jour avec Hopla toute la journée. Pratique pour choisir ton heure dans l'automatisation (heure différente le week-end, par exemple) :

```yaml
triggers:
  - trigger: time
    at: "08:30:00"
conditions:
  - condition: time
    weekday: [sat, sun]
  - condition: template
    value_template: "{{ states('sensor.hopla_taches_du_jour_sans_heure') | int(0) > 0 }}"
actions:
  - action: script.annonce_hopla
    data:
      message: >-
        {% set m = state_attr('sensor.hopla_taches_du_jour_sans_heure', 'members') %}
        Bonjour ! {% for x in m %}{{ x.name }}, aujourd'hui : {{ x.tasks | join(', ') }}. {% endfor %}
```

Pour garder une seule personne depuis le capteur : `{{ m | selectattr('name', 'eq', 'Elena') | list }}`. Pour le filtre fixe (par exemple un briefing seulement pour Anna), le réglage « de qui ? » est plus simple.
