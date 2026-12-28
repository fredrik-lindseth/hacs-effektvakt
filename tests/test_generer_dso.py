"""Generatoren tar med tariffer som starter senere, med datoen de gjelder fra.

Kilden er syntetiske fri-nettleie-filer i samme form som `tariffer/*.yml`.
Testene gjelder hva generatoren gjør med formen, ikke hva et nettselskap tar
betalt; de ekte tallene vokter `test_dso_data.py` og `just dso-sjekk`.
"""

from __future__ import annotations

import json
import math
from datetime import date
from typing import Any

import pytest

from scripts import generer_dso_fra_fri_nettleie as generator
from scripts.generer_dso_fra_fri_nettleie import (
    bygg_rader,
    generer,
    kommende_tariffer,
    utloeper_uten_etterfoelger,
)

PAA = date(2026, 12, 1)
META = {"kilde": "https://github.com/kraftsystemet/fri-nettleie", "commit": "abc123", "tariff_dato": "2026-12-01"}
KILDE = {"navn": "Testnett", "prisomrade": "NO5", "slug": "testnett", "mva": 0.25}


def _tariff(fra: str, til: str | None = None, *, priser=(1200, 2400, 4800), metode="TRE_DØGNMAX_MND", **fastledd):
    tariff: dict[str, Any] = {
        "kundegrupper": ["husholdning", "fritid"],
        "fastledd": {
            "metode": metode,
            "terskler": [{"terskel": t, "pris": p} for t, p in zip((0, 2, 5), priser, strict=True)],
            **fastledd,
        },
        "gyldig_fra": fra,
    }
    if til:
        tariff["gyldig_til"] = til
    return tariff


def _rader(*tariffer: dict[str, Any]):
    return bygg_rader({"testnett": KILDE}, {"testnett": {"tariffer": list(tariffer)}}, PAA)


def test_kommende_tariff_faar_egne_trinn_og_egen_grenseregel():
    rader, utelatt, _ = _rader(
        _tariff("2026-01-01", "2027-01-01", terskel_inkludert=True),
        _tariff("2027-01-01", priser=(2400, 3600, 6000), terskel_inkludert=False),
    )
    assert not utelatt
    rad = rader["testnett"]
    assert rad["kapasitetstrinn"] == [(2.0, 125.0), (5.0, 250.0), (math.inf, 500.0)]
    assert rad["terskel_inkludert"] is True
    assert rad["kommende_tariffer"] == [
        {
            "gyldig_fra": "2027-01-01",
            "fastledd_metode": "TRE_DØGNMAX_MND",
            "terskel_inkludert": False,
            "kapasitetstrinn": [(2.0, 250.0), (5.0, 375.0), (math.inf, 625.0)],
        }
    ]


def test_uten_kommende_tariff_er_raden_som_foer():
    rader, _, _ = _rader(_tariff("2026-01-01"))
    assert "kommende_tariffer" not in rader["testnett"]


def test_kommende_tariffer_sorteres_og_utgaatte_og_andre_kundegrupper_holdes_utenfor():
    naering = _tariff("2027-03-01")
    naering["kundegrupper"] = ["liten_næring"]
    data = {
        "tariffer": [
            _tariff("2027-07-01"),
            _tariff("2025-01-01", "2026-01-01"),
            _tariff("2026-01-01", "2027-01-01"),
            naering,
            _tariff("2027-01-01", "2027-07-01"),
        ]
    }
    assert [t["gyldig_fra"] for t in kommende_tariffer(data, PAA)] == ["2027-01-01", "2027-07-01"]


def test_to_kommende_tariffer_med_samme_dato_stopper_generatoren():
    rader, utelatt, _ = _rader(_tariff("2026-01-01"), _tariff("2027-01-01"), _tariff("2027-01-01"))
    assert "testnett" not in rader
    assert utelatt == ["testnett: to husholdningstariffer gyldig fra 2027-01-01"]


def test_kommende_tariff_uten_kw_trinn_stopper_generatoren_med_dato():
    rader, utelatt, _ = _rader(_tariff("2026-01-01"), _tariff("2027-01-01", metode="OV_TREFASE"))
    assert "testnett" not in rader
    assert utelatt == ["testnett: tariff fra 2027-01-01: fastledd-metode OV_TREFASE er ikke kW-trinn"]


def test_kommende_tariff_med_annen_metode_listes():
    _, _, ikke_nve = _rader(_tariff("2026-01-01"), _tariff("2027-01-01", metode="MND_MAX"))
    assert ikke_nve == ["testnett fra 2027-01-01 (MND_MAX)"]


@pytest.mark.parametrize("med_kommende", [False, True])
def test_generert_fil_gir_samme_rader_tilbake(med_kommende):
    tariffer = [_tariff("2026-01-01", "2027-01-01")]
    if med_kommende:
        tariffer.append(_tariff("2027-01-01", priser=(2400, 3600, 6000), terskel_inkludert=False))
    rader, _, _ = _rader(*tariffer)
    navnerom: dict[str, Any] = {}
    exec(compile(generer(META, rader), "dso.py", "exec"), navnerom)
    assert navnerom["KAPASITETSTRINN_PER_DSO"] == rader


# --- kildefil som tar over fra en dato -----------------------------------------

BYTTE = {**KILDE, "slug": "gammel", "kommende_slug": {"slug": "felles", "gyldig_fra": "2027-01-01"}}


def _bytte(gammel: list[dict[str, Any]], felles: list[dict[str, Any]], paa: date = PAA):
    return bygg_rader({"testnett": BYTTE}, {"gammel": {"tariffer": gammel}, "felles": {"tariffer": felles}}, paa)


def test_kildefilen_byttes_paa_datoen_og_noekkelen_er_den_samme():
    fritid = _tariff("2026-01-01", "2027-01-01", priser=(9, 9, 9))
    fritid["kundegrupper"] = ["fritid"]
    rader, utelatt, _ = _bytte(
        [_tariff("2026-01-01", "2027-01-01")], [fritid, _tariff("2027-01-01", priser=(2400, 3600, 6000))]
    )
    assert not utelatt
    rad = rader["testnett"]
    assert [kr for _, kr in rad["kapasitetstrinn"]] == [125.0, 250.0, 500.0]
    (ny,) = rad["kommende_tariffer"]
    assert ny["gyldig_fra"] == "2027-01-01"
    assert [kr for _, kr in ny["kapasitetstrinn"]] == [250.0, 375.0, 625.0]


def test_den_gamle_filen_gjelder_aldri_etter_byttet_selv_om_den_staar_aapen():
    """Den gamle filen mangler sluttdato, og den nye startet før byttet for andre områder."""
    gammel = [_tariff("2026-01-01"), _tariff("2027-07-01", priser=(1, 2, 3))]
    felles = [_tariff("2026-06-01", priser=(2400, 3600, 6000))]
    rader, utelatt, _ = _bytte(gammel, felles)
    assert not utelatt
    assert [v["gyldig_fra"] for v in rader["testnett"]["kommende_tariffer"]] == ["2027-01-01"]
    assert rader["testnett"]["kapasitetstrinn"][0] == (2.0, 125.0)

    etter, utelatt, _ = _bytte(gammel, felles, date(2027, 1, 1))
    assert not utelatt
    assert etter["testnett"]["kapasitetstrinn"][0] == (2.0, 250.0)


def test_ny_fil_uten_tariff_paa_byttedatoen_stopper_generatoren():
    gammel = [_tariff("2026-01-01", "2027-01-01")]
    rader, utelatt, _ = _bytte(gammel, [_tariff("2027-02-01")])
    assert not rader
    assert utelatt == ["testnett: felles.yml har ingen husholdningstariff gyldig 2027-01-01"]

    rader, utelatt, _ = bygg_rader({"testnett": BYTTE}, {"gammel": {"tariffer": gammel}}, PAA)
    assert not rader
    assert utelatt == ["testnett: fri-nettleie har ingen felles.yml"]


# --- tariffer som utløper --------------------------------------------------------


def _utloeper(*tariffer: dict[str, Any], kilde: dict[str, Any] = KILDE, **filer: list[dict[str, Any]]):
    data = {"testnett": {"tariffer": list(tariffer)}, **{k: {"tariffer": v} for k, v in filer.items()}}
    return utloeper_uten_etterfoelger({"testnett": kilde}, data, PAA)


def test_tariff_som_utloeper_uten_etterfoelger_meldes():
    assert _utloeper(_tariff("2026-01-01", "2027-01-01")) == [
        "testnett: tariffen fra 2026-01-01 utløper 2027-01-01 uten etterfølger"
    ]


def test_etterfoelger_samme_dag_eller_aapen_tariff_meldes_ikke():
    assert _utloeper(_tariff("2026-01-01")) == []
    assert _utloeper(_tariff("2026-01-01", "2027-01-01"), _tariff("2027-01-01")) == []


def test_hull_og_kommende_tariff_som_utloeper_meldes():
    assert _utloeper(_tariff("2026-01-01", "2027-01-01"), _tariff("2027-02-01", "2027-07-01")) == [
        "testnett: tariffen fra 2026-01-01 utløper 2027-01-01 uten etterfølger",
        "testnett: tariffen fra 2027-02-01 utløper 2027-07-01 uten etterfølger",
    ]


def test_etterfoelger_i_ny_kildefil_teller():
    filer = {"gammel": [_tariff("2026-01-01", "2027-01-01")], "felles": [_tariff("2027-01-01")]}
    assert _utloeper(kilde=BYTTE, **filer) == []


def test_kjoeringen_skriver_advarselen_uten_aa_felle_sjekken(tmp_path, monkeypatch, capsys):
    katalog = tmp_path / "tariffer"
    katalog.mkdir()
    (katalog / "testnett.yml").write_text(
        json.dumps({"tariffer": [_tariff("2026-01-01", "2027-01-01")]}), encoding="utf-8"
    )
    monkeypatch.setattr(generator, "les_kilder", lambda: (META, {"testnett": KILDE}))
    monkeypatch.setattr(generator, "DSO_PY", tmp_path / "dso.py")
    assert generator.main(["--kilde", str(tmp_path)]) == 0
    capsys.readouterr()
    assert generator.main(["--check", "--kilde", str(tmp_path)]) == 0
    assert "testnett: tariffen fra 2026-01-01 utløper 2027-01-01 uten etterfølger" in capsys.readouterr().err


# --- øvre kildegrense ------------------------------------------------------------


@pytest.mark.parametrize(
    "felt,ventet_2027",
    [
        ({"kjent_fastledd_maks_kw": 25, "kjent_fastledd_maks_kw_til": "2027-01-01"}, {}),
        (
            {"kjent_fastledd_maks_kw": 75, "kjent_fastledd_maks_kw_inkludert": False},
            {"kjent_fastledd_maks_kw": 75.0, "kjent_fastledd_maks_kw_inkludert": False},
        ),
    ],
)
def test_kildegrensen_foelger_hver_tariff(felt, ventet_2027):
    tariffer = [_tariff("2026-01-01", "2027-01-01"), _tariff("2027-01-01")]
    rader, _, _ = bygg_rader({"testnett": {**KILDE, **felt}}, {"testnett": {"tariffer": tariffer}}, PAA)
    rad = rader["testnett"]
    (ny,) = rad["kommende_tariffer"]
    assert rad["kjent_fastledd_maks_kw"] == felt["kjent_fastledd_maks_kw"]
    assert {k: v for k, v in ny.items() if k.startswith("kjent_")} == ventet_2027
    navnerom: dict[str, Any] = {}
    exec(compile(generer(META, rader), "dso.py", "exec"), navnerom)
    assert navnerom["KAPASITETSTRINN_PER_DSO"] == rader
