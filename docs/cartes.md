# Cartes

Les deux cartes sont fournies avec l'intégration et chargées automatiquement :
rien à installer à part. Après une mise à jour et le redémarrage de Home
Assistant, un tableau de bord ouvert (navigateur, appli ou tablette) se recharge
tout seul une fois pour prendre les nouvelles cartes. Elles suivent la langue de Home Assistant, en français ou en anglais ; leurs textes
sont dans [`frontend/locales`](../custom_components/hopla/frontend/locales), un
fichier par langue.

Une tâche montre la tête de la personne à qui elle est attribuée maintenant. Une
tâche avec la règle « Tous ensemble » montre la tête de chacune de ses personnes
et apparaît dans la liste de chacune : la première qui la fait la termine pour
tout le monde et gagne les points.

## Carte famille

Sur les deux cartes, le mode d'une tâche à plusieurs (chacun la sienne, premier arrivé, un seul à la fois) n'est montré que par son symbole : personnes, éclair, une personne. Le nom du mode s'affiche en info-bulle. Comme sur le web de Hopla, une ligne de symboles sous le nom réunit le mode, les hops, le bonus chrono (avec son bouton « + » pour un parent) et la surprise, sur téléphone comme sur tablette.

Le bloc d'une routine en cours se lit **étape par étape**, comme dans Aujourd'hui sur le web : en haut le nom, « jusqu'à 8:30 » et une barre avec le nombre de têtes faites (« 7/10 », avec « · 1 manquée » le cas échéant) ; les étapes faites par tous sont repliées en une ligne (« 2 étapes faites par tous ») ; chaque autre étape montre son nom, son moment (orange une fois passé) et la tête de chaque enfant concerné : cerclée de violet à toucher, pâle avec un sablier si elle attend la validation d'un parent, verte avec une coche si faite, pâle (pastille « ensuite ») si elle viendra plus tard, flèche orange si manquée (un parent la rattrape), grisée avec un petit éclair quand une autre personne a fait la tâche (« Faite par Elena », pour « Premier arrivé »). Sous la barre, **le lapin de chaque enfant** (au moins 2 étapes) avance sur un bloc par étape, jusqu'à la porte : il se tient après les étapes faites dans l'ordre, attend à une étape sautée (« Le lapin de Elena attend : Dents », ce n'est pas une erreur) et arrive à la porte quand tout est fait. Il ne donne aucun hop, il met en scène la routine. Avant son ouverture, la routine reste en pointillé avec le nombre d'étapes et la première étape de chaque enfant. Avec un Hopla plus ancien qui n'envoie pas le détail des étapes, la carte garde l'ancienne lecture, une ligne par enfant.

Dans le bloc d'une routine, une tâche « Premier arrivé » (une seule copie pour tous) apparaît dans le parcours de chaque personne concernée, pas seulement du premier enfant de la liste : la première qui la coche la fait pour tous.

`custom:hopla-family-card` est faite pour une tablette murale. Un podium classe
les membres par points gagnés depuis le début, pour qu'une récompense échangée ne
fasse pas reculer, avec une couronne pour le premier (les ex æquo partagent la
marche, et une marche vide n'est pas dessinée : deux enfants à zéro au départ
se tiennent côte à côte sur une seule marche) ; les points gagnés s'affichent dans la marche. Une pastille ⭐ sur la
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
parent sur la tablette) touche la pastille, ou le petit bouton chrono « + » à côté des hops d'une tâche qui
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

Pour une tâche que chacun doit faire, comme faire son lit, crée-la dans Hopla en
« Chacun la sienne » : Hopla en fait une copie par membre, reliées par un groupe
(`copy_group`). La carte regroupe les copies d'un même groupe sur une ligne ; deux
tâches qui portent le même nom sans être des copies (une copie dissociée dans
Hopla) restent sur deux lignes.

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

Dans l'historique, une tâche manquée depuis moins de 7 jours porte, pour un parent, un
bouton **Valider** : elle est comptée faite le jour où elle était due (hops complets, sans
bonus chrono ; la routine de ce jour-là, la série, les quêtes et les défis suivent), comme
le bouton « Valider » du Bilan sur le web. Il demande Hopla 1.274.0 ou plus.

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
task_members: [2, 3]   # seulement les tâches de ces personnes (par défaut : toutes)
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
show_goals: true       # les quêtes, les défis, l'objectif de la tribu et les badges
```

Chaque partie peut être masquée : la même carte peut n'afficher que les
récompenses sur une autre vue. Les photos viennent des profils Hopla ; un parent
règle celle d'un enfant dans Hopla, sous Réglages → Comptes gérés.

### Objectif d'une tâche « Toujours »

Une tâche « Toujours » qui a un objectif (« Courir, 4 fois par semaine ») montre
sa jauge sur les deux cartes, comme sur le web : « 2/4 cette semaine », avec le
bonus à gagner, puis « Objectif atteint » en vert. La tâche reste à faire
ensuite : on peut en faire plus. Avec « Chacun la sienne », la carte famille
montre une jauge par enfant, avec son prénom. Une réalisation qui attend un
parent compte une fois validée. Il faut Hopla 1.289.0 ou plus ; rien n'est à
régler sur la carte.

## Carte des tâches d'un membre

`custom:hopla-user-todo-card` affiche les tâches d'un membre (ou de tous) avec
une case pour terminer et des boutons pour passer une occurrence, changer
l'échéance et réassigner. Son éditeur visuel regroupe les réglages en sections :
Essentiel, Filtres des tâches, Tâches terminées, Détails des tâches, Actions
disponibles et Apparence.
Comme la carte famille et le web, elle montre les personnes par leur tête (la
photo du profil Hopla, ou l'initiale) : la tête de la personne assignée sur une
tâche à faire, et la tête de celle qui l'a faite, avec la pastille verte ✓, dans
les tâches terminées. Le nom reste en info-bulle et pour les lecteurs d'écran.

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

## Référence des options

### Carte famille (`custom:hopla-family-card`)

Aucune option n'est obligatoire : `type: custom:hopla-family-card` suffit. Un
éditeur visuel existe aussi (tableau de bord → modifier → la carte).

| Option | Valeurs | Défaut | Explication |
| --- | --- | --- | --- |
| `title` | texte | aucun | Titre affiché en haut de la carte |
| `members` | liste d'ID de membres | tout le monde | Les membres qui ont un bouton photo. Les ID sont ceux de Hopla (`hopla_member_id` du capteur de points) |
| `task_members` | liste d'ID de membres | toutes les tâches | Seulement les tâches de ces personnes, sans étiquette à poser. Ne change ni les boutons photo ni le podium, réglés par `members`. Voir « Choisir les tâches par personne » |
| `labels` | liste d'étiquettes | toutes | Seulement les tâches portant l'une de ces étiquettes. La tâche surprise du jour (et la copie de chaque enfant) passe toujours le filtre. Sous « À faire », une ligne grise nomme les tâches du jour que le filtre cache, par exemple « 2 tâches du jour masquées par le filtre d’étiquettes : Manger, Faire son lit » : ajoute l'étiquette à ces tâches dans Hopla pour les voir |
| `due` | `today`, `all` | `today` | `today` : tâches du jour, en retard ou sans date ; `all` : toutes les tâches chargées |
| `show_points` | oui/non | `true` | Le podium et les points |
| `show_todo` | oui/non | `true` | Le bloc « À faire » |
| `todo_open` | oui/non | `true` | « À faire » déplié au départ |
| `show_done` | oui/non | `true` | Le bloc « Déjà fait » (tâches faites aujourd'hui) |
| `done_open` | oui/non | `false` | « Déjà fait » déplié au départ |
| `show_history` | oui/non | `false` | Le bloc « Historique » des derniers changements de points |
| `history_open` | oui/non | `false` | « Historique » déplié au départ |
| `show_rewards` | oui/non | `true` | Le bloc « Récompenses » |
| `rewards_open` | oui/non | `true` | « Récompenses » déplié au départ |
| `show_approval` | oui/non | `false` | Boutons Valider et Refuser (et la grille des créneaux) pour les parents |
| `allow_redeem` | oui/non | `false` | Échanger une récompense depuis la carte (deux touches) |
| `show_bonus` | oui/non | `true` | Les boutons Bonus et Pénalité, pour les parents |
| `show_goals` | oui/non | `true` | Ancien réglage global : sert de valeur par défaut aux cases `show_quests`, `show_challenges`, `show_tribe`, `show_badges` et `show_recre` quand elles ne sont pas écrites |
| `show_streak` | oui/non | `true` | La série (flamme) et les jokers à côté du prénom |
| `show_badges` | oui/non | `show_goals` | Les médailles sous le rang, dans le podium |
| `show_recre` | oui/non | `show_goals` | Les minutes de Récré (pastille sur la photo) et les défis croisés à relever |
| `show_tribe` | oui/non | `show_goals` | L'objectif commun de la tribu |
| `show_challenges` | oui/non | `show_goals` | Les défis |
| `show_quests` | oui/non | `show_goals` | Les quêtes de la semaine |

Chaque élément a sa case : décoche `show_todo`, `show_done`, `show_rewards`, `show_bonus` et les autres pour une carte qui ne montre que le podium, ou garde seulement `show_points` et `show_badges` pour une carte classement. Plusieurs cartes peuvent coexister sur un même tableau de bord.

Une valeur inconnue pour `due` ou une liste qui n'est pas une liste (`members`,
`task_members`, `labels`) affiche une erreur claire à la place de la carte.

Exemples :

Une carte « récompenses seules » sur une autre vue :

```yaml
type: custom:hopla-family-card
title: Récompenses
show_points: false
show_todo: false
show_done: false
show_rewards: true
allow_redeem: true
```

La carte des enfants, où un parent garde son bouton photo :

```yaml
type: custom:hopla-family-card
members: [2, 3, 1]     # les deux enfants et un parent
task_members: [2, 3]   # mais seulement les tâches des enfants
```

### Choisir les tâches par personne

Avec `task_members`, la carte garde une tâche selon la façon dont elle est partagée :

| Tâche | Affichée quand |
| --- | --- |
| À une seule personne | cette personne est choisie |
| Chacun la sienne | seulement les copies des personnes choisies |
| Premier arrivé | au moins une personne choisie est concernée ; les autres personnes concernées gardent leur bouton |
| Un seul à la fois | c'est le tour d'une personne choisie |
| Sans personne assignée | toujours : tout le monde peut la faire |
| Tâche surprise du jour | toujours |

Une personne « Pas là » ne compte pas, sauf pour une tâche déjà cochée qui attend
la validation d'un parent. « Déjà fait » garde les tâches faites par une personne
choisie, et celles qu'elle partageait avec la personne qui les a faites. Les
routines montrent le parcours des personnes choisies, et les projets leurs tâches ;
l'avancement d'un projet compte toujours toutes ses tâches. Avec `labels` en
plus, une tâche doit passer les deux filtres.

La carte d'une seule enfant, avec ses tâches « enfants » seulement :

```yaml
type: custom:hopla-family-card
members: [2]
labels: [enfants]
show_history: true
history_open: true
```

La carte de la tablette murale, tout ouvert pour les parents :

```yaml
type: custom:hopla-family-card
show_approval: true
allow_redeem: true
show_bonus: true
due: today
```

### Carte des tâches d'un membre (`custom:hopla-user-todo-card`)

Seul `entity` est obligatoire : une liste `todo.hopla_…` créée par l'intégration
(la liste de tout le monde, ou celle d'une personne).

#### Essentiel et filtres

| Option | Valeurs | Défaut | Explication |
| --- | --- | --- | --- |
| `entity` | `todo.hopla_…` | obligatoire | La liste de tâches Hopla |
| `title` | texte | nom de la liste | Titre de la carte |
| `user_id` | ID de membre, ou `all` | `all` | Pour qui afficher les tâches (fixé tout seul avec la liste d'une personne) |
| `display_filters` | `overdue`, `today`, `future`, `undated` | toutes | Quelles tâches montrer : en retard, du jour, à venir, sans date. Vide : toutes |
| `upcoming_days` | 0 à 365 | `7` | Jours d'avance de « À venir » ; `0` : sans limite |
| `include_anyone` | oui/non | `false` | Ajouter les tâches « pour n'importe qui » |
| `labels` | liste d'étiquettes | aucune | Filtrer par étiquettes |
| `label_match` | `any`, `all` | `any` | `any` : une des étiquettes (OU) ; `all` : toutes (ET) |
| `sort_by` | `due_date`, `name` | `due_date` | Tri |
| `task_view` | `pending`, `completed`, `both` | `both` | À faire, terminées, ou les deux |
| `completed_days` | 1 à 7 | `1` | Jours d'historique des tâches terminées |
| `completed_filter` | `all`, `matching` | `all` | `matching` : les tâches terminées suivent le filtre de dates |
| `completed_limit` | 0 à 500 | `0` | Nombre maximum de tâches terminées (`0` : pas de limite) |

(`display_filter` et `include_overdue`, anciennes options, marchent encore ;
`sort_by: priority` aussi, il trie alors par échéance.)

#### Détails affichés

| Option | Défaut | Explication |
| --- | --- | --- |
| `due_display` (`date`, `relative`, `both`) | `date` | Échéance en date (« 12 déc. »), relative (« dans 2 jours ») ou les deux |
| `show_points` | `false` | Points de la tâche |
| `show_recurrence` | `false` | Récurrence |
| `show_labels` | `false` | Étiquettes |
| `use_label_colors` | `false` | Couleur des étiquettes |
| `show_assignee` | `true` | Tête de la personne assignée |

#### Actions disponibles

| Option | Défaut | Explication |
| --- | --- | --- |
| `show_complete` | `true` | Terminer la tâche |
| `show_postpone` | `true` | Passer à la prochaine occurrence |
| `show_due_date` | `true` | Changer l'échéance |
| `show_reassign` | `true` | Réassigner à un autre membre |
| `complete_control` | `checkbox` | `checkbox` (case à cocher) ou `button` (un bouton) |

Quand la sécurité de la tablette est active, passer, changer l'échéance et
réassigner demandent un parent (voir [tablette.md](tablette.md)).

#### Apparence

| Option | Valeurs | Défaut |
| --- | --- | --- |
| `row_spacing` | `auto`, `compact`, `comfortable` | `auto` |
| `button_style` | `text`, `outlined`, `filled` | `text` |
| `button_size` | `compact`, `normal`, `large` | `compact` |
| `button_shape` | `rounded`, `pill`, `square` | `rounded` |
| `button_content` | `icon`, `icon_and_label`, `label` | `icon` |
| `complete_icon`, `postpone_icon`, `due_date_icon`, `reassign_icon` | icône `mdi:…` | `mdi:check`, `mdi:calendar-arrow-right`, `mdi:calendar-edit`, `mdi:account-switch-outline` |
| `complete_label`, `postpone_label`, `due_date_label`, `reassign_label` | texte | textes standard |
| `complete_color`, `postpone_color`, `due_date_color`, `reassign_color` | couleur | `primary` (couleur du thème) |

Dans l'éditeur visuel, le « Style de départ » (Liste HA — icônes compactes, Icônes
avec libellés, Boutons à contour, Boutons pleins) fixe d'un coup le style, la
taille, la forme et le contenu des boutons ; il réinitialise les icônes, libellés
et couleurs personnalisés.

Exemples :

Les tâches d'Anna, en retard et du jour seulement, avec les points :

```yaml
type: custom:hopla-user-todo-card
entity: todo.hopla_taches_de_anna
title: Anna
display_filters: [overdue, today]
show_points: true
```

La liste de la maison : seulement l'étiquette « maison », triée par nom, des gros
boutons pleins :

```yaml
type: custom:hopla-user-todo-card
entity: todo.hopla_toutes_les_taches
labels: [maison]
sort_by: name
button_style: filled
button_size: normal
button_content: icon_and_label
```

Une liste en lecture seule (rien à cocher) pour un écran d'information :

```yaml
type: custom:hopla-user-todo-card
entity: todo.hopla_toutes_les_taches
show_complete: false
show_postpone: false
show_due_date: false
show_reassign: false
```

## Langue et mise à jour des cartes

Les cartes suivent la langue de Home Assistant (français ou anglais). Leurs textes
sont dans [`frontend/locales`](../custom_components/hopla/frontend/locales), un
fichier par langue. Après une mise à jour de l'intégration, un tableau de bord
ouvert se recharge tout seul une fois.

## Icônes des tâches, récompenses, projets et routines

La carte dessine l'icône choisie dans Hopla pour chaque tâche, récompense,
projet, routine et défi. Les dessins et la liste des identifiants sont une
copie du catalogue de Hopla, dans `custom_components/hopla/frontend/icons/` :
une icône que la carte ne connaît pas s'affiche avec l'icône par défaut de son
type. Quand Hopla ajoute des icônes, on met la copie à jour avec :

```sh
python3 scripts/sync-icons.py /chemin/vers/hopla-web
```

Exemple : après l'ajout des icônes « balai », « chien » ou « valise » dans
Hopla, une tâche qui les utilise s'affiche sur la carte avec le bon dessin dès
que la version de l'intégration qui embarque la copie est installée.

## Couleurs des cartes

La carte des tâches d'un membre définit les mêmes variables que la carte famille.

Les cartes reprennent la palette de l'interface web de Hopla : violet `#5B4FE0` pour les actions, vert `#23934F` pour ce qui est fait ou gagné, rouge `#B42318` pour les retraits et les retards graves, carotte `#E8590C` pour les jeux et les moments dépassés, or `#F5B400` pour les hops. Elles sont définies une seule fois, au début de la feuille de style de la carte famille (`--hp-violet`, `--hp-green`, `--hp-red`, `--hp-carrot`, `--hp-gold`, avec une variante `-text` plus foncée pour le texte). Pour ajouter une couleur à la carte, réutilise ces variables plutôt qu'une nouvelle valeur.

## L'objectif de la tribu et les badges

Avec `show_goals`, la carte famille montre sous la période bonus la **jauge
commune** réglée dans Hopla (Gérer › Missions › Objectif commun) : la valeur de
la semaine ou du mois, ce qu'il reste avant la prochaine récompense et les
paliers déjà gagnés. Dans une famille réglée « adultes seulement » (Gérer ›
Famille › Réglages › Type de foyer), le titre devient « Le foyer ». Sans objectif
actif, rien ne s'affiche.

Plus bas, après les quêtes, une ligne par personne montre ses trois derniers
badges (en couleur), combien elle en a (« 7 / 15 ») et une pastille verte quand
il y en a de nouveaux. Les badges viennent de Hopla (série, tâches faites,
chapitres d'Apprendre) ou ont été donnés par un parent.

Les mêmes informations sont dans les attributs du capteur des jeux
(`tribe`, `household`) et de chaque capteur de points (`badges`), et deux
événements permettent de réagir : [`hopla_badge_earned` et
`hopla_tribe_tier_reached`](evenements.md#événements-pour-les-automatisations).

Les badges se montrent sous le rang de chaque personne, dans le podium : la meilleure médaille de chaque série (une flamme pour la régularité, une carotte pour les tâches, un livre pour Apprendre), avec son palier dans une pastille (3 jours, 10 tâches, 20 chapitres). Toucher une médaille affiche son nom. Les minutes de Récré se montrent en pastille « manette » sur la photo.
