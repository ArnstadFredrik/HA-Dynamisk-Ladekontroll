"""Koordinator: lytter, beregner og skriver ladeeffekt for en laderkrets."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, State, callback
from homeassistant.helpers.event import async_call_later, async_track_state_change_event
from homeassistant.util import dt as dt_util

from . import calc
from .const import (
    AVRUNDING_DEFAULT,
    CHARGING_STATES,
    CONF_AKTUELT,
    CONF_AMP,
    CONF_BATERI,
    CONF_ESTIMERT,
    CONF_EV_STATUS,
    CONF_FART,
    CONF_LADING,
    CONF_MAKS_A,
    CONF_MIN_A,
    CONF_MIN_ENDRING,
    CONF_OFFLINE_A,
    CONF_THROTTLE,
    CONF_WPA,
    KAPASITET_DEFAULT,
    STATE_IDLE,
    STATE_JUSTERER,
    STATE_OFFLINE,
    STATE_VENTER,
)
from .statistikk import LadeStatistikk

_LOGGER = logging.getLogger(__name__)


def er_lading(tilstand: str | None) -> bool:
    """Sant naar entiteten som viser lading sier at lading paagaar."""
    return (tilstand or "").lower() in CHARGING_STATES


class DLKKoordinator:
    """Eier alle runtime-verdier for en laderkrets.

    Verdier som styres av egne number-entiteter (kapasitetstrinn, avrunding)
    leses aldri tilbake fra state machine - de bor hos koordinatoren.
    """

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.kapasitet_kw = KAPASITET_DEFAULT
        self.avrunding_pht = AVRUNDING_DEFAULT
        self.tilstand: str = STATE_IDLE
        self.beregnet_a: float | None = None
        self.beregnet_fart: float | None = None
        self.differanse_w: float | None = None
        self.sist_beregnet: str | None = None
        self.sist_skrevet_iso: str | None = None
        self._v: dict[str, Any] = {}
        self._lyttere: list[Any] = []
        self._timer: Any = None
        self._entiteter: list[Any] = []
        self._sist_skrive: datetime | None = None
        self._sist_skrevet_a: float | None = None
        self.statistikk = LadeStatistikk()
        self.oppdater_options()

    # ---------- options ----------

    def oppdater_options(self) -> None:
        """Les entry-data pa nytt (ved oppstart og options-endring)."""
        ga = self.entry.data or {}
        opts = self.entry.options or {}
        self._v = {**ga, **opts}

    @property
    def v(self) -> dict[str, Any]:
        return self._v

    def get(self, noekkel: str, default: Any) -> Any:
        val = self._v.get(noekkel, default)
        return default if val is None else val

    def _sporede(self) -> list[str]:
        felter = [self._v[CONF_ESTIMERT], self._v[CONF_LADING]]
        for valgfri in (CONF_EV_STATUS, CONF_AKTUELT):
            eid = self._v.get(valgfri)
            if eid:
                felter.append(eid)
        return [f for f in felter if f]

    # ---------- livssyklus ----------

    def start(self) -> None:
        """Abonner paa tilstandsendringer og gjoer initiell beregning."""
        self.stopp()
        self._lyttere.append(
            async_track_state_change_event(self.hass, self._sporede(), self._paa_endring)
        )
        self.hass.async_create_task(self.kalkuler_og_skriv())

    def stopp(self) -> None:
        for unsub in self._lyttere:
            unsub()
        self._lyttere.clear()
        self._kanseller_timer()

    def resubscribe(self) -> None:
        """Etter options-endring: bygg lyttere pa nytt og regn ut."""
        self.start()

    # ---------- tilstandslisening ----------

    @callback
    def _paa_endring(self, _event: Event) -> None:
        self.hass.async_create_task(self.kalkuler_og_skriv())

    def _les_state(self, eid: str | None) -> State | None:
        if not eid:
            return None
        return self.hass.states.get(eid)

    def _les_float(self, eid: str | None) -> float | None:
        st = self._les_state(eid)
        if st is None:
            return None
        try:
            return float(st.state)
        except (TypeError, ValueError):
            return None

    # ---------- beregning og skriving ----------

    async def kalkuler_og_skriv(self) -> None:
        """Sentriskles: les kilder, beregn, skriv om noedvendig."""
        try:
            await self._kalkuler_og_skriv()
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Uventet feil i beregning")

    async def _kalkuler_og_skriv(self) -> None:
        lading = self._les_state(self._v.get(CONF_LADING))
        if lading is None or lading.state in ("unknown", "unavailable"):
            self._sett_tilstand(STATE_IDLE)
            return
        lader_na = er_lading(lading.state)
        if not lader_na:
            self._sett_tilstand(STATE_IDLE)
            self.statistikk.oppdater(False, None, dt_util.now())
            return

        # Statistikk: proeven laderens ampere (eller beregnet A) ved hver
        # beregning, saa min/maks/gjennomsnitt per oekt holder til naering.
        amp_proeve = self._les_float(self._v.get(CONF_AMP))
        if amp_proeve is None:
            amp_proeve = self.beregnet_a
        self.statistikk.oppdater(True, amp_proeve, dt_util.now())

        estimert_kw = self._les_float(self._v[CONF_ESTIMERT])
        if estimert_kw is None:
            # Kan ikke maale forbruk: skriv trygg offline-effekt (7 A) og stopp.
            offline_a = self.get(CONF_OFFLINE_A, 7.0)
            fart_off, _ = calc.beregn_fart(
                offline_a, self.get(CONF_WPA, 232.6), self.get(CONF_BATERI, 64.0), self.avrunding_pht
            )
            self.beregnet_a = offline_a
            self.beregnet_fart = fart_off
            self.differanse_w = None
            self.sist_beregnet = dt_util.utcnow().isoformat()
            await self._skriv(offline_a, fart_off)
            self._sett_tilstand(STATE_OFFLINE)
            return

        grense_w = (self.kapasitet_kw if self.kapasitet_kw else KAPASITET_DEFAULT) * 1000.0
        wpa = self.get(CONF_WPA, 232.6)
        maks_a = self.get(CONF_MAKS_A, 25.0)
        aktuell_a = self._les_float(self._v[CONF_AMP])
        feltpaeldig = self.beregnet_a
        if aktuell_a is None:
            aktuell_a = feltpaeldig if feltpaeldig else maks_a

        ny_a, differanse = calc.beregn_ampere(
            aktuell_a,
            estimert_kw * 1000.0,
            grense_w,
            wpa,
            self.get(CONF_MIN_A, 6.0),
            maks_a,
        )
        fart, _ = calc.beregn_fart(ny_a, wpa, self.get(CONF_BATERI, 64.0), self.avrunding_pht)
        self.beregnet_a = ny_a
        self.beregnet_fart = fart
        self.differanse_w = differanse
        self.sist_beregnet = dt_util.utcnow().isoformat()

        # throttle: maks N sekunder mellom skrivinger
        if self._sist_skrive is not None:
            gaatt = (dt_util.utcnow() - self._sist_skrive).total_seconds()
            gjerde = self.get(CONF_THROTTLE, 30)
            try:
                gjerde = float(gjerde)
            except (TypeError, ValueError):
                gjerde = 30.0
            if gaatt < gjerde:
                self._sett_tilstand(STATE_VENTER)
                self._planlegg_timer(gjerde - gaatt)
                return

        siste = self._sist_skrevet_a
        if siste is not None and abs(ny_a - siste) < float(self.get(CONF_MIN_ENDRING, 0.1)):
            self._sett_tilstand(STATE_JUSTERER)
            return

        ok = await self._skriv(ny_a, fart)
        self._sett_tilstand(STATE_JUSTERER if ok else STATE_OFFLINE)

    async def _skriv(self, ny_a: float, fart: float) -> bool:
        """Skriv ampere til laderen og %/t til EV Smart Charging."""
        amp_ok = await self._skriv_entitet(self._v[CONF_AMP], ny_a)
        fart_ok = await self._skriv_entitet(self._v[CONF_FART], fart)
        if amp_ok:
            self._sist_skrive = dt_util.utcnow()
            self._sist_skrevet_a = ny_a
            self.sist_skrevet_iso = dt_util.utcnow().isoformat()
        return amp_ok

    async def _skriv_entitet(self, eid: str | None, verdi: float) -> bool:
        if not eid:
            return False
        st = self._les_state(eid)
        if st is None or st.state in ("unknown", "unavailable"):
            return False
        try:
            await self.hass.services.async_call(
                "number",
                "set_value",
                {"value": round(float(verdi), 4)},
                target={"entity_id": eid},
                blocking=True,
            )
            return True
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Klarte ikke skrive %s = %s: %s", eid, verdi, err)
            return False

    async def nullstill(self) -> None:
        """Nullstill-knappen: ampere = maks, tilhoerende %/t."""
        maks = self.get(CONF_MAKS_A, 25.0)
        fart, _ = calc.beregn_fart(
            maks, self.get(CONF_WPA, 232.6), self.get(CONF_BATERI, 64.0), self.avrunding_pht
        )
        self.beregnet_a = maks
        self.beregnet_fart = fart
        self.differanse_w = None
        self.sist_beregnet = dt_util.utcnow().isoformat()
        await self._skriv(maks, fart)
        self._sett_tilstand(STATE_JUSTERER)

    async def oppdatere_kapasitet(self, verdi: float) -> None:
        self.kapasitet_kw = verdi
        await self.kalkuler_og_skriv()

    async def oppdatere_avrunding(self, verdi: float) -> None:
        self.avrunding_pht = verdi
        await self.kalkuler_og_skriv()

    # ---------- blink ----------

    def _planlegg_timer(self, sekunder: float) -> None:
        self._kanseller_timer()

        @callback
        def _tick(_now):
            self._timer = None
            self.hass.async_create_task(self.kalkuler_og_skriv())

        self._timer = async_call_later(self.hass, max(0.0, sekunder), _tick)

    def _kanseller_timer(self) -> None:
        if self._timer is not None:
            self._timer()
            self._timer = None

    @callback
    def _sett_tilstand(self, tilstand: str) -> None:
        # Alltid skriv ny tilstand og varsel entiteter (aldri tidlig return
        # som etterlater attributter paa skogstadverdier).
        self.tilstand = tilstand
        self._varsle()

    @callback
    def _varsle(self) -> None:
        for ent in self._entiteter:
            if getattr(ent, "entity_id", None) is not None and getattr(ent, "hass", None) is not None:
                try:
                    ent.async_write_ha_state()
                except Exception:  # noqa: BLE001
                    _LOGGER.debug("Kunne ikke varsle %s", getattr(ent, "entity_id", None))

    def registrer_entitet(self, entitet: Any) -> None:
        self._entiteter.append(entitet)
