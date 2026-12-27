#!/usr/bin/env bash
# Publication d'une version de hopla-ha, depuis le pipeline GitLab de main.
#
#   bash scripts/ci/publier_version.sh publier   # job publier-version (main)
#   bash scripts/ci/publier_version.sh verifier  # job controle-publication (MR) : aucune écriture
#
# 1. La version de manifest.json a une étiquette vX.Y.Z sur GitLab, créée ici
#    avec sa release GitLab si elle manque (les contrôles du pipeline ont réussi,
#    sinon ce job ne tourne pas).
# 2. Le miroir GitLab → GitHub copie l'étiquette : on attend qu'elle soit sur
#    GitHub, sur le même commit.
# 3. Son arrivée lance .github/workflows/release.yml, qui publie la release
#    GitHub ; on attend qu'elle soit publiée (ni brouillon ni absente) et que la
#    plus haute version soit la release « latest », celle que HACS propose.
#
# Rejouer le job est sans risque : rien n'est recréé ni dupliqué. Une version
# déjà étiquetée ne change jamais d'étiquette, et une version inférieure à la
# plus haute étiquette est refusée.
#
# Variables : CI_JOB_TOKEN, CI_API_V4_URL, CI_PROJECT_ID, CI_COMMIT_SHA (GitLab),
# HOPLA_HA_GITHUB (propriétaire/dépôt du miroir public), HOPLA_ATTENTE_MAX
# (secondes d'attente du miroir et de la release, 900 par défaut).
set -euo pipefail

mode="${1:-verifier}"
github="${HOPLA_HA_GITHUB:?HOPLA_HA_GITHUB manquant}"
attente_max="${HOPLA_ATTENTE_MAX:-900}"
api_gitlab="$CI_API_V4_URL/projects/$CI_PROJECT_ID"
depot_github="https://github.com/$github.git"

lire_version() { python3 -c 'import json, sys; print(json.load(sys.stdin)["version"])'; }
version=$(lire_version < custom_components/hopla/manifest.json)
echo "$version" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+$' || { echo "Version invalide : $version"; exit 1; }

# Étiquettes vX.Y.Z de GitLab, avec le commit pointé (étiquettes annotées comprises).
etiquettes_gitlab() {
  git ls-remote --tags origin 'refs/tags/v*' | awk '{print $2, $1}' | sed 's#refs/tags/##' \
    | awk '{ n=$1; sub(/\^\{\}$/, "", n); c[n]=$2 } END { for (n in c) print n, c[n] }' \
    | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+ ' || true
}
commit_github() {
  git ls-remote "$depot_github" "refs/tags/$1" "refs/tags/$1^{}" | awk '{print $1}' | tail -1
}
plus_haute() { sort -V | tail -1; }

liste=$(etiquettes_gitlab)
plus_haute_etiquette=$(echo "$liste" | awk 'NF {print $1}' | plus_haute)
etiquette="v$version"
commit_etiquette=$(echo "$liste" | awk -v e="$etiquette" '$1 == e {print $2}')

if [ "$mode" = "verifier" ]; then
  # Essai à blanc sur la dernière version publiée : même chemin de vérification
  # que la publication, sans rien créer.
  if [ -z "$commit_etiquette" ]; then
    [ "$(printf '%s\n%s\n' "$plus_haute_etiquette" "$etiquette" | plus_haute)" = "$etiquette" ] \
      || { echo "La version $version est inférieure à $plus_haute_etiquette."; exit 1; }
    echo "$etiquette n'existe pas encore : elle sera créée après la fusion. Essai sur $plus_haute_etiquette."
  fi
  etiquette="$plus_haute_etiquette"
  commit_etiquette=$(echo "$liste" | awk -v e="$etiquette" '$1 == e {print $2}')
elif [ -z "$commit_etiquette" ]; then
  if [ -n "$plus_haute_etiquette" ] && [ "$(printf '%s\n%s\n' "$plus_haute_etiquette" "$etiquette" | plus_haute)" != "$etiquette" ]; then
    echo "La version $version est inférieure à l'étiquette $plus_haute_etiquette : rien n'est publié."
    exit 1
  fi
  precedente="$plus_haute_etiquette"
  notes=$(git log --no-merges --format='- %s' ${precedente:+"$precedente"..}HEAD | head -50)
  python3 - "$etiquette" "$version" "$notes" > release.json <<'PY'
import json, os, sys
etiquette, version, notes = sys.argv[1:4]
print(json.dumps({"tag_name": etiquette, "ref": os.environ["CI_COMMIT_SHA"], "name": "Hopla " + version,
                  "description": "Version " + version + "\n\n" + (notes or "- Maintenance")}))
PY
  echo "Création de $etiquette et de sa release GitLab sur ${CI_COMMIT_SHA:0:8}"
  curl -fsS -X POST -H "JOB-TOKEN: $CI_JOB_TOKEN" -H "Content-Type: application/json" \
    --data @release.json "$api_gitlab/releases" -o /dev/null
  commit_etiquette="$CI_COMMIT_SHA"
else
  echo "$etiquette existe déjà sur GitLab (${commit_etiquette:0:8}) : vérification de sa publication."
fi

[ -n "$etiquette" ] && [ -n "$commit_etiquette" ] || { echo "Aucune étiquette à vérifier."; exit 1; }

# Attente avec des intervalles croissants (10 s, 20 s, … 60 s au plus).
attendre() {
  local quoi="$1" test="$2" debut=$SECONDS pause=10
  until eval "$test"; do
    if [ $((SECONDS - debut)) -ge "$attente_max" ]; then
      echo "$quoi : toujours absent après ${attente_max} s."
      return 1
    fi
    echo "$quoi : pas encore, nouvel essai dans ${pause} s."
    sleep "$pause"; pause=$((pause < 60 ? pause + 10 : 60))
  done
}

attendre "Étiquette $etiquette sur GitHub" '[ "$(commit_github "$etiquette")" = "$commit_etiquette" ]' || {
  vu=$(commit_github "$etiquette")
  [ -n "$vu" ] && echo "GitHub a $etiquette sur ${vu:0:8}, au lieu de ${commit_etiquette:0:8} : boucle ou modification directe sur GitHub ?"
  echo "Vérifier le miroir (Réglages › Dépôt › Dépôts miroirs) puis rejouer ce job."
  exit 1
}
echo "Étiquette $etiquette présente sur GitHub (${commit_etiquette:0:8})."

# API publique de GitHub, sans jeton : une release brouillon n'y est pas visible.
release_publiee() {
  curl -fsS -H "Accept: application/vnd.github+json" "https://api.github.com/repos/$github/releases/tags/$1" 2>/dev/null \
    | python3 -c 'import json, sys; r = json.load(sys.stdin); sys.exit(0 if not r["draft"] and not r["prerelease"] else 1)'
}
attendre "Release GitHub $etiquette" 'release_publiee "$etiquette"' || {
  echo "Le workflow Release de GitHub n'a pas publié $etiquette. Il repasse chaque jour et rattrape"
  echo "les releases manquantes ; on peut aussi le lancer à la main (Actions › Release › Run workflow)."
  exit 1
}

# La release est créée puis marquée « latest » quelques secondes après : on attend
# aussi cette marque. Une version plus haute déjà « latest » convient.
derniere=""
latest_a_jour() {
  derniere=$(curl -fsS -H "Accept: application/vnd.github+json" "https://api.github.com/repos/$github/releases/latest" 2>/dev/null \
    | python3 -c 'import json, sys; print(json.load(sys.stdin)["tag_name"])' 2>/dev/null) || return 1
  [ "$(printf '%s\n%s\n' "$derniere" "$etiquette" | plus_haute)" = "$derniere" ]
}
attendre "Marque « latest » de $etiquette" 'latest_a_jour' || {
  echo "La release « latest » de GitHub est ${derniere:-illisible}, pas $etiquette : HACS ne proposerait pas la mise à jour."
  exit 1
}
echo "Release $etiquette publiée sur GitHub ; HACS propose $derniere."
