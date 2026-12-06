"""Generatoren tar med tariffer som starter senere, med datoen de gjelder fra.

Kilden er syntetiske fri-nettleie-filer i samme form som `tariffer/*.yml`.
Testene gjelder hva generatoren gjør med formen, ikke hva et nettselskap tar
betalt; de ekte tallene vokter `test_dso_data.py` og `just dso-sjekk`.
"""

from __future__ import annotations

import math
from datetime import date
from typing import Any

import pytest

from scripts.generer_dso_fra_fri_nettleie import bygg_rader, generer, kommende_tariffer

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
