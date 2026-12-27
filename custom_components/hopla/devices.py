"""Les appareils de Hopla : un par personne de la famille, qui disparaît avec elle."""
from __future__ import annotations

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceEntry

from .const import DOMAIN
from .entity import family_device_fields, member_device_id
from .model import HoplaMember


def _member_of(entry_id: str, device: DeviceEntry) -> int | None:
    """L'identifiant Hopla de la personne que représente cet appareil, s'il en représente une."""
    prefix = f"member_{entry_id}_"
    for domain, identifier in device.identifiers:
        if domain == DOMAIN and identifier.startswith(prefix) and identifier[len(prefix):].isdigit():
            return int(identifier[len(prefix):])
    return None


@callback
def async_register_family_device(hass: HomeAssistant, entry_id: str, url: str) -> str:
    """Crée (ou retrouve) l'appareil de la famille et rend son identifiant de registre.

    Fait avant les entités : un appareil ne peut être relié qu'à un appareil déjà connu.
    """
    device = dr.async_get(hass).async_get_or_create(config_entry_id=entry_id, **family_device_fields(entry_id, url))
    return device.id


@callback
def async_prune_member_devices(hass: HomeAssistant, entry_id: str, members: list[HoplaMember]) -> None:
    """Retire les appareils des personnes qui ne sont plus dans la famille ou sont désactivées.

    Sans personne lue (Hopla vient de répondre vide), on ne retire rien : mieux vaut un appareil en trop.
    """
    if not members:
        return
    active = {member.user_id for member in members if member.is_active}
    registry = dr.async_get(hass)
    for device in dr.async_entries_for_config_entry(registry, entry_id):
        user_id = _member_of(entry_id, device)
        if user_id is not None and user_id not in active:
            registry.async_remove_device(device.id)


def async_device_is_stale(entry_id: str, members: list[HoplaMember], device: DeviceEntry) -> bool:
    """Vrai si l'appareil est celui d'une personne qui n'est plus active : l'utilisateur peut le supprimer."""
    user_id = _member_of(entry_id, device)
    return user_id is not None and user_id not in {m.user_id for m in members if m.is_active}


__all__ = ["async_device_is_stale", "async_prune_member_devices", "async_register_family_device", "member_device_id"]
