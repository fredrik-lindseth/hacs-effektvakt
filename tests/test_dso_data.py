"""Sanity-sjekker på generert dso.py."""

from __future__ import annotations

import itertools
import json
import math
from datetime import date
from pathlib import Path

import pytest

from custom_components.effektvakt.dso import KAPASITETSTRINN_PER_DSO

KILDER = Path(__file__).resolve().parent.parent / "scripts" / "dso_kilder.json"

# Nøklene ligger i brukernes config entries. Forsvinner en av dem, mister
# installasjonen nettselskapet sitt og faller tilbake til tomme sensorer. Nye
# nettselskap kan legges til; disse kan ikke fjernes uten en migrering.
NOKLER_I_BRUK = frozenset({
    "area_nett_omrade1", "area_nett_omrade2", "area_nett_omrade3", "arva", "asker_nett",
    "barents_nett", "bindal_kraftnett", "bkk", "bomlo_kraftnett", "breheim_nett", "de_nett",
    "elinett", "elmea", "elvenett", "elvia", "enida", "etna_nett", "everket", "fagne", "foie",
    "fore", "glitre", "griug", "haringnett", "havnett", "holand_setskog", "indre_hordaland",
    "jaren_everk", "ke_nett", "klive", "kystnett", "lede", "linea", "linja", "lnett", "lucerna",
    "lysna", "mellom", "meloy_energi", "midtnett", "modalen_kraftlag", "nettselskapet",
    "noranett", "noranett_andoy", "noranett_hadsel", "nordvest_nett", "norefjell_nett",
    "norgesnett", "r_nett", "rakkestad_energi", "rk_nett", "romsdalsnett", "s_nett",
    "sor_aurdal_energi", "stannum", "stram", "straumen_nett", "straumnett", "sygnir",
    "telemark_nett", "tendranett", "tensio_tn", "tensio_ts", "tinfos", "uvdal_kraftforsyning",
    "vang_energiverk", "vestall", "vestmar_nett", "vevig", "viermie", "vissi",
})  # fmt: skip


def test_har_minst_en_dso():
    assert len(KAPASITETSTRINN_PER_DSO) >= 10, "Forventer minst 10 DSO-er"


def test_ingen_nokkel_i_bruk_har_forsvunnet():
    mangler = NOKLER_I_BRUK - set(KAPASITETSTRINN_PER_DSO)
    assert not mangler, f"Nøkler brukere har i config entry er borte: {sorted(mangler)}"


def test_nokler_matcher_kildetabellen():
    kilder = json.loads(KILDER.read_text(encoding="utf-8"))["nettselskap"]
    assert set(kilder) == set(KAPASITETSTRINN_PER_DSO), (
        "dso.py og scripts/dso_kilder.json er ute av takt, kjør generer-scriptet"
    )


def test_alle_dso_har_navn_og_kapasitetstrinn():
    for dso_id, info in KAPASITETSTRINN_PER_DSO.items():
        assert info["navn"], f"{dso_id}: mangler navn"
        assert info["kapasitetstrinn"], f"{dso_id}: tom kapasitetstrinn-liste"


def test_kapasitetstrinn_terskler_stigende():
    for dso_id, info in KAPASITETSTRINN_PER_DSO.items():
        trinn = info["kapasitetstrinn"]
        terskler = [t[0] for t in trinn]
        assert terskler == sorted(terskler), f"{dso_id}: terskler ikke stigende: {terskler}"


def test_oeverste_trinn_er_uendelig():
    """Et tak på 999 kW er ikke et tak, og et forbruk over det ville falt ut av tabellen."""
    for dso_id, info in KAPASITETSTRINN_PER_DSO.items():
        siste = info["kapasitetstrinn"][-1][0]
        assert math.isinf(siste), f"{dso_id}: øverste trinn stopper på {siste} kW"


def test_kapasitetstrinn_priser_stigende_eller_likt():
    for dso_id, info in KAPASITETSTRINN_PER_DSO.items():
        trinn = info["kapasitetstrinn"]
        priser = [t[1] for t in trinn]
        # Noen DSO-er kan ha samme pris over flere trinn, men aldri synkende
        for prev, curr in itertools.pairwise(priser):
            assert curr >= prev, f"{dso_id}: pris {curr} < forrige {prev}"


def test_bkk_stemmer_med_prislisten():
    """Fasit fra bkk.no per 01.01.2026, den ene tabellen vi har verifisert mot faktura."""
    bkk = KAPASITETSTRINN_PER_DSO["bkk"]
    assert bkk["navn"] == "BKK"
    assert bkk["prisomrade"] == "NO5"
    assert bkk["kapasitetstrinn"][:3] == [(2.0, 155), (5.0, 250), (10.0, 415)]


def test_alle_terskler_positive():
    for dso_id, info in KAPASITETSTRINN_PER_DSO.items():
        for terskel, pris in info["kapasitetstrinn"]:
            assert terskel > 0, f"{dso_id}: ikke-positiv terskel {terskel}"
            assert pris > 0, f"{dso_id}: ikke-positiv pris {pris}"


def _alle_tabeller():
    """Hver trinntabell i dso.py, den gjeldende og de kommende, med en etikett."""
    for dso_id, info in KAPASITETSTRINN_PER_DSO.items():
        yield dso_id, info["kapasitetstrinn"]
        for versjon in info.get("kommende_tariffer", []):
            yield f"{dso_id} fra {versjon['gyldig_fra']}", versjon["kapasitetstrinn"]


def test_kommende_tabeller_holder_samme_form_som_den_gjeldende():
    for etikett, trinn in _alle_tabeller():
        terskler = [t[0] for t in trinn]
        priser = [t[1] for t in trinn]
        assert trinn, f"{etikett}: tom tabell"
        assert terskler == sorted(terskler), f"{etikett}: terskler ikke stigende"
        assert math.isinf(terskler[-1]), f"{etikett}: øverste trinn stopper på {terskler[-1]} kW"
        assert all(t > 0 for t in terskler), f"{etikett}: ikke-positiv terskel"
        assert all(b >= a > 0 for a, b in itertools.pairwise(priser)), f"{etikett}: priser {priser}"


def test_kommende_tariffer_starter_etter_tariffdatoen_og_staar_i_rekkefoelge():
    tariff_dato = date.fromisoformat(json.loads(KILDER.read_text(encoding="utf-8"))["_meta"]["tariff_dato"])
    for dso_id, info in KAPASITETSTRINN_PER_DSO.items():
        datoer = [date.fromisoformat(v["gyldig_fra"]) for v in info.get("kommende_tariffer", [])]
        assert datoer == sorted(set(datoer)), f"{dso_id}: {datoer}"
        assert all(d > tariff_dato for d in datoer), f"{dso_id}: kommende tariff før {tariff_dato}"


def test_bkk_2027_stemmer_med_prislisten():
    """Fasit fra https://www.bkk.no/nettleiepriser/priser-privatkunder, hentet 6. desember 2026.

    Grensene er de samme som i 2026, alle prisene er nye.
    """
    (versjon,) = KAPASITETSTRINN_PER_DSO["bkk"]["kommende_tariffer"]
    assert versjon["gyldig_fra"] == "2027-01-01"
    assert versjon["terskel_inkludert"] is True
    assert [kr for _, kr in versjon["kapasitetstrinn"]] == [200, 325, 550, 1000, 1350, 1700, 2050, 3975, 5950, 9000]
    assert [kw for kw, _ in versjon["kapasitetstrinn"]] == [
        kw for kw, _ in KAPASITETSTRINN_PER_DSO["bkk"]["kapasitetstrinn"]
    ]


# Kroner per måned fra nettselskapenes egne prislister fra 1. januar 2027, hentet
# 29. desember 2026. Etna er regnet fra prisen uten mva, fordi listen runder
# beløpet med mva til nærmeste ti øre.
PRISLISTER_2027 = {
    # https://www.elvia.no/siteassets/dokumenter/priser/2027/tariffblad-1_0-privat-standard-2027.pdf
    "elvia": [175, 290, 480, 670, 865, 1060, 2010, 2975, 3940, 7790],
    # https://www.tensio.no/no/kunde/nettleie/nettleiepriser-for-privat
    "tensio_ts": [162, 289, 492, 725, 961, 1195, 2052, 3223, 4395, 6345, 8684, 12582, 17267, 21944, 26627],
    "tensio_tn": [169, 341, 614, 931, 1249, 1566, 2729, 4318, 5905, 8548, 11724, 17010, 23360, 29711, 36055],
    # https://www.l-nett.no/getfile.php/131580868-1796104684/Tariffhefte%20fra%201.%20januar%202027.pdf
    "lnett": [165, 275, 440, 715, 990, 1265, 2365, 3465, 4565, 7865, 11165, 15455, 19745, 24035, 31545],
    # https://www.glitrenett.no/kunde/nettleie-og-priser/nettleiepriser-privatkunde
    "glitre": [185, 312.5, 525, 890, 1190, 1475, 2380, 3550, 4730, 8290],
    "norgesnett": [185, 312.5, 525, 890, 1190, 1475, 2380, 3550, 4730, 8290],
    # https://www.griug.no/nettleie/priser-nettleie/nettleiepriser-2027/nettleie-for-husholdning-og-fritidsbolig/
    "griug": [335, 510, 765, 1065, 1360, 1625, 2565, 4100, 5505, 10915],
    # https://etna.no/uploads/Etna-Nett-NETTLEIEPRISER-GJELDENE-FRA-1-JANUAR-2027.pdf
    "etna_nett": [455, 543.75, 701.25, 956.25, 1298.75, 1575, 2450, 3771.25, 4713.75, 5657.5],
    # https://www.area.no/getfile.php/133651-1797406645/Dokumenter/2027%20Prisliste%20inkl%20enovaavgift-V3.pdf
    "area_nett_omrade1": [419, 597, 724, 909, 1022, 1194, 1477],
    "area_nett_omrade2": [419, 597, 724, 909, 1022, 1194, 1477],
    "area_nett_omrade3": [419, 597, 724, 909, 1022, 1194, 1477],
}


@pytest.mark.parametrize("dso_id", sorted(PRISLISTER_2027))
def test_2027_stemmer_med_prislisten(dso_id):
    (versjon,) = KAPASITETSTRINN_PER_DSO[dso_id]["kommende_tariffer"]
    assert versjon["gyldig_fra"] == "2027-01-01"
    assert [kr for _, kr in versjon["kapasitetstrinn"]] == PRISLISTER_2027[dso_id]


def test_tinfos_2027_er_nves_tall_med_mva_og_fortsatt_ukjent_metode():
    """Tinfos publiserer ikke prisene selv. NVE oppgir 450, 708, 966, 1224, 1483, 2257 og 6446 kr/mnd uten mva."""
    tinfos = KAPASITETSTRINN_PER_DSO["tinfos"]
    (versjon,) = tinfos["kommende_tariffer"]
    assert versjon["gyldig_fra"] == "2027-01-01"
    assert tinfos["fastledd_metode"] == versjon["fastledd_metode"] == "UKJENT"
    uten_mva = [450, 708, 966, 1224, 1483, 2257, 6446]
    assert [kr for _, kr in versjon["kapasitetstrinn"]] == [kr * 1.25 for kr in uten_mva]
    assert [kw for kw, _ in versjon["kapasitetstrinn"]] == [kw for kw, _ in tinfos["kapasitetstrinn"]]


def test_enida_stemmer_med_prislisten_fra_februar():
    """https://enida.no/uploads/Tariffhefte-01.02.2027.pdf, kolonnen med mva, hentet 29. desember 2026."""
    (versjon,) = KAPASITETSTRINN_PER_DSO["enida"]["kommende_tariffer"]
    assert versjon["gyldig_fra"] == "2027-02-01"
    assert [kr for _, kr in versjon["kapasitetstrinn"]] == [
        290, 350, 510, 750, 937.5, 1225, 1937.5, 3125, 4125, 6250,
    ]  # fmt: skip


def test_area_beholder_egne_2026_priser_per_omraade():
    """Områdene får felles pris først 1. januar 2027."""
    foerste = [KAPASITETSTRINN_PER_DSO[f"area_nett_omrade{n}"]["kapasitetstrinn"][0] for n in (1, 2, 3)]
    assert foerste == [(2.0, 525.0), (2.0, 390.0), (2.0, 358.0)]
