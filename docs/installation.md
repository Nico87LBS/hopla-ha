# Installation

Cette page explique, pas à pas, comment installer l'intégration Hopla dans Home
Assistant, la relier à ton serveur Hopla, et la mettre à jour.

## Ce qu'il te faut

| Élément | Version | Pourquoi |
| --- | --- | --- |
| Un serveur Hopla | 1.29.0 ou plus | L'intégration lui parle par son API et reçoit ses changements en direct |
| Home Assistant | 2024.2 ou plus | Version minimale des listes de tâches et des cartes |
| HACS | récent | Pour installer et mettre à jour l'intégration (sinon, copie à la main) |
| Un compte Hopla de **parent** | | Il crée le jeton d'API ; les actions de la tablette (valider, bonus…) s'y font en son nom |

Le fonctionnement de Hopla lui-même (tâches, jeux, Apprendre, API) est décrit
dans la documentation du serveur Hopla. Cette documentation-ci ne parle que de
l'intégration Home Assistant.

## 1. Créer un jeton d'API dans Hopla

1. Ouvre Hopla avec ton compte de parent.
2. Va dans **Gérer › Avancé › Jetons d'accès**, puis crée un jeton (donne-lui un
   nom reconnaissable, par exemple « Home Assistant »).
3. Copie-le tout de suite : il n'est affiché qu'une fois.

Le jeton agit au nom du compte qui l'a créé. Prends donc un compte de parent :
c'est lui qui permettra à la tablette de valider une tâche ou de donner un
bonus. Une tâche « pour n'importe qui » terminée depuis Home Assistant est créditée
au propriétaire du jeton.

## 2. Installer l'intégration avec HACS

1. Ouvre **HACS** dans Home Assistant.
2. Menu « ⋮ » → **Dépôts personnalisés**.
3. Ajoute `https://github.com/Nico87LBS/hopla-ha`, catégorie **Intégration**.
4. Cherche « Hopla » dans HACS, ouvre-la, puis **Télécharger**.
5. **Redémarre Home Assistant** (Paramètres → Système → Redémarrer).

Sans HACS : copie le dossier `custom_components/hopla` de ce dépôt dans le dossier
`config/custom_components/` de Home Assistant, puis redémarre.

## 3. Ajouter l'intégration

**Paramètres** → **Appareils et services** → **Ajouter une intégration** →
cherche **Hopla**.

Deux écrans se suivent :

1. **Connexion** : l'adresse du serveur et le jeton d'API.
2. **Organisation des tâches** : combien de tâches montrer et quelles listes créer.

| Champ | Exemple | Explication |
| --- | --- | --- |
| Adresse du serveur Hopla | `http://192.168.1.20:2021` ou `https://hopla.example.fr` | L'adresse que Home Assistant utilise pour joindre Hopla. Avec `https`, les liens des jeux Apprendre ouverts depuis la tablette fonctionnent aussi quand Home Assistant est lui-même en `https` |
| Jeton d'API | `dt_…` | Celui de l'étape 1 |
| Nombre de jours de tâches à venir | `7` | Jusqu'à combien de jours à l'avance les tâches sont chargées. `0` charge toutes les tâches |
| Afficher les tâches sans échéance | coché | Les tâches sans date restent visibles |
| Liste « Toutes les tâches » | coché | Crée `todo.hopla_toutes_les_taches` |
| Une liste par personne | décoché | Crée une liste `todo.hopla_taches_de_<prénom>` par membre |

Les réglages complets, y compris ceux qu'on ne trouve qu'après coup (parents,
code, annonces, briefing), sont détaillés dans [reglages.md](reglages.md).

Si l'écran affiche « Impossible de joindre Hopla » : l'adresse n'est pas
joignable depuis Home Assistant. S'il affiche « Hopla a refusé ce jeton
d'API » : le jeton est faux ou supprimé. Un même serveur ne peut être ajouté
qu'une fois. Voir [depannage.md](depannage.md).

## 4. Ajouter les cartes à un tableau de bord

Les cartes sont fournies avec l'intégration et se chargent toutes seules : il n'y
a aucune ressource à déclarer. Dans un tableau de bord, **Modifier** → **Ajouter
une carte** → cherche « Hopla » : « Hopla, famille » (tablette) et « Hopla,
tâches d'un membre ». Les options sont décrites dans [cartes.md](cartes.md).

## Mettre à jour

Chaque version de l'intégration est publiée comme une *release* GitHub
(étiquette `vX.Y.Z`, la même version que `manifest.json`). HACS la voit et crée
une entité de mise à jour, `update.hopla_update`. Home Assistant l'affiche dans
**Paramètres**, avec un badge ; on l'installe d'une touche, puis on redémarre.

Après le redémarrage, un tableau de bord ouvert (navigateur, appli ou tablette)
se recharge tout seul une fois pour prendre les nouvelles cartes.

Pour être prévenu sur ton téléphone, une automatisation sur cette entité suffit :

```yaml
alias: Hopla - mise à jour disponible
triggers:
  - trigger: state
    entity_id: update.hopla_update
    to: "on"
actions:
  - action: notify.mobile_app_ton_telephone
    data:
      title: "Mise à jour de Hopla"
      message: >-
        La version {{ state_attr('update.hopla_update', 'latest_version') }} est disponible
        (installée : {{ state_attr('update.hopla_update', 'installed_version') }}).
```

L'icône et le logo de l'intégration (clair et sombre) sont fournis dans
`custom_components/hopla/brand/`. Home Assistant les affiche à partir de la
version 2026.3.

## Désinstaller

**Paramètres** → **Appareils et services** → **Hopla** → menu « ⋮ » → **Supprimer**,
puis supprime l'intégration dans HACS. Rien n'est supprimé dans Hopla : les tâches,
les points et les récompenses restent sur le serveur.
