"""Le lien entre un compte Home Assistant et une personne de Hopla.

Chaque personne de la famille peut être reliée à un compte Home Assistant
(réglé dans les options). Sur son téléphone, ses actions sont alors faites pour
elle sans qu'elle ait à se nommer, et un compte relié à un parent de Hopla
compte comme parent.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from .const import CONF_MEMBER_USERS, PARENT_ROLES


def linked_users(data: Mapping[str, Any]) -> dict[int, str]:
    """Pour chaque personne de Hopla (identifiant), son compte Home Assistant."""
    links = data.get(CONF_MEMBER_USERS) or {}
    return {int(member): str(user) for member, user in links.items() if user}


def member_for_user(data: Mapping[str, Any], members: Iterable[Any], ha_user_id: str | None) -> Any | None:
    """La personne de Hopla reliée à ce compte, ou None (automatisation, tablette, compte non relié)."""
    if ha_user_id is None:
        return None
    links = linked_users(data)
    return next((m for m in members if m.is_active and links.get(m.user_id) == ha_user_id), None)


def linked_parent_users(data: Mapping[str, Any], members: Iterable[Any]) -> set[str]:
    """Les comptes Home Assistant reliés à un administrateur ou à un gérant de Hopla."""
    links = linked_users(data)
    return {links[m.user_id] for m in members if m.is_active and m.role in PARENT_ROLES and m.user_id in links}


def user_for_member(data: Mapping[str, Any], user_id: int) -> str | None:
    """Le compte Home Assistant d'une personne de Hopla, s'il est relié."""
    return linked_users(data).get(user_id)
