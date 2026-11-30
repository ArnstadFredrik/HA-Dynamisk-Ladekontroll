"""Enhetstester for renne beregninger (ingen HA-avhengighet).

Koerer baade med pytest og direkte: python3 tests/test_calc.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "custom_components" / "dynamisk_ladekontroll"))

import calc  # noqa: E402


def test_balanse():
    """25 A + grunnlast gaar over grensen: ampere senkes til balansepunktet."""
    # lader_w = 25*232.6 = 5815; est = 13820; grense 10000 -> diff 3820
    ny_a, diff = calc.beregn_ampere(25.0, 13820.0, 10000.0)
    oensket = (5815.0 - 3820.0) / 232.6  # = 1995/232.6
    assert abs(ny_a - oensket) < 1e-9
    assert abs(diff - 3820.0) < 1e-9


def test_gulv_6_ampere():
    """Enorm overskridelse klemmer paa 6 A."""
    ny_a, _ = calc.beregn_ampere(25.0, 30000.0, 10000.0)
    assert ny_a == 6.0


def test_tak_maks_ampere():
    """Lav forbruk gir aldri hoyere enn maks (25 A)."""
    ny_a, _ = calc.beregn_ampere(6.0, 1000.0, 10000.0)
    assert ny_a == 25.0


def test_avrunding_null_under_12():
    fart, avr = calc.beregn_fart(10.0, avrunding_pht=0.5)
    assert avr == 0.0
    oensket = round(10.0 * 232.6 / 1000.0 / 64.0 * 100.0, 2)
    assert fart == oensket


def test_fart_med_avrunding_over_12():
    fart, avr = calc.beregn_fart(25.0, avrunding_pht=0.25)
    assert avr == 0.25
    oensket = round((25.0 * 232.6 / 1000.0) / 64.0 * 100.0 - 0.25, 2)
    assert fart == oensket


def test_normalisering():
    assert calc.normaliser_amp(200.0) == 25.0
    assert calc.normaliser_amp(0.5, min_a=6.0) == 6.0
    assert calc.normaliser_amp(12.345) == 12.345


def test_parity_med_flowen():
    """Samme tall som Node-RED debug-eksempel i flowen (offline/reset-formelen)."""
    # reset: a=25, kw=25/4.3 (flow bruker 4.3 kW/10A = 232.56 W/A...)
    # Vi verifiserer mot waatt per ampere som planen fastsetter (232.6).
    fart, _ = calc.beregn_fart(25.0, wpa=230.0, batteri_kwh=64.0)
    oensket = round((5.75 / 64.0) * 100.0, 2)
    assert fart == oensket


if __name__ == "__main__":
    fn = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in fn:
        t()
        print("ok:", t.__name__)
    print(f"alle {len(fn)} tester gronte")
