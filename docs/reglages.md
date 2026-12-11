# Réglages de l'intégration

Tous les réglages se trouvent au même endroit : **Paramètres** → **Appareils et
services** → **Hopla** → **Configurer**. Enregistrer recharge l'intégration
toute seule (les entités reviennent en quelques secondes).

Le serveur et le jeton se choisissent à l'installation (voir
[installation.md](installation.md)) ; pour les changer, supprime l'intégration et
ajoute-la de nouveau.

| Réglage | Valeur par défaut | Rôle |
| --- | --- | --- |
| Parents | aucun | Les comptes Home Assistant autorisés à valider, modifier et dépenser |
| Code parent | aucun | Quatre chiffres qui ouvrent le mode parent sur la tablette |
| Nombre de jours de tâches à venir | `7` | Jusqu'où charger les tâches futures (`0` : toutes) |
| Afficher les tâches sans échéance | oui | Garde les tâches sans date dans les listes |
| Liste « Toutes les tâches » | oui | Crée la liste de toutes les tâches |
| Une liste par personne | non | Crée une liste de tâches par membre |
| Annoncer avant un début ou une fin (minutes) | `10,5` | Les annonces `hopla_time_notice` « avant » |
| Heure du briefing du matin (HH:MM) | vide (désactivé) | Heure de l'événement `hopla_daily_briefing` |
| Tâches du briefing : de qui ? | tout le monde | Les personnes listées dans le briefing |

## Parents et code parent

Voir [tablette.md](tablette.md) pour le détail. En bref :

- **Parents** : choisis les comptes Home Assistant des parents. Sans parent choisi,
  rien n'est protégé : tout le monde garde tous les droits.
- **Code parent** : exactement quatre chiffres. Laisse le champ vide pour garder
  le code actuel. Seul un condensé du code est enregistré, jamais le code.

## Combien de tâches charger

- **Nombre de jours de tâches à venir** : avec `7`, une tâche prévue dans dix jours
  n'apparaît pas encore dans les listes ni sur les cartes. `0` charge tout, utile si
  tu veux voir les tâches mensuelles à l'avance.
- **Afficher les tâches sans échéance** : décoche-le si tu ne veux que des tâches
  datées. Une tâche sans date se fait n'importe quel jour ; elle reste dans « À faire
  aujourd'hui » sur la carte famille. Une tâche « déclenchée de l'extérieur » sans
  date, elle, attend qu'une automatisation lui en donne une (voir
  [automatisations.md](automatisations.md)).

## Les listes

- **Toutes les tâches** : `todo.hopla_toutes_les_taches`, avec création, modification,
  fin et suppression de tâches.
- **Une liste par personne** : `todo.hopla_taches_de_<prénom>`. Pratique pour la
  carte « Liste de tâches » standard de Home Assistant ou pour des assistants vocaux.

Les cartes Hopla n'ont pas besoin de ces listes pour la carte famille ; la carte des
tâches d'un membre, elle, s'appuie sur une liste (voir [cartes.md](cartes.md)).

## Annoncer avant un début ou une fin (minutes)

Une liste de minutes séparées par des virgules, du plus grand au plus petit :
`10,5`. Pour chaque début ou fin (d'une routine qui a des horaires, d'un moment
d'une tâche faite plusieurs fois par jour, d'une tâche avec délai), Hopla envoie un
événement `hopla_time_notice` :

- une fois par durée de la liste, avant l'heure (`kind: before`) ;
- une fois pile à l'heure (`kind: now`), toujours.

Exemples :

| Réglage | Annonces par début ou fin |
| --- | --- |
| `10,5` (défaut) | 10 minutes avant, 5 minutes avant, pile à l'heure |
| `15` | 15 minutes avant, pile à l'heure |
| `30, 10, 2` | 30, 10 et 2 minutes avant, pile à l'heure |
| vide | seulement pile à l'heure |

Seuls les nombres entiers positifs comptent (`;` est accepté comme séparateur).
Une annonce dont l'heure est déjà passée n'est pas envoyée, et celles qui ne
servent plus (routine finie, moment coché) sont annulées. Les événements et leur
utilisation sont détaillés dans [evenements.md](evenements.md).

## Briefing du matin

- **Heure du briefing du matin (HH:MM)** : par exemple `07:30`. Vide : l'événement
  `hopla_daily_briefing` n'est pas envoyé (le capteur reste disponible).
- **Tâches du briefing : de qui ?** : coche une ou plusieurs personnes, et/ou
  « Tâches sans personne ». Tout décoché : tout le monde.

| Choix | Le briefing contient |
| --- | --- |
| rien de coché | les tâches de tout le monde, et celles de personne |
| Elena | seulement les tâches d'Elena |
| Elena et Anna | leurs tâches, pas celles de personne |
| Tâches sans personne | seulement les tâches attribuées à « n'importe qui » |
| Anna + Tâches sans personne | les tâches d'Anna et celles de personne |

Le briefing ne liste que les tâches du jour (et en retard) **qui n'ont aucune
heure** : ni moment, ni délai, ni rappel. Les autres sont déjà annoncées par leurs
rappels et par `hopla_time_notice`.

## Réglages qui se font dans Hopla, pas ici

Beaucoup de choses se règlent dans le serveur Hopla, et l'intégration les suit :

| Dans Hopla | Effet dans Home Assistant |
| --- | --- |
| Rappels d'une tâche (avant, à l'échéance, après ; référence ; heure fixe) | Événements `hopla_task_reminder` |
| Moments d'une tâche (matin, midi, soir) | Pastilles et anneaux sur la carte, `slots_today` |
| Bonus chrono d'une tâche | Pastille violette sur la carte, événements `hopla_chrono_*` |
| Récompenses, limites par période | Capteur `sensor.hopla_recompenses`, cartes |
| Rangs, séries, quêtes, défis, périodes bonus, tâche surprise (Gérer › Missions, Rangs et règles) | Capteur de points, `sensor.hopla_jeux_du_jour`, événements |
| Monnaie de la famille (hops, points, étoiles, carottes, pièces, jetons) | Tous les textes des cartes |
| Fuseau horaire de la famille | Jours et heures des cartes (voir [tablette.md](tablette.md)) |
| Photos des profils (Réglages → Comptes gérés) | Têtes des cartes |
