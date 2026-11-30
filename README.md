# HA-Dynamisk-Ladekontroll

Custom Home Assistant-integrasjon (HACS) som dynamisk justerer ladeeffekten for en
elbillader basert paa hjemmets oppmaalte strømforbruk, slik at totalforbruket holdes
innenfor det valgte kapasitetstrinnet.

> Status: **Under utvikling** (planlegging). Se [PLAN.md](PLAN.md) for integrasjonsplan
> og arkitekturvalg. Node-RED-flowen som er utgangspunktet, ligger i
> [node-red.json](node-red.json).

## Hvorfor

En elbillader er ofte den største enkeltforbrukeren i huset. Full ladeeffekt kan gi
toppforbruk over kapasitetstrinnet (f.eks. Elvia-tariffen), som gir høyere nettleie.
Integrasjonen beregner løpende hvor mye effekt laderen kan bruke, gitt det som allerede
forbrukes i huset, og skriver grensen tilbake til laderen.

## Utgangspunkt: den eksisterende Node-RED-flowen

Dagens løsning er en manuelt bygget Node-RED-flow (se `node-red.json`) som:

1. Reagerer på endringer i aktuelt forbruk (HAN-sensor i watt).
2. Lesers kapasitetstrinn (kW, `input_number`), laderens nåværende strømgrense (A) og
   avrunding av ladeprosent.
3. Beregner ny amperesarg slik: `ny_A = (laderens_effekt - (aktuelt_forbruk - grense)) / 232,6`
   – begrenset ned til 6 A, og med null avrunding under 12 A.
4. Skriver:
   - `number.elbil_lader_charge_limit` – strømgrense (A) på laderen
   - `number.smart_elbil_lader_charging_speed` – Ladehastighet (%/t) hos EV Smart
     Charging, beregnet ut fra batteristørrelse (64 kWh).

Flowen har i tillegg reset til maks (25 A) og en offline-verdi (7 A). Integrasonen skal
dekke denne logiken, pluss konfigurasjon via UI, valg av entiteter og
tilbakemeldingsentiteter.

## Installasjon

### HACS (anbefalt)

1. Legg repoet til som custom repository i HACS:
   `HACS -> Tre prikker -> Custom repositories`
   - Repository: `https://github.com/ArnstadFredrik/HA-Dynamisk-Ladekontroll`
   - Kategori: `Integration`
2. Installer "Dynamisk ladekontroll" fra HACS og start Home Assistant på nytt.
3. Gå til `Innstillinger -> Enheter og tjenester -> Legg til integrasjon` og søk
   opp "Dynamisk ladekontroll".

### Manuell

Kopier mappen `custom_components/dynamisk_ladekontroll` til `<config>/custom_components/`
i din Home Assistant-instans og start på nytt.

## Konfigurering

Integrasjonen konfigureres i tre seksjoner:

| Seksjon | Felter |
|---|---|
| Kilder | Estimert forbruk inneværende time (kW-sensor), «Lading pågår»-entitet, valgfri EV-status og aktuelt forbruk (W) |
| Styring | Laderens strømgrense (number-entitet i ampere) og Ladehastighet %/t (EV Smart Charging) |
| Konstanter | Batteristørrelse, watt per ampere, min./maks./offline/start-ampere, throttle og minimum endring |

Kapasitetstrinn (kW) og Avrunding (%/t) er egne number-entiteter integrasjonen
oppretter, så du kan endre dem i dashbordet uten å gå via konfigurasjonen.

Status-sensoren viser tilstand (Justerer / Venter / Lading ikke pågår / Offline)
pluss beregnet ampere, ladehastighet, differanse og tidspunkt for siste skriving.
«Nullstill ladekontroll»-knappen setter laderen tilbake til maks ampere.

## Krav i Home Assistant

- En kW-sensor for estimert forbruk inneværende time (f.eks. fra strømleverandøren
  eller HAN-måleren)
- En entitet som er «on» mens lading pågår
- `number`-entiteter for laderens ampere-grense og EV Smart Charging Ladehastighet
- EV Smart Charging (HACS) for ladeplanen — integrasjonen gjør bare
  ladeeffekt-regulering, ikke smartlading/ladeplan

## Entiteter som leses og styres

| Rolle | Eksempel fra flowen | I integrasjonen |
|---|---|---|
|Aktuelt forbruk (W) | `sensor.power_a_gate_1` | velges i konfig-flow |
|Estimert forbruk denne timen (kW) | `sensor.estimated_consumption_current_hour_a_gate_1` | valgfri |
|Kapasitetstrinn (kW) | `input_number.elbillader_kapasitetstrinn` | konfigverdi + sensor |
|Laderens strømgrense (A) | `number.elbil_lader_charge_limit` | styres av integrasjonen |
|Ladehastighet (%/t) | `number.smart_elbil_lader_charging_speed` | styres av integrasjonen |
|Lading pågår | `sensor.smart_elbil_lader_charging` | velges / utledes |
|EV-koblet / laderstatus | `sensor.elbil_lader_ev_status` | velges / utledes |
|Batteristørrelse, reset-A, offline-A, avrunding | faste verdier i flowen | konfigverdier |

## Lisens

MIT – se [LICENSE](LICENSE).
