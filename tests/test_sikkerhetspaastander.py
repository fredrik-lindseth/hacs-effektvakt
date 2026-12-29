"""Holder påstandene i SECURITY.md sanne.

SECURITY.md sier hva integrasjonen gjør og ikke gjør. Blir en test her rød, er
enten koden eller teksten feil, og de må rettes sammen. Vaktene fanger vanlige
skrivemåter, ikke kode noen skjuler med vilje.

Python leses som syntakstre, så ord i kommentarer og docstrings ikke teller.
Hver vakt prøves også mot kode den skal stoppe, ellers kunne den vært grønn
fordi den ikke ser noe.
"""

from __future__ import annotations

import ast
import asyncio
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
import yaml

from custom_components.effektvakt.lastvern import TILLATTE_KALL, Lastvern

REPO = Path(__file__).resolve().parents[1]
PAKKEN = REPO / "custom_components" / "effektvakt"
KORTET = PAKKEN / "www" / "effektvakt-card.js"

# Fasiten for hva Effektvakt kan be en enhet om. Skal listen vokse, må brukeren
# få vite det i SECURITY.md og CHANGELOG i samme endring.
KALL_SECURITY_LOVER = {("switch", "turn_off"), ("switch", "turn_on"), ("climate", "set_temperature")}
EGNE_HANDLINGER = {"SERVICE_SET_SAFETY_BUFFER", "SERVICE_RESET_TOPP_3", "SERVICE_STYR_LAST"}
HA_KOMPONENTER = {
    "binary_sensor",
    "frontend",
    "http",
    "recorder",
    "recorder.history",
    "sensor",
    "switch",
    "websocket_api",
}

# Standardbiblioteket er tillatt, bortsett fra det som åpner nettverk, starter
# prosesser, kjører kode eller leser serialiserte objekter som kan kjøre kode.
FORBUDTE_MODULER = frozenset(
    [
        "_socket",
        "_ssl",
        "asyncore",
        "code",
        "codeop",
        "ctypes",
        "dbm",
        "ftplib",
        "http",
        "imaplib",
        "marshal",
        "multiprocessing",
        "nntplib",
        "os",
        "pickle",
        "poplib",
        "posix",
        "pty",
        "runpy",
        "shelve",
        "shutil",
        "smtplib",
        "socket",
        "socketserver",
        "ssl",
        "subprocess",
        "telnetlib",
        "tempfile",
        "urllib",
        "webbrowser",
        "xmlrpc",
    ]
)
# probatio er Home Assistants egen erstatning for voluptuous, og leses bare av typesjekken.
TREDJEPART = frozenset({"homeassistant", "voluptuous", "probatio"})
FORBUDTE_KALL = frozenset({"eval", "exec", "compile", "__import__", "open", "import_module"})
FORBUDTE_NAVN = frozenset(
    {
        # Hendelser og HAs egne veier til tjenestekall utenom hass.services.
        "async_call_from_config",
        "async_call_action_from_config",
        "Script",
        "async_handle",
        "async_fire",
        "async_fire_internal",
        # HAs egne HTTP-klienter og veier inn utenfra.
        "aiohttp_client",
        "httpx_client",
        "async_get_clientsession",
        "async_create_clientsession",
        "get_async_client",
        "HomeAssistantView",
        "register_view",
        "webhook",
        # asyncio kan åpne forbindelser og starte prosesser uten egen import.
        "open_connection",
        "create_connection",
        "create_datagram_endpoint",
        "create_subprocess_exec",
        "create_subprocess_shell",
        "subprocess_exec",
        "subprocess_shell",
        # Filskriving utenom HAs Store.
        "write_text",
        "write_bytes",
        "unlink",
        "rmdir",
        "rmtree",
    }
)
FILTYPER = frozenset({".py", ".json", ".js", ".md", ".png", ".yaml"})
# Navnerommet for SVG er en identifikator, og documentationURL en lenke brukeren
# selv åpner fra kortvelgeren. Ingen av dem lastes av kortet.
KORTETS_ADRESSER = {
    "http://www.w3.org/2000/svg",
    "https://github.com/fredrik-lindseth/hacs-effektvakt/blob/main/docs/dashboard-kort.md",
}
KORTFORBUD = {
    "nettverkskall": r"\bfetch\b|\bXMLHttpRequest\b|\bWebSocket\b|\bEventSource\b|\bsendBeacon\b",
    "annen lagring enn slepemerket": r"\bsessionStorage\b|\bindexedDB\b|\bcookie\b",
    "kjøring av tekst": r"\beval\b|\bFunction\s*\(",
    "rå HTML": r"\binnerHTML\b|\bouterHTML\b|\binsertAdjacentHTML\b|\bsetHTMLUnsafe\b|\bdocument\.write",
    "import": r"\bimport\s*[({\"'*]|\bimport\s+\w+\s+from\b|\bimportScripts\b",
    "HA-kall som kan styre noe": (
        r"\bcallService\b|\bcallApi\b|\bfetchWithAuth\b|\bsendMessage\w*\b|\bsubscribeMessage\b"
    ),
}


def sporede_filer(rot: Path) -> list[Path]:
    """Filene git kjenner. ZIP-en bygges av dem, og .DS_Store og lignende hører ikke til."""
    ut = subprocess.run(["git", "ls-files", "-z"], cwd=rot, capture_output=True, check=True, text=True).stdout
    return sorted(rot / navn for navn in ut.split("\0") if navn and (rot / navn).is_file())


def _kilder() -> dict[str, str]:
    return {
        str(fil.relative_to(PAKKEN)): fil.read_text("utf-8") for fil in sporede_filer(PAKKEN) if fil.suffix == ".py"
    }


def ulovlige_importer(kilde: str) -> list[str]:
    funn = []
    for node in ast.walk(ast.parse(kilde)):
        if isinstance(node, ast.Import):
            moduler = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            moduler = [node.module or ""]
        else:
            continue
        for modul in moduler:
            rot = modul.split(".")[0]
            if rot in FORBUDTE_MODULER or (rot not in sys.stdlib_module_names and rot not in TREDJEPART):
                funn.append(f"{node.lineno}: {modul}")
    return funn


def ulovlige_navn(kilde: str) -> list[str]:
    funn = []
    for node in ast.walk(ast.parse(kilde)):
        navn: list[str] = []
        if isinstance(node, ast.Name):
            # `compile` og `open` som bare navn er de innebygde. `re.compile` er et attributt.
            navn = [node.id] if node.id in FORBUDTE_NAVN | FORBUDTE_KALL else []
        elif isinstance(node, ast.Attribute):
            tilstand = node.attr in {"async_set", "async_remove"} and _siste_ledd(node.value) == "states"
            navn = [node.attr] if node.attr in FORBUDTE_NAVN | FORBUDTE_KALL - {"compile"} or tilstand else []
        elif isinstance(node, ast.Import | ast.ImportFrom):
            ledd = [del_ for alias in node.names for del_ in alias.name.split(".")]
            ledd += (getattr(node, "module", None) or "").split(".")
            navn = [n for n in ledd if n in FORBUDTE_NAVN]
        funn += [f"{node.lineno}: {n}" for n in navn]
    return funn


def _siste_ledd(node: ast.expr) -> str | None:
    if isinstance(node, ast.Attribute):
        return node.attr
    return node.id if isinstance(node, ast.Name) else None


def ha_komponenter(kilde: str) -> set[str]:
    """Delene av homeassistant.components koden henter noe fra."""
    funn = set()
    for node in ast.walk(ast.parse(kilde)):
        if isinstance(node, ast.Import):
            moduler = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module == "homeassistant.components":
            moduler = [f"{node.module}.{alias.name}" for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            moduler = [node.module or ""]
        else:
            continue
        prefiks = "homeassistant.components."
        funn |= {modul.removeprefix(prefiks) for modul in moduler if modul.startswith(prefiks)}
    return funn


def tjenestebruk(kilde: str) -> list[str]:
    """Hver bruk av tjenesteregisteret, som funksjonen den står i og metoden som kalles.

    Registeret kan også legges i en variabel eller hentes med getattr. Da kan
    ikke vakten følge det, og bruken meldes som «ukjent».
    """
    funn: list[str] = []

    def les(node: ast.AST, funksjon: str) -> None:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            funksjon = node.name
        if isinstance(node, ast.Attribute) and _siste_ledd(node.value) == "services":
            funn.append(f"{funksjon}: {node.attr}")
            return
        if isinstance(node, ast.Attribute | ast.Name) and _siste_ledd(node) == "services":
            funn.append(f"{funksjon}: ukjent")
        if isinstance(node, ast.Constant) and node.value == "services":
            funn.append(f"{funksjon}: ukjent")
        for barn in ast.iter_child_nodes(node):
            les(barn, funksjon)

    les(ast.parse(kilde), "modul")
    return funn


def registrerte_handlinger(kilde: str) -> dict[str, str]:
    """Hver registrert handling og navnet på funksjonen som tar den imot.

    En funksjon uten navn, for eksempel en lambda, står som hele uttrykket og
    blir dermed ikke funnet av handlinger_uten_tilgangskrav.
    """
    funn = {}
    for node in ast.walk(ast.parse(kilde)):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "async_register"
            and _siste_ledd(node.func.value) == "services"
        ):
            argumenter = dict(enumerate(node.args)) | {k.arg: k.value for k in node.keywords}
            mottaker = argumenter.get(2, argumenter.get("service_func"))
            navn = argumenter.get(1, argumenter.get("service"))
            funn[ast.unparse(navn) if navn else "?"] = (
                (_siste_ledd(mottaker) or ast.unparse(mottaker)) if mottaker else "?"
            )
    return funn


def handlinger_uten_tilgangskrav(kilde: str) -> list[str]:
    """Mottakerne av registrerte handlinger som ikke krever tilgang som første setning.

    Går ut fra registreringen og ikke fra typen på argumentet, så en mottaker
    uten annotasjon, eller en som ligger i en annen fil, også vises.
    """
    funksjoner: dict[str, list[ast.FunctionDef | ast.AsyncFunctionDef]] = {}
    for node in ast.walk(ast.parse(kilde)):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            funksjoner.setdefault(node.name, []).append(node)
    return [
        navn
        for navn in registrerte_handlinger(kilde).values()
        if navn not in funksjoner or not all(_krever_tilgang(f) for f in funksjoner[navn])
    ]


def _krever_tilgang(funksjon: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    argumenter = [a.arg for a in funksjon.args.args if a.arg != "self"]
    kropp = funksjon.body[1:] if ast.get_docstring(funksjon) else funksjon.body
    if not argumenter or not kropp:
        return False
    return re.match(rf"await async_krev_styring\({argumenter[0]}[,)]", ast.unparse(kropp[0])) is not None


def kortbrudd(kilde: str) -> list[str]:
    brudd = [navn for navn, monster in KORTFORBUD.items() if re.search(monster, kilde)]
    adresser = set(re.findall(r"(?:https?|wss?)://[^\s\"'`)]*", kilde)) - KORTETS_ADRESSER
    if adresser or re.search(r"[\"'`(=]\s*//\w", kilde):
        brudd.append("ekstern adresse")
    return brudd


def ukjente_filer(rot: Path) -> list[str]:
    return [str(fil.relative_to(rot)) for fil in sporede_filer(rot) if fil.suffix not in FILTYPER]


def sokeblokker(tekst: str) -> list[list[str]]:
    blokker = re.findall(r"^```bash\n(.*?)^```", tekst, re.MULTILINE | re.DOTALL)
    sok = [[linje for linje in blokk.splitlines() if linje.startswith("grep ")] for blokk in blokker]
    return [linjer for linjer in sok if linjer]


def nullsok(tekst: str) -> list[str]:
    """grep-kommandoene i den første blokken med søk. SECURITY.md lover null treff på hver av dem."""
    return sokeblokker(tekst)[0]


def _kjor(kommando: str, rot: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(shlex.split(kommando), cwd=rot, capture_output=True, text=True, check=False)


SECURITY = (REPO / "SECURITY.md").read_text("utf-8")
SOK = nullsok(SECURITY)


def test_manifestet_krever_ingen_pakker() -> None:
    manifest = json.loads((PAKKEN / "manifest.json").read_text("utf-8"))
    assert manifest["requirements"] == []
    assert set(manifest["dependencies"]) == {"http", "frontend", "lovelace", "websocket_api"}


@pytest.mark.parametrize("vakt", [ulovlige_importer, ulovlige_navn])
def test_python_koden_holder_seg_innenfor(vakt) -> None:
    funn = {navn: treff for navn, kilde in _kilder().items() if (treff := vakt(kilde))}
    assert not funn


def test_bare_kjente_ha_komponenter() -> None:
    assert set().union(*(ha_komponenter(kilde) for kilde in _kilder().values())) == HA_KOMPONENTER


def test_ett_sted_kaller_tjenester() -> None:
    funn = {navn: treff for navn, kilde in _kilder().items() if (treff := tjenestebruk(kilde))}
    assert funn == {
        "lastvern.py": ["_kall: async_call", "async_setup_lastvern: async_register"],
        "services.py": ["async_setup_services: async_register"] * 2,
    }


def test_tillatte_kall_er_de_security_lover() -> None:
    assert TILLATTE_KALL == KALL_SECURITY_LOVER


@pytest.mark.parametrize(
    ("entity_id", "tjeneste", "tillatt"),
    [
        *((f"{domene}.x", tjeneste, True) for domene, tjeneste in sorted(KALL_SECURITY_LOVER)),
        ("lock.x", "unlock", False),
        ("light.x", "turn_on", False),
        ("switch.x", "toggle", False),
        ("climate.x", "turn_off", False),
        ("homeassistant.x", "restart", False),
    ],
)
async def test_lastvernet_sender_bare_tillatte_kall(entity_id: str, tjeneste: str, tillatt: bool) -> None:
    hass = MagicMock()
    hass.services.async_call = AsyncMock()
    hass.async_create_background_task = lambda kall, _navn: asyncio.ensure_future(kall)
    data = {"entity_id": entity_id}
    if tillatt:
        await Lastvern(hass)._kall(tjeneste, data)
        hass.services.async_call.assert_awaited_once_with(entity_id.split(".")[0], tjeneste, data, blocking=True)
    else:
        with pytest.raises(ValueError):
            await Lastvern(hass)._kall(tjeneste, data)
        hass.services.async_call.assert_not_called()


def test_handlingene_krever_styringstilgang() -> None:
    kilder = _kilder()
    assert set().union(*(registrerte_handlinger(kilde) for kilde in kilder.values())) == EGNE_HANDLINGER
    assert not {navn: treff for navn, kilde in kilder.items() if (treff := handlinger_uten_tilgangskrav(kilde))}


def test_en_websocket_kommando() -> None:
    registreringer = [
        (navn, ast.unparse(node.args[1]))
        for navn, kilde in _kilder().items()
        for node in ast.walk(ast.parse(kilde))
        if isinstance(node, ast.Call) and _siste_ledd(node.func) == "async_register_command"
    ]
    assert registreringer == [("frontend.py", "ws_faceplate")]


def test_kortet_holder_seg_i_home_assistant() -> None:
    kilde = KORTET.read_text("utf-8")
    assert not kortbrudd(kilde)
    # Begge kallene henter skiven.
    assert kilde.count("callWS(") == 2
    assert kilde.count("type: WS_FACEPLATE") == 2


def test_www_har_bare_kortet() -> None:
    """Mappen kan hentes uten innlogging."""
    assert {fil.name for fil in sporede_filer(KORTET.parent)} == {"README.md", KORTET.name}


def test_pakken_har_bare_kjente_filtyper() -> None:
    assert not ukjente_filer(PAKKEN)


def test_security_har_sok_som_skal_vaere_tomme() -> None:
    assert len(SOK) == 3


def test_security_viser_det_ene_kallet_og_hele_listen() -> None:
    kall, liste = sokeblokker(SECURITY)[1]
    treff = _kjor(kall, REPO).stdout.splitlines()
    assert len(treff) == 1
    assert "/lastvern.py:" in treff[0]
    vist = set(re.findall(r'\("(\w+)", "(\w+)"\)', _kjor(liste, REPO).stdout))
    assert vist == KALL_SECURITY_LOVER


def test_ci_kjorer_zizmor() -> None:
    ci = yaml.safe_load((REPO / ".github" / "workflows" / "ci.yml").read_text("utf-8"))
    assert "just zizmor" in [steg.get("run") for steg in ci["jobs"]["check"]["steps"]]


@pytest.mark.parametrize("kommando", SOK)
def test_sokene_i_security_gir_null_treff(kommando: str) -> None:
    resultat = _kjor(kommando, REPO)
    # grep gir 1 uten treff og 2 ved feil, for eksempel når en sti er borte.
    assert (resultat.returncode, resultat.stdout, resultat.stderr) == (1, "", "")


@pytest.mark.parametrize(
    ("vakt", "kilde"),
    [
        (ulovlige_importer, "import requests"),
        (ulovlige_importer, "def f():\n    from urllib.request import urlopen"),
        (ulovlige_importer, "import pickle"),
        (ulovlige_importer, "import subprocess as s"),
        (ulovlige_navn, "from homeassistant.helpers.aiohttp_client import async_get_clientsession"),
        (ulovlige_navn, "from homeassistant.helpers.service import async_call_from_config"),
        (ulovlige_navn, "importlib.import_module('x')"),
        (ulovlige_navn, "hass.bus.async_fire('x')"),
        (ulovlige_navn, "hass.states.async_set('sensor.x', 1)"),
        (ulovlige_navn, "asyncio.open_connection('x', 1)"),
        (ulovlige_navn, "eval('1')"),
        (ulovlige_navn, "builtins.eval('1')"),
        (ulovlige_navn, "exec('1')"),
        (ulovlige_navn, "compile('1', 'x', 'eval')"),
        (ulovlige_navn, "__import__('x')"),
        (ulovlige_navn, "Path('x').write_text('y')"),
    ],
)
def test_vaktene_stopper_brudd(vakt, kilde: str) -> None:
    assert vakt(kilde)


def test_re_compile_er_ikke_et_brudd() -> None:
    assert not ulovlige_navn("re.compile('x')")


@pytest.mark.parametrize(
    ("kilde", "ventet"),
    [
        ("def f():\n    hass.services.async_call('lock', 'unlock')", ["f: async_call"]),
        ("self.hass.services.async_remove('x', 'y')", ["modul: async_remove"]),
        ("r = hass.services", ["modul: ukjent"]),
        ("getattr(hass, 'services')", ["modul: ukjent"]),
    ],
)
def test_tjenestebruk_vises(kilde: str, ventet: list[str]) -> None:
    assert tjenestebruk(kilde) == ventet


@pytest.mark.parametrize(
    "kilde",
    [
        "from homeassistant.components import lock",
        "import homeassistant.components.lock",
        "from homeassistant.components.lock import x",
    ],
)
def test_ny_ha_komponent_vises(kilde: str) -> None:
    assert ha_komponenter(kilde) == {"lock"}


@pytest.mark.parametrize(
    ("funksjon", "mottaker"),
    [
        ("async def f(call: ServiceCall):\n    slett()\n    await async_krev_styring(call)", "f"),
        ("async def f(call):\n    slett()", "f"),
        ("async def f(kall):\n    await async_krev_styring(call)", "f"),
        ("class A:\n    async def f(self, call):\n        slett()", "a.f"),
        ("from .annet import f", "f"),
        ("", "lambda call: slett()"),
    ],
)
def test_handling_uten_tilgangskrav_vises(funksjon: str, mottaker: str) -> None:
    assert handlinger_uten_tilgangskrav(f"{funksjon}\nhass.services.async_register(D, S, {mottaker})")
    assert handlinger_uten_tilgangskrav(f"{funksjon}\nhass.services.async_register(D, S, service_func={mottaker})")


def test_handling_med_tilgangskrav_godtas() -> None:
    kilde = 'async def f(kall):\n    """Tekst."""\n    await async_krev_styring(kall)\nhass.services.async_register(D, S, f)'
    assert not handlinger_uten_tilgangskrav(kilde)


@pytest.mark.parametrize(
    "kilde",
    [
        'const a = "https://example.org";',
        '<img src="//example.org/a.png">',
        'fetch("/api")',
        "new XMLHttpRequest()",
        "new WebSocket(a)",
        "navigator.sendBeacon(a)",
        "sessionStorage.x = 1",
        "document.cookie",
        "eval(a)",
        "new Function(a)",
        'import a from "./a.js"',
        "await import(a)",
        'hass.callService("light", "turn_on")',
        "a.innerHTML = b",
    ],
)
def test_kortvakten_stopper_brudd(kilde: str) -> None:
    assert kortbrudd(kilde)


def test_ukjent_filtype_vises(tmp_path: Path) -> None:
    (tmp_path / "a.py").touch()
    (tmp_path / "b.so").touch()
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "a.py", "b.so"], cwd=tmp_path, check=True)
    (tmp_path / ".DS_Store").touch()
    assert ukjente_filer(tmp_path) == ["b.so"]


@pytest.mark.parametrize(
    ("nr", "fil", "innhold"),
    [
        (0, "x.py", "import requests\n"),
        (1, "x.py", "eval(x)\n"),
        (2, "www/effektvakt-card.js", 'fetch("/x")\n'),
    ],
)
def test_sokene_i_security_finner_brudd(tmp_path: Path, nr: int, fil: str, innhold: str) -> None:
    mappe = tmp_path / "custom_components" / "effektvakt"
    (mappe / "www").mkdir(parents=True)
    (mappe / fil).write_text(innhold, encoding="utf-8")
    assert _kjor(SOK[nr], tmp_path).returncode == 0
