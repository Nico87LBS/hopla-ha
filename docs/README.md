# Documentation de l'intégration Hopla pour Home Assistant

Cette documentation explique tout ce que l'intégration fait, avec des exemples :
pour une famille qui l'installe, pour qui écrit des automatisations, et pour qui
maintient le dépôt.

## Pour commencer

| Page | Contenu |
| --- | --- |
| [installation.md](installation.md) | Prérequis, création du jeton, HACS, premier réglage, mise à jour |
| [fonctions.md](fonctions.md) | Les fonctions de Hopla face à ce que Home Assistant en montre |
| [reglages.md](reglages.md) | Tous les réglages de l'intégration (parents, code, minutes d'annonce, briefing…) |
| [cartes.md](cartes.md) | La carte famille et la carte des tâches : toutes les options YAML, avec exemples |
| [tablette.md](tablette.md) | Compte « Tablette », mode parent, code, fuseau |

## Pour les automatisations

| Page | Contenu |
| --- | --- |
| [entites.md](entites.md) | Les entités, tous leurs attributs, modèles d'exemple, « enfant pas là » |
| [evenements.md](evenements.md) | Tous les événements avec tous leurs champs, et des exemples |
| [services.md](services.md) | Tous les services avec leurs champs et des exemples |
| [blueprints.md](blueprints.md) | Les blueprints et leurs champs |
| [automatisations.md](automatisations.md) | Recettes prêtes à copier |
| [annonces-vocales-sonos.md](annonces-vocales-sonos.md) | Annonces à voix haute sur une enceinte (Sonos et Music Assistant) |

## Aussi

| Page | Contenu |
| --- | --- |
| [idees-taches-et-recompenses.md](idees-taches-et-recompenses.md) | Un exemple de barème de tâches et de récompenses |
| [depannage.md](depannage.md) | Les problèmes courants et leurs solutions |
| [publication.md](publication.md) | Pour le mainteneur : comment une version est publiée |

Le fonctionnement de Hopla lui-même (tâches, jeux, Apprendre, API) est décrit dans
la documentation du serveur Hopla.

## Vocabulaire

| Mot | Sens |
| --- | --- |
| Membre | Une personne de la famille dans Hopla (enfant ou parent) |
| Moment, créneau | Une tâche faite plusieurs fois par jour (matin, midi, soir) a un moment par fois |
| Routine | Des tâches à faire dans l'ordre, parfois avec des horaires |
| Monnaie de la famille | Ce que la famille gagne : hops, points, étoiles, carottes… (choisi dans Hopla) |
| Mode parent | Ouvert avec le code sur la tablette, pour deux minutes |
| Bonus chrono | Des points en plus si la tâche est faite vite |
| Enfant « pas là » | Un enfant absent (garde partagée) : ses tâches sont en pause |
