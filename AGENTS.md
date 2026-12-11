# Consignes obligatoires pour les agents — hopla-ha

Intégration Home Assistant de Hopla, installée par HACS depuis le dépôt GitHub public. Le dépôt GitLab (`origin`) est l'unique source : on y crée les branches, les merge requests et les versions. Le dépôt GitHub n'est qu'un miroir de distribution pour HACS, alimenté par GitLab : ne jamais y pousser, ni y ouvrir de PR ou d'issue.

## Branche, version et commits
1. Créer une branche dédiée à partir de `main` à jour ; ne jamais modifier `main` directement.
2. Monter `version` dans `custom_components/hopla/manifest.json` dans chaque merge request qui change autre chose que la documentation, les scripts, les tests ou la CI : correctif → `0.34.0` à `0.34.1`, nouveauté → `0.35.0`.
3. Rédiger **tous** les messages de commit et le titre de la merge request en français, sans préfixe anglais (`fix:`, `feat:`…).
4. Garder le même style visuel que l'interface web de Hopla (têtes et photos avec pastilles d'état).
5. Ne **jamais fusionner** une merge request sans accord explicite de l'utilisateur.

## Documentation
La documentation est dans `README.md` (présentation) et `docs/` (une page par sujet : installation, réglages, cartes, tablette, entités, événements, services, blueprints). Quand une option, une entité, un événement ou un service change, mettre à jour la page correspondante dans la même merge request, en français, avec un exemple. Aucun guide ne doit rester hors du dépôt.

## Contrôles à lancer avant de pousser
Ce sont ceux de `.gitlab-ci.yml`, qui tournent sur chaque merge request GitLab :

```sh
git fetch origin main
PR_TITLE="<titre de la merge request>" bash scripts/check-french.sh origin/main
bash scripts/check-version.sh origin/main
python3 scripts/check-manifest.py
python -m unittest discover -s tests -v
for t in tests/test_*.mjs; do node --experimental-default-type=module "$t" || exit 1; done
```

Les tests `*_dom.mjs` demandent `happy-dom` : `npm install --prefix /tmp/hopla-card-tests --no-package-lock happy-dom@20.14.5` puis `DOM_TEST_MODULE=/tmp/hopla-card-tests/node_modules/happy-dom/lib/index.js`. Les tests attendent `TZ=Europe/Brussels`.

## Où voir le résultat de la CI
Sur la merge request GitLab : pousser la branche avec `git push -o ci.skip`, puis créer la merge request (un seul pipeline). Corriger tant que le pipeline est rouge ; la fusion est refusée sans pipeline vert. Sur GitHub ne restent que la validation HACS (`validate.yml`) et la publication des releases (`release.yml`), déclenchées par le miroir.

## Publication
La version est publiée par le job `publier-version` du pipeline de `main` (étiquette, attente du miroir puis de la release GitHub) : voir `docs/publication.md`. Ne jamais créer d'étiquette ni de release à la main sur GitHub.
