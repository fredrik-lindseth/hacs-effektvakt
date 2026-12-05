"""Eksakt grensetreff: hvilket trinn 5,000 kW havner i, og at vakten sikter under.

fri-nettleie oppgir per tariff om terskelen hører til trinnet over
(`terskel_inkludert: true`, det vanlige) eller er «til og med» i trinnet under.
BKK står med `true`: et topp-3-snitt på nøyaktig 5,000 kW koster 10 kW-trinnet.
"""

from __future__ import annotations

from datetime import date

import pytest

from custom_components.effektvakt.dso import KAPASITETSTRINN_PER_DSO
from custom_components.effektvakt.modell import beregn_terskel, compute_kostnad, trinn_indeks

BKK = list(KAPASITETSTRINN_PER_DSO["bkk"]["kapasitetstrinn"])
D1, D2, D3 = (date(2026, 11, d) for d in (1, 2, 3))


def test_eksakt_grensetreff_koster_trinnet_over():
    info = compute_kostnad(
        trinn=BKK,
        daily_max_kw={D1: 5.0, D2: 5.0},
        today=D3,
        projected_kw=5.0,
        forrige_maaned_topp_3_kw=4.0,
    )
    assert info is not None
    assert info.topp_3_projisert_kw == 5.0
    assert info.trinn_na_kr == 415


def test_vakten_sikter_under_grensen_ikke_paa_den():
    """Den som legger på nøyaktig det vakten sier timen tåler, skal ikke lande i trinnet over."""
    dager = {D1: 4.9, D2: 4.9}
    t = beregn_terskel(trinn=BKK, daily_max_kw=dager, today=D3, projected_kw=4.0)
    assert t.maal_terskel_kw == 5.0
    assert t.time_tak_kw is not None
    assert t.kan_legge_paa_kw is not None
    sluttsnitt = (4.9 + 4.9 + 4.0 + t.kan_legge_paa_kw) / 3
    assert trinn_indeks(sluttsnitt, BKK) == 1
    assert t.time_tak_kw < 5.0


def test_til_og_med_nettselskap_holder_grensetreffet_i_trinnet_under():
    info = compute_kostnad(
        trinn=BKK,
        daily_max_kw={D1: 5.0, D2: 5.0},
        today=D3,
        projected_kw=5.0,
        forrige_maaned_topp_3_kw=4.0,
        terskel_inkludert=False,
    )
    assert info is not None
    assert info.trinn_na_kr == 250
    t = beregn_terskel(trinn=BKK, daily_max_kw={D1: 4.9, D2: 4.9}, today=D3, projected_kw=4.0, terskel_inkludert=False)
    assert t.time_tak_kw == pytest.approx(5.0)


@pytest.mark.parametrize(("noekkel", "forventet"), [("bkk", True), ("fore", False), ("stram", False)])
def test_grensen_foelger_kilden(noekkel, forventet):
    assert KAPASITETSTRINN_PER_DSO[noekkel]["terskel_inkludert"] is forventet
