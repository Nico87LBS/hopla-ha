"""Installe les blueprints de Hopla dans la configuration de Home Assistant.

HACS ne copie que le dossier de l'intégration : les blueprints sont donc livrés
dedans, puis recopiés dans `config/blueprints/automation/hopla/` pour paraître
dans la liste des blueprints. Un fichier que l'utilisateur a modifié n'est
jamais écrasé sans qu'il le demande.
"""
from __future__ import annotations

import hashlib
import logging
import shutil
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

_LOGGER = logging.getLogger(__name__)

SOURCE = Path(__file__).parent / "blueprints" / "automation" / "hopla"
STORE_VERSION = 1
STORE_KEY = "hopla_blueprints"

INSTALLED = "installed"
UPDATED = "updated"
KEPT = "kept"
REMOVED = "removed"
UNCHANGED = "unchanged"


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sync_blueprints(config_dir: Path, known: dict[str, str], overwrite: bool = False) -> tuple[dict[str, str], dict[str, str]]:
    """Copie les blueprints manquants ou restés tels que Hopla les avait installés.

    `known` dit, par fichier, l'empreinte de la dernière version posée par Hopla.
    Rend le résultat par fichier (installed, updated, kept, unchanged) et les
    nouvelles empreintes. Un fichier modifié à la main reste (« kept »), sauf `overwrite` ; un fichier
    que l'utilisateur a supprimé n'est pas reposé (« removed »), sauf `overwrite`.
    """
    target = config_dir / "blueprints" / "automation" / "hopla"
    target.mkdir(parents=True, exist_ok=True)
    result: dict[str, str] = {}
    digests = dict(known)
    for source in sorted(SOURCE.glob("*.yaml")):
        destination = target / source.name
        shipped = _digest(source)
        if not destination.exists():
            if source.name in known and not overwrite:
                # Posé autrefois puis supprimé par l'utilisateur : il ne revient pas à chaque démarrage.
                result[source.name] = REMOVED
                continue
            outcome = INSTALLED
        elif _digest(destination) == shipped:
            digests[source.name] = shipped
            result[source.name] = UNCHANGED
            continue
        elif overwrite or _digest(destination) == known.get(source.name):
            outcome = UPDATED
        else:
            result[source.name] = KEPT
            continue
        shutil.copyfile(source, destination)
        digests[source.name] = shipped
        result[source.name] = outcome
    return result, digests


async def async_install_blueprints(hass: HomeAssistant, overwrite: bool = False) -> dict[str, str]:
    """Pose les blueprints de Hopla et retient ce qui a été posé."""
    store: Store[dict[str, Any]] = Store(hass, STORE_VERSION, STORE_KEY)
    known: dict[str, str] = ((await store.async_load()) or {}).get("digests", {})
    result, digests = await hass.async_add_executor_job(
        sync_blueprints, Path(hass.config.config_dir), known, overwrite)
    await store.async_save({"digests": digests})
    changed = [name for name, outcome in result.items() if outcome in (INSTALLED, UPDATED)]
    if changed:
        _LOGGER.info("Hopla blueprints installed or updated: %s", ", ".join(changed))
    return result
