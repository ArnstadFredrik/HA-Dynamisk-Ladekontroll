"""E2E: simulert hel kjede for dynamisk ladekontroll.

Kjores i dev-containeren: docker exec -e HA_TOKEN=... <c> python3 /config/e2e_dlk/e2e_dlk.py

Scenario:
  1. Reset av dummies. Forvent status lading_ikke_paagar.
  2. Start ladesyklus-skriptet. Forvent status justerer og ampere konvergerer
     mot balansen (grense - grunnlast) / watt_pr_ampere.
  3. Grunnlast oekes mens lading paa gaar: ny balanse, status justerer.
  4. Lading slutter. Forvent lading_ikke_paagar.
  5. Nullstill-knappen: ampere = maks (25), fart tilhoerende.
"""

import sys
import time
sys.path.insert(0, "/config/e2e_dlk")

import e2e_dlk_client as k  # noqa: E402

STATUS_ENTITET = "sensor.dynamisk_ladekontroll_ladekontroll"
AMP_ENTITET = "number.sim_lader_grense_amp_number"
FART_ENTITET = "number.sim_ladehastighet_pht_number"
ESTIMERT_ENTITET = "sensor.sim_estimert_forbruk"

WPA = 232.6
GRENSE_KW = 10.0
BATTERI = 64.0


def hent_status():
    return k.lese_state(STATUS_ENTITET).get("state")


def hent_nummer(eid):
    try:
        return float(k.lese_state(eid).get("state"))
    except (TypeError, ValueError):
        return None


def hent_kapasitet():
    st = k.lese_state("number.dynamisk_ladekontroll_kapasitetstrinn")
    try:
        return float(st.get("state"))
    except (TypeError, ValueError):
        return 10.0


def hent_avrunding():
    st = k.lese_state("number.dynamisk_ladekontroll_avrunding")
    try:
        return float(st.get("state"))
    except (TypeError, ValueError):
        return 0.0


def forventet_fart(amp):
    avr = 0.0 if amp < 12.0 else hent_avrunding()
    return round((amp * WPA / 1000.0) / BATTERI * 100.0 - avr, 2)


def rens(hva, ok, detaljer=None):
    if ok:
        k.klart(hva)
    else:
        k.feilet(hva, detaljer)
        sys.exit(1)


def vent_status(ventet, maks_s=90):
    return k.vent(maks_s, lambda: hent_status() == ventet, poll=1.5)


def vent_amp(maal, toleranse, maks_s=90):
    def _skjekk():
        a = hent_nummer(AMP_ENTITET)
        return a is not None and abs(a - maal) < toleranse
    return k.vent(maks_s, _skjekk, poll=2.0)


# ---------- 1. reset ----------
k.tjeneste("script", "turn_on", {"entity_id": "script.sim_reset_start"})
time.sleep(6)
rens(
    "1a. reset: grunnlast = 5000 W",
    hent_nummer("input_number.sim_grunnlast") == 5000.0,
    k.lese_state("input_number.sim_grunnlast")["state"],
)
rens("1b. reset: status = lading_ikke_paagar", vent_status("lading_ikke_paagar", 30), hent_status())

# ---------- 2. ladesyklus start ----------
k.tjeneste("script", "turn_on", {"entity_id": "script.sim_ladesyklus"})
rens(
    "2a. lading starter -> integrasjonen aktiveres",
    k.vent(40, lambda: hent_status() in ("justerer", "venter"), poll=2.0),
    {"status": hent_status()},
)
balanse = max(
    6.0,
    (hent_kapasitet() * 1000.0 - 8000.0) / WPA,  # grunnlast 8000 W fra skriptet
)
rens(
    f"2b. ampere konvergerer mot {balanse:.2f} A",
    vent_amp(balanse, 0.25, 120),
    {"amp": hent_nummer(AMP_ENTITET), "estimert": hent_nummer(ESTIMERT_ENTITET), "status": hent_status(), "kapasitet": hent_kapasitet()},
)
amp = hent_nummer(AMP_ENTITET)
fart_oensket = forventet_fart(amp)
rens(
    f"2c. ladehastighet skrevet ({fart_oensket} %/t)",
    abs((hent_nummer(FART_ENTITET) or -99) - fart_oensket) < 0.1,
    {"fart": hent_nummer(FART_ENTITET), "amp": amp, "avrunding": hent_avrunding()},
)

# ---------- 3. mer grunnlast mens lading paa gaar ----------
k.tjeneste("input_number", "set_value", {"entity_id": "input_number.sim_grunnlast", "value": 9000})
ny_balanse = max(6.0, (hent_kapasitet() * 1000.0 - 9000.0) / WPA)  # 4.3 -> klemmes paa gulv 6 A (med 10 kW)
rens(
    "3a. ampere justeres tilsvarende (senkes mot gulv)",
    vent_amp(ny_balanse, 0.6, 90),
    {"amp": hent_nummer(AMP_ENTITET), "_forventet_raw": (hent_kapasitet() * 1000.0 - 9000.0) / WPA},
)
rens("3b. status aktiv under lading (justerer/venter)", hent_status() in ("justerer", "venter"), hent_status())

# ---------- 4. lading stopper (skriptet avslutter automatisk) ----------
rens("4a. lading slutter -> lading_ikke_paagar", vent_status("lading_ikke_paagar", 180), hent_status())

# ---------- 5. nullstill-knappen ----------
knapp = "button.dynamisk_ladekontroll_nullstill_ladekontroll"
k.tjeneste("button", "press", {"entity_id": knapp})
time.sleep(6)
rens("5a. nullstill: ampere = 25", abs((hent_nummer(AMP_ENTITET) or -1) - 25.0) < 0.05, hent_nummer(AMP_ENTITET))
fart_reset = forventet_fart(25.0)
rens(
    f"5b. nullstill: fart = {fart_reset} %/t",
    abs((hent_nummer(FART_ENTITET) or -1) - fart_reset) < 0.1,
    hent_nummer(FART_ENTITET),
)

print("\nHEL KJEDE: OK")
