"""Konstanter og standardverdier for dynamisk ladekontroll."""

DOMAIN = "dynamisk_ladekontroll"
MANUFACTURER = "ArnstadFredrik"

# Config/options-noekler (kilder og styring)
CONF_ESTIMERT = "konf_estimert"        # sensor, estimert forbruk denne timen (kW)
CONF_LADING = "konf_lading"            # entitet som er 'on' naar lading paagaar
CONF_EV_STATUS = "konf_ev_status"      # valgfri: EV-statussensor ("Not Connected"/...)
CONF_AKTUELT = "konf_aktuelt"          # valgfri: aktuelt forbruk i watt (kun visning)
CONF_AMP = "konf_amp"                  # number-entitet: laderens effektgrense (A)
CONF_FART = "konf_fart"                # number-entitet: Ladehastighet (%/t, EV Smart Charging)

# Config/options-noekler (fast konfig)
CONF_BATERI = "batteri_kwh"
CONF_WPA = "watt_per_ampere"
CONF_MIN_A = "min_ampere"
CONF_MAKS_A = "maks_ampere"
CONF_OFFLINE_A = "offline_ampere"
CONF_START_A = "start_ampere"
CONF_THROTTLE = "throttle_s"
CONF_MIN_ENDRING = "min_endring_a"

# Konfigurerbare verdier som integrasjonen viser som egne number-entiteter
# (kapasitetstrinn og avrunding) - ingen config-noekkel, bare standardverdier.
CONF_KAPASITET = "kapasitet_kw"        # bare som initial verdi for number-entiteten
CONF_AVRUNDING = "avrunding_pht"       # bare som initial verdi for number-entiteten

DEFAULTS = {
    CONF_BATERI: 64.0,
    CONF_WPA: 232.6,
    CONF_MIN_A: 6.0,
    CONF_MAKS_A: 25.0,
    CONF_OFFLINE_A: 7.0,
    CONF_START_A: 20.0,
    CONF_THROTTLE: 30,
    CONF_MIN_ENDRING: 0.1,
}

KAPASITET_DEFAULT = 10.0
AVRUNDING_DEFAULT = 0.0

# Sensor-tilstander (diagnostikksensor)
STATE_JUSTERER = "justerer"
STATE_VENTER = "venter"
STATE_IDLE = "lading_ikke_paagar"
STATE_OFFLINE = "offline"

# Verktøytilstander som telles som "lading paagaar"
CHARGING_STATES = {"on", "true", "charging", "chargin", "lading"}
