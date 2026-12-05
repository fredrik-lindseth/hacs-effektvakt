"""Standardmålet tidlig i måneden: trinnet huset faktisk kan lande på.

Topp-3-skranken deler alltid på tre, så dag 1 ser måneden ut til å kunne ende
på 0 til 2 kW. Det er en sann nedre skranke, men ikke et trinn en bolig som
landet på 7 kW forrige måned har grunn til å forsvare. Uten et gulv kuttet
vakten lasten for å holde et trinn ingen kunne nå, og kostnadssensoren viste
kroner for timer som ikke endret utfallet.

Tallene er regnet for hånd mot BKKs trinn: 2 kW 155 kr, 5 kW 250 kr, 10 kW 415 kr.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.effektvakt.const import RISIKO_OVER_TERSKEL
from custom_components.effektvakt.coordinator import EffektvaktCoordinator
from custom_components.effektvakt.dso import KAPASITETSTRINN_PER_DSO
from custom_components.effektvakt.modell import beregn_terskel, compute_kostnad, vurder_kuttkriterium
from tests.conftest import make_entry, make_hass_with_states, make_state

BKK = list(KAPASITETSTRINN_PER_DSO["bkk"]["kapasitetstrinn"])
NOW_PATH = "custom_components.effektvakt.coordinator.dt_util_now"
D1, D2, D3, D4 = (date(2026, 11, d) for d in (1, 2, 3, 4))


async def _foerste_dag_med_sju_kw(*, forrige: float | None) -> dict:
    """Klokka 18:30 dag 1, 7 kW jevnt hele timen, ingen dager låst inn ennå."""
    na = datetime(2026, 11, 1, 18, 30, 0)
    hass = make_hass_with_states({"sensor.power": make_state("7000", unit="W")})
    with patch("custom_components.effektvakt.coordinator.Store"), patch(NOW_PATH, return_value=na):
        coord = EffektvaktCoordinator(hass, make_entry(energy_sensor=None))
    coord._store = MagicMock()
    coord._store.async_load = AsyncMock(return_value=None)
    coord._store.async_save = AsyncMock()
    regnskap = coord._regnskap
    regnskap.previous_month_top_3_snitt_kw = forrige
    regnskap.current_hour_start = na.replace(minute=0)
    regnskap.current_hour_kwh = 3.5 - 7 * 30 / 3600
    regnskap.siste_effekt_ts = na - timedelta(seconds=30)
    regnskap.siste_effekt_kw = 7.0
    regnskap.dekket_fra = na.replace(minute=0)
    with patch(NOW_PATH, return_value=na):
        return await coord._async_update_data()


@pytest.mark.asyncio
async def test_foerste_dag_forsvarer_ikke_et_trinn_huset_aldri_lander_paa():
    data = await _foerste_dag_med_sju_kw(forrige=7.0)
    assert data["projected_avg_kw"] == pytest.approx(7.0)
    # Forrige måned landet på 7 kW. Måneden ligger an til 5 til 10 kW, og det
    # er det trinnet vakten forsvarer.
    assert data["maal_terskel_kw"] == 10.0
    assert data["trinn_na_kr"] == 415
    assert data["kostnad_denne_timen_kr"] == 0
    assert data["mulig_besparelse_kr"] == 0
    assert data["risiko_niva"] != RISIKO_OVER_TERSKEL


@pytest.mark.asyncio
async def test_uten_historikk_er_det_billigste_trinnet_fortsatt_maalet():
    """Uten forrige måned og uten en eneste hel dag finnes det ikke belegg for noe annet."""
    data = await _foerste_dag_med_sju_kw(forrige=None)
    assert data["maal_terskel_kw"] == 2.0
    assert data["kostnad_denne_timen_kr"] == 95


def test_uten_forrige_maaned_gjelder_skranken_alene():
    """Den første måneden finnes det ikke noe gulv: 7 / 3 = 2,33 gir 2 til 5 kW."""
    t = beregn_terskel(trinn=BKK, daily_max_kw={D1: 7.0}, today=D2, projected_kw=7.0)
    assert t.maal_terskel_kw == 5.0


def test_en_rolig_natt_senker_ikke_gulvet():
    """Dagens dagsmaks så langt er bare en nedre skranke, og teller ikke som belegg."""
    t = beregn_terskel(trinn=BKK, daily_max_kw={D1: 1.0}, today=D1, projected_kw=7.0, forrige_maaned_topp_3_kw=7.0)
    assert t.maal_terskel_kw == 10.0


def test_en_rolig_maaned_etter_en_kald_senker_maalet_med_en_gang():
    """Forrige måned 7 kW, men gårsdagen holdt seg på 4: da er 2 til 5 kW realistisk igjen."""
    t = beregn_terskel(trinn=BKK, daily_max_kw={D1: 4.0}, today=D2, projected_kw=6.0, forrige_maaned_topp_3_kw=7.0)
    assert t.maal_terskel_kw == 5.0
    assert t.margin_kw < 0


def test_forrige_maaned_under_terskelen_holder_det_lave_maalet():
    """Landet huset på 4,5 kW forrige måned, er 2 til 5 kW verdt å forsvare fra dag 1."""
    t = beregn_terskel(trinn=BKK, daily_max_kw={}, today=D1, projected_kw=7.0, forrige_maaned_topp_3_kw=4.5)
    assert t.maal_terskel_kw == 5.0
    k = vurder_kuttkriterium(
        trinn=BKK,
        daily_max_kw={},
        today=D1,
        projected_kw=7.0,
        actual_kwh_this_hour=3.5,
        elapsed_h=0.5,
        tilgjengelig_kutt_kw=3.0,
        forrige_maaned_topp_3_kw=4.5,
    )
    # 7 kW alene i dag gir 2,33 og ligger fortsatt i 2 til 5 kW. Timen koster ingenting.
    assert k.mulig_besparelse_kr == 0


def test_fra_fjerde_dag_er_det_skranken_som_gjelder():
    """Med tre hele dager er dagene selv belegget, og gulvet endrer ingenting."""
    dager = {D1: 4.0, D2: 4.0, D3: 4.0}
    med = beregn_terskel(trinn=BKK, daily_max_kw=dager, today=D4, projected_kw=6.0, forrige_maaned_topp_3_kw=7.0)
    uten = beregn_terskel(trinn=BKK, daily_max_kw=dager, today=D4, projected_kw=6.0)
    assert med.maal_terskel_kw == uten.maal_terskel_kw == 5.0


def test_kostnaden_er_differansen_fra_det_realistiske_trinnet():
    """Dag 3 etter to dager på 7: en ny 7 kW-time gir 7,0, og det er trinnet måneden alt ligger an til."""
    info = compute_kostnad(
        trinn=BKK, daily_max_kw={D1: 7.0, D2: 7.0}, today=D3, projected_kw=7.0, forrige_maaned_topp_3_kw=7.0
    )
    assert info is not None
    assert info.trinn_na_kr == 415
    assert info.kostnad_denne_timen_kr == 0
    # En time som drar snittet over 10 kW koster fortsatt hoppet: (7 + 7 + 17) / 3 = 10,33.
    dyr = compute_kostnad(
        trinn=BKK, daily_max_kw={D1: 7.0, D2: 7.0}, today=D3, projected_kw=17.0, forrige_maaned_topp_3_kw=7.0
    )
    assert dyr is not None
    assert dyr.kostnad_denne_timen_kr == 600 - 415
