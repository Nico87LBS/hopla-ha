# Blueprints

Les blueprints sont des automatisations prêtes à l'emploi. Ils sont dans
[`custom_components/hopla/blueprints/automation/hopla`](../custom_components/hopla/blueprints/automation/hopla).

## Installation automatique

Tu n'as rien à importer : à chaque démarrage, l'intégration copie ses blueprints
dans `config/blueprints/automation/hopla/`. Ils apparaissent tout de suite dans
**Paramètres** → **Automatisations et scènes** → **Blueprints**.

- Un blueprint manquant est posé.
- Un blueprint que tu n'as pas modifié est mis à jour avec la nouvelle version de
  l'intégration.
- Un blueprint que tu as modifié à la main **n'est jamais écrasé**.
- Un blueprint que tu as **supprimé** ne revient pas au démarrage suivant (seule
  l'action ci-dessous avec `overwrite: true` le repose).

Pour forcer la mise à jour de tous, y compris ceux que tu as modifiés (tes
modifications sont alors perdues), appelle l'action :

```yaml
action: hopla.install_blueprints
data:
  overwrite: true
response_variable: resultat
```

La réponse dit, pour chaque fichier : `installed` (posé), `updated` (mis à jour),
`kept` (gardé car modifié), `removed` (supprimé par toi, donc pas reposé) ou `unchanged` (déjà à jour). L'action est réservée aux
parents (voir [tablette.md](tablette.md)).

Ensuite, **Créer une automatisation** à partir du blueprint, remplis les champs et
enregistre.

## Importer à la main (si tu préfères)

**Paramètres** → **Automatisations et scènes** → **Blueprints** → **Importer un
blueprint**, puis colle l'adresse GitHub du fichier :

| Blueprint | Adresse |
| --- | --- |
| Rappel de tâche | `https://github.com/Nico87LBS/hopla-ha/blob/main/custom_components/hopla/blueprints/automation/hopla/task_reminder.yaml` |
| Demandes à valider | `https://github.com/Nico87LBS/hopla-ha/blob/main/custom_components/hopla/blueprints/automation/hopla/approval_notification.yaml` |
| Enfants à la maison selon l'agenda | `https://github.com/Nico87LBS/hopla-ha/blob/main/custom_components/hopla/blueprints/automation/hopla/custody_calendar.yaml` |
| Tâches du jour le matin | `https://github.com/Nico87LBS/hopla-ha/blob/main/custom_components/hopla/blueprints/automation/hopla/morning_briefing.yaml` |
| Flux direct perdu | `https://github.com/Nico87LBS/hopla-ha/blob/main/custom_components/hopla/blueprints/automation/hopla/live_lost.yaml` |
| Félicitations | `https://github.com/Nico87LBS/hopla-ha/blob/main/custom_components/hopla/blueprints/automation/hopla/celebration.yaml` |

## Page ouverte au clic

Tous les blueprints qui notifient un téléphone ont le champ **Page ouverte au clic** :
toucher la notification ouvre cette page dans l'appli Home Assistant (Android et iPhone).
Donne le chemin de ton tableau de bord, tel qu'il s'affiche dans la barre d'adresse
après le nom du serveur. Sans réglage, c'est la page d'accueil qui s'ouvre.

```yaml
use_blueprint:
  path: hopla/approval_notification.yaml
  input:
    notify_device: 0123456789abcdef0123456789abcdef
    click_url: /dashboard-taches/taches
```

## Rappel de tâche (`task_reminder.yaml`)

Un rappel par personne : crée **une automatisation par personne**. Il se déclenche
à chaque événement `hopla_task_reminder` (voir [evenements.md](evenements.md)) qui
concerne cette personne.

| Champ | Défaut | Explication |
| --- | --- | --- |
| Personne | | Le capteur de points Hopla de la personne à prévenir (`sensor.hopla_points_elena`) |
| Tâches sans personne attribuée | non | Prévenir aussi pour les tâches « pour n'importe qui » |
| Service de notification | vide | Par exemple `notify.mobile_app_telephone_de_nico` : le téléphone de la personne. Vide : seules les autres actions s'exécutent |
| Page ouverte au clic | `/` | La page ouverte en touchant la notification, par exemple `/dashboard-taches/taches` (voir [plus haut](#page-ouverte-au-clic)) |
| Boutons Fait et Plus tard | oui | Ajoute les deux boutons à la notification (voir ci-dessous). Sans effet si le service de notification est vide |
| Bouton Fait / Bouton Plus tard | « ✅ Fait » / « ⏰ Plus tard » | Le texte des boutons |
| Délai de « Plus tard » | 10 minutes | Au bout de ce délai, la notification revient |
| Titre | `⏰ {{ task_name }}` | Titre de la notification |
| Message | modèle | Par exemple « à faire dans 15 min · Matin · jusqu'à 08:00 · 5 points » |
| Autres actions | aucune | Par exemple une annonce sur une enceinte |

Variables disponibles dans le titre, le message et les autres actions :
`task_name`, `quand` (« à faire dans 15 min », « en retard de 1 h », « ouvre dans
10 min »…), `moment`, `fin` (heure de fin), `points` et `person`.

### Les boutons Fait et Plus tard

Sur le téléphone (appli mobile Home Assistant), la notification porte deux boutons :

- **✅ Fait** termine la tâche **au nom de la personne choisie** (`hopla.complete_task`
  avec `completed_by`), sans ouvrir l'appli : les hops, les séries et les routines
  suivent, et une tâche à valider attend un parent comme d'habitude.
- **⏰ Plus tard** garde la tâche à faire et fait **revenir la notification** après le
  délai choisi (10 minutes par défaut), jusqu'à **trois fois** en tout. Si la tâche
  est terminée entre-temps, où que ce soit (Hopla, carte, liste, autre téléphone), la
  notification disparaît et rien ne revient.

Si personne ne répond, l'automatisation s'arrête au bout de **2 heures**. Les autres
actions (une annonce sur une enceinte, par exemple) partent tout de suite, avant la
notification. Décoche « Boutons Fait et Plus tard » pour retrouver la notification
simple d'avant. Chaque rappel qui attend une réponse est une exécution en cours de
l'automatisation, qui est maintenant en mode parallèle (50 au plus) ; un
redémarrage de Home Assistant les interrompt, la notification reste sans effet.

Exemple : un rappel pour Elena sur son téléphone **et** une annonce sur la Sonos :

```yaml
use_blueprint:
  path: hopla/task_reminder.yaml
  input:
    member: sensor.hopla_points_elena
    notify_service: notify.mobile_app_telephone_elena
    title: "⏰ {{ task_name }}"
    extra_actions:
      - action: script.annonce_hopla
        data:
          message: "Elena, {{ quand }} : {{ task_name }}."
```

Le serveur Hopla n'envoie aucune notification : c'est ce blueprint (ou une
automatisation écrite à la main) qui prévient.

## Tâches du jour le matin (`morning_briefing.yaml`)

Envoie à une personne, chaque matin, ses tâches du jour **sans heure** (celles
qu'aucun rappel n'annonce, y compris les tâches en retard), à partir de l'événement
`hopla_daily_briefing` (voir [evenements.md](evenements.md)). Rien n'est envoyé si
elle n'a aucune tâche ce jour-là. Crée **une automatisation par personne**.

Il faut d'abord régler **l'heure du briefing du matin** dans Paramètres → Appareils et
services → Hopla → Configurer (vide : pas de briefing), voir [reglages.md](reglages.md).

| Champ | Défaut | Explication |
| --- | --- | --- |
| Personne | | Le capteur de points Hopla de la personne (`sensor.hopla_points_elena`) |
| Tâches sans personne attribuée | non | Ajoute à la liste les tâches « pour n'importe qui » |
| Service de notification | vide | Par exemple `notify.mobile_app_telephone_de_nico`. Vide : seules les autres actions s'exécutent |
| Page ouverte au clic | `/` | La page ouverte en touchant la notification, par exemple `/dashboard-taches/taches` (voir [plus haut](#page-ouverte-au-clic)) |
| Titre | `☀️ Tes tâches du jour` | Titre de la notification |
| Message | `3 tâches : ranger ta chambre, …` | Variables : `count`, `taches` (la liste des noms), `person`, `late` (nombre de tâches en retard) |
| Autres actions | aucune | Par exemple une annonce sur une enceinte, avec les mêmes variables |

Exemple : le matin d'Elena sur son téléphone, avec les tâches pour tout le monde.

```yaml
use_blueprint:
  path: hopla/morning_briefing.yaml
  input:
    member: sensor.hopla_points_elena
    include_unassigned: true
    notify_service: notify.mobile_app_telephone_elena
    message: >-
      {{ person }}, {{ count }} tâche{{ 's' if count > 1 }} aujourd'hui :
      {{ taches | join(', ') }}{% if late %} (dont {{ late }} en retard){% endif %}.
```

## Demandes à valider (`approval_notification.yaml`)

Envoie sur le téléphone d'un parent une notification avec les boutons **Valider** et
**Refuser** pour chaque tâche à valider, chaque demande de récompense et chaque
résultat de défi donné par un enfant. Elle disparaît dès que la demande est traitée,
où que ce soit (téléphone, tableau de bord, Hopla).

| Champ | Défaut | Explication |
| --- | --- | --- |
| Téléphone | | L'appareil de l'appli mobile Home Assistant du parent |
| Page ouverte au clic | `/` | La page ouverte en touchant la notification, par exemple `/dashboard-taches/taches` (voir [plus haut](#page-ouverte-au-clic)) |
| Bouton Valider / Bouton Refuser | « ✅ Valider » / « ❌ Refuser » | Le texte des boutons |
| Demandes de récompense | oui | Notifier aussi les récompenses demandées |
| Résultats de défis | oui | Notifier aussi les résultats de défis notés |

Pour deux parents, crée une automatisation par téléphone.

## Enfants à la maison selon l'agenda (`custody_calendar.yaml`)

Met les tâches des enfants en pause hors des événements d'un agenda (garde partagée,
par exemple). Un enfant est « à la maison » pendant un événement dont le titre
contient le mot choisi. Voir « Enfant pas là » dans [entites.md](entites.md).

| Champ | Défaut | Explication |
| --- | --- | --- |
| Agenda | | L'agenda qui contient les jours de présence |
| Mot dans le titre de l'événement | `filles` | Sans tenir compte des majuscules |
| Enfants | | Les interrupteurs `switch.hopla_<enfant>_a_la_maison` des enfants concernés |

Exemples de titres reconnus avec le mot `filles` : « Semaine des filles »,
« Les Filles chez papa ». L'état est recalculé au démarrage de Home Assistant, à
chaque début ou fin d'événement, quand l'agenda revient après une coupure, et
toutes les heures par sécurité.

## Flux direct perdu (`live_lost.yaml`)

Prévient quand Home Assistant ne reçoit plus les changements de Hopla en direct
depuis un certain temps (une minute par défaut), et, si tu le veux, quand le flux
revient. Il surveille `binary_sensor.hopla_flux_direct` (voir « Flux direct » dans
[entites.md](entites.md)). Une coupure plus courte que la durée choisie ne prévient
pas, et le message de retour ne part qu'après une coupure qui avait prévenu.

| Champ | Défaut | Explication |
| --- | --- | --- |
| Capteur du flux direct | | `binary_sensor.hopla_flux_direct` |
| Durée de la coupure avant de prévenir | 1 minute | Au-delà, la notification part |
| Service de notification | vide | Par exemple `notify.mobile_app_telephone_de_nico`. Vide : seules les autres actions s'exécutent |
| Page ouverte au clic | `/` | La page ouverte en touchant la notification, par exemple `/dashboard-taches/taches` (voir [plus haut](#page-ouverte-au-clic)) |
| Titre / Message quand le flux est perdu | « ⚠️ Hopla : flux direct perdu » | Le modèle `{{ minutes }}` donne la durée en minutes |
| Prévenir aussi au retour | oui | Une notification quand le flux revient |
| Titre / Message au retour du flux | « ✅ Hopla : flux direct revenu » | `{{ minutes }}` : durée de la coupure |
| Autres actions | aucune | Par exemple une annonce sur une enceinte. `trigger.id` vaut `lost` ou `back` |

Exemple :

```yaml
use_blueprint:
  path: hopla/live_lost.yaml
  input:
    live_sensor: binary_sensor.hopla_flux_direct
    notify_service: notify.mobile_app_telephone_de_nico
```

## Félicitations (`celebration.yaml`)

Encourage une personne quand elle réussit quelque chose dans Hopla : un nouveau
rang (`hopla_rank_up`), une quête réussie (`hopla_quest_completed`), un défi gagné
(`hopla_challenge_won`) et, si tu le veux, chaque tâche terminée
(`hopla_task_completed`). Crée **une automatisation par personne**. Pour une
famille sans enfants, elle sert tout autant aux adultes qui jouent le jeu des
points.

| Champ | Défaut | Explication |
| --- | --- | --- |
| Personne | | Le capteur de points Hopla de la personne à féliciter (`sensor.hopla_points_elena`) |
| Nouveau rang | oui | Félicite à chaque rang, et à chaque étoile ⭐ |
| Quête réussie | oui | |
| Défi gagné | oui | |
| Tâche terminée | non | Un message à chaque tâche : à réserver à qui aime ça |
| Service de notification | vide | Par exemple `notify.mobile_app_telephone_elena`. Vide : seules les autres actions s'exécutent |
| Page ouverte au clic | `/` | La page ouverte en touchant la notification, par exemple `/dashboard-taches/taches` (voir [plus haut](#page-ouverte-au-clic)) |
| Autres actions | aucune | Par exemple une annonce sur une enceinte |

Variables disponibles dans les autres actions : `message` (« Elena devient « Grand
Hop » et gagne une étoile ⭐. »), `title`, `person` et `kind` (`rank`, `quest`,
`challenge` ou `task`).

Exemple : fêter Elena par une annonce sur la Sonos et un message sur son téléphone :

```yaml
use_blueprint:
  path: hopla/celebration.yaml
  input:
    member: sensor.hopla_points_elena
    notify_service: notify.mobile_app_telephone_elena
    extra_actions:
      - action: script.annonce_hopla
        data:
          message: "{{ message }}"
```
