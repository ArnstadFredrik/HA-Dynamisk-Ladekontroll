"""Nullstill-knapp for en laderkrets."""

from __future__ import annotations

from typing import Any

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import DLKKoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Sett opp Nullstill-knappen for en laderkrets."""
    koordinator: DLKKoordinator = hass.data[DOMAIN][entry.entry_id]["koordinator"]
    async_add_entities([DLKNullstillButton(koordinator)])


class DLKNullstillButton(ButtonEntity):
    """Setter ampere tilbake til maks (som reset-inject i Node-RED-flowen)."""

    _attr_has_entity_name = True
    _attr_translation_key = "nullstill"

    def __init__(self, koordinator: DLKKoordinator) -> None:
        self._koordinator = koordinator
        self._attr_unique_id = f"{koordinator.entry.entry_id}_nullstill"
        self._koordinator.registrer_entitet(self)

    @property
    def device_info(self) -> dict[str, Any]:
        return {
            "identifiers": {("dynamisk_ladekontroll", self._koordinator.entry.entry_id)},
            "name": "Dynamisk ladekontroll",
            "manufacturer": "ArnstadFredrik",
        }

    async def async_press(self) -> None:
        await self._koordinator.nullstill()
