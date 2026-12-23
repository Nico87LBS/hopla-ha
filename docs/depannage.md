# Dépannage

## « Impossible de se connecter à Hopla » à l'installation

- L'adresse doit être joignable **depuis Home Assistant** : un `localhost` ne
  marche pas si Hopla est sur une autre machine. Essaie dans un terminal de
  Home Assistant : `curl http://ton-serveur:2021`.
- Avec `https`, le certificat doit être valide.
- Le jeton est refusé : recrée-en un (Gérer › Avancé › Jetons d'accès) avec un
  compte de parent.

## « Hopla a refusé le jeton d'API » (réauthentification)

Quand Hopla répond « non autorisé » (jeton supprimé, expiré ou remplacé),
Home Assistant n'insiste pas : l'intégration passe en « À reconfigurer » et une
notification apparaît dans **Paramètres › Appareils et services**.

1. Crée un nouveau jeton dans Hopla (**Gérer › Avancé › Jetons d'accès**).
2. Clique sur **Reconfigurer** à côté de Hopla et colle-le.

L'intégration se recharge toute seule ; les tâches, les entités et les
automatisations sont conservées.

## Hopla a changé d'adresse

**Paramètres › Appareils et services › Hopla › ⋮ › Reconfigurer** : saisis la
nouvelle adresse (par exemple `https://hopla.example.fr`). Le jeton est gardé et
l'intégration se recharge. Une adresse déjà utilisée par une autre entrée
Hopla est refusée.

## Les cartes n'apparaissent pas dans la liste

- Redémarre Home Assistant après l'installation par HACS.
- Vide le cache du navigateur ou de l'appli (l'appli Home Assistant : Paramètres →
  Application → Vider le cache de l'interface).
- Un tableau de bord ouvert se recharge tout seul une fois après une mise à jour.

## Une tâche n'apparaît pas sur la carte

- Elle est plus loin que **« Nombre de jours de tâches à venir »** : augmente-le, ou `0`.
- Elle est « déclenchée de l'extérieur » et n'a pas de date : une automatisation
  doit lui en donner une.
- L'enfant est « pas là » (`switch.hopla_<enfant>_a_la_maison` éteint) : ses tâches
  sont en pause.
- La carte a `labels` ou `members` et ne la retient pas.
- La carte est réglée sur `due: today` et la tâche n'est pas pour aujourd'hui.

## La carte est en retard

- Regarde `binary_sensor.hopla_flux_direct` : s'il est **éteint**, le lien direct avec
  Hopla est coupé et Home Assistant ne relit Hopla que toutes les 5 minutes. Il revient
  seul (nouvel essai après 5 s, puis de plus en plus espacé, 5 minutes au plus) et
  relit alors tout. Le blueprint « flux direct perdu » (voir
  [blueprints.md](blueprints.md)) prévient d'une coupure.
- S'il est allumé, une routine à heures fixes passe à l'heure : Hopla l'annonce
  lui-même (version 1.252.0 ou plus récente de Hopla).

## Un événement n'arrive pas

- Regarde-le en direct : Outils de développement → Événements → « Écouter » avec
  son nom (`hopla_task_reminder`…).
- Les rappels et annonces dont l'heure est passée pendant que Home Assistant était
  arrêté ne sont **pas** envoyés après coup.
- `hopla_routine_reminder` : une routine sans rappel, sans horaires pour un rappel
  compté depuis l'ouverture ou la fin, hors de ses jours ou que tous ont finie
  n'en envoie pas. Les rappels se règlent dans Hopla, dans l'éditeur de la routine.
- `hopla_daily_briefing` : il faut régler l'heure, et il n'est envoyé que s'il y a
  au moins une tâche sans heure.

## Un service est refusé : « Seul un parent peut faire ça »

Des parents sont choisis dans les options et le compte qui appelle n'en est pas un :
ouvre le mode parent (code) sur la tablette, ou appelle le service depuis une
automatisation. Voir [tablette.md](tablette.md).

## « Code faux » ou « trop de codes faux »

Cinq codes faux bloquent pendant cinq minutes. Pour un code oublié, tape un
nouveau code dans les options de l'intégration.

## Les jeux Apprendre ne s'ouvrent pas depuis la tablette

La tablette doit pouvoir ouvrir l'adresse de Hopla réglée dans l'intégration (et en
`https` si Home Assistant l'est). Le lien ne vaut qu'une minute et une fois.

## Les heures sont décalées

Les cartes utilisent le fuseau de la famille réglé dans Hopla. Si la tablette est
ailleurs, la carte famille propose de changer le fuseau de la famille. Voir
[tablette.md](tablette.md).

## Les mises à jour de Hopla n'arrivent pas dans HACS

HACS vérifie de temps en temps : ouvre l'intégration dans HACS, menu « ⋮ » →
**Mettre à jour les informations**.

## « State attributes for todo… exceed maximum size of 16384 bytes »

Les listes `todo.*` portent en attributs les tâches (`tasks`, `anyone_tasks`),
les tâches terminées (`completed_tasks`) et les membres (`family_members`) : la
carte et les automatisations les lisent. Ces attributs sont **exclus de
l'historique** (recorder), car ils dépassent vite 16 384 octets ; ils restent lisibles
dans l'état courant (`state_attr('todo.all_tasks', 'tasks')`). Les autres attributs
(`config_entry_id`, `hopla_url`, `hopla_user_id`) sont enregistrés normalement.
Pour vérifier : *Outils de développement → États*, la taille ne change pas, mais
l'avertissement n'apparaît plus dans les journaux après le redémarrage.

## Aider à diagnostiquer

**Paramètres › Appareils et services › Hopla › ⋮ › Télécharger les diagnostics** produit un
fichier à joindre à ta demande. Il contient des décomptes (tâches, validations,
récompenses), les réglages et l'état du flux direct, mais **ni l'adresse, ni le jeton,
ni le code parent, ni les comptes Home Assistant des parents ou reliés aux personnes, ni les noms ou les photos**.

Pour aller plus loin, active les journaux détaillés dans `configuration.yaml`, redémarre, puis joins les
lignes `custom_components.hopla` à ta demande :

```yaml
logger:
  logs:
    custom_components.hopla: debug
```
