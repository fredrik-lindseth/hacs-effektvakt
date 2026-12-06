"""Kapasitetstrinnene følger tariffens gyldighetsdato, også mens HA kjører.

BKK bytter tariff 1. januar 2027. Før dette leste coordinatoren trinnene én
gang ved oppstart, og vakten ville regnet risiko, margin og kostnad mot
fjorårets priser til noen slapp en ny versjon og brukeren startet på nytt.

Tallene for BKK kommer fra den pinnede fri-nettleie-kilden gjennom generatoren,
og stemmer med https://www.bkk.no/nettleiepriser/priser-privatkunder (hentet
6. desember 2026). Testene som handler om andre grenser enn BKKs, bruker et
syntetisk nettselskap lagt inn med monkeypatch.
"""

from __future__ import annotations

import logging
import math
from datetime import UTC, date, datetime
from unittest.mock import AsyncMock, MagicMock, patch
from zoneinfo import ZoneInfo

import pytest

from custom_components.effektvakt.coordinator import EffektvaktCoordinator
from custom_components.effektvakt.dso import KAPASITETSTRINN_PER_DSO
from custom_components.effektvakt.modell import GRENSE_STEG_KW
from custom_components.effektvakt.oppsett import les_trinn
from tests.conftest import maalt_fra_timestart, make_entry, make_hass_with_states, make_state

NOW_PATH = "custom_components.effektvakt.coordinator.dt_util_now"
OSLO = ZoneInfo("Europe/Oslo")

BKK_2026 = [
    (2.0, 155.0),
    (5.0, 250.0),
    (10.0, 415.0),
    (15.0, 600.0),
    (20.0, 770.0),
    (25.0, 940.0),
    (50.0, 1800.0),
    (75.0, 2650.0),
    (100.0, 3500.0),
    (math.inf, 6900.0),
]
BKK_2027 = [
    (2.0, 200.0),
    (5.0, 325.0),
    (10.0, 550.0),
    (15.0, 1000.0),
    (20.0, 1350.0),
    (25.0, 1700.0),
    (50.0, 2050.0),
    (75.0, 3975.0),
    (100.0, 5950.0),
    (math.inf, 9000.0),
]

# Siste tick i 2026 og første tick i 2027, begge lokal tid. Klokka 00:00:30 i
# Oslo er det fortsatt 31. desember i UTC, så et skifte på UTC-midnatt ville
# kommet en time for sent.
NYTTAARSAFTEN = datetime(2026, 12, 31, 23, 59, 30, tzinfo=OSLO)
FOERSTE_TICK_2027 = datetime(2027, 1, 1, 0, 0, 30, tzinfo=OSLO)

# Et nettselskap som bytter både grenser, priser og grenseregel ved nyttår.
SYNTETISK = "syntetisk_nett"
SYNTETISK_2026 = [(2.0, 100.0), (5.0, 200.0), (10.0, 300.0), (math.inf, 500.0)]
SYNTETISK_2027 = [(3.0, 110.0), (6.0, 210.0), (12.0, 310.0), (math.inf, 510.0)]


@pytest.fixture
def syntetisk_nett(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(
        KAPASITETSTRINN_PER_DSO,
        SYNTETISK,
        {
            "navn": "Syntetisk Nett",
            "prisomrade": "NO5",
            "fastledd_metode": "TRE_DØGNMAX_MND",
            "terskel_inkludert": True,
            "kapasitetstrinn": SYNTETISK_2026,
            "kommende_tariffer": [
                {
                    "gyldig_fra": "2027-01-01",
                    "fastledd_metode": "TRE_DØGNMAX_MND",
                    "terskel_inkludert": False,
                    "kapasitetstrinn": SYNTETISK_2027,
                },
                {
                    "gyldig_fra": "2027-07-01",
                    "fastledd_metode": "MND_MAX",
                    "terskel_inkludert": True,
                    "kapasitetstrinn": SYNTETISK_2027,
                },
            ],
        },
    )


# --- oppslaget ----------------------------------------------------------------


def test_bkk_bytter_tabell_ved_midnatt_paa_gyldighetsdatoen():
    assert les_trinn(dso_id="bkk", custom=None, paa=date(2026, 12, 31)).trinn == BKK_2026
    assert les_trinn(dso_id="bkk", custom=None, paa=date(2027, 1, 1)).trinn == BKK_2027
    assert les_trinn(dso_id="bkk", custom=None, paa=date(2027, 1, 1)).gyldig_fra == "2027-01-01"
    assert les_trinn(dso_id="bkk", custom=None, paa=date(2031, 6, 1)).trinn == BKK_2027


def test_uten_dato_gjelder_tariffen_tabellen_ble_generert_for():
    """Kallere som ikke sender dato, får det samme som før datoene fantes."""
    oppsett = les_trinn(dso_id="bkk", custom=None)
    assert oppsett.trinn == BKK_2026
    assert oppsett.gyldig_fra is None


@pytest.mark.parametrize(
    "dso_id", sorted(k for k, v in KAPASITETSTRINN_PER_DSO.items() if "kommende_tariffer" not in v)
)
def test_nettselskap_uten_kommende_tariff_er_uendret_hver_dato(dso_id):
    """Uten en publisert endring skal oppslaget være det samme som i dag, uansett dato."""
    i_dag = les_trinn(dso_id=dso_id, custom=None)
    for dag in (date(2026, 12, 31), date(2027, 1, 1), date(2027, 7, 1), date(2030, 1, 1)):
        assert les_trinn(dso_id=dso_id, custom=None, paa=dag) == i_dag


def test_egendefinerte_trinn_har_ingen_dato():
    custom = [[2, 155], [5, 250], [None, 415]]
    assert les_trinn(dso_id="bkk", custom=custom, paa=date(2027, 1, 1)) == les_trinn(dso_id="bkk", custom=custom)


@pytest.mark.usefixtures("syntetisk_nett")
def test_grenseregelen_foelger_tariffen_som_gjelder():
    assert les_trinn(dso_id=SYNTETISK, custom=None, paa=date(2026, 12, 31)).terskel_inkludert is True
    assert les_trinn(dso_id=SYNTETISK, custom=None, paa=date(2027, 1, 1)).terskel_inkludert is False


@pytest.mark.usefixtures("syntetisk_nett")
def test_tariff_med_annen_metode_sperres_fra_sin_dato():
    """Bytter nettselskapet avregningsmetode, er rådene ukjente fra den dagen, ikke før."""
    juni = les_trinn(dso_id=SYNTETISK, custom=None, paa=date(2027, 6, 30))
    juli = les_trinn(dso_id=SYNTETISK, custom=None, paa=date(2027, 7, 1))
    assert juni.trinn == SYNTETISK_2027
    assert not juni.metode_ikke_stoettet
    assert juli.trinn == []
    assert juli.metode_ikke_stoettet
    assert juli.fastledd_metode == "MND_MAX"


# --- coordinatoren over nyttår ---------------------------------------------------


def _states() -> dict[str, object]:
    return {
        "sensor.power": make_state("500", unit="W"),
        "sensor.energy": make_state("100.0", unit="kWh"),
    }


def _coordinator(
    now: datetime, *, dso: str = "bkk", stored: dict | None = None, **data: object
) -> EffektvaktCoordinator:
    entry = make_entry(dso=dso)
    entry.data.update(data)
    with patch("custom_components.effektvakt.coordinator.Store"), patch(NOW_PATH, return_value=now):
        coord = EffektvaktCoordinator(make_hass_with_states(_states()), entry)
    coord._store = MagicMock()
    coord._store.async_load = AsyncMock(return_value=stored)
    coord._store.async_save = AsyncMock()
    return coord


async def _tick(coord: EffektvaktCoordinator, now: datetime) -> dict:
    with patch(NOW_PATH, return_value=now):
        return await coord._async_update_data()


def _desember(kw: float) -> dict[date, float]:
    return {date(2026, 12, d): kw for d in (3, 10, 17)}


async def _over_midnatt(coord: EffektvaktCoordinator, *, desember_kw: float) -> tuple[dict, dict]:
    """Én tick siste minutt i 2026 og én første minutt i 2027, uten reload."""
    await coord._load_stored_data()
    coord._regnskap.daily_max_kw = _desember(desember_kw)
    maalt_fra_timestart(coord, NYTTAARSAFTEN)
    foer = await _tick(coord, NYTTAARSAFTEN)
    etter = await _tick(coord, FOERSTE_TICK_2027)
    return foer, etter


@pytest.mark.asyncio
async def test_coordinatoren_bytter_bkk_trinn_ved_lokal_midnatt_uten_reload():
    assert FOERSTE_TICK_2027.astimezone(UTC).date() == date(2026, 12, 31)
    coord = _coordinator(NYTTAARSAFTEN)
    foer, etter = await _over_midnatt(coord, desember_kw=6.0)

    assert foer["beregning_gyldig"]
    assert foer["trinn_na_kr"] == 415.0
    assert foer["maal_trinn_kr"] == 415.0

    assert etter["beregning_gyldig"]
    assert coord.kapasitetstrinn == BKK_2027
    assert coord.trinn_oppsett.gyldig_fra == "2027-01-01"
    # Desember er arkivert som gulv: 6 kW holder måneden i 5 til 10 kW-trinnet,
    # som fra 1. januar koster 550 kr.
    assert coord._regnskap.previous_month_top_3_snitt_kw == 6.0
    assert etter["maal_terskel_kw"] == 10.0
    assert etter["maal_trinn_kr"] == 550.0
    assert etter["trinn_na_kr"] == 550.0
    assert etter["trinn_neste_kr"] == 1000.0
    assert etter["kostnad_neste_trinn_kr"] == 450.0


@pytest.mark.asyncio
async def test_skiftet_logges_en_gang(caplog: pytest.LogCaptureFixture):
    coord = _coordinator(NYTTAARSAFTEN)
    with caplog.at_level(logging.INFO, logger="custom_components.effektvakt.coordinator"):
        await _over_midnatt(coord, desember_kw=6.0)
        await _tick(coord, datetime(2027, 1, 1, 0, 1, 30, tzinfo=OSLO))
    meldinger = [r.getMessage() for r in caplog.records if "Ny tariff" in r.getMessage()]
    assert meldinger == ["Ny tariff for «bkk» gjelder fra 2027-01-01."]


@pytest.mark.asyncio
@pytest.mark.usefixtures("syntetisk_nett")
async def test_gulvet_fra_desember_leses_mot_de_nye_grensene():
    """Gulvet er husets topp-3 i kW, ikke et trinnummer.

    Desember landet på 5,5 kW, i 5 til 10 kW-trinnet. Fra 1. januar er
    grensene 3, 6 og 12 kW. Vakten skal da forsvare 3 til 6 kW-trinnet, det
    laveste huset har belegg for. Leste den gulvet som trinn nummer tre, ville
    den forsvart 6 til 12 kW, og med den gamle tabellen 10 kW.
    """
    coord = _coordinator(NYTTAARSAFTEN, dso=SYNTETISK)
    foer, etter = await _over_midnatt(coord, desember_kw=5.5)
    assert foer["maal_terskel_kw"] == 10.0
    assert etter["maal_terskel_kw"] == 6.0
    assert etter["maal_trinn_kr"] == 210.0


@pytest.mark.asyncio
@pytest.mark.usefixtures("syntetisk_nett")
async def test_vakten_sikter_under_grensen_bare_naar_tariffen_sier_det():
    """Med `terskel_inkludert` koster grensetreffet trinnet over, og taket ligger ett målesteg under.

    2026-tariffen har det, 2027-tariffen har trinnene «til og med». Uten andre
    dager i januar er dagstaket da selve terskelen.
    """
    coord = _coordinator(NYTTAARSAFTEN, dso=SYNTETISK)
    foer, etter = await _over_midnatt(coord, desember_kw=5.5)
    assert foer["dagstak_kw"] == pytest.approx(10.0 - GRENSE_STEG_KW)
    assert etter["dagstak_kw"] == pytest.approx(6.0)


@pytest.mark.asyncio
@pytest.mark.usefixtures("syntetisk_nett")
async def test_valgt_maal_som_ikke_finnes_i_ny_tariff_blir_ugyldig():
    """Et mål er et katalogtrinn. Forsvinner terskelen, faller vakten til standardmålet og sier fra."""
    coord = _coordinator(NYTTAARSAFTEN, dso=SYNTETISK, valgt_maal_kw=10.0)
    foer, etter = await _over_midnatt(coord, desember_kw=5.5)
    assert foer["maal_status"] == "aktiv"
    assert etter["maal_status"] == "ugyldig"
    assert etter["maal_terskel_kw"] == 6.0


@pytest.mark.asyncio
async def test_lagring_fra_forrige_versjon_leses_over_nyttaar_uten_tap():
    """Lagringsformatet er uendret. En fil skrevet i desember gir gulv og trinn i januar.

    Innholdet er skrevet for hånd i formatet `Timeregnskap.til_lagring` hadde
    før trinnene fikk dato, slik en bruker har det på disk ved oppgradering.
    """
    lagret = {
        "data": {
            "current_month": "2026-12",
            "daily_max_kw": {"2026-12-03": 6.0, "2026-12-10": 6.2, "2026-12-17": 5.8},
            "current_hour_kwh": 0.4,
            "current_hour_start": "2026-12-31T23:00:00+01:00",
            "siste_maaler_kwh": 99.6,
            "siste_maaler_ts": "2026-12-31T23:59:00+01:00",
            "hysterese_state": {"nivå": "naermer_seg_terskel", "pending_nivå": None, "pending_since": None},
        }
    }
    coord = _coordinator(FOERSTE_TICK_2027, stored=lagret)
    data = await _tick(coord, FOERSTE_TICK_2027)

    assert coord._regnskap.previous_month_name == "2026-12"
    assert coord._regnskap.previous_month_top_3_snitt_kw == pytest.approx(6.0)
    assert coord.kapasitetstrinn == BKK_2027
    assert data["beregning_gyldig"]
    assert data["maal_trinn_kr"] == 550.0
    assert data["trinn_na_kr"] == 550.0
    # Nivået fra disk står til holdetiden er ute, som etter enhver omstart.
    assert data["risiko_niva"] == "naermer_seg_terskel"


@pytest.mark.asyncio
@pytest.mark.usefixtures("syntetisk_nett")
async def test_tariff_med_ustoettet_metode_gir_ukjente_raad_fra_midnatt(caplog: pytest.LogCaptureFixture):
    siste_i_juni = datetime(2027, 6, 30, 23, 59, 30, tzinfo=OSLO)
    coord = _coordinator(siste_i_juni, dso=SYNTETISK)
    maalt_fra_timestart(coord, siste_i_juni)
    foer = await _tick(coord, siste_i_juni)
    with caplog.at_level(logging.WARNING, logger="custom_components.effektvakt.coordinator"):
        etter = await _tick(coord, datetime(2027, 7, 1, 0, 0, 30, tzinfo=OSLO))
    assert foer["beregning_gyldig"]
    assert not etter["beregning_gyldig"]
    assert etter["maalegrunnlag_problem"] == "kapasitetstrinn_mangler"
    assert etter["risiko_niva"] is None
    assert any("MND_MAX" in r.getMessage() for r in caplog.records)
