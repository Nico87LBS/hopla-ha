"""Les réparations : ce que Home Assistant signale quand Hopla demande un geste de l'utilisateur."""
from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN, PARENT_ROLES
from .coordinator import HoplaCoordinator
from .parental import ParentGuard

DOCS_TABLET = "https://github.com/Nico87LBS/hopla-ha/blob/main/docs/tablette.md"
ISSUE_NO_PARENTS = "no_parents"


def _issue_id(entry_id: str, kind: str) -> str:
    return f"{kind}_{entry_id}"


def async_update_issues(hass: HomeAssistant, coordinator: HoplaCoordinator, parental: ParentGuard) -> None:
    """Signale une famille avec enfants où tout le monde est parent, et retire le signalement dès que c'est réglé.

    Sans parent choisi, n'importe quel compte Home Assistant (une tablette, un enfant) peut valider des tâches,
    modifier des points et dépenser. Une famille sans enfant n'a rien à régler : aucun signalement.
    """
    entry_id = coordinator.entry.entry_id
    children = [m for m in coordinator.family_members if m.is_active and m.role not in PARENT_ROLES]
    issue_id = _issue_id(entry_id, ISSUE_NO_PARENTS)
    if children and not parental.enabled:
        ir.async_create_issue(
            hass, DOMAIN, issue_id, is_fixable=False, severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_NO_PARENTS, learn_more_url=DOCS_TABLET,
            translation_placeholders={"children": str(len(children))})
    else:
        ir.async_delete_issue(hass, DOMAIN, issue_id)


def async_remove_issues(hass: HomeAssistant, entry_id: str) -> None:
    """Retire les signalements d'une entrée supprimée."""
    ir.async_delete_issue(hass, DOMAIN, _issue_id(entry_id, ISSUE_NO_PARENTS))
