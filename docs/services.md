# Services

Tous les services de l'intégration s'appellent `hopla.<nom>`. On les utilise dans
une automatisation, un script, un bouton de tableau de bord, ou pour essayer :
**Outils de développement** → **Actions**.

Chaque service accepte en plus `config_entry_id` (facultatif) : l'identifiant de
l'intégration, utile seulement si tu as plusieurs serveurs Hopla. Les identifiants
de tâche (`task_id`), de membre (`user_id`), de récompense (`reward_id`) sont ceux
de Hopla : tu les lis dans les attributs des capteurs (`task_id`,
`hopla_member_id`, `rewards[].id`…).


## Liste des services

| Service | Rôle | Réservé aux parents |
| --- | --- | --- |
| `hopla.complete_task` | Terminer une tâche, éventuellement pour un membre (`completed_by`). Une tâche à valider attend un parent, et la réponse contient `pending_approval: true`. Une tâche déjà faite pour son échéance n'est pas refaite (pas de points en double) : la réponse contient `already_done: true`, sans erreur. `early: true` la fait exprès en avance | |
| `hopla.complete_assigned_task` | Terminer une tâche pour son membre assigné | |
| `hopla.redeem_reward` | Échanger une récompense pour un membre (`user_id`). Venant d'un parent, c'est validé tout de suite ; sinon c'est une demande (`pending: true`) | |
| `hopla.approve_task` / `hopla.reject_task` | Valider ou refuser une tâche en attente. Pour une tâche à créneaux, `slot` (0 pour le premier) vise un seul créneau du jour ; sans `slot`, la validation couvre tous ceux en attente | ✓ |
| `hopla.catch_up_slot` | Cocher pour un enfant (`completed_by`) un créneau du jour (`slot`) : celui en cours, ou un créneau oublié jusqu'à minuit | ✓ |
| `hopla.validate_missed` | Valider après coup une tâche manquée depuis 7 jours au plus : `task_id` et `history_id` (l'`id` de sa ligne `missed` dans `hopla.get_points_history`). L'enfant reçoit les hops (sans bonus chrono) et la routine de ce jour-là, la série, les quêtes et les défis suivent, comme la validation du Bilan sur le web. Demande Hopla 1.274.0 ou plus | ✓ |
| `hopla.start_routine` | Lancer une routine réglée « Démarrer seulement sur un signal » (`routine_id`) pour un ou plusieurs enfants (`user_id`, un ID ou une liste). Hors de ses heures ou un jour où elle ne passe pas, Hopla refuse et l'automatisation reçoit l'erreur | ✓ |
| `hopla.approve_reward` / `hopla.reject_reward` | Valider ou refuser une demande de récompense (`redemption_id`) | ✓ |
| `hopla.submit_challenge_result` | Donner le résultat d'un membre (`user_id`) dans un défi noté en cours (`challenge_id`) : un niveau de l'échelle (`level_key`) ou un nombre (`value`). Un parent le valide ensuite. Une touche sur une tête sur la carte appelle ce service | |
| `hopla.approve_challenge_result` / `hopla.reject_challenge_result` | Valider ou refuser un résultat de défi en attente (`result_id`) | ✓ |
| `hopla.create_task`, `hopla.update_task`, `hopla.delete_task` | Créer, modifier, supprimer une tâche | ✓ |
| `hopla.skip_task`, `hopla.postpone_task` | Passer une tâche à sa prochaine occurrence | ✓ |
| `hopla.adjust_points` | Donner un bonus ou une pénalité à un membre (`user_id`), avec `points` (négatif pour une pénalité) ou un préréglage (`preset_id`), et une raison (`reason`) si tu veux. Une pénalité baisse les points gagnés, donc le rang et le podium, sans jamais faire passer le solde sous zéro | ✓ |
| `hopla.start_chrono` | Lancer un bonus chrono sur une tâche (`task_id`) : `points` en plus (5 par défaut) pour qui la fait, elle ou une de ses copies, dans les `minutes` qui viennent (15 par défaut), une fois par enfant. Le relancer remplace celui en cours. Répond `points` et `ends_at` | ✓ |
| `hopla.stop_chrono` | Arrêter avant l'heure le bonus chrono lancé sur une tâche (`task_id`) | ✓ |
| `hopla.get_points_history` | Lire l'historique des points d'un membre (`user_id`), du plus récent au plus ancien : `limit` lignes (20 par défaut), plus anciennes que la ligne `before` pour remonter. Répond `entries` et `more` | |
| `hopla.open_games` | Donner l'adresse des jeux Apprendre d'un membre (`user_id`), valable une fois et une minute, qui les ouvre sans compte et ne permet que de jouer. Répond `url` et `expires_at` | |
| `hopla.set_family_timezone` | Passer la famille à un autre fuseau horaire (`timezone`, par exemple `Europe/Lisbon`), pour les vacances : les tâches gardent leur heure | ✓ |
| `hopla.undo_task` | Annuler la dernière réalisation d'une tâche (`task_id`) : ses hops sont repris | ✓ |
| `hopla.validate_points` | Confirmer ou corriger les hops qu'un enfant a choisis pour une tâche qu'il a créée (`task_id`, `points`, `flash_points`), ce qui lève l'attente et crédite ce qui était gardé | ✓ |
| `hopla.install_blueprints` | Poser ou mettre à jour les blueprints de Hopla dans Home Assistant (`overwrite: true` remplace aussi ceux que tu as modifiés). Répond, pour chaque fichier, `installed`, `updated`, `kept` ou `unchanged` | ✓ |
| `hopla.unlock_parent_mode` | Ouvrir le mode parent pour deux minutes avec le code (`pin`) | |
| `hopla.lock_parent_mode` | Refermer le mode parent | |

Pour réactiver une tâche archivée avec `hopla.update_task`, mets
`force_unarchive: true`. Pour l'assigner, donne `assigned_to` avec l'ID Hopla d'un
membre, ou `null` pour n'importe qui.

## Rendre une tâche à faire quand un état change

Prépare la tâche dans Hopla (points, personne, répétition « Déclenchée de
l'extérieur » si elle ne doit revenir que sur demande), puis donne-lui une
échéance depuis une automatisation :

```yaml
triggers:
  - trigger: state
    entity_id: binary_sensor.lave_vaisselle_termine
    to: "on"
actions:
  - action: hopla.update_task
    data:
      task_id: 42
      due_date: "{{ now().isoformat() }}"
```

## Détail des champs

### Tâches

| Service | Champs | Notes |
| --- | --- | --- |
| `hopla.complete_task` | `task_id` (obligatoire), `completed_by`, `early` (non par défaut), `performed_at`, `external_id` | `completed_by` : le membre qui l'a faite. Sans lui, c'est le membre assigné, ou le propriétaire du jeton pour une tâche « pour n'importe qui ». `early` : la faire avant son échéance malgré le refus de Hopla pour une tâche déjà faite. `performed_at` : quand elle a vraiment été faite (31 derniers jours). `external_id` : l'identifiant de l'activité dans un autre service, enregistré une seule fois par tâche. Ces deux champs demandent Hopla 1.289.0 ; exemple dans [automatisations.md](automatisations.md#valider-une-course-enregistrée-par-une-montre) |
| `hopla.complete_assigned_task` | `task_id`, `completed_by` | Termine la tâche pour son membre assigné |
| `hopla.create_task` | `name` (obligatoire), `description`, `due_date`, `created_by` | `due_date` au format ISO, par exemple `2026-12-24T18:00:00+01:00` |
| `hopla.update_task` | `task_id`, `name`, `description`, `due_date`, `assigned_to`, `force_unarchive` | `assigned_to` : ID d'un membre, ou `null` pour n'importe qui. `force_unarchive: true` réactive une tâche archivée |
| `hopla.delete_task` | `task_id` | Supprime la tâche |
| `hopla.skip_task` | `task_id`, `completed_by` | Passe à la prochaine occurrence sans enregistrer de fin |
| `hopla.postpone_task` | `task_id` | Passe la tâche à sa prochaine occurrence |
| `hopla.approve_task` | `task_id`, `slot` | `slot` (0 à 5) : un seul créneau du jour ; sans `slot`, tous ceux en attente |
| `hopla.reject_task` | `task_id`, `slot`, `note` | `note` : le motif du refus |
| `hopla.catch_up_slot` | `task_id`, `slot` (obligatoires), `completed_by` | Coche un créneau oublié jusqu'à minuit |
| `hopla.validate_missed` | `task_id`, `history_id` (obligatoires) | Compte faite une tâche manquée depuis 7 jours au plus (voir l'exemple ci-dessous) |

Exemple : valider après coup, depuis une automatisation ou un script, la tâche manquée
dont la ligne du journal (`hopla.get_points_history`) porte l'`id` 214 :

```yaml
action: hopla.validate_missed
data:
  task_id: 5
  history_id: 214
```

Le service est réservé aux parents (compte parent ou mode parent). Au-delà de 7 jours, Hopla
le refuse (`too_old`) ; une ligne qui n'est pas « manquée » aussi (`not_missed`).

### Routines

| Service | Champs | Réponse |
| --- | --- | --- |
| `hopla.start_routine` | `routine_id` (obligatoire), `user_id` (un ID ou une liste ; sans lui, le compte de l'intégration) | |

Dans Hopla, ouvre la routine et active « Démarrer seulement sur un signal » : elle ne
s'ouvre plus d'elle-même, ses heures restent sa fenêtre. L'ID de la routine est le champ `id`
de l'attribut `routines` du capteur de la famille. Exemple : le capteur de porte de la chambre
lance la routine du matin pour Elena entre 7 h et 8 h 30 :

```yaml
automation:
  - alias: Routine du matin d'Elena
    triggers:
      - trigger: state
        entity_id: binary_sensor.porte_chambre_elena
        to: "on"
    actions:
      - action: hopla.start_routine
        data:
          routine_id: 4
          user_id: 2
```

Un bouton, la tablette ou un autre capteur s'utilisent de la même façon. Le service
refuse hors des heures de la routine (erreur visible dans la trace de l'automatisation).
Il demande Hopla 1.255.0 ou plus.

### Récompenses

| Service | Champs | Réponse |
| --- | --- | --- |
| `hopla.redeem_reward` | `reward_id`, `user_id` | `pending: true` si c'est une demande (appel d'un non-parent) |
| `hopla.approve_reward` | `redemption_id` | |
| `hopla.reject_reward` | `redemption_id` | |

### Points et jeux

| Service | Champs | Réponse |
| --- | --- | --- |
| `hopla.adjust_points` | `user_id` (obligatoire), `points` (de −1000 à 1000), `preset_id`, `reason` | |
| `hopla.get_points_history` | `user_id`, `limit` (1 à 100, défaut 20), `before` | `entries` (chacune : `id`, `user_id`, `user_name`, `action`, `points`, `delta`, `reason`, `task_id`, `reward_id`, `created_by`, `created_by_name`, `created_at`, `name`) et `more` |
| `hopla.start_chrono` | `task_id`, `points` (défaut 5), `minutes` (1 à 720, défaut 15) | `points`, `ends_at` |
| `hopla.stop_chrono` | `task_id` | |
| `hopla.open_games` | `user_id` | `url`, `expires_at` |
| `hopla.submit_challenge_result` | `challenge_id`, `user_id`, `level_key` ou `value` | |
| `hopla.approve_challenge_result` | `result_id` | |
| `hopla.reject_challenge_result` | `result_id` | |

### Famille et sécurité

| Service | Champs | Notes |
| --- | --- | --- |
| `hopla.set_family_timezone` | `timezone` | Nom IANA, par exemple `Europe/Lisbon` |
| `hopla.validate_points` | `task_id` (obligatoire), `points`, `flash_points` | Sans valeur, le choix de l'enfant est gardé |
| `hopla.install_blueprints` | `overwrite` (non par défaut) | Un blueprint que tu as modifié reste tel quel tant que tu ne demandes pas `overwrite: true` |
| `hopla.unlock_parent_mode` | `pin` | Quatre chiffres. Cinq codes faux : attendre cinq minutes |
| `hopla.lock_parent_mode` | | |

Un service réservé aux parents appelé par un non-parent (quand des parents sont
choisis) est refusé avec le message « Seul un parent peut faire ça. Ouvre le mode parent avec le code parent. » : voir
[tablette.md](tablette.md). Les automatisations comptent comme des parents.

## Exemples

Donner 10 points de bonus à Anna avec une raison :

```yaml
action: hopla.adjust_points
data:
  user_id: 3
  points: 10
  reason: A aidé à porter les courses
```

Une pénalité avec un préréglage de Hopla (le préréglage fixe les points) :

```yaml
action: hopla.adjust_points
data:
  user_id: 2
  preset_id: 4
  reason: Chambre pas rangée
```

Terminer une tâche pour Elena quand le lave-vaisselle a fini :

```yaml
triggers:
  - trigger: state
    entity_id: binary_sensor.lave_vaisselle_termine
    to: "on"
actions:
  - action: hopla.complete_task
    data:
      task_id: 12
      completed_by: 2
```

Lancer un bonus chrono à 18 h sur la tâche « Ranger la chambre » : 10 points en
plus, 15 minutes :

```yaml
triggers:
  - trigger: time
    at: "18:00:00"
actions:
  - action: hopla.start_chrono
    data:
      task_id: 12
      points: 10
      minutes: 15
```

Lire les 5 dernières lignes de l'historique d'Elena (service avec réponse) :

```yaml
actions:
  - action: hopla.get_points_history
    data:
      user_id: 2
      limit: 5
    response_variable: histoire
  - action: notify.mobile_app_ton_telephone
    data:
      message: >-
        {% for e in histoire.entries %}{{ e.name or e.action }} : {{ e.delta }}
        {% endfor %}
```

Ouvrir les jeux Apprendre d'Anna sur une tablette (l'adresse n'est valable qu'une
fois et une minute) :

```yaml
actions:
  - action: hopla.open_games
    data:
      user_id: 3
    response_variable: jeux
  - action: browser_mod.navigate
    data:
      path: "{{ jeux.url }}"
```

(`browser_mod` est une intégration tierce, à titre d'exemple.)

Passer la famille à l'heure de Lisbonne pour les vacances :

```yaml
action: hopla.set_family_timezone
data:
  timezone: Europe/Lisbon
```
