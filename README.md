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
cartes de tableau de bord. Le serveur Hopla n'envoie aucune notification : elles
passent par Home Assistant (blueprints et automatisations).

## Ce que fait l'intégration

- **Listes de tâches** : toutes les tâches, ou une liste par personne, avec création,
  modification, fin et suppression depuis Home Assistant.
- **Capteurs** : points, rang, série et quêtes de chaque membre ; validations en
  attente, récompenses, bonus et pénalités, jeux du jour (tâche surprise, période
  bonus, défis, routines).
- **Calendriers** : les échéances à venir et l'historique des tâches faites.
- **Événements** : tâche terminée, rappel, début et fin d'une routine, briefing du
  matin, rang gagné, défi, bonus chrono… pour tes automatisations.
- **Services** : terminer, valider, créer une tâche, donner un bonus, lancer un
  chrono, ouvrir les jeux…
- **Cartes** pour tableau de bord : la **carte famille** (podium, tâches du jour,
  récompenses, validations) pensée pour une tablette murale, et la **carte des
  tâches d'un membre**.
- **Sécurité de la tablette** : compte « Tablette », code parent, mode parent.
- **Synchro en temps réel** : un changement dans Hopla arrive en quelques secondes.
- **Blueprints** : rappel de tâche, notification avec boutons Valider et Refuser,
  garde partagée selon un agenda, alerte quand le flux direct est perdu.

## Démarrage rapide

Il faut un serveur Hopla 1.29.0 ou plus et Home Assistant 2024.2 ou plus.

1. Dans Hopla, crée un jeton : **Gérer › Avancé › Jetons d'accès** (avec un compte de
   parent).
2. Dans HACS : menu « ⋮ » → **Dépôts personnalisés** → ajoute
   `https://github.com/Nico87LBS/hopla-ha`, catégorie **Intégration** → installe
   « Hopla » → redémarre Home Assistant.
3. **Paramètres** → **Appareils et services** → **Ajouter une intégration** →
   **Hopla** : l'adresse du serveur (par exemple `http://ton-serveur:2021`) et le jeton.
4. Sur un tableau de bord, ajoute la carte « Hopla, famille » :

```yaml
type: custom:hopla-family-card
```

Le détail de chaque étape est dans [docs/installation.md](docs/installation.md).

## Documentation

| Je veux… | Page |
| --- | --- |
| Installer et mettre à jour | [docs/installation.md](docs/installation.md) |
| Connaître tous les réglages | [docs/reglages.md](docs/reglages.md) |
| Régler les cartes (chaque option, des exemples) | [docs/cartes.md](docs/cartes.md) |
| Protéger la tablette (compte, mode parent, code) | [docs/tablette.md](docs/tablette.md) |
| Savoir ce que l'intégration crée (entités, attributs) | [docs/entites.md](docs/entites.md) |
| Écrire des automatisations avec les événements | [docs/evenements.md](docs/evenements.md) |
| Appeler les services | [docs/services.md](docs/services.md) |
| Importer un blueprint | [docs/blueprints.md](docs/blueprints.md) |
| Copier des recettes | [docs/automatisations.md](docs/automatisations.md) |
| Faire annoncer les tâches à voix haute | [docs/annonces-vocales-sonos.md](docs/annonces-vocales-sonos.md) |
| Des idées de tâches et de récompenses | [docs/idees-taches-et-recompenses.md](docs/idees-taches-et-recompenses.md) |
| Résoudre un problème | [docs/depannage.md](docs/depannage.md) |
| Publier une version (mainteneur) | [docs/publication.md](docs/publication.md) |

## Licence

Cette intégration est une version modifiée d'un logiciel libre distribué sous
licence GNU General Public License v3.0, et reste distribuée sous la même
licence : voir le fichier [LICENSE](LICENSE).
