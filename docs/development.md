# Utvikling

## Misjon og avgrensning

Effektvakt hjelper brukeren å holde nettuttaket innenfor et valgt kapasitetstrinn og unngå unødvendig høyt kapasitetsledd. Oppgaven er å regne ut hva timen tåler, gi pålitelige råd og håndtere egne lastkutt med trygg gjeninnkobling. Kapasitetsvakten fungerer uten elbil, lader, solceller, batteri eller kuttbare laster.

| Effektvakt eier | Andre systemer eier |
| --- | --- |
| Timeregnskap, dagsmaks, topp-3 og tariffens terskler. | Ladeøkter, ønsket batterinivå og avreisetid. |
| Månedsmål, projeksjon, margin, risiko og kapasitetskostnad. | Spotprisplanlegging, strømavregning, avgifter og støtteordninger. |
| Målt tilgjengelig kutt og tydelig merkede lastanslag for kapasitetsråd. | Soloverskuddsstyring, batteridisponering og V2H. |
| Hysterese, watchdog og vedvarende ansvar for egne lastkutt. | Beredskapsreserve, øydrift, nettfrakobling og elektriske vern. |

Andre styringer kan bruke kapasitetsrådene gjennom dokumenterte HA-entiteter. De bestemmer når og hvordan lasten kjøres ut fra egne behov. Rådene beskriver tariffens timegjennomsnitt og effektendring resten av timen; de erstatter ikke momentan strøm- eller fasebegrensning. Bruk eksisterende attributter før et nytt grensesnitt innføres. [Sensorer og attributter](sensorer.md) beskriver enheter og betydning.

Styring krever gyldig grunnlag; `unknown` og `null` betyr ukjent. To styringer skal ikke samtidig eie samme aktuator. Bruk av kapasitetsrådene må bevare lastvernets eierskap, frister, minste påtid og gjeninnkobling. Solproduksjon som allerede inngår i nettmålingen trekkes ikke fra igjen. Flyttet forbruk er ikke i seg selv spart energi eller dokumentert kostnadsbesparelse.

En ny funksjon må bidra direkte til bedre kapasitetsberegning, råd eller håndtering av egne lastkutt. Funksjoner med egne mål, som å fylle et bilbatteri før avreise eller holde en beredskapsreserve, hører til en separat styring som kan bruke Effektvakts råd. Leverandørprotokoller og en generell energiplanlegger inngår ikke i Effektvakt.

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

Miljøene er atskilt fordi `tests/conftest.py` stubber HA-moduler. Ekte HA i unit-miljøet ville kollidert med stubbene. Kvalitetsverktøy er pinnet til hook-versjonene.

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

Hookene kjører kvalitet og filkontroller; mypy er blokkerende. Pre-push kjører `just test-unit`. DSO-hooken gjelder generator, kildetabell og generert data. Bruk eksplisitte filer ved samtidig agentarbeid.

## Oppdatere DSO-data

Ikke rediger `dso.py` for hånd. Oppdater pinnen, regenerer og les diffen; se [dso.md](dso.md#oppdatere-satsene).

## Eksportere GEHA-METER-skiven

```bash
python3 scripts/export_faceplate.py --liste
python3 scripts/export_faceplate.py --dso bkk --out bkk.svg
python3 scripts/export_faceplate.py --dso bkk --variant card --png
python3 scripts/export_faceplate.py --dso sygnir --maks-kw 30
```

Standard er `print`: flat skive uten visere. `card` gir skjermvarianten. SVG genereres uten HA; standard filnavn er `geha-meter-<dso>-<variant>.svg`. Skalaverdien rundes opp til lesbar topp. `--png` trenger `rsvg-convert` (`brew install librsvg`) og gir 1181 × 1181 piksler, skjermkorrektur ved 300 dpi/100 mm.

### Mål og tekst

viewBox `0 0 1000 1000` tilsvarer 100 × 100 mm ved riktig importskala. Konverter `<text>` til baner før trykk/gravering. Se [panelguiden](fysisk-panel.md).

## Regenerere ikonet

```bash
python3 scripts/generate_brand_images.py
python3 scripts/generate_brand_images.py --sjekk
```

Kilden er `images/icon.svg`; resultatene er 256/512-pikslers PNG-er i `brand/`. Krever `rsvg-convert`. Rediger SVG-en, aldri PNG-ene. Tester kontrollerer kildehash, størrelser, transparens, trimming og kontrast. Farger ligger i SVG-ens `<style>`; vurder også 24/48-pikslers visning på lys og mørk bakgrunn.

## Prøve Lovelace-kortet

```bash
python3 docs/kort-harness/server.py
```

Åpner `http://127.0.0.1:8799/docs/kort-harness/`, med ekte kortfil og SVG-er generert ved hver forespørsel. `--dso`, `--port` og `--ingen-nettleser` tilpasser kjøringen.

Benken viser begge stiler, 30 kW og manglende målinger. `?sen=3000` simulerer forsinket websocket-registrering. Testverdier ligger i `FELLES`, `tilstander` og `oppsett` i `index.html`; hold dem konsistente med terskelmodellen. Konsollen viser aria-tekst, farger, trinn og vinkler. Skjermlesertekst og redusert animasjon inngår i kortet. [Brukerveiledning](dashboard-kort.md).

## Deploye til lokal HA

HA er produksjon. Ta tidsstemplet backup før endring; ikke opprett testdashbord eller automasjoner der. Kopier integrasjonsfilene, start HA på nytt og kontroller logg og sensorverdier. Følg [AGENTS.md](../AGENTS.md#home-assistant-hos-fredrik).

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

`just zizmor` sjekker workflowene og Dependabot-oppsettet med en låst versjon av [zizmor](https://docs.zizmor.sh/). Funn på middels og høyt nivå feller sjekken, og unntak begrunnes i `.github/zizmor.yml`. Actions pinnes til full commit-SHA med versjonen som kommentar, og Dependabot foreslår nye versjoner ukentlig. Unntaket er `validate.yml`, som følger `main` og `master` for å fange nye krav. CodeQL (`codeql.yml`) analyserer Python, JavaScript og workflowene ved push til `main`, i pull requests og ukentlig. Funnene vises under Security på GitHub og stopper ikke en utgivelse.

`tests/test_sikkerhetspaastander.py` holder påstandene i [SECURITY.md](../SECURITY.md) sanne, blant annet listen over tjenestekall. Blir den rød, rett koden, eller endre test og tekst sammen.

## Tjenester

`services.py` registrerer `set_safety_buffer` og `reset_topp_3` i `async_setup`, og `lastvern.py` registrerer `styr_last`. Alle tre finnes så lenge Home Assistant kjører, også når oppsettet er lastet ut. Uten lastet oppsett svarer de to første med `ServiceValidationError`. Bruken står i [handlinger](handlinger.md), feltene i [services.yaml](../custom_components/effektvakt/services.yaml), og vernets kontrakt i [blueprints](blueprints.md#gjeninnkoblingsvern).

## Diagnostics

Last ned fra **Settings → Devices & Services → Effektvakt → Download diagnostics**. Filen er laget for å kunne legges ved en offentlig sak som den er.

Den inneholder valgene i oppsettet, lastene med terskel og profil, coordinator-data, hysterese, kapasitetstrinn og lastvernets aktive kutt og frister. Entitets-ID-er og entry-tittelen står som aliaser som er stabile innenfor én nedlasting: `sensor.alias_1`, `switch.alias_3`, `automation.alias_5` og `tittel_1`. Samme entitet har samme alias i alle seksjonene, og domenet beholdes, så man ser at bryteren lastvernet holder er den samme som lasten i oppsettet. Lastene heter `last_1`, `last_2` i den rekkefølgen de står i oppsettet, og `last_alias` på en rad sier hvilken last den gjelder.

Navnene brukeren har gitt lastene, friendly_name fra andre integrasjoner, meldingsteksten fra siste feil og ukjente felt i `entry.data` og `entry.options` er ikke med. Listen `utelatt_med_vilje` i filen sier det samme.

`diagnostics.py` bygger alt fra tillatelseslister, både på nøklene og på strengverdiene. En streng som ikke er et kjent ord eller en ISO-dato, blir `<tekst utelatt>`. Får coordinatoren, en last eller lastvernet et nytt felt, feller `tests/test_diagnostics.py` til feltet er tatt med eller utelatt med en begrunnelse. Endrer du feltsettet, bump `DIAGNOSTICS_SCHEMA_VERSION` og legg det nye fingeravtrykket inn i testen. `tests_ha/test_diagnostics.py` laster ned filen gjennom HAs eget endepunkt med personnavn og målepunkt-ID i entitets-ID-er, tittel, lastnavn og enhetsnavn, og feller hvis noe av det står i filen.
