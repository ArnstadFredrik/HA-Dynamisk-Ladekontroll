"""Config- og options-flow med seksjonerte skjemaer (HA 2026.11)."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant import data_entry_flow
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector

from .const import (
    AVRUNDING_DEFAULT,
    CONF_AKTUELT,
    CONF_AMP,
    CONF_BATERI,
    CONF_ESTIMERT,
    CONF_EV_STATUS,
    CONF_FART,
    CONF_KAPASITET,
    CONF_LADING,
    CONF_MAKS_A,
    CONF_MIN_A,
    CONF_MIN_ENDRING,
    CONF_OFFLINE_A,
    CONF_START_A,
    CONF_THROTTLE,
    CONF_WPA,
    DEFAULTS,
    DOMAIN,
    KAPASITET_DEFAULT,
)

_LOGGER = logging.getLogger(__name__)

SEK_KILDER = "kilder"
SEK_STYRING = "styring"
SEK_KONSTANTER = "konstanter"

_SENSOR = lambda doms: selector.EntitySelector(selector.EntitySelectorConfig(domain=doms))  # noqa: E731

KILDER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_ESTIMERT): _SENSOR(["sensor"]),
        vol.Required(CONF_LADING): _SENSOR(["binary_sensor", "sensor", "switch", "input_boolean"]),
        vol.Optional(CONF_EV_STATUS): _SENSOR(["sensor"]),
        vol.Optional(CONF_AKTUELT): _SENSOR(["sensor"]),
    }
)

STYRING_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_AMP): _SENSOR(["number", "input_number"]),
        vol.Required(CONF_FART): _SENSOR(["number", "input_number"]),
    }
)

AMPERE_SN = selector.NumberSelector(selector.NumberSelectorConfig(min=1, max=200, step=0.1, mode="box"))


def antall(minv: float, maxv: float, steg: float) -> selector.NumberSelector:
    return selector.NumberSelector(selector.NumberSelectorConfig(min=minv, max=maxv, step=steg, mode="box"))


KONSTANTER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_BATERI, default=64.0): antall(1.0, 250.0, 0.5),
        vol.Required(CONF_WPA, default=232.6): antall(50.0, 2000.0, 0.1),
        vol.Required(CONF_MIN_A, default=6.0): AMPERE_SN,
        vol.Required(CONF_MAKS_A, default=25.0): AMPERE_SN,
        vol.Required(CONF_OFFLINE_A, default=7.0): AMPERE_SN,
        vol.Required(CONF_START_A, default=20.0): AMPERE_SN,
        vol.Required(CONF_THROTTLE, default=30): antall(5.0, 600.0, 1.0),
        vol.Required(CONF_MIN_ENDRING, default=0.1): antall(0.01, 2.0, 0.01),
    }
)

SKJEMA = vol.Schema(
    {
        vol.Optional(SEK_KILDER): data_entry_flow.section(KILDER_SCHEMA, {"collapsed": False}),
        vol.Optional(SEK_STYRING): data_entry_flow.section(STYRING_SCHEMA, {"collapsed": False}),
        vol.Optional(SEK_KONSTANTER): data_entry_flow.section(KONSTANTER_SCHEMA, {"collapsed": False}),
    }
)

SEKSJONER = {SEK_KILDER: KILDER_SCHEMA, SEK_STYRING: STYRING_SCHEMA, SEK_KONSTANTER: KONSTANTER_SCHEMA}


def flat_til_seksjoner(flat: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Fordel en flat options-dict ut i seksjonsvis innhold (til prefill)."""
    ut = {navn: {} for navn in SEKSJONER}
    for navn, skj in SEKSJONER.items():
        for nokkel in skj.schema:
            nav = getattr(nokkel, "schema", None)
            if isinstance(nav, str) and nav in flat:
                ut[navn][nav] = flat[nav]
    return ut


def seksjoner_til_flat(user_input: dict[str, Any]) -> dict[str, Any]:
    """Flatt nestet seksjonsinnsending; dropper None/tomme felt."""
    ut: dict[str, Any] = {}
    for navn, innhold in user_input.items():
        if not isinstance(innhold, dict):
            continue
        for nokkel, verdi in innhold.items():
            if verdi is None:
                continue
            ut[nokkel] = verdi
    return ut


async def valider_entiteter(hass: HomeAssistant, flat: dict[str, Any]) -> str | None:
    """Sjekk at valgte entiteter finnes. Returnerer feilkode eller None."""
    for nokkel in (CONF_ESTIMERT, CONF_LADING, CONF_AMP, CONF_FART):
        eidv = flat.get(nokkel)
        if not eidv or hass.states.get(eidv) is None:
            return "mangler_entitet"
    return None


class DynamiskLadekontrollConfigFlow(ConfigFlow, domain=DOMAIN):
    """User-flow: opprett en laderkrets."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            flat = seksjoner_til_flat(user_input)
            feil = await valider_entiteter(self.hass, flat)
            if feil is None:
                return self.async_create_entry(title="Dynamisk ladekontroll", data=flat)
            errors["base"] = feil
        return self.async_show_form(step_id="user", data_schema=SKJEMA, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> DynamiskLadekontrollOptionsFlow:
        return DynamiskLadekontrollOptionsFlow()


class DynamiskLadekontrollOptionsFlow(OptionsFlow):
    """Options-flow: endre kilder/styring/konstanter for en eksisterende entry.

    MERK: alternativene hentes/kombineres i stegene via self.config_entry
    (altså IKKE i __init__, hvor den er read-only i moderne HA).
    """

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        kombinert = {**DEFAULTS, **self.config_entry.data, **self.config_entry.options}
        kombinert[CONF_KAPASITET] = KAPASITET_DEFAULT
        if user_input is not None:
            flat = seksjoner_til_flat(user_input)
            feil = await valider_entiteter(self.hass, flat)
            if feil is None:
                # Options erstatter HELE dicten: behold konstanter som ikke er med i
                # formskjemaet (gammel verdi vinner for noekler dette skjemaet ikke har).
                ny = {k: v for k, v in kombinert.items() if k not in flat}
                ny.update(flat)
                return self.async_create_entry(title="", data=ny)
            errors["base"] = feil
            skjema = SKJEMA
        else:
            skjema = self.add_suggested_values_to_schema(SKJEMA, flat_til_seksjoner(kombinert))
        return self.async_show_form(step_id="init", data_schema=skjema, errors=errors)
