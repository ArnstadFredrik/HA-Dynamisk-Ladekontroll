# PLAN.md — HA-Dynamisk-Ladekontroll

Custom integrasjon (hub, config flow) som regulerer ladeeffekten for en elbillader slik at
hjemmets forbruk holdes innenfor kapasitetstrinnet. Port av den manuelle Node-RED-flowen i
`node-red.json`.

## Revisjoner underveis (implementering)

- Status (endelig for M1-M3): alle tre er ferdige og verifisert i dev-instansen;
  se «Reviderte milepæler» for testresultater, og dev/e2e_dlk/ for E2E-skriptene.

| M | Innhold | Verifisering | Status |
|---|---|---|---|
| M1 | Scaffold + manifest + config flow med seksjoner | dev-instans importerer; entry opprettes via REST; exercises-flow prefill fungerer | FERDIG (commit 1c848d8) |
| M2 | Number/sensor/button + koordinator med kalkyle | enhetstester 7/7; E2E hel-kjede (e2e_dlk.py) 10/10 OK | FERDIG (367df7f, e27c6f5) |
| M3 | Options-flow live-endring, offline-tilstand med offline-skriver | e2e_m3.py: bytte kilde live, offline -> 7 A + 2,54 %/t, gjenoppretting, tilbake | FERDIG |
| M4 | HACS: hacs.json, brand-ikoner, nb.json, v0.1.0 tag + release | hacs/action grønn, release synlig | IKKE STARTET (ikke del av omfang foreløpig) |

- Kapasitetstrinn og Avrunding er egne number-entiteter (RestoreNumber) —
  konfig-flow spør IKKE etter dem; defaults seedes og verdien lever videre via
  restore. Delta mot PLAN-skrivet «konstanter»-felt.
- `number.set_value` mot `input_number` er tom no-op (service-targetfiltrering),
  og REST `/api/services` svarar 400 på number.set_value. Skriving skjer derfor
  den vanlige veien `hass.services.async_call(..., blocking=True)` mot EKTE
  number-entiteter; sim-målene i dev er templata `number`-entiteter med
  `set_value`-skript som speiler til input_number (`data: {value: "{{ value }}"}`).
- Wikse: `add_suggested_values_to_schema` returnerer KOPIEN — se opp, kast den ikke.
  I REST-JSON ligger forslag som `description.suggested_value` (frontendlæser dette).
- EntityCategory må være enum; strenger gir ValueError fra plattformen.
- E2E-miljø: delte dev-instansen (room-climate-dev-ha, port 8124) + dummies i
  YAML (input_number/input_boolean/input_text/template/scripts), sim-skript
  `script.sim_ladesyklus` og `script.sim_reset_start`. Estimert-forbruk-sensoren
  er en so lukket feedback-løkke: `grunnlast + amp*232.6` (bare når lading på).
- E2E-skript: `dev/e2e_dlk/` (kjøres via `docker exec -e HA_TOKEN=... -e
  HA_BASE=http://127.0.0.1:8123 room-climate-dev-ha python3 /config/e2e_dlk/e2e_dlk.py`,
  rsync/copied til /config/e2e_dlk/).

## Bestemte valg

| # | Spørsmål | Valg |
|---|---|---|
| 1 | Hva driver justeringen? | **Estimert forbruk inneværende time (kW)** som primærkilde (mindre switching/spam enn aktuelt W-forbruk). Aktuelt forbruk kan legges til som visningsattributt. |
| 2 | Når skal justeres? | Mens lading pågår («lading pågår»-entitet = on). |
| 3 | Konstanter | Alle konstanter (batteri, W/A, min/maks, offline-A, start-A, avrunding, kapasitetstrinn) konfigurerbare i UI. |
| 4 | Skrivemål | Begge styres: laderens effektgrense i ampere (f.eks. `number.elbil_lader_charge_limit`) og EV Smart Charging «Ladehastighet» %/t (f.eks. `number.smart_elbil_lader_charging_speed`). Begge velges i konfig-flow. |

Eksplisitt ikke i omfang: smartlading/planer (det har EV Smart Charging) — kun ladeeffekt.

## Beregningslogikk (portet fra «calculate new amp»)

Gitt: `estimert_kw` (kW), `grense_kw` (kapasitetstrinn), `a` (nåværende amp), `wpa`
(watt per ampere, standard 232,6), `batteri_kwh`, `avrunding_pct`:

```
estimert_w   = estimert_kw * 1000
grense_w     = grense_kw * 1000
lader_w      = a * wpa
differanse_w = estimert_w - grense_w          # > 0 = overskridelse
ny_w         = lader_w - differanse_w         # mål: samlet forbruk == grense
ny_a         = max(6, ny_w / wpa)             # gulv 6 A, tak = maks-A
avrunding    = 0 hvis ny_a < 12 ellers konfigurert
ladehastighet= (ny_a * wpa / 1000) / batteri_kwh * 100 - avrunding   # %/t
```

Reset (manuell «Nullstill»-knapp eller hendelse fra tilkobling): `a = maks-A` (25),
samme hastighetsformel. Offline (lader offline/utilgjengelig):
`a = offline-A` (7) — kun hvis entiteten er tilgjengelig å skrive; ellers kun logg.

## Integrasjonsmodell

- **Domene:** `dynamisk_ladekontroll`. **Type:** `integration_type: hub`,
  `iot_class: calculated`, ingen eksterne avhengigheter.
- **Én config entry per laderkrets.** Config flow i seksjoner (collapsed/innfoldet):
  «Kilder» (estimert forbruk [påkrevd, sensor], lading pågår [påkrevd,
  binærsensor/sensor], EV-status [valgfri], aktuelt forbruk [valgfri]),
  «Styring» (laderens ampere-`number`-entitet [påkrevd], EVSC Ladehastighet %/t
  [påkrevd]), «Konstanter» (kapasitetstrinn kW, batteri kWh, W/A, min A, maks A,
  offline-A, start-A ved EV-tilkobling, avrunding %/t, min endring A for å skrive).
  Flatt options-dict etter flatten av seksjonsinnsending (mønster fra room_climate).

## Entiteter integrasjonen selv oppretter

| Entitet | Plattform | Formål |
|---|---|---|
| Kapasitetstrinn (kW) | `number` (RestoreNumber) | erstatter `input_number.elbillader_kapasitetstrinn`, skrivbar i UI |
| Avrunding (%/t) | `number` (RestoreNumber) | erstatter `input_number.avrunding_h` |
| Diagnostikk | `sensor` | beregnet ampere, ladehastighet %/t, differanse (W), overskridelse, sist beregnet, tilstand: justerer / ventende / lading ikke pågår / offline |
| Nullstill | `button` | setter ampere = maks-A og oppdaterer Ladehastighet, som reset-inject i flowen |

Koordinatoren eier ALLE verdier i minnet (kapasitetstrinn/avrunding lest aldri tilbake
fra egne entiteter — skrev FØRST, deretter kalkyle med koordinatorverdi).

## Atferdsregler

1. Abonnere på state-endringer: estimert forbruk, lading pågår, EV-status — og egne
   number-entiteter (kapasitetstrinn, avrunding) via update-lytter.
2. Kalkyle bare når «lading pågår» = on; ellers tilstand «lading ikke pågår» og ingen skriving.
3. Throttle: skriv maks hver N sekunder (konfig, standard 30 s) OG bare når `ny_a`
   avviker mer enn «minimum endring»-A fra sist skrevne. Ingen tilstandsendring uten
   at attributter oppdateres (ingen tidlig `return` foran oppdatering).
4. Kommer en ny beregning før throttle-vinduet er ute: tilstand «ventende», og
   attributter viser den nyest beregnede verdien.
5. Laderens amp-entitet utilgjengelig → tilstand «offline», ikke skriv; EVSC-hastighet
   settes etter offline-formelen HVIS EVSC entiteten er tilgjengelig.
6. Auto-økning når det blir rom under grensen: **ikke med i første versjon** (eksakt
   paritet med flowen, som bare reduserer; øk igjen gjennom Nullstill-knapp eller
   EV Smart Charging). Evaluert som fremtidig valg «hysterese opp» i options.

## Filstruktur

```
custom_components/dynamisk_ladekontroll/
  manifest.json        # version, config_flow, integration_type hub
  const.py             # DOMAIN, options-nøkler, standardverdier, tilstander
  __init__.py          # async_setup_entry/unload, koordinator, options-lytter (async)
  config_flow.py       # seksjonert user- og options-flow, selectors, prefill merged
  coordinator.py       # kalkyle + state-lyttere + throttled skriving
  number.py            # Kapasitetstrinn, Avrunding (RestoreNumber)
  sensor.py            # diagnostikk (beregnet A, %/t, differanse, tilstand)
  button.py            # Nullstill
  strings.json, translations/{nb,en}.json   # nb.json (IKKE no.json)
  brand/               # ikoner (MDI) for HACS-validering
tests/                 # pytest-homeassistant-custom-component
dev/docker-compose.yml # HA-instans på port 8124 (aldri 8123), custom_components montert live
hacs.json              # repo-rot
```

## Utvikling og verifikasjon

- Enhetstester av kalkylen (tilfellene fra «calculate new amp»: balanse, gulv 6 A,
  avrunding=0 under 12 A, tak), med pytest-homeassistant-custom-component installert
  UTEN egen `homeassistant` (pluginet piner sin egen).
- E2E i dev-instans (docker, port 8124): dummy-hjelpere (input_number- og
  binary_sensor-hjelpere som kilder), verifiser at amp-entiteten og Ladehastighet faktisk blir skrevet, og at aldri-unavailable fortsetter. `docker exec -i` for stdin-skript,
  E2E fra `/config/e2e_…/`.
- Import-gate før entry finnes: `docker exec … python3 -c "import
  custom_components.dynamisk_ladekontroll"` for hver submodule; grep logs for
  tracebacks.
- Paritetssjekk mot flowen: fyre de samme tallene (estimert kW, kapasitetstrinn,
  nåværende A) inn i Node-RED (debug) og integrasjonen (sensor), sammenlign `ny_a` og %/t.

## Milepæler (hver med verifikasjon)

| M | Innhold | Verifisering |
|---|---|---|
| M1 | Scaffold + manifest + config_flow (seksjoner) med entry-oppretting uten entiteter | dev-instans importerer, flow oppretter entry via REST, ingen tracebacks |
| M2 | Number/sensor/button + koordinator med kalkyle (faste kilder) | enhetstester grønne; E2E med dummy-kilder skriver riktige A og %/t |
| M3 | Options-flow (endre konstanter/kilder live), «minimum endring»-throttle, offline-tilstand | options-endring rekonfigurerer lyttere; verifisert over REST |
| M4 | HACS: hacs.json, brand-ikoner (quality gates hassfest+HACS-validation grønne), v0.0.1 tag + release | release v0.0.1 publisert, CI grønn |

## Åpne spørsmål (ikke blokkerende)

- Auto-øk «hysterese opp» (øk ampere igjen når estimert forbruk faller): foreslått
  som M5-valg, standard AV.
- Skal EV-status brukes (f.eks. start-A ved «EV Connected»)? I flowen var den
  grenen deaktivert; foreslått som valgfri funksjon i M3.
