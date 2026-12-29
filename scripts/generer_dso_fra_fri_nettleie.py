#!/usr/bin/env python3
"""Generer custom_components/effektvakt/dso.py fra kraftsystemet/fri-nettleie.

fri-nettleie (CC-BY-4.0) er en dugnadsbasert samling av norske nettleie-tariffer
i YAML, og er allerede den kilden hacs-strømkalkulator validerer satsene sine
mot. Effektvakt henter derfor rett fra samme sted i stedet for å gå via et annet
repo på disk.

Nøklene i dso.py ligger i brukernes config entries og kan ikke endres. Derfor er
det `scripts/dso_kilder.json` som styrer hvilke nettselskap som finnes: den
holder nøkkel, visningsnavn, prisområde, hvilken fri-nettleie-fil satsene hentes
fra, og om husholdninger i området har mva-fritak. Scriptet henter bare prisene.

Kjøringen er pinnet til en commit i `_meta.commit` og en tariff-dato i
`_meta.tariff_dato`, slik at `--check` gir samme svar i dag som om et år. Nye
satser tas inn ved å flytte de to feltene og kjøre scriptet på nytt.

Tariffen som gjelder på tariff-datoen blir feltene på toppnivå, slik de alltid
har vært. Har nettselskapet publisert en tariff som starter senere, skrives den
i tillegg under `kommende_tariffer` med sin `gyldig_fra`. Integrasjonen bytter
til den ved midnatt på datoen, så neste års tariff kan slippes på forhånd.

Flytter fri-nettleie et nettselskap til en annen fil fra en dato, settes
`kommende_slug` med `slug` og `gyldig_fra` ved siden av `slug`. Nøkkelen er den
samme, og prisene følger den nye filen fra datoen.

Har nettselskapet publisert en tariff som mangler i fri-nettleie, føres den i
`manuell_tariff` med `gyldig_fra`, `kilde` (prislisten), `kontrollert` og `trinn`.
Når fri-nettleie får tariffen, sier scriptet fra at den kan fjernes. Er de to
uenige, stopper det.

Bruk:
    python3 scripts/generer_dso_fra_fri_nettleie.py            # regenerer
    python3 scripts/generer_dso_fra_fri_nettleie.py --check    # feiler ved diff
    python3 scripts/generer_dso_fra_fri_nettleie.py --kilde ~/src/fri-nettleie

Uten --kilde lastes tariffene ned fra GitHub på den pinnede commiten. Har du
en utsjekk liggende, peker $FRI_NETTLEIE_ROOT på den én gang for alle.

Data fra https://github.com/kraftsystemet/fri-nettleie (CC-BY-4.0).
"""

from __future__ import annotations

import argparse
import io
import itertools
import json
import math
import os
import sys
import tarfile
import urllib.request
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
KILDER = REPO_ROOT / "scripts" / "dso_kilder.json"
DSO_PY = REPO_ROOT / "custom_components" / "effektvakt" / "dso.py"

TARBALL = "https://codeload.github.com/kraftsystemet/fri-nettleie/tar.gz/{commit}"

# Fastledd-metodene i fri-nettleie som faktisk er kW-trinn. TRE_DØGNMAX_MND er
# NVE-modellen effektvakt regner etter. MND_MAX og UKJENT har samme tabellform
# (kW inn, kr/mnd ut), men slår opp trinnet på et annet tall, så de tas med og
# listes. OV_TREFASE har ampere på tersklene og FEM_VEKTET_ÅR har ingen trinn i
# det hele tatt; begge ville gitt tull i tabellen vår og holdes utenfor.
NVE_METODE = "TRE_DØGNMAX_MND"
KW_TRINN_METODER = frozenset({NVE_METODE, "MND_MAX", "UKJENT"})

# Nettselskapene runder prislisten til hele kroner per måned, mens fri-nettleie
# har kr/år eks. mva. Så mye kan de to skille uten å være uenige.
AVRUNDING_KR_MND = Decimal("0.5")


class Kildefeil(RuntimeError):
    """Kilden ga ikke det vi trenger for å generere tabellen."""


def les_kilder() -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Les scripts/dso_kilder.json og returner (meta, nettselskap)."""
    data = json.loads(KILDER.read_text(encoding="utf-8"))
    return data["_meta"], data["nettselskap"]


def last_ned_tariffer(commit: str) -> dict[str, dict[str, Any]]:
    """Hent tariffer/*.yml fra fri-nettleie på en pinnet commit."""
    url = TARBALL.format(commit=commit)
    with urllib.request.urlopen(url, timeout=60) as svar:
        raa = svar.read()
    ut: dict[str, dict[str, Any]] = {}
    with tarfile.open(fileobj=io.BytesIO(raa), mode="r:gz") as tar:
        for medlem in tar.getmembers():
            deler = Path(medlem.name).parts
            if len(deler) != 3 or deler[1] != "tariffer" or not deler[2].endswith(".yml"):
                continue
            fil = tar.extractfile(medlem)
            if fil is None:
                continue
            ut[deler[2].removesuffix(".yml")] = yaml.safe_load(fil.read())
    if not ut:
        raise Kildefeil(f"Fant ingen tariffer/*.yml i {url}")
    return ut


def les_lokale_tariffer(kilde: Path) -> dict[str, dict[str, Any]]:
    """Les tariffer/*.yml fra en utsjekk av fri-nettleie på disk."""
    katalog = kilde if kilde.name == "tariffer" else kilde / "tariffer"
    if not katalog.is_dir():
        raise Kildefeil(f"Fant ikke {katalog}. Pek --kilde på en utsjekk av fri-nettleie.")
    filer = sorted(katalog.glob("*.yml"))
    if not filer:
        raise Kildefeil(f"{katalog} inneholder ingen *.yml")
    return {p.stem: yaml.safe_load(p.read_text(encoding="utf-8")) for p in filer}


def aktiv_tariff(data: dict[str, Any], paa: date, kundegruppe: str = "husholdning") -> dict[str, Any] | None:
    """Finn tariffen som gjelder for en kundegruppe på en gitt dato."""
    for tariff in data.get("tariffer", []):
        if kundegruppe not in tariff.get("kundegrupper", []):
            continue
        if date.fromisoformat(tariff["gyldig_fra"]) > paa:
            continue
        if "gyldig_til" in tariff and date.fromisoformat(tariff["gyldig_til"]) <= paa:
            continue
        return tariff
    return None


def kommende_tariffer(data: dict[str, Any], etter: date, kundegruppe: str = "husholdning") -> list[dict[str, Any]]:
    """Tariffene for en kundegruppe som starter etter en dato, eldste først.

    To tariffer med samme startdato er en feil i kilden: vi kan ikke vite
    hvilken av dem nettselskapet fakturerer etter.
    """
    kommende = sorted(
        (
            tariff
            for tariff in data.get("tariffer", [])
            if kundegruppe in tariff.get("kundegrupper", []) and date.fromisoformat(tariff["gyldig_fra"]) > etter
        ),
        key=lambda tariff: date.fromisoformat(tariff["gyldig_fra"]),
    )
    for forrige, neste in itertools.pairwise(kommende):
        if forrige["gyldig_fra"] == neste["gyldig_fra"]:
            raise Kildefeil(f"to {kundegruppe}stariffer gyldig fra {neste['gyldig_fra']}")
    return kommende


def manuell_tariff(kilde: dict[str, Any]) -> dict[str, Any]:
    """`manuell_tariff` fra dso_kilder.json i samme form som en tariff i fri-nettleie.

    `trinn` er skrevet av fra prislisten som [øvre kW-grense, kr/mnd slik
    husholdningen betaler det], altså med mva der kunden betaler mva. Øverste
    grense er null. Uten `fastledd_metode` er den topp-3.
    """
    manuell = kilde["manuell_tariff"]
    mangler = {"gyldig_fra", "kilde", "kontrollert", "trinn"} - set(manuell)
    if mangler:
        raise Kildefeil(f"manuell tariff mangler {', '.join(sorted(mangler))}")
    if not str(manuell["kilde"]).startswith("https://"):
        raise Kildefeil("manuell tariff må ha en https-lenke til prislisten i kilde")
    for felt in ("gyldig_fra", "kontrollert"):
        try:
            date.fromisoformat(manuell[felt])
        except ValueError as feil:
            raise Kildefeil(f"manuell tariff har ugyldig dato i {felt}: {manuell[felt]}") from feil

    grenser = [kw for kw, _ in manuell["trinn"]]
    if not grenser or grenser[-1] is not None or None in grenser[:-1]:
        raise Kildefeil("manuell tariff må ha null som øvre grense i siste trinn, og bare der")
    nedre = [0, *grenser[:-1]]
    if any(b <= a for a, b in itertools.pairwise(nedre)):
        raise Kildefeil("manuell tariff har trinn som ikke stiger")

    til_aar_eks_mva = 12 / (1 + Decimal(str(kilde["mva"])))
    fastledd: dict[str, Any] = {
        "metode": manuell.get("fastledd_metode", NVE_METODE),
        "terskler": [
            {"terskel": kw, "pris": Decimal(str(kr)) * til_aar_eks_mva}
            for kw, (_, kr) in zip(nedre, manuell["trinn"], strict=True)
        ],
    }
    if "terskel_inkludert" in manuell:
        fastledd["terskel_inkludert"] = manuell["terskel_inkludert"]
    return {"kundegrupper": ["husholdning"], "gyldig_fra": manuell["gyldig_fra"], "fastledd": fastledd}


def _krev_enighet(manuell: dict[str, Any], fra_kilden: dict[str, Any], mva: float) -> None:
    """Stopp når den manuelle tariffen og fri-nettleie sier forskjellige ting."""
    hvor = f"manuell tariff og fri-nettleie er uenige fra {manuell['gyldig_fra']}"
    metode = (fra_kilden.get("fastledd") or {}).get("metode")
    if metode != manuell["fastledd"]["metode"]:
        raise Kildefeil(f"{hvor}: fri-nettleie har metode {metode}")
    vaare, deres = trinn_fra_tariff(manuell, mva), trinn_fra_tariff(fra_kilden, mva)
    if [kw for kw, _ in vaare] != [kw for kw, _ in deres]:
        raise Kildefeil(f"{hvor}: trinngrensene er ikke de samme")
    for (kw, vaar), (_, deres_kr) in zip(vaare, deres, strict=True):
        if abs(Decimal(str(vaar)) - Decimal(str(deres_kr))) > AVRUNDING_KR_MND:
            raise Kildefeil(f"{hvor}: trinnet opp til {kw} kW koster {vaar} kr/mnd manuelt og {deres_kr} i kilden")
    if terskel_inkludert(manuell) != terskel_inkludert(fra_kilden):
        raise Kildefeil(f"{hvor}: terskel_inkludert er ikke den samme")


def _husholdning_paa_dato(data: dict[str, Any], gyldig_fra: str) -> dict[str, Any] | None:
    for tariff in data.get("tariffer", []):
        if "husholdning" in tariff.get("kundegrupper", []) and str(tariff["gyldig_fra"]) == gyldig_fra:
            return tariff
    return None


def tariffdata(kilde: dict[str, Any], tariffer: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Tariffene for et nettselskap, med den manuelle når kilden ikke har den.

    Har fri-nettleie en tariff fra samme dato, brukes den, og den manuelle må
    stemme med den. Har kilden bare en senere tariff, er datoen trolig feil i
    en av dem, og noen må se på det.
    """
    data = _tariffer_fra_kilden(kilde, tariffer)
    if "manuell_tariff" not in kilde:
        return data
    manuell = manuell_tariff(kilde)
    fra = manuell["gyldig_fra"]
    fra_kilden = _husholdning_paa_dato(data, fra)
    if fra_kilden is not None:
        _krev_enighet(manuell, fra_kilden, float(kilde["mva"]))
        return data
    senere = kommende_tariffer(data, date.fromisoformat(fra))
    if senere:
        raise Kildefeil(
            f"manuell tariff gjelder fra {fra}, men fri-nettleie har en tariff fra {senere[0]['gyldig_fra']}"
        )
    foer = [{**tariff, "gyldig_til": min(str(tariff.get("gyldig_til", fra)), fra)} for tariff in data["tariffer"]]
    return {"tariffer": [*foer, manuell]}


def manuelle_som_kan_fjernes(nettselskap: dict[str, dict[str, Any]], tariffer: dict[str, dict[str, Any]]) -> list[str]:
    """Manuelle tariffer fri-nettleie nå har selv, med samme dato og priser."""
    funn: list[str] = []
    for nokkel, kilde in sorted(nettselskap.items()):
        if "manuell_tariff" not in kilde:
            continue
        fra = kilde["manuell_tariff"]["gyldig_fra"]
        if _husholdning_paa_dato(_tariffer_fra_kilden(kilde, tariffer), fra) is not None:
            funn.append(f"{nokkel}: fri-nettleie har tariffen fra {fra}")
    return funn


def _tariffer_fra_kilden(kilde: dict[str, Any], tariffer: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Tariffene i fri-nettleie, også når en annen kildefil tar over fra en dato.

    Uten `kommende_slug` er det filen som den står. Med den gjelder `slug` fram
    til datoen og den nye filen fra og med den, uansett hva filene ellers sier
    om hverandres perioder.
    """
    slug = kilde["slug"]
    if slug not in tariffer:
        raise Kildefeil(f"fri-nettleie har ingen {slug}.yml")
    data = tariffer[slug]
    if "kommende_slug" not in kilde:
        return data

    ny_slug = kilde["kommende_slug"]["slug"]
    skifte = date.fromisoformat(kilde["kommende_slug"]["gyldig_fra"])
    if ny_slug not in tariffer:
        raise Kildefeil(f"fri-nettleie har ingen {ny_slug}.yml")
    if aktiv_tariff(tariffer[ny_slug], skifte) is None:
        raise Kildefeil(f"{ny_slug}.yml har ingen husholdningstariff gyldig {skifte}")

    foer = [
        {**tariff, "gyldig_til": min(str(tariff.get("gyldig_til", skifte)), str(skifte))}
        for tariff in data.get("tariffer", [])
        if date.fromisoformat(tariff["gyldig_fra"]) < skifte
    ]
    etter = [
        {**tariff, "gyldig_fra": max(str(tariff["gyldig_fra"]), str(skifte))}
        for tariff in tariffer[ny_slug].get("tariffer", [])
        if "gyldig_til" not in tariff or date.fromisoformat(tariff["gyldig_til"]) > skifte
    ]
    return {"tariffer": foer + etter}


def utloeper_uten_etterfoelger(
    nettselskap: dict[str, dict[str, Any]],
    tariffer: dict[str, dict[str, Any]],
    paa: date,
) -> list[str]:
    """Nettselskap der en tariff vi bruker, slutter uten at en ny tar over samme dag.

    Integrasjonen regner videre med den siste tariffen den kjenner. Da er
    prisene trolig feil fra den datoen, og kilden må sjekkes: enten mangler
    neste tariff, eller så har nettselskapet fått en annen fil.
    """
    funn: list[str] = []
    for nokkel, kilde in sorted(nettselskap.items()):
        data = tariffdata(kilde, tariffer)
        gjeldende = aktiv_tariff(data, paa)
        for tariff in ([gjeldende] if gjeldende else []) + kommende_tariffer(data, paa):
            if "gyldig_til" not in tariff:
                continue
            slutt = date.fromisoformat(tariff["gyldig_til"])
            if aktiv_tariff(data, slutt) is None:
                funn.append(f"{nokkel}: tariffen fra {tariff['gyldig_fra']} utløper {slutt} uten etterfølger")
    return funn


def kildegrense(kilde: dict[str, Any], tariff: dict[str, Any]) -> dict[str, Any]:
    """Hvor høyt i kW prislisten er avklart for en tariff. Tomt svar uten grense.

    Grensen i dso_kilder.json gjelder alle tariffene til nettselskapet, eller
    bare dem som starter før `kjent_fastledd_maks_kw_til` når den er satt.
    """
    if "kjent_fastledd_maks_kw" not in kilde:
        return {}
    til = kilde.get("kjent_fastledd_maks_kw_til")
    if til and date.fromisoformat(tariff["gyldig_fra"]) >= date.fromisoformat(til):
        return {}
    grense: dict[str, Any] = {"kjent_fastledd_maks_kw": float(kilde["kjent_fastledd_maks_kw"])}
    if "kjent_fastledd_maks_kw_inkludert" in kilde:
        grense["kjent_fastledd_maks_kw_inkludert"] = kilde["kjent_fastledd_maks_kw_inkludert"]
    return grense


def kr_mnd(aar_eks_mva: float, mva: float) -> float:
    """kr/år eks. mva til kr/mnd inkl. mva, slik dso.py lagrer det.

    Behold ørene i tariffgrunnlaget; avrunding er bare presentasjon.
    """
    maaned = Decimal(str(aar_eks_mva)) / 12 * (1 + Decimal(str(mva)))
    return float(maaned.quantize(Decimal("0.01")))


def trinn_fra_tariff(tariff: dict[str, Any], mva: float) -> list[tuple[float, float]]:
    """Gjør fri-nettleies fastledd om til våre (øvre kW-grense, kr/mnd inkl. mva).

    De oppgir nedre kW-grense og kr/år eks. mva. Øvre grense for trinn i er nedre
    grense for trinn i+1, og siste trinn er uendelig.
    """
    fastledd = tariff.get("fastledd") or {}
    metode = str(fastledd.get("metode", ""))
    if metode not in KW_TRINN_METODER:
        raise Kildefeil(f"fastledd-metode {metode or '(mangler)'} er ikke kW-trinn")
    terskler = fastledd.get("terskler")
    if not terskler:
        raise Kildefeil(f"fastledd-metode {metode} uten terskler")
    trinn: list[tuple[float, float]] = []
    for i, rad in enumerate(terskler):
        oevre = float(terskler[i + 1]["terskel"]) if i + 1 < len(terskler) else math.inf
        trinn.append((oevre, kr_mnd(rad["pris"], mva)))
    return trinn


def terskel_inkludert(tariff: dict[str, Any]) -> bool:
    """Om et topp-3-snitt på nøyaktig en terskel hører til trinnet over.

    fri-nettleie oppgir det per tariff. `true` er det vanlige: 5,000 kW koster
    5-10 kW-trinnet. `false` betyr at trinnene er «til og med». Mangler feltet
    eller står det tomt, regnes grensetreffet som det dyrere trinnet, så en
    vakt aldri sikter på et tall som kan koste mer enn den tror.
    """
    verdi = (tariff.get("fastledd") or {}).get("terskel_inkludert")
    if verdi is None:
        return True
    if not isinstance(verdi, bool):
        raise Kildefeil(f"terskel_inkludert må være true eller false, fikk {verdi!r}")
    return verdi


def _med_dato(regn: Any, tariff: dict[str, Any], *args: Any) -> Any:
    """Kall `regn` på en kommende tariff, og si hvilken tariff som feilet."""
    try:
        return regn(tariff, *args)
    except Kildefeil as feil:
        raise Kildefeil(f"tariff fra {tariff['gyldig_fra']}: {feil}") from feil


def _kildegrense_linjer(rad: dict[str, Any], innrykk: str) -> list[str]:
    return [
        f'{innrykk}"{felt}": {rad[felt]},'
        for felt in ("kjent_fastledd_maks_kw", "kjent_fastledd_maks_kw_inkludert")
        if felt in rad
    ]


def _trinn_literal(kw: float) -> str:
    return 'float("inf")' if math.isinf(kw) else f"{kw}"


def generer(meta: dict[str, Any], rader: dict[str, dict[str, Any]]) -> str:
    """Skriv ut dso.py slik ruff format ville formatert den."""
    linjer = [
        "# AUTOGENERERT fra kraftsystemet/fri-nettleie. Se docs/dso.md.",
        "# Kjør scripts/generer_dso_fra_fri_nettleie.py for å regenerere.",
        "# Manuell redigering blir overskrevet.",
        "",
        '"""Kapasitetstrinn per nettselskap.',
        "",
        f"Satser fra {meta['kilde']} (CC-BY-4.0),",
        f"commit {meta['commit']}, tariff gyldig {meta['tariff_dato']}",
        "og tariffene som er publisert med senere startdato.",
        "",
        "Nøkler, navn og prisområde kommer fra scripts/dso_kilder.json. Det gjør også",
        "tariffer som mangler i kilden og er lest av nettselskapets prisliste eller hos NVE.",
        '"""',
        "",
        "from __future__ import annotations",
        "",
        "from typing import Final, NotRequired, TypedDict",
        "",
        "",
        "class TariffVersjon(TypedDict):",
        '    """En tariff som starter senere enn den som gjaldt da tabellen ble generert."""',
        "",
        "    gyldig_fra: str  # ISO-dato, fra og med midnatt lokal tid",
        "    fastledd_metode: str",
        "    kjent_fastledd_maks_kw: NotRequired[float]",
        "    kjent_fastledd_maks_kw_inkludert: NotRequired[bool]",
        "    terskel_inkludert: bool",
        "    kapasitetstrinn: list[tuple[float, float]]",
        "",
        "",
        "class DSOInfo(TypedDict):",
        '    """Kapasitetstrinn-data for et nettselskap."""',
        "",
        "    navn: str",
        "    prisomrade: str",
        "    fastledd_metode: str",
        "    kjent_fastledd_maks_kw: NotRequired[float]",
        "    kjent_fastledd_maks_kw_inkludert: NotRequired[bool]",
        "    # True: et topp-3-snitt på nøyaktig terskelen hører til trinnet over.",
        "    terskel_inkludert: bool",
        "    kapasitetstrinn: list[tuple[float, float]]  # (kW-terskel, kr/mnd)",
        "    # Feltene over gjelder fram til den første av disse, eldste først.",
        "    kommende_tariffer: NotRequired[list[TariffVersjon]]",
        "",
        "",
        "KAPASITETSTRINN_PER_DSO: Final[dict[str, DSOInfo]] = {",
    ]
    for nokkel in sorted(rader):
        rad = rader[nokkel]
        linjer.append(f'    "{nokkel}": {{')
        linjer.append(f'        "navn": "{rad["navn"]}",')
        linjer.append(f'        "prisomrade": "{rad["prisomrade"]}",')
        linjer.append(f'        "fastledd_metode": "{rad["fastledd_metode"]}",')
        linjer.extend(_kildegrense_linjer(rad, " " * 8))
        linjer.append(f'        "terskel_inkludert": {rad["terskel_inkludert"]},')
        linjer.append('        "kapasitetstrinn": [')
        for kw, pris in rad["kapasitetstrinn"]:
            linjer.append(f"            ({_trinn_literal(kw)}, {pris}),")
        linjer.append("        ],")
        if rad.get("kommende_tariffer"):
            linjer.append('        "kommende_tariffer": [')
            for versjon in rad["kommende_tariffer"]:
                linjer.append("            {")
                linjer.append(f'                "gyldig_fra": "{versjon["gyldig_fra"]}",')
                linjer.append(f'                "fastledd_metode": "{versjon["fastledd_metode"]}",')
                linjer.extend(_kildegrense_linjer(versjon, " " * 16))
                linjer.append(f'                "terskel_inkludert": {versjon["terskel_inkludert"]},')
                linjer.append('                "kapasitetstrinn": [')
                for kw, pris in versjon["kapasitetstrinn"]:
                    linjer.append(f"                    ({_trinn_literal(kw)}, {pris}),")
                linjer.append("                ],")
                linjer.append("            },")
            linjer.append("        ],")
        linjer.append("    },")
    linjer.append("}")
    linjer.append("")
    return "\n".join(linjer)


def bygg_rader(
    nettselskap: dict[str, dict[str, Any]],
    tariffer: dict[str, dict[str, Any]],
    paa: date,
) -> tuple[dict[str, dict[str, Any]], list[str], list[str]]:
    """Regn ut trinn for hvert nettselskap. Returnerer (rader, utelatt, ikke_nve)."""
    rader: dict[str, dict[str, Any]] = {}
    utelatt: list[str] = []
    ikke_nve: list[str] = []
    for nokkel, kilde in sorted(nettselskap.items()):
        try:
            data = tariffdata(kilde, tariffer)
        except Kildefeil as feil:
            utelatt.append(f"{nokkel}: {feil}")
            continue
        tariff = aktiv_tariff(data, paa)
        if tariff is None:
            utelatt.append(f"{nokkel}: ingen husholdningstariff gyldig {paa}")
            continue
        try:
            trinn = trinn_fra_tariff(tariff, float(kilde["mva"]))
            inkludert = terskel_inkludert(tariff)
            kommende = [
                {
                    "gyldig_fra": str(senere["gyldig_fra"]),
                    "fastledd_metode": str((senere.get("fastledd") or {}).get("metode", "")),
                    "terskel_inkludert": _med_dato(terskel_inkludert, senere),
                    "kapasitetstrinn": _med_dato(trinn_fra_tariff, senere, float(kilde["mva"])),
                    **kildegrense(kilde, senere),
                }
                for senere in kommende_tariffer(data, paa)
            ]
        except Kildefeil as feil:
            utelatt.append(f"{nokkel}: {feil}")
            continue
        metode = str((tariff.get("fastledd") or {}).get("metode", ""))
        if metode != NVE_METODE:
            ikke_nve.append(f"{nokkel} ({metode})")
        for versjon in kommende:
            if versjon["fastledd_metode"] != NVE_METODE:
                ikke_nve.append(f"{nokkel} fra {versjon['gyldig_fra']} ({versjon['fastledd_metode']})")
        rader[nokkel] = {
            "navn": kilde["navn"],
            "prisomrade": kilde["prisomrade"],
            "kapasitetstrinn": trinn,
            "fastledd_metode": metode,
            "terskel_inkludert": inkludert,
            **kildegrense(kilde, tariff),
        }
        if kommende:
            rader[nokkel]["kommende_tariffer"] = kommende
    return rader, utelatt, ikke_nve


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generer dso.py fra fri-nettleie")
    parser.add_argument("--check", action="store_true", help="Feil hvis dso.py avviker")
    parser.add_argument(
        "--kilde",
        type=Path,
        default=Path(kilde_env) if (kilde_env := os.environ.get("FRI_NETTLEIE_ROOT")) else None,
        help="Utsjekk av fri-nettleie på disk (default: $FRI_NETTLEIE_ROOT, ellers nedlasting)",
    )
    parser.add_argument("--dato", help="Overstyr tariff-dato (YYYY-MM-DD)")
    parser.add_argument("--commit", help="Overstyr pinnet commit ved nedlasting")
    args = parser.parse_args(argv)

    meta, nettselskap = les_kilder()
    paa = date.fromisoformat(args.dato or meta["tariff_dato"])

    try:
        if args.kilde:
            tariffer = les_lokale_tariffer(args.kilde)
        else:
            tariffer = last_ned_tariffer(args.commit or meta["commit"])
    except (Kildefeil, OSError) as feil:
        print(f"FEIL: fikk ikke tak i tariffene: {feil}", file=sys.stderr)
        return 2

    rader, utelatt, ikke_nve = bygg_rader(nettselskap, tariffer, paa)
    if utelatt:
        print(f"FEIL: {len(utelatt)} nettselskap mangler satser:", file=sys.stderr)
        for linje in utelatt:
            print(f"  - {linje}", file=sys.stderr)
        print("Nøklene ligger i brukernes config entries og kan ikke bare forsvinne.", file=sys.stderr)
        return 2

    utloeper = utloeper_uten_etterfoelger(nettselskap, tariffer, paa)
    if utloeper:
        print(f"ADVARSEL: {len(utloeper)} tariffer utløper uten etterfølger i kilden:", file=sys.stderr)
        for linje in utloeper:
            print(f"  - {linje}", file=sys.stderr)

    overfloedige = manuelle_som_kan_fjernes(nettselskap, tariffer)
    if overfloedige:
        print("ADVARSEL: fjern manuell_tariff fra dso_kilder.json for disse:", file=sys.stderr)
        for linje in overfloedige:
            print(f"  - {linje}", file=sys.stderr)

    # Før --check returnerer: CI kjører bare den, og det er der et selskap som
    # bytter metode skal synes.
    if ikke_nve:
        print(f"Annen fastledd-metode enn {NVE_METODE}: {', '.join(ikke_nve)}")

    generert = generer(meta, rader)

    if args.check:
        if not DSO_PY.exists():
            print(f"FEIL: {DSO_PY} finnes ikke. Kjør uten --check først.", file=sys.stderr)
            return 1
        if DSO_PY.read_text(encoding="utf-8") != generert:
            print("FEIL: dso.py stemmer ikke med fri-nettleie på pinnet commit.", file=sys.stderr)
            print("Kjør: python3 scripts/generer_dso_fra_fri_nettleie.py", file=sys.stderr)
            return 1
        print(f"OK: dso.py er i takt med fri-nettleie ({len(rader)} nettselskap).")
        return 0

    DSO_PY.write_text(generert, encoding="utf-8")
    print(f"Skrev {DSO_PY} ({len(rader)} nettselskap, tariff gyldig {paa}).")
    brukte = {k["slug"] for k in nettselskap.values()}
    brukte |= {k["kommende_slug"]["slug"] for k in nettselskap.values() if "kommende_slug" in k}
    ukjente = sorted(set(tariffer) - brukte)
    if ukjente:
        print(f"I fri-nettleie, men ikke i dso_kilder.json: {', '.join(ukjente)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
