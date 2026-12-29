# Testing

## Kjøre tester

Bruk [just](https://github.com/casey/just) og [uv](https://docs.astral.sh/uv/), med låste avhengigheter fra `uv.lock`.

```bash
just test-unit             # tests/ med stubbet HA
just test-unit -k terskel   # send argumenter til pytest
just check                 # ruff, format, mypy, vulture
just check-ha-typer        # streng mypy mot typene i ekte HA
just zizmor                # sikkerhetssjekk av workflowene
just test                  # kreves før commit: unit + check
just test-ha minimum       # ekte HA på lovet minimum
just test-ha current       # ekte HA på aktuell versjon
just test-ha-versjon 2027.1.0b0   # ekte HA på en valgt versjon, også beta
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

`just check` ser alt fra Home Assistant som `Any`. `just check-ha-typer` kjører derfor `mypy --strict` i `.venv-ha-typer`, med gruppene `ha-current` og `kvalitet`. `coordinator.py` og `timeregnskap.py` har ett unntak i `pyproject.toml`, for typeparametre som mangler.

`ha-current` bruker `pytest-homeassistant`, Home Assistants egen testpakke. Den finnes ikke for minimumsversjonen, så `ha-minimum` bruker `pytest-homeassistant-custom-component`. Importer hjelpere som `MockConfigEntry` fra `tests_ha/testpakke.py`, så virker testen på begge.

`just test-ha-versjon` henter en versjon fra PyPI til et midlertidig miljø, uten å endre `pyproject.toml` eller `uv.lock`. Kjør den når en beta kommer, så feilene er rettet før versjonen er ute. Den virker fra 2026.12.4. Når den stabile versjonen er grønn, heves `ha-current` i `pyproject.toml`, og `uv lock` oppdaterer låsefilen.

## Pre-commit hooks

```bash
pre-commit install
pre-commit install --hook-type pre-push
pre-commit run --files <filene dine>
```

Hookene kjører kvalitet og filkontroller, og mypy er blokkerende. Pre-push kjører `just test-unit`. DSO-hooken slår bare inn når generatoren, kildetabellen eller den genererte tabellen er endret. Oppgi filene dine eksplisitt, for flere kan jobbe i samme arbeidstre.

## Hva du kjører når

| Endring | Kjør |
| --- | --- |
| Alt | `just test` |
| Oppsett, entiteter, tjenester, lagring eller lastvern | I tillegg `just test-ha minimum` og `just test-ha current` |
| Kall mot Home Assistant | I tillegg `just check-ha-typer` |
| Ny kode | I tillegg `just coverage` |
| Workflowene | I tillegg `just zizmor` |
| En regel i `quality_scale.yaml` | `just test-unit -k quality_scale` |
| Lovelace-kortet | I tillegg [prøvebenken](development.md#prøve-lovelace-kortet), i lyst og mørkt tema |

En feilretting skal ha en test som er rød uten rettingen.

## Kvalitetsreglene

`custom_components/effektvakt/quality_scale.yaml` vurderer koden mot [kvalitetsreglene i Home Assistant](https://contributors.home-assistant.io/core/quality-scale/). De gjelder integrasjonene i Core, så dette er vår egen vurdering og ingen godkjenning. `done` betyr at regelen er oppfylt, `todo` sier hva som mangler, og `exempt` hvorfor regelen ikke gjelder.

hassfest hopper over filen for integrasjoner utenfor Core. `tests/test_quality_scale.py` krever derfor at alle reglene er med, og feiler når en status ikke stemmer med koden. `tests_ha/test_uendret_flate.py` holder entitets-ID-er, enheter, navn og enheten i registeret like dem fra 0.5.0.

Regler som ikke kan leses ut av koden, som testdekning og loggføring, må du kontrollere selv før du setter dem til `done`.

## Fuzzing

[Hypothesis](https://hypothesis.readthedocs.io/) prøver egenskapstestene med noen hundre tilfeldige verdier. [Atheris](https://github.com/google/atheris) kjører de samme testene, men velger verdiene etter hvilken kode de når, og kan lete så lenge du vil. `just fuzz timeregnskap_egenskaper 60` kjører ett mål i ett minutt, i en container hvis du ikke er på Linux x86-64. Målene står i `fuzz/run.py`.

`fuzz.yml` kjører ett minutt per mål på pull requests som rører koden, og femten minutter hver lørdag. Den er ikke en del av releaseporten. Finner den en feil, skriver du en vanlig test med verdiene som feilet, sammen med rettingen.

## CI-workflows

`ci.yml` har seks jobber og en releaseport:

| Jobb | Kontroll |
| --- | --- |
| `test-unit` | Replay-fixturer, unit-tester og unit-dekning. |
| `test-ha` | Ekte HA på minimum og aktuell versjon. |
| `coverage` | Samlet dekning fra begge suitene; `just coverage-gate` krever 95 %. |
| `check` | Kvalitet, `just check-ha-typer`, `just zizmor`, DSO-kilde, manifest og versjonssamsvar. |
| `hacs`, `hassfest` | Integrasjonsvalidering. |
| `release-gate` | Alle seks må være `success`; skipped/cancelled er feil. |

Codecov-opplasting er rådgivende; lokal coverage-port er blokkerende. `validate.yml` gjentar HACS/hassfest nattlig. [Releaseflyt](release-notes.md).

`just zizmor` sjekker workflowene og Dependabot-oppsettet med en låst versjon av [zizmor](https://docs.zizmor.sh/). Funn på middels og høyt nivå feller sjekken, og unntak begrunnes i `.github/zizmor.yml`. Actions pinnes til full commit-SHA med versjonen som kommentar, og Dependabot foreslår nye versjoner ukentlig. HACS og hassfest henter reglene i containerbilder uten fast versjon, så `validate.yml` fanger nye krav selv om actionene er pinnet. CodeQL (`codeql.yml`) analyserer Python, JavaScript og workflowene ved push til `main`, i pull requests og ukentlig. Funnene vises under Security på GitHub og stopper ikke en utgivelse.

Kjente sårbarheter i `uv.lock` står i `osv-scanner.toml`, som OSV-Scanner og [OpenSSF Scorecard](https://scorecard.dev/viewer/?uri=github.com/fredrik-lindseth/hacs-effektvakt) leser. Unntakene gjelder bare pakker en Home Assistant-versjon i testene krever i akkurat den versjonen, og de utløper. `tests/test_sarbarhetsunntak.py` feiler hvis en av dem havner i `manifest.json` eller ZIP-en. Kan en sårbar pakke oppdateres, gjør du det framfor å legge til et unntak.

`tests/test_sikkerhetspaastander.py` holder påstandene i [SECURITY.md](../SECURITY.md) sanne, blant annet listen over tjenestekall. Blir den rød, rett koden, eller endre test og tekst sammen.
