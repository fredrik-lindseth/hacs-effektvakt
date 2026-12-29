"""Timeregnskapet når måleren glipper, HA er borte og måneden ruller før måleren melder seg."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.effektvakt.coordinator import EffektvaktCoordinator
from custom_components.effektvakt.timeregnskap import Timeregnskap
from tests.conftest import make_entry, make_hass_with_states, make_state

NOW_PATH = "custom_components.effektvakt.coordinator.dt_util_now"


def _tick(regnskap: Timeregnskap, na: datetime, *, kw: float, stand: float | None) -> None:
    regnskap.akkumuler(now=na, power_kw=kw)
    if stand is not None:
        regnskap.avstem_mot_maaler(energy_now=stand, now=na, maaler_ts_raa=na)
    regnskap.handle_month_rollover(now=na)


def _time_med_maaler(*, glipp: dict[int, float]) -> Timeregnskap:
    """3 kW jevnt fra 10:00 til 11:00, måleren leses hvert minutt."""
    start = datetime(2026, 11, 5, 10, 0, 0)
    regnskap = Timeregnskap(current_month="2026-11")
    stand = 12345.0
    _tick(regnskap, start, kw=3.0, stand=stand)
    for minutt in range(1, 61):
        stand += 0.05
        _tick(regnskap, start + timedelta(minutes=minutt), kw=3.0, stand=glipp.get(minutt, stand))
    _tick(regnskap, start + timedelta(minutes=61), kw=3.0, stand=stand + 0.05)
    return regnskap


@pytest.mark.parametrize(
    "glipp",
    [
        # Ett minutt med en lavere stand, så tilbake: 12345 -> 12300 -> 12346.
        {20: 12300.0},
        # Ett minutt med en for høy stand, så tilbake.
        {20: 12390.0},
    ],
)
def test_maalerglipp_gir_ikke_falsk_dagsmaks(glipp):
    regnskap = _time_med_maaler(glipp=glipp)
    assert regnskap.daily_max_kw[date(2026, 11, 5)] == pytest.approx(3.0, abs=0.06)


def test_nullstilt_maaler_er_fortsatt_et_nytt_anker():
    """En måler som er byttet eller nullstilt, går ned mer enn en glipp gjør."""
    regnskap = _time_med_maaler(glipp={20: 0.5})
    assert regnskap.daily_max_kw[date(2026, 11, 5)] == pytest.approx(3.0, abs=0.06)


def test_sen_maalerretting_av_maanedens_siste_time_kommer_med_i_arkivet():
    """Første tick etter midnatt kommer før måleren. Rettingen skal likevel inn i november."""
    start = datetime(2026, 11, 30, 23, 0, 0)
    regnskap = Timeregnskap(current_month="2026-11")
    stand = 1000.0
    # Måleren melder 23:00:10 og så ikke igjen før 00:00:13, som en timesmåler.
    _tick(regnskap, start, kw=8.0, stand=None)
    regnskap.avstem_mot_maaler(energy_now=stand, now=start, maaler_ts_raa=start)
    for minutt in range(1, 60):
        _tick(regnskap, start + timedelta(minutes=minutt), kw=8.0, stand=stand)
    etter_midnatt = datetime(2026, 12, 1, 0, 0, 5)
    _tick(regnskap, etter_midnatt, kw=8.0, stand=stand)
    assert regnskap.current_month == "2026-12"
    assert regnskap.previous_month_top_3_snitt_kw == pytest.approx(8.0, abs=0.05)

    maaler_ts = datetime(2026, 12, 1, 0, 0, 13)
    regnskap.akkumuler(now=maaler_ts + timedelta(seconds=2), power_kw=8.0)
    regnskap.avstem_mot_maaler(energy_now=stand + 10.0, now=maaler_ts + timedelta(seconds=2), maaler_ts_raa=maaler_ts)
    regnskap.handle_month_rollover(now=maaler_ts + timedelta(seconds=2))
    assert regnskap.previous_month_top_3_snitt_kw == pytest.approx(10.0, abs=0.05)
    # Den nye måneden har bare sin egen tid.
    assert all(dag.month == 12 for dag in regnskap.daily_max_kw)


def _koordinator(na: datetime) -> EffektvaktCoordinator:
    hass = make_hass_with_states({"sensor.power": make_state("12000", unit="W")})
    with patch("custom_components.effektvakt.coordinator.Store"), patch(NOW_PATH, return_value=na):
        coord = EffektvaktCoordinator(hass, make_entry(energy_sensor=None))
    coord._store = MagicMock()
    coord._store.async_load = AsyncMock(return_value=None)
    coord._store.async_save = AsyncMock()
    return coord


async def _kjor(coord: EffektvaktCoordinator, na: datetime) -> dict:
    with patch(NOW_PATH, return_value=na):
        return await coord._async_update_data()


@pytest.mark.asyncio
async def test_lang_nedetid_midt_i_timen_gir_ukjent_raad():
    """HA borte fra 10:05 til 10:45 med 12 kW: 40 minutter av timen er ikke målt."""
    start = datetime(2026, 11, 5, 9, 59, 0)
    coord = _koordinator(start)
    for minutt in range(7):
        await _kjor(coord, start + timedelta(minutes=minutt))
    data = await _kjor(coord, datetime(2026, 11, 5, 10, 45, 0))
    assert data["beregning_gyldig"] is False
    assert data["maalegrunnlag_problem"] == "maalehull_i_timen"
    assert data["margin_kw"] is None
    assert data["risiko_niva"] is None
    # Det som faktisk er målt, beholdes.
    assert data["actual_kwh_this_hour"] == pytest.approx(1.0, abs=0.01)


@pytest.mark.asyncio
async def test_kort_blipp_i_effekten_holder_beregningen_gyldig():
    """Ett ugyldig tick midt i timen er et hull på to minutter, ikke et ukjent svar."""
    start = datetime(2026, 11, 5, 9, 59, 0)
    coord = _koordinator(start)
    for minutt in range(20):
        await _kjor(coord, start + timedelta(minutes=minutt))
    coord.hass = make_hass_with_states({"sensor.power": make_state("unavailable")})
    await _kjor(coord, start + timedelta(minutes=20))
    coord.hass = make_hass_with_states({"sensor.power": make_state("12000", unit="W")})
    data = await _kjor(coord, start + timedelta(minutes=21))
    assert data["beregning_gyldig"] is True


@pytest.mark.asyncio
async def test_maaleren_fyller_hullet_og_raadet_kommer_tilbake():
    """Melder energimåleren seg etter nedetiden, dekker avlesningen hele hullet."""
    start = datetime(2026, 11, 5, 9, 59, 0)
    states = {
        "sensor.power": make_state("12000", unit="W"),
        "sensor.energy": make_state("500.0", unit="kWh", last_changed=start),
    }
    hass = make_hass_with_states(states)
    with patch("custom_components.effektvakt.coordinator.Store"), patch(NOW_PATH, return_value=start):
        coord = EffektvaktCoordinator(hass, make_entry())
    coord._store = MagicMock()
    coord._store.async_load = AsyncMock(return_value=None)
    coord._store.async_save = AsyncMock()
    for minutt in range(7):
        na = start + timedelta(minutes=minutt)
        states["sensor.energy"] = make_state(f"{500 + 0.2 * minutt:.3f}", unit="kWh", last_changed=na)
        await _kjor(coord, na)
    na = datetime(2026, 11, 5, 10, 45, 0)
    states["sensor.energy"] = make_state(f"{500 + 0.2 * 6 + 12 * 40 / 60:.3f}", unit="kWh", last_changed=na)
    data = await _kjor(coord, na)
    assert data["beregning_gyldig"] is True
    assert data["actual_kwh_this_hour"] == pytest.approx(9.0, abs=0.05)


# --- lagringsformatet --------------------------------------------------------


def test_hull_og_arkivdager_overlever_en_omstart():
    regnskap = Timeregnskap(current_month="2026-12")
    regnskap.akkumuler(now=datetime(2026, 12, 1, 10, 0, 0), power_kw=3.0)
    regnskap.akkumuler(now=datetime(2026, 12, 1, 10, 20, 0), power_kw=3.0)
    regnskap.previous_month_name = "2026-11"
    regnskap.previous_month_daily_max_kw = {date(2026, 11, 30): 8.0}
    lest = Timeregnskap.fra_lagring(regnskap.til_lagring(), now=datetime(2026, 12, 1, 10, 21, 0))
    assert lest.maalehull == [(datetime(2026, 12, 1, 10, 0, 0), datetime(2026, 12, 1, 10, 20, 0))]
    assert lest.umaalte_minutter() == 20
    assert lest.siste_dekket_ts == datetime(2026, 12, 1, 10, 20, 0)
    assert lest.previous_month_daily_max_kw == {date(2026, 11, 30): 8.0}


def test_lagring_fra_foer_hullene_gjoer_tiden_foer_dekningen_til_et_hull():
    """Eldre lagring kjenner bare `dekket_fra`. Alt før den i timen kan ha vært umålt."""
    lagret = {
        "current_month": "2026-12",
        "current_hour_start": "2026-12-01T10:00:00",
        "current_hour_kwh": 1.0,
        "dekket_fra": "2026-12-01T10:12:00",
        "siste_effekt_ts": "2026-12-01T10:20:00",
        "siste_effekt_kw": 3.0,
    }
    lest = Timeregnskap.fra_lagring(lagret, now=datetime(2026, 12, 1, 10, 21, 0))
    assert lest.umaalte_minutter() == 12
    assert lest.har_maalehull()
    # Siste lesbare effekt er det beste vi har for hvor dekningen sluttet.
    assert lest.siste_dekket_ts == datetime(2026, 12, 1, 10, 20, 0)
    assert lest.previous_month_daily_max_kw is None


def test_lagring_uten_dekning_gir_ingen_hull():
    lest = Timeregnskap.fra_lagring(
        {"current_month": "2026-12", "current_hour_start": "2026-12-01T10:00:00", "dekket_fra": "2026-12-01T10:00:00"},
        now=datetime(2026, 12, 1, 10, 21, 0),
    )
    assert lest.maalehull == []


def test_nullstilt_topp_3_kommer_ikke_tilbake_med_neste_maaleravlesning():
    """Timen som nettopp sluttet venter på måleren, og husker dagsmaksen fra før seg."""
    start = datetime(2026, 11, 5, 10, 0, 0)
    regnskap = Timeregnskap(current_month="2026-11")
    regnskap.daily_max_kw = {start.date(): 9.0}
    _tick(regnskap, start, kw=3.0, stand=100.0)
    for minutt in range(1, 61):
        _tick(regnskap, start + timedelta(minutes=minutt), kw=3.0, stand=None)

    regnskap.nullstill_topp_3(now=start + timedelta(minutes=60))
    assert regnskap.daily_max_kw == {}
    _tick(regnskap, start + timedelta(minutes=61), kw=3.0, stand=103.05)
    assert regnskap.daily_max_kw[start.date()] == pytest.approx(3.0, abs=0.06)
