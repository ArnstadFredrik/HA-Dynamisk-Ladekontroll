"""Number-entiteter integrasjonen selv oppretter: Kapasitetstrinn og Avrunding."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.number import NumberEntity, RestoreNumber
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import AVRUNDING_DEFAULT, DOMAIN, KAPASITET_DEFAULT
from .coordinator import DLKKoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Sett opp Kapasitetstrinn og Avrunding for en laderkrets."""
    koordinator: DLKKoordinator = hass.data[DOMAIN][entry.entry_id]["koordinator"]
    async_add_entities([DLKKapasitetstrinn(koordinator), DLKAvrunding(koordinator)])


class _DLKNumber(RestoreNumber):
    """Felles basis for koordinator-styrte number-entiteter."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_has_entity_name = True

    def __init__(
        self,
        koordinator: DLKKoordinator,
        nokkel: str,
        standard: float,
        nedre: float,
        ovre: float,
        steg: float,
        enhet: str,
    ) -> None:
        self._koordinator = koordinator
        self._nokkel = nokkel
        self._standard = standard
        self._verdi = standard
        self._attr_native_min_value = nedre
        self._attr_native_max_value = ovre
        self._attr_native_step = steg
        self._attr_native_unit_of_measurement = enhet
        self._attr_translation_key = nokkel
        self._attr_unique_id = f"{koordinator.entry.entry_id}_{nokkel}"

    @property
    def device_info(self) -> dict[str, Any]:
        return {
            "identifiers": {("dynamisk_ladekontroll", self._koordinator.entry.entry_id)},
            "name": "Dynamisk ladekontroll",
            "manufacturer": "ArnstadFredrik",
        }

    @property
    def native_value(self) -> float:
        if self._nokkel == "kapasitet":
            return self._koordinator.kapasitet_kw if self._koordinator.kapasitet_kw else self._standard
        return self._koordinator.avrunding_pht if self._koordinator.avrunding_pht else self._standard  # noqa: SIM108

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        siste = await self.async_get_last_number_data()
        if siste is not None and siste.native_value is not None:
            self._verdi = float(siste.native_value)
        if self._nokkel == "kapasitet":
            self._koordinator.kapasitet_kw = self._verdi
        else:
            self._koordinator.avrunding_pht = self._verdi
        self._koordinator.registrer_entitet(self)

    async def async_set_native_value(self, verdi: float) -> None:
        # skriv mot koordinator foerst, aldri lese egen tilstand tilbake
        self._verdi = float(verdi)
        if self._nokkel == "kapasitet":
            self._koordinator.kapasitet_kw = float(verdi)
            self._koordinator.hass.async_create_task(
                self._koordinator.oppdatere_kapasitet(float(verdi))
            )
        else:
            self._koordinator.avrunding_pht = float(verdi)
            self._koordinator.hass.async_create_task(
                self._koordinator.oppdatere_avrunding(float(verdi))
            )
        self.async_write_ha_state()


class DLKKapasitetstrinn(_DLKNumber):
    """Kapasitetstrinn i kW (erstatter input_number.elbillader_kapasitetstrinn)."""

    def __init__(self, koordinator: DLKKoordinator) -> None:
        super().__init__(koordinator, "kapasitet", KAPASITET_DEFAULT, 1.0, 200.0, 0.5, "kW")


class DLKAvrunding(_DLKNumber):
    """Avrunding av ladeprosent (%/t, erstatter input_number.avrunding_h)."""

    def __init__(self, koordinator: DLKKoordinator) -> None:
        super().__init__(koordinator, "avrunding", AVRUNDING_DEFAULT, 0.0, 50.0, 0.1, "%/t")
