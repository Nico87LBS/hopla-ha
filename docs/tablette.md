# Mode tablette et sécurité

Une tablette murale que toute la famille touche doit laisser les enfants cocher
leurs tâches et demander des récompenses, mais pas valider leurs propres points.
Hopla protège pour cela les actions réservées aux parents.

## Mise en place, pas à pas

1. Dans Home Assistant, crée un utilisateur dédié à la tablette qui **n'est pas
   administrateur**, par exemple « Tablette » (Paramètres → Personnes → Utilisateurs).
2. Connecte la tablette avec ce compte et affiche la carte famille
   (`custom:hopla-family-card`, voir [cartes.md](cartes.md)).
3. Dans **Paramètres → Appareils et services → Hopla → Configurer** :
   - **Parents** : coche les comptes Home Assistant des parents (pas « Tablette »).
   - **Code parent** : quatre chiffres.
4. Sur la carte, active `show_approval: true` et, si tu veux, `allow_redeem: true`.

Sans parent choisi, rien ne change : tout le monde garde tous les droits.

## Qui peut quoi

| Action | Tout le monde (tablette) | Parent (compte parent ou mode parent) |
| --- | --- | --- |
| Terminer une tâche, demander une récompense | ✓ | ✓ |
| Voir l'historique des points, le détail d'un rang, les jeux | ✓ | ✓ |
| Valider ou refuser une tâche | | ✓ |
| Créer, modifier, passer, repousser, supprimer une tâche | | ✓ |
| Valider une demande de récompense | | ✓ |
| Donner un bonus ou une pénalité | | ✓ |
| Lancer ou arrêter un bonus chrono | | ✓ |
| Valider un résultat de défi | | ✓ |
| Changer le fuseau horaire de la famille | | ✓ |

Les automatisations comptent comme des parents, puisque ce sont eux qui les
écrivent : un service appelé depuis une automatisation n'a pas besoin du code.

## Le mode parent

- Sur la tablette, le cadenas en haut à droite de la carte famille ouvre le pavé
  du code parent.
- Avec le bon code, le **mode parent** s'ouvre pour **deux minutes**. Le temps qui
  reste est affiché ; une touche le referme avant l'heure. Il se referme aussi tout
  seul. Le capteur `binary_sensor.hopla_mode_parent` est allumé tant qu'il est ouvert.
- Les boutons Valider et Refuser, les bonus et pénalités n'apparaissent qu'en mode
  parent (ou pour un compte parent).
- Après **cinq codes faux**, il faut attendre **cinq minutes**. Redémarrer Home Assistant ne remet pas les essais à zéro, et l’attribut `locked_out_until` du capteur « Mode parent » dit jusqu’à quand le code est refusé.
- Seul un condensé du code est enregistré, jamais le code lui-même. Pour le changer,
  retape un nouveau code dans les options ; vide, le champ garde l'ancien.

Depuis une automatisation, on peut aussi ouvrir et refermer le mode parent :

```yaml
action: hopla.unlock_parent_mode
data:
  pin: "1234"
```

```yaml
action: hopla.lock_parent_mode
```

## Les récompenses sur la tablette

Une récompense échangée depuis la tablette devient une **demande** : les points ne
sont dépensés qu'une fois qu'un parent l'a validée (sur la carte en mode parent,
dans Hopla, ou depuis la notification du blueprint
[`approval_notification`](blueprints.md)). En attendant, la photo de l'enfant
montre un sablier sur la récompense. Un parent qui échange une récompense la valide
tout de suite.

## Les jeux Apprendre depuis la tablette

La manette de la fenêtre d'un enfant ouvre ses jeux en plein écran, sans code
parent : la tablette demande à Hopla un lien valable **une fois et une minute**, qui
ne permet que de jouer. La croix en haut à droite revient à la carte. La tablette
doit pouvoir ouvrir l'adresse de Hopla réglée dans l'intégration (en `https` si
Home Assistant l'est).

## Heure de la famille

Les cartes comptent les jours et affichent les heures à l'heure de la famille,
celle choisie dans Hopla, même sur un appareil réglé sur un autre fuseau. Si la
tablette est à l'heure d'ailleurs (en vacances, par exemple), la carte famille
propose de passer la famille à cette heure. Il faut un parent (ou le code parent),
et rien ne change tout seul. « Ignorer sur cette tablette » cache la proposition
tant que la tablette et la famille restent sur ces deux fuseaux. Le même changement
se fait avec le service `hopla.set_family_timezone`.

## Bonnes pratiques

- Ne donne jamais le compte d'un parent à la tablette : utilise le compte « Tablette »
  non administrateur.
- Choisis un code que les enfants ne devinent pas (pas `1234`, ni l'année).
- Mets la tablette en mode kiosque (tableau de bord plein écran) pour qu'on ne
  puisse pas sortir de la carte.
