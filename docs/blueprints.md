# Blueprints

Les blueprints sont des automatisations prêtes à l'emploi. Ils sont dans
[`blueprints/automation/hopla`](../blueprints/automation/hopla).

## Importer un blueprint

**Paramètres** → **Automatisations et scènes** → **Blueprints** → **Importer un
blueprint**, puis colle l'adresse GitHub du fichier :

| Blueprint | Adresse |
| --- | --- |
| Rappel de tâche | `https://github.com/Nico87LBS/hopla-ha/blob/main/blueprints/automation/hopla/task_reminder.yaml` |
| Demandes à valider | `https://github.com/Nico87LBS/hopla-ha/blob/main/blueprints/automation/hopla/approval_notification.yaml` |
| Enfants à la maison selon l'agenda | `https://github.com/Nico87LBS/hopla-ha/blob/main/blueprints/automation/hopla/custody_calendar.yaml` |

Puis **Créer une automatisation** à partir du blueprint, remplis les champs et
enregistre.

## Rappel de tâche (`task_reminder.yaml`)

Un rappel par personne : crée **une automatisation par personne**. Il se déclenche
à chaque événement `hopla_task_reminder` (voir [evenements.md](evenements.md)) qui
concerne cette personne.

| Champ | Défaut | Explication |
| --- | --- | --- |
| Personne | | Le capteur de points Hopla de la personne à prévenir (`sensor.hopla_points_elena`) |
| Tâches sans personne attribuée | non | Prévenir aussi pour les tâches « pour n'importe qui » |
| Service de notification | vide | Par exemple `notify.mobile_app_telephone_de_nico` : le téléphone de la personne. Vide : seules les autres actions s'exécutent |
| Titre | `⏰ {{ task_name }}` | Titre de la notification |
| Message | modèle | Par exemple « à faire dans 15 min · Matin · jusqu'à 08:00 · 5 points » |
| Autres actions | aucune | Par exemple une annonce sur une enceinte |

Variables disponibles dans le titre, le message et les autres actions :
`task_name`, `quand` (« à faire dans 15 min », « en retard de 1 h », « ouvre dans
10 min »…), `moment`, `fin` (heure de fin), `points` et `person`.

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

## Demandes à valider (`approval_notification.yaml`)

Envoie sur le téléphone d'un parent une notification avec les boutons **Valider** et
**Refuser** pour chaque tâche à valider, chaque demande de récompense et chaque
résultat de défi donné par un enfant. Elle disparaît dès que la demande est traitée,
où que ce soit (téléphone, tableau de bord, Hopla).

| Champ | Défaut | Explication |
| --- | --- | --- |
| Téléphone | | L'appareil de l'appli mobile Home Assistant du parent |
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
