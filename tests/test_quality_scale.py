"""Holder quality_scale.yaml til reglene Home Assistant har for Core.

hassfest hopper over filen for integrasjoner utenfor Core, så ingen andre
kontrollerer vår. Testen krever samme regelliste og skjema som hassfest, at
hver todo sier hva som mangler, og at en regel som står som done eller exempt,
stemmer med koden der det kan leses ut av den.

Regellisten er kopiert fra script/hassfest/quality_scale.py i
home-assistant/core, dev på e3ce35814149508d485c550c431ad3fcc2757ab0
(29. desember 2026). Kommer det en ny regel, kopieres listen på nytt, og
regelen får en status i filen.

Reglene som ikke har en kontroll her, må vurderes av den som setter dem til
done: teksten står på https://contributors.home-assistant.io/core/quality-scale/.
"""

from __future__ import annotations

import ast
import json
import re
import shutil
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import yaml

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

REPO = Path(__file__).resolve().parents[1]
PAKKE = Path("custom_components/effektvakt")

REGLER = {
    "bronze": (
        "action-setup",
        "appropriate-polling",
        "brands",
        "common-modules",
        "config-flow",
        "config-flow-test-coverage",
        "dependency-transparency",
        "docs-actions",
        "docs-conditions",
        "docs-high-level-description",
        "docs-installation-instructions",
        "docs-removal-instructions",
        "docs-triggers",
        "entity-event-setup",
        "entity-unique-id",
        "has-entity-name",
        "runtime-data",
        "test-before-configure",
        "test-before-setup",
        "unique-config-entry",
    ),
    "silver": (
        "action-exceptions",
        "config-entry-unloading",
        "docs-configuration-parameters",
        "docs-installation-parameters",
        "entity-unavailable",
        "integration-owner",
        "log-when-unavailable",
        "parallel-updates",
        "reauthentication-flow",
        "test-coverage",
    ),
    "gold": (
        "devices",
        "diagnostics",
        "discovery",
        "discovery-update-info",
        "docs-data-update",
        "docs-examples",
        "docs-known-limitations",
        "docs-supported-devices",
        "docs-supported-functions",
        "docs-troubleshooting",
        "docs-use-cases",
        "dynamic-devices",
        "entity-category",
        "entity-device-class",
        "entity-disabled-by-default",
        "entity-translations",
        "exception-translations",
        "icon-translations",
        "reconfiguration-flow",
        "repair-issues",
        "stale-devices",
    ),
    "platinum": (
        "async-dependency",
        "inject-websession",
        "strict-typing",
    ),
}
ALLE_REGLER = [regel for nivaa in REGLER.values() for regel in nivaa]

# Samme uttrykk som hassfest: en kommentar skal si hva som mangler, ikke peke
# på en pull request.
PR_REFERANSE = re.compile(
    r"github\.com/[\w.-]+/[\w.-]+/pull/\d+|[\w.-]+/[\w.-]+#\d+|\bPR\s*#?\d+|(?<![\w&/])#\d{3,}\b", re.IGNORECASE
)


class _StrengLaster(yaml.SafeLoader):
    """SafeLoader som avviser doble nøkler. PyYAML lar ellers den siste vinne."""

    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict:
        nokler = [self.construct_object(k, deep=deep) for k, _ in node.value]
        if doble := {n for n in nokler if nokler.count(n) > 1}:
            raise yaml.YAMLError(f"dobbel nøkkel: {sorted(doble)}")
        return super().construct_mapping(node, deep=deep)


def _status(verdi: object) -> str:
    return str(verdi.get("status")) if isinstance(verdi, dict) else str(verdi)


def skjemafeil(data: dict) -> list[str]:
    """Det hassfest ville avvist, og todo uten forklaring, som hassfest godtar."""
    if set(data) != {"rules"} or not isinstance(data["rules"], dict):
        return ["filen skal bare ha nøkkelen rules, med reglene under"]
    regler = data["rules"]
    feil = [f"mangler {regel}" for regel in ALLE_REGLER if regel not in regler]
    for regel, verdi in regler.items():
        if regel not in ALLE_REGLER:
            feil.append(f"ukjent regel {regel}")
        elif not isinstance(verdi, dict):
            if verdi != "done":
                feil.append(f"{regel}: {verdi!r} må være done, eller ha status og comment")
        elif set(verdi) != {"status", "comment"}:
            feil.append(f"{regel}: skal ha nøyaktig status og comment")
        elif verdi["status"] not in {"todo", "done", "exempt"}:
            feil.append(f"{regel}: ukjent status {verdi['status']!r}")
        elif not isinstance(verdi["comment"], str) or not verdi["comment"].strip():
            feil.append(f"{regel}: tom comment")
        elif PR_REFERANSE.search(verdi["comment"]):
            feil.append(f"{regel}: kommentaren viser til en pull request")
    return feil


# --- Lesing av koden --------------------------------------------------------


# Prøvene under leser den samme koden om igjen med én endring om gangen.
_les_kode = lru_cache(maxsize=None)(ast.parse)


class Kode:
    """Integrasjonen og dokumentasjonen under en rot, lest uten å kjøre noe."""

    def __init__(self, rot: Path) -> None:
        self.rot = rot
        self.pakke = rot / PAKKE
        self.manifest = json.loads(self.tekst(PAKKE / "manifest.json"))
        self.moduler = {fil.stem: _les_kode(fil.read_text(encoding="utf-8")) for fil in self.pakke.glob("*.py")}
        self.plattformer = sorted(
            navn for navn in self.moduler if navn != "__init__" and self.funksjon(navn, "async_setup_entry")
        )
        self.spraak = {
            fil.name: json.loads(fil.read_text(encoding="utf-8"))
            for fil in (self.pakke / "strings.json", *sorted((self.pakke / "translations").glob("*.json")))
        }

    def tekst(self, sti: Path | str) -> str:
        fil = self.rot / sti
        return fil.read_text(encoding="utf-8") if fil.is_file() else ""

    def kall(self, navn: str) -> Iterator[tuple[str, ast.Call]]:
        """Hvert kall på en funksjon eller metode med dette navnet, med modulen."""
        for modul, tre in self.moduler.items():
            for node in ast.walk(tre):
                if isinstance(node, ast.Call) and _kallnavn(node) == navn:
                    yield modul, node

    def funksjon(self, modul: str, navn: str) -> ast.AST | None:
        for node in ast.walk(self.moduler.get(modul, ast.Module([], []))):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == navn:
                return node
        return None


def _kallnavn(node: ast.AST) -> str | None:
    if not isinstance(node, ast.Call):
        return None
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    return node.func.id if isinstance(node.func, ast.Name) else None


def _kaller(node: ast.AST | None) -> set[str | None]:
    return {_kallnavn(n) for n in ast.walk(node)} if node else set()


def _registrerer_handling(node: ast.AST) -> bool:
    return any(
        isinstance(n, ast.Call) and ast.unparse(n.func).endswith("services.async_register") for n in ast.walk(node)
    )


# --- Kontrollene. Hver av dem gir en liste over det som ikke stemmer. -------


def _action_setup(kode: Kode) -> list[str]:
    registrerer = {
        node.name
        for tre in kode.moduler.values()
        for node in tre.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and _registrerer_handling(node)
    }
    i_setup = _kaller(kode.funksjon("__init__", "async_setup"))
    i_entry = _kaller(kode.funksjon("__init__", "async_setup_entry"))
    feil = [f"{navn} kalles ikke fra async_setup" for navn in sorted(registrerer - i_setup - {"async_setup"})]
    feil += [f"{navn} kalles fra async_setup_entry" for navn in sorted(registrerer & i_entry)]
    if "async_setup_entry" in registrerer:
        feil.append("async_setup_entry registrerer handlinger")
    return feil


def _brands(kode: Kode) -> list[str]:
    return [
        f"brand/{navn} mangler" for navn in ("icon.png", "icon@2x.png") if not (kode.pakke / "brand" / navn).is_file()
    ]


def _common_modules(kode: Kode) -> list[str]:
    feil = [f"{navn}.py mangler" for navn in ("coordinator", "entity") if navn not in kode.moduler]
    return feil + [
        f"{modul}.py lager enhetsinfoen selv" for modul, _ in kode.kall("DeviceInfo") if modul in kode.plattformer
    ]


def _config_flow(kode: Kode) -> list[str]:
    feil = [] if kode.manifest.get("config_flow") is True else ["config_flow er ikke på i manifestet"]
    for fil, tekster in kode.spraak.items():
        for flyt in ("config", "options"):
            for steg, innhold in tekster[flyt]["step"].items():
                uten = {k for k in innhold.get("data", {}) if not innhold.get("data_description", {}).get(k)}
                feil += [f"{fil}: {flyt}.{steg}.{felt} mangler data_description" for felt in sorted(uten)]
    for node in ast.walk(kode.moduler["config_flow"]):
        if isinstance(node, ast.ClassDef) and "OptionsFlow" in {ast.unparse(b).split(".")[-1] for b in node.bases}:
            feil += [
                f"{node.name} skriver innstillinger til entry.data"
                for n in ast.walk(node)
                if _kallnavn(n) == "async_update_entry" and any(k.arg == "data" for k in n.keywords)
            ]
    return feil


def _ingen_avhengigheter(kode: Kode) -> list[str]:
    return [f"manifestet krever {pakke}" for pakke in kode.manifest.get("requirements", [])]


def _docs_actions(kode: Kode) -> list[str]:
    tekst = kode.tekst("docs/handlinger.md")
    feil = []
    for handling, innhold in yaml.safe_load(kode.tekst(PAKKE / "services.yaml")).items():
        if f"`effektvakt.{handling}`" not in tekst:
            feil.append(f"docs/handlinger.md mangler {handling}")
        feil += [
            f"docs/handlinger.md mangler {handling}.{felt}"
            for felt in (innhold or {}).get("fields", {})
            if f"`{felt}`" not in tekst
        ]
    return feil


def _finnes_ikke(*navn: str) -> Callable[[Kode], list[str]]:
    return lambda kode: [f"{n}.py finnes" for n in navn if n in kode.moduler]


def _lenket_fra_readme(*filer: str) -> Callable[[Kode], list[str]]:
    """Siden finnes og kan nås fra begge README-ene."""

    def sjekk(kode: Kode) -> list[str]:
        feil = [f"{fil} mangler" for fil in filer if not kode.tekst(fil)]
        for readme in ("README.md", "README.en.md"):
            feil += [f"{readme} lenker ikke til {fil}" for fil in filer if f"({fil}" not in kode.tekst(readme)]
        return feil

    return sjekk


def _docs_supported_functions(kode: Kode) -> list[str]:
    tekst = kode.tekst("docs/sensorer.md")
    return [
        f"docs/sensorer.md mangler {plattform}.effektvakt_{nokkel}"
        for plattform, entiteter in kode.spraak["strings.json"]["entity"].items()
        for nokkel in entiteter
        if f"{plattform}.effektvakt_{nokkel}`" not in tekst
    ]


def _entity_event_setup_fritak(kode: Kode) -> list[str]:
    lyttere = {"async_listen", "async_listen_once", "async_track_state_change_event", "async_track_time_interval"}
    return [
        f"{modul}.py kaller {navn}"
        for navn in sorted(lyttere)
        for modul, _ in kode.kall(navn)
        if modul in kode.plattformer
    ]


def _runtime_data(kode: Kode) -> list[str]:
    for node in ast.walk(kode.funksjon("__init__", "async_setup_entry") or ast.Module([], [])):
        if isinstance(node, ast.Attribute) and node.attr == "runtime_data" and isinstance(node.ctx, ast.Store):
            return []
    return ["async_setup_entry setter ikke entry.runtime_data"]


def _kaller_i(modul: str, funksjon: str | None, *navn: str) -> Callable[[Kode], list[str]]:
    def sjekk(kode: Kode) -> list[str]:
        node = kode.funksjon(modul, funksjon) if funksjon else kode.moduler.get(modul)
        return [f"{modul}.py kaller ikke {n}" for n in navn if n not in _kaller(node)]

    return sjekk


def _har_funksjon(modul: str, navn: str) -> Callable[[Kode], list[str]]:
    return lambda kode: [] if kode.funksjon(modul, navn) else [f"{modul}.py mangler {navn}"]


def _har_ikke_funksjon(modul: str, navn: str) -> Callable[[Kode], list[str]]:
    return lambda kode: [f"{modul}.py har {navn}"] if kode.funksjon(modul, navn) else []


def _integration_owner(kode: Kode) -> list[str]:
    return [] if kode.manifest.get("codeowners") else ["manifestet har ingen codeowners"]


def _parallel_updates(kode: Kode) -> list[str]:
    feil = []
    for navn in kode.plattformer:
        satt = {
            ast.unparse(maal)
            for node in kode.moduler[navn].body
            if isinstance(node, (ast.Assign, ast.AnnAssign))
            for maal in (node.targets if isinstance(node, ast.Assign) else [node.target])
        }
        if "PARALLEL_UPDATES" not in satt:
            feil.append(f"{navn}.py mangler PARALLEL_UPDATES")
    return feil


def _devices(kode: Kode) -> list[str]:
    kall = list(kode.kall("DeviceInfo"))
    feil = [] if kall else ["ingen DeviceInfo"]
    for modul, node in kall:
        mangler = {"entry_type", "sw_version"} - {k.arg for k in node.keywords}
        feil += [f"{modul}.py: DeviceInfo mangler {felt}" for felt in sorted(mangler)]
    return feil


def _discovery_fritak(kode: Kode) -> list[str]:
    nokler = {"bluetooth", "dhcp", "homekit", "mqtt", "ssdp", "usb", "zeroconf"}
    return [f"manifestet har {nokkel}" for nokkel in sorted(nokler & set(kode.manifest))]


def _entity_translations(kode: Kode) -> list[str]:
    fasit = {p: set(e) for p, e in kode.spraak["strings.json"]["entity"].items()}
    feil = []
    for fil, tekster in kode.spraak.items():
        for plattform, nokler in fasit.items():
            entiteter = tekster.get("entity", {}).get(plattform, {})
            feil += [
                f"{fil}: {plattform}.{n} mangler navn" for n in sorted(nokler) if not entiteter.get(n, {}).get("name")
            ]
    return feil


def _exception_translations(kode: Kode) -> list[str]:
    """Hver feil brukeren kan få se, har en nøkkel som finnes på alle språk."""
    typer = {
        "HomeAssistantError",
        "ServiceValidationError",
        "UpdateFailed",
        "ConfigEntryNotReady",
        "ConfigEntryError",
        "ConfigEntryAuthFailed",
    }
    feil = []
    for navn in sorted(typer):
        for modul, node in kode.kall(navn):
            sted = f"{modul}.py:{node.lineno}"
            nokkel = next((k.value for k in node.keywords if k.arg == "translation_key"), None)
            if node.args or not isinstance(nokkel, ast.Constant):
                feil.append(f"{sted}: {navn} har tekst i koden eller mangler translation_key")
                continue
            feil += [
                f"{sted}: {fil} mangler exceptions.{nokkel.value}"
                for fil, tekster in kode.spraak.items()
                if not tekster.get("exceptions", {}).get(nokkel.value, {}).get("message")
            ]
    return feil


def _icon_translations(kode: Kode) -> list[str]:
    feil = [] if (kode.pakke / "icons.json").is_file() else ["icons.json mangler"]
    for modul, tre in kode.moduler.items():
        for node in ast.walk(tre):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith("mdi:"):
                feil.append(f"{modul}.py:{node.lineno}: {node.value} står i koden")
    return feil


def _repair_issues(kode: Kode) -> list[str]:
    nokler = [
        node.value.value
        for node in kode.moduler.get("reparasjoner", ast.Module([], [])).body
        if isinstance(node, ast.Assign)
        and ast.unparse(node.targets[0]).startswith("ISSUE_")
        and isinstance(node.value, ast.Constant)
    ]
    if not nokler:
        return ["reparasjoner.py har ingen meldinger"]
    return [
        f"{fil}: issues.{nokkel} mangler {felt}"
        for fil, tekster in kode.spraak.items()
        for nokkel in nokler
        for felt in ("title", "description")
        if not tekster.get("issues", {}).get(nokkel, {}).get(felt)
    ]


def _inject_websession_fritak(kode: Kode) -> list[str]:
    feil = []
    for modul, tre in kode.moduler.items():
        for node in ast.walk(tre):
            navn = (
                [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else [node.module or ""]
                if isinstance(node, ast.ImportFrom)
                else []
            )
            feil += [
                f"{modul}.py importerer {n}"
                for n in navn
                if n.split(".")[0] in {"aiohttp", "httpx", "requests", "urllib"} or n.endswith("aiohttp_client")
            ]
    return feil


def _strict_typing(kode: Kode) -> list[str]:
    feil = [] if re.search(r"\bmypy\b.*--strict\b", kode.tekst("justfile")) else ["justfile kjører ikke mypy --strict"]
    for modul in ("__init__", "diagnostics", *kode.plattformer):
        for node in kode.moduler[modul].body:
            if isinstance(node, ast.AsyncFunctionDef):
                feil += [
                    f"{modul}.py: {node.name} bruker ConfigEntry uten egen type"
                    for a in node.args.args
                    if a.annotation and ast.unparse(a.annotation).strip("'\"") == "ConfigEntry"
                ]
    return feil


# (regel, status) til kontrollen som må være ren før statusen kan stå.
KONTROLLER: dict[tuple[str, str], Callable[[Kode], list[str]]] = {
    ("action-setup", "done"): _action_setup,
    ("brands", "done"): _brands,
    ("common-modules", "done"): _common_modules,
    ("config-flow", "done"): _config_flow,
    ("dependency-transparency", "done"): _ingen_avhengigheter,
    ("docs-actions", "done"): _docs_actions,
    ("docs-conditions", "exempt"): _finnes_ikke("condition", "device_condition"),
    ("docs-removal-instructions", "done"): _lenket_fra_readme("docs/fjerning.md"),
    ("docs-triggers", "exempt"): _finnes_ikke("trigger", "device_trigger"),
    ("entity-event-setup", "exempt"): _entity_event_setup_fritak,
    ("runtime-data", "done"): _runtime_data,
    ("test-before-setup", "done"): _kaller_i("__init__", "async_setup_entry", "async_config_entry_first_refresh"),
    ("unique-config-entry", "done"): _kaller_i(
        "config_flow", None, "async_set_unique_id", "_abort_if_unique_id_configured"
    ),
    ("config-entry-unloading", "done"): _har_funksjon("__init__", "async_unload_entry"),
    ("docs-installation-parameters", "done"): _lenket_fra_readme("docs/oppsett.md", "docs/input-sensorer.md"),
    ("integration-owner", "done"): _integration_owner,
    ("parallel-updates", "done"): _parallel_updates,
    ("reauthentication-flow", "exempt"): _har_ikke_funksjon("config_flow", "async_step_reauth"),
    ("devices", "done"): _devices,
    ("diagnostics", "done"): _har_funksjon("diagnostics", "async_get_config_entry_diagnostics"),
    ("discovery", "exempt"): _discovery_fritak,
    ("docs-examples", "done"): _lenket_fra_readme("docs/blueprints.md"),
    ("docs-known-limitations", "done"): _lenket_fra_readme("docs/begrensninger.md"),
    ("docs-supported-functions", "done"): _docs_supported_functions,
    ("docs-troubleshooting", "done"): _lenket_fra_readme("docs/feilsoking.md"),
    ("entity-translations", "done"): _entity_translations,
    ("exception-translations", "done"): _exception_translations,
    ("icon-translations", "done"): _icon_translations,
    ("reconfiguration-flow", "done"): _har_funksjon("config_flow", "async_step_reconfigure"),
    ("repair-issues", "done"): _repair_issues,
    ("async-dependency", "exempt"): _ingen_avhengigheter,
    ("inject-websession", "exempt"): _inject_websession_fritak,
    ("strict-typing", "done"): _strict_typing,
}


def kodefeil(data: dict, kode: Kode) -> list[str]:
    """Statusene i filen som koden ikke bærer."""
    return [
        f"{regel}: {feil}"
        for regel, verdi in data["rules"].items()
        if (kontroll := KONTROLLER.get((regel, _status(verdi))))
        for feil in kontroll(kode)
    ]


def _fil() -> dict:
    return yaml.load((REPO / PAKKE / "quality_scale.yaml").read_text(encoding="utf-8"), Loader=_StrengLaster)


# --- Filen ------------------------------------------------------------------


def test_regellisten_er_komplett():
    assert len(ALLE_REGLER) == len(set(ALLE_REGLER)) == 54


def test_filen_har_alle_reglene_med_gyldig_status():
    assert skjemafeil(_fil()) == []


def test_reglene_staar_i_samme_rekkefoelge_som_hos_home_assistant():
    assert list(_fil()["rules"]) == ALLE_REGLER


def test_koden_foelger_statusene():
    assert kodefeil(_fil(), Kode(REPO)) == []


def test_manifestet_oppgir_ikke_et_nivaa():
    """Nivåene deles ut av Home Assistant, og bare til integrasjoner i Core."""
    assert "quality_scale" not in Kode(REPO).manifest


# --- Kontrollene må feile når noe er galt -----------------------------------


def _alle(status: str = "done") -> dict:
    return {"rules": dict.fromkeys(ALLE_REGLER, status)}


@pytest.mark.parametrize(
    ("verdi", "ventet"),
    [
        ("exempt", "må være done"),
        ("todo", "må være done"),
        ("ferdig", "må være done"),
        ({"status": "exempt"}, "nøyaktig status og comment"),
        ({"status": "hoppet over", "comment": "x"}, "ukjent status"),
        ({"status": "todo", "comment": " \n"}, "tom comment"),
        ({"status": "todo", "comment": "Kommer i PR 12"}, "pull request"),
        ({"status": "done", "comment": "x", "note": "y"}, "nøyaktig status og comment"),
    ],
)
def test_ugyldig_verdi_avvises(verdi, ventet):
    data = _alle()
    assert skjemafeil(data) == []
    data["rules"]["brands"] = verdi
    (feil,) = skjemafeil(data)
    assert feil.startswith("brands") and ventet in feil


def test_manglende_og_ukjent_regel_avvises():
    data = _alle()
    del data["rules"]["brands"]
    data["rules"]["finnes-ikke"] = "done"
    assert skjemafeil(data) == ["mangler brands", "ukjent regel finnes-ikke"]
    assert skjemafeil({**_alle(), "ekstra": {}})


def test_dobbel_regel_avvises():
    with pytest.raises(yaml.YAMLError, match="brands"):
        yaml.load("rules:\n  brands: done\n  brands: done\n", Loader=_StrengLaster)


@pytest.fixture
def kopi(tmp_path: Path) -> Path:
    """Et eksemplar av det kontrollene leser, som en test kan ødelegge."""
    shutil.copytree(REPO / PAKKE, tmp_path / PAKKE, ignore=shutil.ignore_patterns("__pycache__"))
    (tmp_path / "docs").mkdir()
    for fil in (*(REPO / "docs").glob("*.md"), *(REPO / navn for navn in ("README.md", "README.en.md", "justfile"))):
        shutil.copy(fil, tmp_path / fil.relative_to(REPO))
    return tmp_path


def _bytt(fil: str, gammel: str, ny: str) -> Callable[[Path], None]:
    def endre(rot: Path) -> None:
        sti = rot / fil
        tekst = sti.read_text(encoding="utf-8")
        assert gammel in tekst, f"{fil} har ikke {gammel!r} lenger, så prøven beviser ingenting"
        sti.write_text(tekst.replace(gammel, ny), encoding="utf-8")

    return endre


def _legg_til(fil: str, tekst: str) -> Callable[[Path], None]:
    def endre(rot: Path) -> None:
        sti = rot / fil
        eldre = sti.read_text(encoding="utf-8") if sti.exists() else ""
        sti.write_text(eldre + tekst, encoding="utf-8")

    return endre


def _slett(fil: str) -> Callable[[Path], None]:
    return lambda rot: (rot / fil).unlink()


def _manifest(nokkel: str, verdi: object) -> Callable[[Path], None]:
    def endre(rot: Path) -> None:
        sti = rot / PAKKE / "manifest.json"
        sti.write_text(json.dumps({**json.loads(sti.read_text(encoding="utf-8")), nokkel: verdi}), encoding="utf-8")

    return endre


_KODE = str(PAKKE)
_HANDLING = "\n\nasync def async_setup_ny(hass):\n    hass.services.async_register('effektvakt', 'ny', None)\n"
_NY_ENHET = "\n\nENHET = DeviceInfo(identifiers=set())\n"

# Én endring per kontroll som skal gjøre den rød.
BRUDD: dict[str, Callable[[Path], None]] = {
    "action-setup": _legg_til(f"{_KODE}/services.py", _HANDLING),
    "brands": _slett(f"{_KODE}/brand/icon.png"),
    "common-modules": _legg_til(f"{_KODE}/sensor.py", _NY_ENHET),
    "config-flow": _manifest("config_flow", False),
    "dependency-transparency": _manifest("requirements", ["noe==1.0"]),
    "docs-actions": _bytt("docs/handlinger.md", "`max_off_minutes`", "maks"),
    "docs-conditions": _legg_til(f"{_KODE}/condition.py", ""),
    "docs-removal-instructions": _bytt("README.en.md", "(docs/fjerning.md)", "(docs/faq.md)"),
    "docs-triggers": _legg_til(f"{_KODE}/device_trigger.py", ""),
    "entity-event-setup": _legg_til(f"{_KODE}/sensor.py", "\n\ndef f(hass):\n    hass.bus.async_listen('x', None)\n"),
    "runtime-data": _bytt(f"{_KODE}/__init__.py", "entry.runtime_data = coordinator", "pass"),
    "test-before-setup": _bytt(f"{_KODE}/__init__.py", "async_config_entry_first_refresh", "async_refresh"),
    "unique-config-entry": _bytt(f"{_KODE}/config_flow.py", "self._abort_if_unique_id_configured()", "pass"),
    "config-entry-unloading": _bytt(f"{_KODE}/__init__.py", "async def async_unload_entry", "async def ta_ned"),
    "docs-installation-parameters": _slett("docs/oppsett.md"),
    "integration-owner": _manifest("codeowners", []),
    "parallel-updates": _legg_til(f"{_KODE}/number.py", "async def async_setup_entry(): ...\n"),
    "reauthentication-flow": _bytt(f"{_KODE}/config_flow.py", "async_step_pricing", "async_step_reauth"),
    "devices": _legg_til(f"{_KODE}/sensor.py", _NY_ENHET),
    "diagnostics": _slett(f"{_KODE}/diagnostics.py"),
    "discovery": _manifest("zeroconf", ["_x._tcp.local."]),
    "docs-examples": _slett("docs/blueprints.md"),
    "docs-known-limitations": _slett("docs/begrensninger.md"),
    "docs-supported-functions": _bytt("docs/sensorer.md", "switch.effektvakt_automatikk`", "bryteren`"),
    "docs-troubleshooting": _slett("docs/feilsoking.md"),
    "entity-translations": _bytt(f"{_KODE}/translations/en.json", '"automatikk": {', '"automatikken": {'),
    "exception-translations": _bytt(f"{_KODE}/translations/en.json", '"lastvern_opptatt"', '"lastvern_ledig"'),
    "icon-translations": _legg_til(f"{_KODE}/sensor.py", '\nIKON = "mdi:flash"\n'),
    "reconfiguration-flow": _bytt(f"{_KODE}/config_flow.py", "def async_step_reconfigure(", "def async_step_endre("),
    "repair-issues": _bytt(f"{_KODE}/translations/en.json", '"ukjent_dso": {', '"ukjent": {'),
    "async-dependency": _manifest("requirements", ["noe==1.0"]),
    "inject-websession": _legg_til(f"{_KODE}/tid.py", "\nimport aiohttp\n"),
    "strict-typing": _legg_til(f"{_KODE}/sensor.py", "\n\nasync def f(hass, entry: ConfigEntry): ...\n"),
}


def test_hver_kontroll_har_et_brudd():
    assert set(BRUDD) == {regel for regel, _ in KONTROLLER}


@pytest.mark.parametrize(("regel", "status"), list(KONTROLLER), ids=lambda v: v)
def test_kontrollen_ser_bruddet(kopi: Path, regel: str, status: str):
    """Bruddet gir flere feil enn koden har fra før. En todo-regel har noen alt."""
    kontroll = KONTROLLER[regel, status]
    foer = kontroll(Kode(kopi))
    BRUDD[regel](kopi)
    assert len(kontroll(Kode(kopi))) > len(foer)


def test_reglene_som_mangler_kan_oppfylles(kopi: Path):
    """Kontrollene for todo-reglene må kunne bli grønne, ellers står de i veien."""
    for navn in Kode(kopi).plattformer:
        _legg_til(f"{_KODE}/{navn}.py", "\nPARALLEL_UPDATES = 0\n")(kopi)
    sti = kopi / PAKKE / "switch.py"
    sti.write_text(re.sub(r'"mdi:[^"]+"', "None", sti.read_text(encoding="utf-8")), encoding="utf-8")
    _legg_til(f"{_KODE}/icons.json", "{}")(kopi)
    kode = Kode(kopi)
    assert _parallel_updates(kode) == []
    assert _icon_translations(kode) == []
