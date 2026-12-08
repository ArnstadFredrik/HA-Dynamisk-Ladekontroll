"""Statistikk for ladeoekter (ren logikk, uten HA-avhengigheter).

Koordinatoren kaller ``oppdater()`` ved hver beregning med:
  - om lading paaagaar (fra lading-entiteten)
  - ampere-verdien som proeves (laderens effektgrense, evt. beregnet A)
  - tidspunktet (dt_util.now(), lokal tid, saa klokkesletter vises riktig)

Samplingen skjer ved tilstandsendringer og throttle-tikker (ca. hvert 30. sek),
saa min/maks/gjennomsnitt er proever - ikke en kontinuerlig kurve. Varighet er
derimot eksakt (den regnes av start-/sluttidspunkt, ikke antall proever).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass
class LadeOekt:
    """En ladeoekt: fra lading starter til lading slutter."""

    start: datetime
    slutt: datetime | None = None
    min_a: float | None = None
    maks_a: float | None = None
    sum_a: float = 0.0
    antall_prover: int = 0

    def varighet_s(self, naa: datetime) -> float:
        slutt = self.slutt if self.slutt is not None else naa
        return max(0.0, (slutt - self.start).total_seconds())

    def gjennomsnitt_a(self) -> float | None:
        if self.antall_prover == 0:
            return None
        return self.sum_a / self.antall_prover

    def som_attributter(self, naa: datetime) -> dict[str, object]:
        gjsnitt = self.gjennomsnitt_a()
        return {
            "starttid": self.start.isoformat(),
            "slutttid": self.slutt.isoformat() if self.slutt else None,
            "varighet_min": round(self.varighet_s(naa) / 60.0, 1),
            "gjennomsnitt_a": round(gjsnitt, 2) if gjsnitt is not None else None,
            "maks_a": round(self.maks_a, 2) if self.maks_a is not None else None,
            "min_a": round(self.min_a, 2) if self.min_a is not None else None,
        }


class LadeStatistikk:
    """Fulger lading-tilstanden og samler statistikk per oekt."""

    def __init__(self) -> None:
        self.paa_gaar: bool = False
        self.aktiv: LadeOekt | None = None
        self.siste: LadeOekt | None = None
        self.antall_oekt: int = 0
        self.total_varighet_s: float = 0.0

    def oppdater(self, lader: bool, amp: float | None, naa: datetime) -> None:
        """Kall ved hver beregning: overganger + sampling av ampere."""
        if lader and not self.paa_gaar:
            # Ny oekt starter
            self.aktiv = LadeOekt(start=naa)
            self.paa_gaar = True
        elif not lader and self.paa_gaar:
            # Oekta slutter
            if self.aktiv is not None:
                self.aktiv.slutt = naa
                self.total_varighet_s += self.aktiv.varighet_s(naa)
                self.antall_oekt += 1
                self.siste = self.aktiv
            self.aktiv = None
            self.paa_gaar = False

        if self.paa_gaar and self.aktiv is not None and amp is not None:
            try:
                a = float(amp)
            except (TypeError, ValueError):
                return
            oekt = self.aktiv
            oekt.min_a = a if oekt.min_a is None else min(oekt.min_a, a)
            oekt.maks_a = a if oekt.maks_a is None else max(oekt.maks_a, a)
            oekt.sum_a += a
            oekt.antall_prover += 1
