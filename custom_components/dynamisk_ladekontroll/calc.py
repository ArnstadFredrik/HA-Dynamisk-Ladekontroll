"""Rene beregninger for dynamisk ladekontroll (ingen Home Assistant-avhengigheter).

Direkte port av Node-RED-funksjonen "calculate new amp", se PLAN.md.
"""

WPA_DEFAULT = 232.6
MIN_A_DEFAULT = 6.0
MAKS_A_DEFAULT = 25.0
AVRUNDING_TERSKEL_A = 12.0
BATTERI_DEFAULT = 64.0


def beregn_ampere(
    aktuell_a: float,
    estimert_w: float,
    grense_w: float,
    wpa: float = WPA_DEFAULT,
    min_a: float = MIN_A_DEFAULT,
    maks_a: float = MAKS_A_DEFAULT,
) -> tuple[float, float]:
    """Beregn ny ladegrense i ampere."""
    lader_w = aktuell_a * wpa
    differanse_w = estimert_w - grense_w
    ny_w = lader_w - differanse_w
    ny_a = normaliser_amp(ny_w / wpa, min_a, maks_a)
    return ny_a, differanse_w


def beregn_fart(
    ny_a: float,
    wpa: float = WPA_DEFAULT,
    batteri_kwh: float = BATTERI_DEFAULT,
    avrunding_pht: float = 0.0,
) -> tuple[float, float]:
    """Ladehastighet i %/t, som i flowens percent_pr_hour."""
    avr = 0.0 if ny_a < 12 else float(avrunding_pht)
    prosent = (ny_a * wpa / 1000.0) / batteri_kwh * 100.0
    return round(prosent - avr, 2), avr


def normaliser_amp(ny_a: float, min_a: float = MIN_A_DEFAULT, maks_a: float = MAKS_A_DEFAULT) -> float:
    """Klem ny ampereverdi til intervallet [min_a, maks_a]."""
    return max(min_a, min(maks_a, ny_a))
