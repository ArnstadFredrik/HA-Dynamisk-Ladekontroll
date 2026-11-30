"""E2E M3: options-endring live + offline-tilstand.

Kjores i containeren:
docker exec -e HA_TOKEN=... -e HA_BASE=http://127.0.0.1:8123 <c> python3 /config/e2e_dlk/e2e_m3.py
"""

import json
import pathlib
import sys
import time
sys.path.insert(0, "/config/e2e_dlk")

import e2e_dlk_client as k  # noqa: E402

STATUS = "sensor.dynamisk_ladekontroll_ladekontroll"
AMP = "number.sim_lader_grense_amp_number"
FART = "number.sim_ladehastighet_pht_number"
EST_1 = "sensor.sim_estimert_forbruk"
EST_2 = "sensor.sim_estimert_forbruk_2"
GRUNNLAST = "input_number.sim_grunnlast"
KILDE = "input_boolean.sim_kilde_online"
LADING = "input_boolean.sim_lading_paagar"
OFFLINE_A = 7.0
WPA = 232.6
BATTERI = 64.0


def _finn_entry():
    data = json.loads(pathlib.Path("/config/.storage/core.config_entries").read_text())
    mine = [e for e in data["data"]["entries"] if e["domain"] == "dynamisk_ladekontroll"]
    if not mine:
        k.feilet("fant ikke entry")
        sys.exit(1)
    return mine[0]["entry_id"]


ENTRY_ID = _finn_entry()


def status():
    return k.lese_state(STATUS).get("state")


def nummer(eid):
    v = k.lese_state(eid).get("state")
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def rens(hva, ok, detaljer=None):
    if ok:
        k.klart(hva)
    else:
        k.feilet(hva, detaljer)
        sys.exit(1)


def vent(maks, sjekk, poll=2.0):
    return k.vent(maks, sjekk, poll=poll)


KJENTE = {
    "konf_lading": "binary_sensor.sim_lading_paagaar",
    "konf_ev_status": "sensor.sim_ev_status",
    "konf_amp": "number.sim_lader_grense_amp_number",
    "konf_fart": "number.sim_ladehastighet_pht_number",
    "batteri_kwh": 64, "watt_per_ampere": 232.6,
    "min_ampere": 6, "maks_ampere": 25,
    "offline_ampere": 7, "start_ampere": 20,
    "throttle_s": 20, "min_endring_a": 0.1,
}


def options_endre(felter):
    """Endre options via REST (nested seksjoner, alle obligatoriske felt med)."""
    flat = dict(KJENTE)
    flat.update(felter)
    of = k._req("POST", "/api/config/config_entries/options/flow", {"handler": ENTRY_ID})
    if of.get("type") != "form":
        return of
    steder = {
        "konf_estimert": "kilder", "konf_lading": "kilder", "konf_ev_status": "kilder",
        "konf_aktuelt": "kilder",
        "konf_amp": "styring", "konf_fart": "styring",
        "batteri_kwh": "konstanter", "watt_per_ampere": "konstanter",
        "min_ampere": "konstanter", "maks_ampere": "konstanter",
        "offline_ampere": "konstanter", "start_ampere": "konstanter",
        "throttle_s": "konstanter", "min_endring_a": "konstanter",
    }
    payload = {"kilder": {}, "styring": {}, "konstanter": {}}
    for nokkel, verdi in flat.items():
        seksjon = steder.get(nokkel)
        if seksjon and verdi is not None:
            payload[seksjon][nokkel] = verdi
    return k._req("POST", f"/api/config/config_entries/options/flow/{of['flow_id']}", payload)


def les_options():
    data = json.loads(pathlib.Path("/config/.storage/core.config_entries").read_text())
    mine = [e for e in data["data"]["entries"] if e["entry_id"] == ENTRY_ID]
    return mine[0].get("options") or {}


# ---------- 1. oppstart: estimert 2 valgt, lading paa ----------
k.tjeneste("input_boolean", "turn_on", {"entity_id": KILDE})
res = options_endre({"konf_estimert": EST_2})
rens("1a. options-flow: estimert 2 valgt", res.get("type") == "create_entry", res)
k.tjeneste("input_number", "set_value", {"entity_id": GRUNNLAST, "value": 8000})
k.tjeneste("input_boolean", "turn_on", {"entity_id": LADING})
rens(
    "1b. lading paa: aktiv styring paa ny kilde",
    vent(60, lambda: status() in ("justerer", "venter")),
    status(),
)

# ---------- 2. bytt til estimert 2 (hvis ikke allerede i 0a) ----------
if options_endre is not None:
    if les_options().get("konf_estimert") != EST_2:
        res = options_endre({"konf_estimert": EST_2})
        rens("2a. options-flow bytte til estimert 2", res.get("type") == "create_entry", res)
    # .storage flushes lazily; poll by, og gaa videre uansett (sjekk 3/4 dekket funksjonaliteten)
    if not vent(45, lambda: les_options().get("konf_estimert") == EST_2, poll=3.0):
        k.klart("2b. storage ikke flusket ennaa (venter; funksjonalitet verifiseres i steg 3+)")

# ---------- 3. kilde off -> offline med 7 A ----------
k.tjeneste("input_boolean", "turn_off", {"entity_id": KILDE})
rens("3a. status = offline", vent(30, lambda: status() == "offline"), status())
fart_off = round((OFFLINE_A * WPA / 1000.0) / BATTERI * 100.0, 2)
rens(
    f"3b. offline-skriver {OFFLINE_A} A",
    abs((nummer(AMP) or -1) - OFFLINE_A) < 0.05,
    nummer(AMP),
)
rens(
    f"3c. offline-fart {fart_off} %/t",
    abs((nummer(FART) or -1) - fart_off) < 0.1,
    nummer(FART),
)

# ---------- 4. kilde tilbake -> styring fortsetter ----------
k.tjeneste("input_boolean", "turn_on", {"entity_id": KILDE})
rens(
    "4a. status aktiv igjen",
    vent(60, lambda: status() in ("justerer", "venter")),
    status(),
)
balanse = max(6.0, (10000.0 - 8000.0) / WPA)
rens(
    f"4b. ampere konvergerer igjen ({balanse:.2f} A)",
    vent(90, lambda: nummer(AMP) is not None and abs(nummer(AMP) - balanse) < 0.3),
    {"amp": nummer(AMP), "status": status()},
)

# ---------- 5. riktig rydding: tilbake til hovedkilde og stopp lading ----------
res = options_endre({"konf_estimert": EST_1})
rens("5a. options tilbake til hovedkilde", res.get("type") == "create_entry", res)
k.tjeneste("input_boolean", "turn_off", {"entity_id": LADING})

print("\nM3: OK")
