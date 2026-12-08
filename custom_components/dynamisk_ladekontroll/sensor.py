"""Sensorer for en laderkrets: diagnostikk + ladeoekt-statistikk."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import DOMAIN, STATE_IDLE, STATE_JUSTERER, STATE_OFFLINE, STATE_VENTER
from .coordinator import DLKKoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Sett opp diagnostikk- og statistikksensorer for en laderkrets."""
    koordinator: DLKKoordinator = hass.data[DOMAIN][entry.entry_id]["koordinator"]
    async_add_entities(
        [
            DLKStatusSensor(koordinator),
            DLKSisteLadingSensor(koordinator),
            DLKLadingPaagarSensor(koordinator),
            DLKLadingGjennomsnittSensor(koordinator),
            DLKLadingMaksSensor(koordinator),
            DLKLadingMinSensor(koordinator),
            DLKLadingTotalSensor(koordinator),
        ]
    )


class DLKBasisSensor(SensorEntity):
    """Felles: kobling til koordinator, unique_id og device-info."""

    _attr_has_entity_name = True
    _suffiks = ""

    def __init__(self, koordinator: DLKKoordinator) -> None:
        self._koordinator = koordinator
        self._attr_unique_id = f"{koordinator.entry.entry_id}_{self._suffiks}"
        self._koordinator.registrer_entitet(self)

    @property
    def device_info(self) -> dict[str, Any]:
        return {
            "identifiers": {(DOMAIN, self._koordinator.entry.entry_id)},
            "name": "Dynamisk ladekontroll",
            "manufacturer": "ArnstadFredrik",
        }

    @property
    def _naa(self):
        return dt_util.now()


class DLKStatusSensor(DLKBasisSensor):
    """Viser tilstand og beregnede verdier for ladekontrollen."""

    _attr_translation_key = "statussensor"
    _attr_device_class = None  # enum-stil tilstand
    _attr_state_class = None
    _suffiks = "status"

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


class DLKSisteLadingSensor(DLKBasisSensor):
    """Siste fullfoerte ladeoekt: state = varighet i minutter."""

    _attr_translation_key = "siste_lading"
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = "min"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:history"
    _suffiks = "siste_lading"

    @property
    def native_value(self) -> float | None:
        siste = self._koordinator.statistikk.siste
        if siste is None or siste.slutt is None:
            return None
        return round(siste.varighet_s(self._naa) / 60.0, 1)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        siste = self._koordinator.statistikk.siste
        if siste is None:
            return {}
        attrs = dict(siste.som_attributter(self._naa))
        attrs["antall_ladinger"] = self._koordinator.statistikk.antall_oekt
        return attrs


class DLKLadingPaagarSensor(DLKBasisSensor):
    """Paagaende ladeoekt: state = minutter saa langt (None naar ikke lader)."""

    _attr_translation_key = "lading_paagar"
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = "min"
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_icon = "mdi:battery-charging"
    _suffiks = "lading_paagar"

    @property
    def native_value(self) -> float | None:
        aktiv = self._koordinator.statistikk.aktiv
        if aktiv is None:
            return None
        return round(aktiv.varighet_s(self._naa) / 60.0, 1)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        ko = self._koordinator
        aktiv = ko.statistikk.aktiv
        if aktiv is None:
            return {"paagaar": False}
        attrs = {"paagaar": True}
        attrs.update(aktiv.som_attributter(self._naa))
        return attrs


class _DLKLadingAmpSensor(DLKBasisSensor):
    """Felles for per-oekt ampere-statistikk fra SISTE oekt."""

    _attr_device_class = SensorDeviceClass.CURRENT
    _attr_native_unit_of_measurement = "A"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def _verdi(self) -> float | None:  # pragma: no cover - overstyres
        raise NotImplementedError

    @property
    def native_value(self) -> float | None:
        siste = self._koordinator.statistikk.siste
        if siste is None or siste.slutt is None:
            return None
        verdi = self._verdi()
        return round(verdi, 2) if verdi is not None else None


class DLKLadingGjennomsnittSensor(_DLKLadingAmpSensor):
    """Gjennomsnittlig ampere i siste ladeoekt."""

    _attr_translation_key = "lading_gjennomsnitt"
    _attr_icon = "mdi:sigma"
    _suffiks = "lading_gjennomsnitt"

    def _verdi(self) -> float | None:
        return self._koordinator.statistikk.siste.gjennomsnitt_a()


class DLKLadingMaksSensor(_DLKLadingAmpSensor):
    """Hoeyeste ampere i siste ladeoekt."""

    _attr_translation_key = "lading_maks"
    _attr_icon = "mdi:arrow-up-bold"
    _suffiks = "lading_maks"

    def _verdi(self) -> float | None:
        return self._koordinator.statistikk.siste.maks_a


class DLKLadingMinSensor(_DLKLadingAmpSensor):
    """Laveste ampere i siste ladeoekt."""

    _attr_translation_key = "lading_min"
    _attr_icon = "mdi:arrow-down-bold"
    _suffiks = "lading_min"

    def _verdi(self) -> float | None:
        return self._koordinator.statistikk.siste.min_a


class DLKLadingTotalSensor(DLKBasisSensor):
    """Totale ladeoekt-tall: state = antall oekt (totalt)."""

    _attr_translation_key = "lading_total"
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _suffiks = "lading_total"
    _attr_icon = "mdi:counter"

    @property
    def native_value(self) -> int:
        return self._koordinator.statistikk.antall_oekt

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        ko = self._koordinator
        return {
            "total_varighet_min": round(ko.statistikk.total_varighet_s / 60.0, 1),
            "paagaar_na": ko.statistikk.paa_gaar,
        }
