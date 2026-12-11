# Publication d'une version

Pour le mainteneur. Le code est développé, vérifié et fusionné dans le dépôt de
développement (GitLab) ; ce dépôt GitHub n'en est que la copie.

1. Une merge request augmente `version` dans `custom_components/hopla/manifest.json`
   (0.41.1 pour une correction, 0.42.0 pour une nouveauté). Ses contrôles
   (règles, tests Python et des cartes, manifeste) doivent réussir pour qu'elle
   puisse être fusionnée.
2. Après la fusion, le pipeline de `main` repasse les contrôles, puis le job
   `publier-version` crée l'étiquette `vX.Y.Z` et la release du dépôt de
   développement. Une version déjà étiquetée ou inférieure à la plus haute
   n'est jamais republiée.
3. Le miroir copie `main` et l'étiquette ici ; le job attend qu'elle arrive,
   sur le même commit.
4. L'étiquette lance le workflow **Release**, qui publie la release GitHub avec
   les messages des commits depuis la version précédente, et la marque comme
   dernière version.
5. Le job attend que la release soit publiée et visible comme dernière version :
   HACS la propose alors dans Home Assistant (au plus tard à sa prochaine
   vérification, ou avec **Mettre à jour les informations** dans HACS).

En cas d'échec temporaire (GitHub indisponible, miroir en retard), rejouer le
job `publier-version` : il reprend là où il s'est arrêté. Le workflow
**Release** repasse aussi chaque jour et publie une release manquante ; il peut
être lancé à la main (Actions › Release › Run workflow). Les releases
existantes ne sont jamais supprimées ni recréées.
