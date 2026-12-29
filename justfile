# Effektvakt: portene. Krever `just` (https://github.com/casey/just) og uv.
# På macOS: `brew install just`, og uv fra https://docs.astral.sh/uv/.
#
# Oppskriftene her er de samme kommandolinjene som pre-commit og CI kjører.
# Det finnes ikke en «annen» kommando bygget bruker: er `just check` grønn
# lokalt, er check-jobben i ci.yml grønn på den samme commiten.
#
# Miljøene, ett venv per gruppe, ingen av dem deler sys.modules:
#
#   unit + kvalitet   tests/ med stubbet Home Assistant, Python 3.13
#   ha-minimum        tests_ha/ mot ekte HA 2025.1.0 (Python 3.13)
#   ha-current        tests_ha/ mot ekte HA 2026.12.4 (Python 3.14.2 eller nyere)
#
# Gruppene står i pyproject.toml og er låst i uv.lock. tests/ og tests_ha/ kan
# ikke dele miljø: tests/conftest.py stubber homeassistant.* i sys.modules, og
# en ekte homeassistant ved siden av ville kollidert med stubbene.

set shell := ["bash", "-uc"]

# Coverage-flaggene lokalt og i CI er de samme.
cov_args := "--cov=custom_components/effektvakt --cov-report=term-missing"

default:
    @just --list

# Unit- og replay-testene. Ekstra argumenter sendes videre til pytest.
test-unit *args:
    UV_PROJECT_ENVIRONMENT=.venv-unit uv run --frozen --python 3.13 --group unit pytest tests/ {{args}}

# tests_ha/ mot en ekte Home Assistant. target=minimum er versjonen hacs.json
# lover brukerne, target=current den nyeste vi har sett på. Begge skal være
# grønne: feller minimum, er det enten en kompatibilitetsfeil å rette eller et
# minimum å heve med vilje, aldri noe å hoppe over.
#
# Testene som er markert xfail der er ekte feil i integrasjonen, ikke i
# testene, og markørene er strict. Se kommentarene i tests_ha/test_frontend.py
# og tests_ha/test_config_flow.py.
#
# Ekte HA-tester, target=minimum eller current.
test-ha target="current" *args:
    #!/usr/bin/env bash
    set -euo pipefail
    # `just test-ha target=minimum` sender hele strengen som posisjonsargument,
    # så prefikset strippes framfor å avvise skrivemåten docs bruker.
    target="{{target}}"; target="${target#target=}"
    case "$target" in
        minimum) python=3.13; valg="" ;;
        # uv velger nyeste 3.14 det finner; gruppen krever minst 3.14.2.
        # Home Assistant anbefaler å slå av pytest-pluginen til respx når
        # pytest-homeassistant brukes. HTTP-mockene i pakken virker fortsatt.
        current) python=3.14; valg="-p no:respx" ;;
        *) echo "Ukjent target '$target'. Bruk minimum eller current." >&2; exit 2 ;;
    esac
    # asyncio_mode står i pyproject, men fixture-loopens scope gjør det ikke,
    # og uten den advarer pytest-asyncio på hver kjøring.
    UV_PROJECT_ENVIRONMENT=".venv-ha-$target" uv run --frozen --python "$python" \
        --group "ha-$target" pytest tests_ha $valg -o asyncio_default_fixture_loop_scope=function {{args}}

# Henter versjonen fra PyPI til et eget midlertidig miljø, så pyproject.toml og
# uv.lock står urørt. Begge pakkene er skrevet ut fordi uv bare slipper gjennom
# en beta som er oppgitt ved navn. Versjoner før 2026.12.4 feiler i oppsettet,
# fordi testpakken deres ikke låser bluetooth-pakkene den trenger. CI kjører
# ikke denne.
#
# tests_ha/ mot en valgt Home Assistant, for eksempel en beta: 2027.1.0b0.
test-ha-versjon versjon *args:
    uv run --isolated --no-project --python 3.14 \
        --with "homeassistant=={{versjon}}" --with "pytest-homeassistant=={{versjon}}" \
        pytest tests_ha -p no:respx -p no:cacheprovider -o asyncio_default_fixture_loop_scope=function {{args}}

# Lint, formatsjekk, typer og død kode. Samme verktøyversjoner som hookene.
# mypy er blokkerende: den var rådgivende med `|| true` fram til september
# 2026, og de 26 feilene den samlet opp var nettopp det en rådgivende port
# koster. Legger du igjen en typefeil nå, stopper den bygget.
#
# Lint, formatsjekk, typer og død kode. Blokkerende, alle fire.
check:
    UV_PROJECT_ENVIRONMENT=.venv-kvalitet uv run --frozen --python 3.13 --group kvalitet ruff check custom_components/effektvakt/ tests/ tests_ha/ scripts/ docs/kort-harness/ vulture_whitelist.py
    UV_PROJECT_ENVIRONMENT=.venv-kvalitet uv run --frozen --python 3.13 --group kvalitet ruff format --check custom_components/effektvakt/ tests/ tests_ha/ scripts/ docs/kort-harness/ vulture_whitelist.py
    UV_PROJECT_ENVIRONMENT=.venv-kvalitet uv run --frozen --python 3.13 --group kvalitet mypy custom_components/effektvakt/ --ignore-missing-imports
    UV_PROJECT_ENVIRONMENT=.venv-kvalitet uv run --frozen --python 3.13 --group kvalitet vulture custom_components/effektvakt vulture_whitelist.py --min-confidence 80 --exclude "*test*"

# `just check` kjører uten Home Assistant og ser alt derfra som Any, så et feil
# kall mot HA går grønt der. Versjonen er den samme som i test-ha current.
#
# Streng typesjekk mot ekte Home Assistant.
check-ha-typer:
    UV_PROJECT_ENVIRONMENT=.venv-ha-typer uv run --frozen --python 3.14 --group ha-current --group kvalitet mypy --strict --python-version 3.14 custom_components/effektvakt/

# Fuzz egenskapstestene i én testfil med Atheris i så mange sekunder du vil.
# fuzz/run.py har listen over mål. En feil skrives til fuzz/funn/ og blir en
# vanlig test sammen med rettingen.
fuzz maal="timeregnskap_egenskaper" sekunder="60":
    #!/usr/bin/env bash
    set -euo pipefail
    mkdir -p "fuzz/funn/korpus-{{maal}}"
    kjor=(uv run --locked --script fuzz/run.py "{{maal}}" "fuzz/funn/korpus-{{maal}}"
          -max_total_time={{sekunder}} -max_len=1000 -timeout=20 -artifact_prefix=fuzz/funn/)
    if [ "$(uname -sm)" = "Linux x86_64" ]; then
        PYTHONPATH=. "${kjor[@]}"
    else
        docker run --rm --platform linux/amd64 -v "$PWD":/src -w /src \
            -e PYTHONPATH=. -e PYTHONDONTWRITEBYTECODE=1 -e HOME=/tmp --user "$(id -u):$(id -g)" \
            ghcr.io/astral-sh/uv:python3.13-bookworm-slim "${kjor[@]}"
    fi

# Feller funn på middels og høy; unntakene står med begrunnelse i
# .github/zizmor.yml. Offline, så en ny sårbarhetsmelding hos andre ikke stopper
# en release uten at noe er endret her.
#
# Sikkerhetssjekk av workflowene og Dependabot-oppsettet.
zizmor:
    uvx zizmor==1.33.1 --offline --strict-collection --min-severity medium .github/

# Formater. Den eneste oppskriften her som skriver til filer.
fmt:
    UV_PROJECT_ENVIRONMENT=.venv-kvalitet uv run --frozen --python 3.13 --group kvalitet ruff format custom_components/effektvakt/ tests/ tests_ha/ scripts/ docs/kort-harness/ vulture_whitelist.py
    UV_PROJECT_ENVIRONMENT=.venv-kvalitet uv run --frozen --python 3.13 --group kvalitet ruff check --fix custom_components/effektvakt/ tests/ tests_ha/ scripts/ docs/kort-harness/ vulture_whitelist.py

# Det AGENTS.md ber om før commit: unit + kvalitet. Krever ikke Home Assistant.
test: test-unit check

# Er dso.py fortsatt nøyaktig det generatoren ville skrevet? Uten --kilde
# lastes tariffene ned fra fri-nettleie på commiten i scripts/dso_kilder.json;
# har du en utsjekk, er `just dso-sjekk _fri-nettleie` den samme sjekken uten
# nett, og det er varianten CI kjører.
#
# Er dso.py i takt med fri-nettleie?
dso-sjekk kilde="":
    #!/usr/bin/env bash
    set -euo pipefail
    # Kjøres i unit-miljøet fordi generatoren trenger pyyaml, og system-Python
    # på en CI-runner ikke har det.
    kjor=(env UV_PROJECT_ENVIRONMENT=.venv-unit uv run --frozen --python 3.13 --group unit
          python scripts/generer_dso_fra_fri_nettleie.py --check)
    if [[ -n "{{kilde}}" ]]; then
        "${kjor[@]}" --kilde "{{kilde}}"
    else
        "${kjor[@]}"
    fi

# Hent fri-nettleie på den pinnede commiten til _fri-nettleie/, så dso-sjekk
# kan kjøres uten nett etterpå. Katalogen er i .gitignore.
#
# Hent fri-nettleie på pinnet commit til _fri-nettleie/.
dso-hent:
    #!/usr/bin/env bash
    set -euo pipefail
    commit=$(jq -r '._meta.commit' scripts/dso_kilder.json)
    rm -rf _fri-nettleie
    git clone --quiet https://github.com/kraftsystemet/fri-nettleie _fri-nettleie
    git -C _fri-nettleie checkout --quiet "$commit"
    echo "_fri-nettleie står på $commit"

# ---------------------------------------------------------------------------
# Coverage
#
# Begge suitene måler, og bare summen av dem betyr noe: hver av dem alene
# lar kode stå udekket som den andre dekker, og ingen av dem er ment å bære
# tallet alene. Derfor combine før rapport, og derfor ingen terskel per suite.
#
# tests_ha måles bare på current. Minimum kjører nøyaktig de samme testene mot
# en eldre HA, så en måling til ville vært det samme tallet en gang til.
# ---------------------------------------------------------------------------

# Coverage for hele suiten, med terskel.
coverage: (coverage-unit "-q") (coverage-ha "-q") coverage-gate

# tests/ med coverage, inn i .coverage.unit og coverage-unit.xml.
coverage-unit *args:
    COVERAGE_FILE=.coverage.unit just test-unit {{cov_args}} --cov-report=xml:coverage-unit.xml {{args}}

# tests_ha/ på current med coverage, inn i .coverage.ha og coverage-ha.xml.
coverage-ha *args:
    COVERAGE_FILE=.coverage.ha just test-ha current {{cov_args}} --cov-report=xml:coverage-ha.xml {{args}}

# Slår sammen de to datafilene, skriver ut linjene som mangler og feller
# under terskelen. CI kjører den i en egen jobb som venter på begge suitene
# og henter datafilene som artefakter.
coverage-gate:
    UV_PROJECT_ENVIRONMENT=.venv-unit uv run --frozen --python 3.13 --group unit \
        coverage combine --data-file=.coverage .coverage.unit .coverage.ha
    UV_PROJECT_ENVIRONMENT=.venv-unit uv run --frozen --python 3.13 --group unit \
        coverage report --data-file=.coverage --show-missing --fail-under=95

# ---------------------------------------------------------------------------
# Release
#
# Samme kjerne som .github/workflows/release.yml kjører, altså
# scripts/release_publish.py. Ingen av oppskriftene her skriver noe på GitHub:
# publiseringen skjer bare i workflowen, på en commit CI har sett grønn.
#
# Rekkefølgen på en release: skriv datoen i CHANGELOG-overskriften, bump
# manifest.json og pyproject.toml i samme commit, og la release.yml gjøre
# resten. Uten datoen melder flyten `utfall=venter` og skriver ingenting, så
# manifestet kan stå på versjonen det jobbes mot hele veien.
# ---------------------------------------------------------------------------

# Deterministisk: samme commit gir bit-lik fil, så den kan sammenlignes med
# den som ligger ute.
#
# Bygg HACS-ZIP-en for en commit og skriv sha256-en.
release-zip sha="HEAD":
    python3 scripts/release_publish.py build --sha {{sha}} --output dist/effektvakt.zip

# Hva ville releaseflyten gjort med denne commiten? Leser GitHub, skriver ingenting.
release-plan sha="HEAD":
    python3 scripts/release_publish.py plan --sha {{sha}}

# --krev-dato feller hvis overskriften fortsatt sier «Ikke sluppet».
#
# Release-noten HACS viser i oppdateringspanelet, hentet ut av CHANGELOG.md.
release-note versjon:
    python3 scripts/release_notes.py {{versjon}} --kort --krev-dato

# Exit 2 hvis de ikke gjør det.
#
# Peker taggen, ZIP-en og attestasjonen på samme artefakt?
release-verify tag:
    python3 scripts/release_publish.py verify --sha {{tag}}
