"""Ce que l'intégration garde pour une entrée de configuration, dans `entry.runtime_data`."""
from __future__ import annotations

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry

from .api import HoplaApiClient
from .coordinator import HoplaCoordinator
from .model import HoplaMember
from .parental import ParentGuard
from .realtime import RealtimeListener


@dataclass
class HoplaData:
    """Tout ce qu'une entrée Hopla chargée met à disposition de ses entités et de ses actions."""

    client: HoplaApiClient
    coordinator: HoplaCoordinator
    family_members: list[HoplaMember]
    listener: RealtimeListener
    parental: ParentGuard


type HoplaConfigEntry = ConfigEntry[HoplaData]
