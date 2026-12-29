"""Månedens dagsmaks hentes fra ekte langtidsstatistikk ved oppstart."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

import pytest
from homeassistant.components.recorder import models
from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.util import dt as dt_util

from custom_components.effektvakt.diagnostics import async_get_config_entry_diagnostics

from .conftest import ENERGY_SENSOR, POWER_SENSOR, lag_entry
from .testpakke import async_wait_recording_done

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

TOPP_3 = "sensor.effektvakt_topp_3_snitt_denne_maned"


@pytest.fixture
def mock_recorder_before_hass(recorder_db_url):
    """Forbered databasemiljoet foer HA-fixturen opprettes."""


def _meta(sensor: str, enhet: str, *, sum_: bool) -> dict[str, Any]:
    meta: dict[str, Any] = {
        "has_mean": not sum_,
        "has_sum": sum_,
        "name": None,
        "source": "recorder",
        "statistic_id": sensor,
        "unit_of_measurement": enhet,
    }
    # Kom etter minste versjon vi støtter, og ny HA klager når de mangler.
    if hasattr(models, "StatisticMeanType"):
        meta["mean_type"] = models.StatisticMeanType.NONE if sum_ else models.StatisticMeanType.ARITHMETIC
        meta["unit_class"] = "energy" if sum_ else "power"
    return meta


async def _start(hass: HomeAssistant) -> Any:
    entry = lag_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return entry


@pytest.fixture
async def statistikk(recorder_mock, hass: HomeAssistant, freezer) -> datetime:
    """Tre dager med effekt i W, og energi i Wh som sier noe mer på dag to."""
    await hass.config.async_set_time_zone("Europe/Oslo")
    naa = datetime(2026, 11, 5, 14, 30, tzinfo=dt_util.get_default_time_zone())
    freezer.move_to(naa)
    for sensor, verdi, enhet, klasse in (
        (POWER_SENSOR, "1500", "W", "power"),
        (ENERGY_SENSOR, "12345", "kWh", "energy"),
    ):
        hass.states.async_set(sensor, verdi, {"unit_of_measurement": enhet, "device_class": klasse})

    def tid(dag: int, time: int) -> datetime:
        return dt_util.as_utc(naa.replace(day=dag, hour=time, minute=0))

    async_import_statistics(
        hass,
        _meta(POWER_SENSOR, "W", sum_=False),
        [{"start": tid(d, t), "mean": w} for d, t, w in ((1, 8, 3000), (2, 8, 4000), (3, 8, 6000), (3, 9, 1000))],
    )
    async_import_statistics(
        hass,
        _meta(ENERGY_SENSOR, "Wh", sum_=True),
        [{"start": tid(2, 7), "sum": 1000, "state": 1000}, {"start": tid(2, 8), "sum": 5500, "state": 5500}],
    )
    await async_wait_recording_done(hass)
    return naa


async def test_topp_3_er_riktig_rett_etter_oppsett(hass: HomeAssistant, statistikk: datetime) -> None:
    entry = await _start(hass)
    # 3,0 og 6,0 fra effekten, 4,5 fra måleren den dagen begge finnes.
    assert float(hass.states.get(TOPP_3).state) == pytest.approx((3.0 + 4.5 + 6.0) / 3, abs=0.01)
    koordinator = entry.runtime_data
    assert (koordinator.historikk_status, koordinator.historikk_dager) == ("hentet", 3)


async def test_omstart_teller_ikke_dobbelt_og_beholder_egen_maaling(hass: HomeAssistant, statistikk: datetime) -> None:
    entry = await _start(hass)
    dag = statistikk.replace(day=1).date()
    entry.runtime_data._regnskap.daily_max_kw[dag] = 7.0
    foer = dict(entry.runtime_data._regnskap.daily_max_kw)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.runtime_data._regnskap.daily_max_kw == foer
    assert entry.runtime_data.historikk_dager == 0


async def test_nullstilling_staar_etter_omstart(hass: HomeAssistant, statistikk: datetime) -> None:
    entry = await _start(hass)
    await hass.services.async_call("effektvakt", "reset_topp_3", blocking=True)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.runtime_data._regnskap.daily_max_kw == {}


async def test_uten_statistikk_starter_maaneden_paa_null(recorder_mock, hass: HomeAssistant, maalere: None) -> None:
    entry = await _start(hass)
    assert entry.runtime_data._regnskap.daily_max_kw == {}
    assert entry.runtime_data.historikk_dager == 0


async def test_uten_recorder_virker_oppsettet_som_foer(hass: HomeAssistant, freezer, maalere: None) -> None:
    freezer.move_to(dt_util.now().replace(day=5, hour=12) + timedelta(days=31))
    hass.states.async_set(POWER_SENSOR, "1500", {"unit_of_measurement": "W"}, force_update=True)
    entry = await _start(hass)
    assert entry.runtime_data.historikk_status == "utilgjengelig"


async def test_diagnostikken_sier_hvor_dagene_kommer_fra(hass: HomeAssistant, statistikk: datetime) -> None:
    entry = await _start(hass)
    dump = await async_get_config_entry_diagnostics(hass, entry)
    seksjon = next(v for v in dump.values() if isinstance(v, dict) and "historikk_status" in v)
    assert (seksjon["historikk_status"], seksjon["historikk_dager"]) == ("hentet", 3)
