"""Diagnostikksensor for en laderkrets."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, STATE_IDLE, STATE_JUSTERER, STATE_OFFLINE, STATE_VENTER
from .coordinator import DLKKoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Sett opp diagnostikksensoren for en laderkrets."""
    koordinator: DLKKoordinator = hass.data[DOMAIN][entry.entry_id]["koordinator"]
    async_add_entities([DLKStatusSensor(koordinator)])


class DLKStatusSensor(SensorEntity):
    """Viser tilstand og beregnede verdier for ladekontrollen."""

    _attr_has_entity_name = True
    _attr_translation_key = "statussensor"
    _attr_device_class = None  # enum-stil tilstand
    _attr_state_class = None

    def __init__(self, koordinator: DLKKoordinator) -> None:
        self._koordinator = koordinator
        self._attr_unique_id = f"{koordinator.entry.entry_id}_status"
        self._koordinator.registrer_entitet(self)

    @property
    def device_info(self) -> dict[str, Any]:
        return {
            "identifiers": {("dynamisk_ladekontroll", self._koordinator.entry.entry_id)},
            "name": "Dynamisk ladekontroll",
            "manufacturer": "ArnstadFredrik",
        }

    @property
    def native_value(self) -> str:
        return self._koordinator.tilstand

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        ko = self._koordinator
        attrs: dict[str, Any] = {
            "beregnet_ampere": ko.beregnet_a,
            "ladehastighet_pht": ko.beregnet_fart,
            "differanse_watt": ko.differanse_w,
            "overskridelse": (ko.differanse_w or 0) > 0,
            "kapasitetstrinn_kw": ko.kapasitet_kw,
            "avrunding_pht": ko.avrunding_pht,
            "sist_beregnet": ko.sist_beregnet,
            "sist_skrevet": ko.sist_skrevet_iso,
        }
        for feltnavn, eid in (
            ("estimert_entitet", ko.v.get("konf_estimert")),
            ("aktuelt_entitet", ko.v.get("konf_aktuelt")),
            ("lader_amp_entitet", ko.v.get("konf_amp")),
        ):
            if eid:
                attrs[feltnavn] = eid
        return attrs
