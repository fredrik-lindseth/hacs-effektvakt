# Utvikling

## Misjon og avgrensning

Effektvakt hjelper brukeren å holde nettuttaket innenfor et kapasitetstrinn: regn ut hva timen tåler, gi pålitelige råd, og kutt laster med trygg gjeninnkobling. Den skal fungere uten elbil, solceller, batteri eller kuttbare laster.

| Effektvakt eier | Andre systemer eier |
| --- | --- |
| Timeregnskap, dagsmaks, topp-3 og tariffens terskler. | Ladeøkter, ønsket batterinivå og avreisetid. |
| Månedsmål, projeksjon, margin, risiko og kapasitetskostnad. | Spotprisplanlegging, strømavregning, avgifter og støtteordninger. |
| Målt tilgjengelig kutt og tydelig merkede lastanslag for kapasitetsråd. | Soloverskuddsstyring, batteridisponering og V2H. |
| Hysterese, watchdog og vedvarende ansvar for egne lastkutt. | Beredskapsreserve, øydrift, nettfrakobling og elektriske vern. |

En ny funksjon må gi bedre kapasitetsberegning, bedre råd eller bedre håndtering av egne lastkutt. Har den et eget mål, som å fylle et bilbatteri før avreise, hører den til i en annen styring som bruker rådene fra Effektvakt. Leverandørprotokoller og en generell energiplanlegger er utenfor.

Andre styringer leser rådene gjennom [de dokumenterte entitetene](sensorer.md). Se om et eksisterende attributt dekker behovet før du lager et nytt grensesnitt. Tre ting må holde:

- `unknown` og `null` betyr ukjent, og da skal ingen styre etter rådet.
- To styringer eier aldri samme aktuator, og lastvernets eierskap, frister, minste påtid og gjeninnkobling skal bevares.
- Rådene gjelder timegjennomsnittet. De erstatter ikke en strøm- eller fasegrense.

Solproduksjon som alt er med i nettmålingen, trekkes ikke fra igjen. Flyttet forbruk er ikke spart energi.

## Repo-struktur

| Område | Ansvar |
| --- | --- |
| `__init__.py`, `config_flow.py` | Oppsett, migrering og watchdog. |
| `coordinator.py`, `avlesning.py` | Hente målinger, kjøre domenelogikk og lagre tilstand. |
| `modell.py`, `timeregnskap.py`, `hysterese.py` | Terskler, timeregnskap og risiko uten HA-import. |
| `laster.py`, `lastprofil.py`, `profilestimat.py`, `lastprofiler.py` | Lastbidrag og profilanalyse. |
| `profilhistorikk.py`, `lastvern.py` | Recorder-adapter og vedvarende kuttansvar. |
| `services.py`, `tilgang.py` | Tjenestene for sikkerhetsmargin og topp-3, og tilgangskravet for alle tre. |
| `reparasjoner.py`, `sensorvakt.py` | Meldingene i Reparasjoner, også når en sensor er borte. |
| `sensor.py`, `binary_sensor.py`, `switch.py` | Entiteter og attributter. |
| `dso.py`, `oppsett.py`, `tid.py` | Tariffer, validering og faktisk tid. |
| `faceplate.py`, `frontend.py`, `www/` | SVG-skive, HA-registrering og kort. |
| `strings.json`, `translations/`, `brand/` | HA-tekster og genererte ikoner. |
| `scripts/`, `tests/`, `tests_ha/` | Lokal analyse, releaseverktøy og tester. |
| `docs/kort-harness/`, `esphome/` | Kortprøvebenk og fysisk panel. |

Integrasjonsfilene ligger i `custom_components/effektvakt/`. Arkitekturregler står i [AGENTS.md](../AGENTS.md).

## Kjøre tester

Bruk [just](https://github.com/casey/just) og [uv](https://docs.astral.sh/uv/), med låste avhengigheter fra `uv.lock`.

```bash
just test-unit             # tests/ med stubbet HA
just test-unit -k terskel   # send argumenter til pytest
just check                 # ruff, format, mypy, vulture
just zizmor                # sikkerhetssjekk av workflowene
just test                  # kreves før commit: unit + check
just test-ha minimum       # ekte HA på lovet minimum
just test-ha current       # ekte HA på aktuell versjon
just coverage              # samlet dekning, minst 95 %
just fmt                   # skriver formatteringsendringer
```

### Miljøene

| Gruppe | Miljø | Python | HA |
| --- | --- | --- | --- |
| `unit` | `.venv-unit` | 3.13 | Stubbet |
| `kvalitet` | `.venv-kvalitet` | 3.13 | Ingen |
| `ha-minimum` | `.venv-ha-minimum` | 3.13 | 2025.1.0 |
| `ha-current` | `.venv-ha-current` | 3.14.2 eller nyere | 2026.12.4 |

Miljøene er atskilt fordi `tests/conftest.py` stubber HA-modulene og ville kollidert med ekte HA. Kvalitetsverktøyene er pinnet til samme versjoner som hookene.

`ha-current` bruker `pytest-homeassistant`, Home Assistants egen testpakke. Den finnes ikke for minimumsversjonen, så `ha-minimum` bruker `pytest-homeassistant-custom-component`. Importer hjelpere som `MockConfigEntry` fra `tests_ha/testpakke.py`, så virker testen på begge.

### DSO-tabellen

```bash
just dso-hent                # pinnet kilde til _fri-nettleie/
just dso-sjekk _fri-nettleie  # uten nett
just dso-sjekk               # last ned kilden
```

## Pre-commit hooks

```bash
pre-commit install
pre-commit install --hook-type pre-push
pre-commit run --files <filene dine>
```

Hookene kjører kvalitet og filkontroller, og mypy er blokkerende. Pre-push kjører `just test-unit`. DSO-hooken slår bare inn når generatoren, kildetabellen eller den genererte tabellen er endret. Oppgi filene dine eksplisitt, for flere kan jobbe i samme arbeidstre.

## Oppdatere DSO-data

`dso.py` er generert. Slik [oppdaterer du satsene](satsvedlikehold.md).

## Eksportere GEHA-METER-skiven

```bash
python3 scripts/export_faceplate.py --liste
python3 scripts/export_faceplate.py --dso bkk --out bkk.svg
python3 scripts/export_faceplate.py --dso bkk --variant card --png
python3 scripts/export_faceplate.py --dso sygnir --maks-kw 30
```

Standard er `print`: flat skive uten visere. `card` gir skjermvarianten. Filen heter `geha-meter-<dso>-<variant>.svg` når du ikke oppgir navn, og skalaen rundes opp til lesbar topp. `--png` trenger `rsvg-convert` (`brew install librsvg`) og gir 1181 × 1181 piksler, altså 300 dpi på 100 mm.

Mål og klargjøring for trykk står i [panelguiden](fysisk-panel.md#fra-svg-til-plate).

## Analysere lastprofiler

Verktøyet trenger Python 3.11 eller nyere, men ikke Home Assistant. Dette er en kunstig `profil.json` med én hel påperiode på tjue minutter:

```json
{
  "punkter": [
    {"tid": "2026-01-01T00:00:00+01:00", "watt": 0},
    {"tid": "2026-01-01T00:10:00+01:00", "watt": 300},
    {"tid": "2026-01-01T00:30:00+01:00", "watt": 0},
    {"tid": "2026-01-01T01:00:00+01:00", "watt": null}
  ],
  "vinduer": [["2026-01-01T00:00:00+01:00", "2026-01-01T01:00:00+01:00"]]
}
```

```bash
uv run --group unit python scripts/analyser_lastprofil.py profil.json --start 2026-01-01T00:00:00+01:00 --slutt 2026-01-01T01:00:00+01:00 --terskel-w 100 --allerede-paa-minutter 10 --minst-videre-minutter 5 > rapport.json
```

Resultatet er 100 Wh, 33,3 % påandel, 300 W når lasten er på, og én hel syklus. Den støtter også anslaget for restvarighet etter ti minutter. I `vinduer` kan du legge inn husets faktiske topptimer.

### Hente historikk

Lag et langvarig tilgangstoken i HA-profilen din, og bytt ut adresse, sensor og tidsrom. Verktøyet spør etter tokenet uten å vise det eller lagre det i shell-historikken.

```bash
uv run --group unit python scripts/hent_lastprofil.py --url https://ha.example --sensor sensor.example_power --start 2026-01-01T00:00:00+01:00 --slutt 2026-01-08T00:00:00+01:00 --utfil profil.json
uv run --group unit python scripts/analyser_lastprofil.py profil.json --start 2026-01-01T00:00:00+01:00 --slutt 2026-01-08T00:00:00+01:00 --terskel-w 100 > rapport.json
```

Bare `tid` og `watt` lagres, uten token, navn eller entitets-ID, og W/kW regnes om til W.[^historikk] Behold filen lokalt, for den viser når dere bruker strøm.

`HA_URL` og `HA_TOKEN` kan også settes i miljøet, men tokenet godtas ikke som kommandolinjeargument. Tidsavbruddet er 60 sekunder som standard, og omdirigering avvises. Er historikken tom, kan sensoren være utelatt fra recorder, dataene være slettet eller tilgangen mangle.

### Slik regner verktøyet

En måling gjelder fram til den neste, og lasten er aktiv når effekten er strengt over terskelen. Dekningen er andelen av målevinduet med kjent effekt. Den sier ikke om målingene er ferske, men med `--maks-hold-sekunder 600` blir en verdi ukjent etter ti minutter uten rapport.

Restvarigheten bygger bare på hele påperioder som er minst like lange som tiden lasten alt har stått på. Perioder med ukjent effekt eller over kanten av vinduet er ikke med, og det kan gi overvekt av korte sykluser. Tidspunktene må ha tidssone.[^varighet]

## Regenerere ikonet

```bash
python3 scripts/generate_brand_images.py
python3 scripts/generate_brand_images.py --sjekk
```

Rediger `images/icon.svg`, aldri PNG-ene på 256 og 512 piksler i `brand/`. Scriptet krever `rsvg-convert`. Testene kontrollerer kildehash, størrelser, transparens, trimming og kontrast. Se selv på ikonet i 24 og 48 piksler på lys og mørk bakgrunn.

## Prøve Lovelace-kortet

```bash
python3 docs/kort-harness/server.py
```

Prøvebenken åpnes på `http://127.0.0.1:8799/docs/kort-harness/`, med den ekte kortfilen og SVG-er som lages ved hver forespørsel. Den viser begge stiler, 30 kW og manglende målinger, og `?sen=3000` simulerer forsinket websocket-registrering. Valgene er `--dso`, `--port` og `--ingen-nettleser`.

Testverdiene ligger i `FELLES`, `tilstander` og `oppsett` i `index.html` og må stemme med terskelmodellen. Konsollen viser aria-tekst, farger, trinn og vinkler. Sjekk også skjermlesertekst og redusert animasjon. [Brukerveiledning](dashboard-kort.md).

## Deploye til lokal HA

**HA er produksjon.** Ta tidsstemplet backup først, og ikke opprett testdashbord eller automasjoner der. Kopier integrasjonsfilene, start HA på nytt, og kontroller logg og sensorverdier. Følg [AGENTS.md](../AGENTS.md#home-assistant-hos-fredrik).

## CI-workflows

`ci.yml` har seks jobber og en releaseport:

| Jobb | Kontroll |
| --- | --- |
| `test-unit` | Replay-fixturer, unit-tester og unit-dekning. |
| `test-ha` | Ekte HA på minimum og aktuell versjon. |
| `coverage` | Samlet dekning fra begge suitene; `just coverage-gate` krever 95 %. |
| `check` | Kvalitet, `just zizmor`, DSO-kilde, manifest og versjonssamsvar. |
| `hacs`, `hassfest` | Integrasjonsvalidering. |
| `release-gate` | Alle seks må være `success`; skipped/cancelled er feil. |

Codecov-opplasting er rådgivende; lokal coverage-port er blokkerende. `validate.yml` gjentar HACS/hassfest nattlig. [Releaseflyt](release-notes.md).

`just zizmor` sjekker workflowene og Dependabot-oppsettet med en låst versjon av [zizmor](https://docs.zizmor.sh/). Funn på middels og høyt nivå feller sjekken, og unntak begrunnes i `.github/zizmor.yml`. Actions pinnes til full commit-SHA med versjonen som kommentar, og Dependabot foreslår nye versjoner ukentlig. HACS og hassfest henter reglene i containerbilder uten fast versjon, så `validate.yml` fanger nye krav selv om actionene er pinnet. CodeQL (`codeql.yml`) analyserer Python, JavaScript og workflowene ved push til `main`, i pull requests og ukentlig. Funnene vises under Security på GitHub og stopper ikke en utgivelse.

Kjente sårbarheter i `uv.lock` står i `osv-scanner.toml`, som OSV-Scanner og [OpenSSF Scorecard](https://scorecard.dev/viewer/?uri=github.com/fredrik-lindseth/hacs-effektvakt) leser. Unntakene gjelder bare pakker en Home Assistant-versjon i testene krever i akkurat den versjonen, og de utløper. `tests/test_sarbarhetsunntak.py` feiler hvis en av dem havner i `manifest.json` eller ZIP-en. Kan en sårbar pakke oppdateres, gjør du det framfor å legge til et unntak.

`tests/test_sikkerhetspaastander.py` holder påstandene i [SECURITY.md](../SECURITY.md) sanne, blant annet listen over tjenestekall. Blir den rød, rett koden, eller endre test og tekst sammen.

## Tjenester

`services.py` registrerer `set_safety_buffer` og `reset_topp_3` i `async_setup`, og `lastvern.py` registrerer `styr_last`. Alle tre finnes så lenge Home Assistant kjører, også når oppsettet er lastet ut. Uten lastet oppsett svarer de to første med `ServiceValidationError`. Bruken står i [handlinger](handlinger.md), feltene i [services.yaml](../custom_components/effektvakt/services.yaml), og vernets kontrakt i [blueprints](blueprints.md#gjeninnkoblingsvern).

## Diagnostics

Diagnostikkfilen skal kunne legges ved en offentlig sak som den er. [Slik lastes den ned](feilsoking.md#last-ned-diagnostikk).

Den inneholder valgene i oppsettet, lastene med terskel og profil, coordinator-data, hysterese, kapasitetstrinn og lastvernets aktive kutt og frister. Entitets-ID-er og tittelen er byttet ut med aliaser som `sensor.alias_1` og `tittel_1`. Samme entitet har samme alias i hele filen, men aliasene gjelder bare for den ene nedlastingen. Lastene heter `last_1`, `last_2` i rekkefølgen fra oppsettet, og `last_alias` sier hvilken last en rad gjelder.

Navn på laster, friendly_name fra andre integrasjoner, meldingsteksten fra siste feil og ukjente felt i `entry.data` og `entry.options` er utelatt. Filen lister dette selv i `utelatt_med_vilje`.

`diagnostics.py` bygger på tillatelseslister for både nøkler og strenger. En streng som ikke er et kjent ord eller en ISO-dato, blir `<tekst utelatt>`. Får coordinatoren, en last eller lastvernet et nytt felt, feller `tests/test_diagnostics.py` til feltet er tatt med eller utelatt med en begrunnelse. Da bumper du `DIAGNOSTICS_SCHEMA_VERSION` og legger det nye fingeravtrykket i testen. `tests_ha/test_diagnostics.py` laster ned filen gjennom HA med personnavn og målepunkt-ID i navnene, og feller hvis noe av det står igjen.

[^historikk]: Verktøyet leser `/api/history/period` og tar med tilstanden sensoren hadde da tidsrommet begynte.

[^varighet]: Varighet regnes i faktisk tid, også når klokken stilles.
