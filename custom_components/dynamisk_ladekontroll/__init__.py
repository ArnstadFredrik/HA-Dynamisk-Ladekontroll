"""Dynamisk ladekontroll: justerer ladeeffekten innenfor kapasitetstrinnet."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .coordinator import DLKKoordinator
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

PLATFORMS = ["number", "sensor", "button"]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Sett opp en laderkrets."""
    koordinator = DLKKoordinator(hass, entry)
    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = {"koordinator": koordinator}

    devicereg = dr.async_get(hass)
    devicereg.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.entry_id)},
        manufacturer="ArnstadFredrik",
        name="Dynamisk ladekontroll",
        model="Ladekontroll",
    )

    async def _paa_options(hass: HomeAssistant, oppdatert_entry: ConfigEntry) -> None:
        koordinator.oppdater_options()
        koordinator.resubscribe()

    entry.async_on_unload(entry.add_update_listener(_paa_options))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    koordinator.start()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Ta ned en laderkrets."""
    stoppet = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    koordinator: DLKKoordinator | None = hass.data.get(DOMAIN, {}).pop(entry.entry_id, {}).get("koordinator")
    if koordinator is not None:
        koordinator.stopp()
    return stoppet


async def async_remove_config_entry_device(hass: HomeAssistant, config_entry: ConfigEntry, device_entry) -> bool:
    """Alltid lov aa fjerne devicet (helper-preget integrasjon)."""
    return True
