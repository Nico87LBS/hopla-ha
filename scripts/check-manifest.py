#!/usr/bin/env python3
"""Validation du manifeste Home Assistant et de hacs.json, avant la fusion.

Reprend les exigences de HACS (clés obligatoires du manifeste d'une
intégration) et de Home Assistant (domaine, version X.Y.Z, dossier unique dans
custom_components). La validation HACS complète, qui examine le dépôt GitHub
lui-même, reste dans .github/workflows/validate.yml.
"""
import json
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
erreurs = []


def lire(chemin):
    try:
        return json.loads((RACINE / chemin).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        erreurs.append(f"{chemin} illisible : {exc}")
        return {}


dossiers = sorted(p.name for p in (RACINE / "custom_components").iterdir() if p.is_dir() and not p.name.startswith("__"))
if dossiers != ["hopla"]:
    erreurs.append(f"custom_components doit contenir un seul dossier, « hopla » : {dossiers}")

manifeste = lire("custom_components/hopla/manifest.json")
for cle in ("domain", "name", "version", "documentation", "issue_tracker", "codeowners", "iot_class"):
    if not manifeste.get(cle):
        erreurs.append(f"manifest.json : clé « {cle} » absente ou vide")
if manifeste.get("domain") != "hopla":
    erreurs.append(f"manifest.json : domain doit être « hopla », pas « {manifeste.get('domain')} »")
if not re.fullmatch(r"\d+\.\d+\.\d+", str(manifeste.get("version", ""))):
    erreurs.append(f"manifest.json : version X.Y.Z attendue, pas « {manifeste.get('version')} »")
for cle in ("documentation", "issue_tracker"):
    if manifeste.get(cle) and not str(manifeste[cle]).startswith("https://"):
        erreurs.append(f"manifest.json : {cle} doit être une adresse https")
if not isinstance(manifeste.get("codeowners"), list):
    erreurs.append("manifest.json : codeowners doit être une liste")
if not isinstance(manifeste.get("requirements", []), list):
    erreurs.append("manifest.json : requirements doit être une liste")

hacs = lire("hacs.json")
if not hacs.get("name"):
    erreurs.append("hacs.json : clé « name » absente")
if not re.fullmatch(r"\d{4}\.\d+(\.\d+)?", str(hacs.get("homeassistant", ""))):
    erreurs.append(f"hacs.json : homeassistant (version minimale AAAA.M) attendue, pas « {hacs.get('homeassistant')} »")
inconnues = set(hacs) - {"name", "homeassistant", "hacs", "render_readme", "content_in_root", "zip_release",
                         "filename", "country", "hide_default_branch", "persistent_directory"}
if inconnues:
    erreurs.append(f"hacs.json : clés inconnues de HACS {sorted(inconnues)}")
if hacs.get("zip_release") and not hacs.get("filename"):
    erreurs.append("hacs.json : zip_release demande filename")

for chemin in sorted((RACINE / "custom_components/hopla").rglob("*.json")):
    try:
        json.loads(chemin.read_text(encoding="utf-8"))
    except ValueError as exc:
        erreurs.append(f"{chemin.relative_to(RACINE)} : JSON invalide ({exc})")

if erreurs:
    print("\n".join(erreurs))
    sys.exit(1)
print(f"Manifeste {manifeste['version']} et hacs.json valides (Home Assistant {hacs['homeassistant']} minimum).")
