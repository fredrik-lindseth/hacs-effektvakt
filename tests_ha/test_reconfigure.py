"""Reconfigure: bytt nettselskap, sensorer og egne trinn uten å miste måneden."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util

from custom_components.effektvakt.const import (
    CONF_CONFIRM_PEAK_SENSOR,
    CONF_DSO,
    CONF_ENERGY_SENSOR,
    CONF_KAPASITETSTRINN_CUSTOM,
    CONF_LASTER,
    CONF_POWER_SENSOR,
)

from .conftest import ENERGY_SENSOR, POWER_SENSOR, lag_entry

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .testpakke import MockConfigEntry

NY_EFFEKT = "sensor.ny_maaler_effekt"
NY_ENERGI = "sensor.ny_maaler_energi"


@pytest.fixture
def ny_maaler(hass: HomeAssistant, maalere: None) -> None:
    hass.states.async_set(NY_EFFEKT, "2000", {"unit_of_measurement": "W", "device_class": "power"})
    hass.states.async_set(NY_ENERGI, "50000", {"unit_of_measurement": "kWh", "device_class": "energy"})


async def _svar(hass: HomeAssistant, entry: MockConfigEntry, **svar: Any) -> dict:
    flyt = await entry.start_reconfigure_flow(hass)
    assert flyt["type"] is FlowResultType.FORM, flyt
    assert flyt["step_id"] == "reconfigure"
    resultat = await hass.config_entries.flow.async_configure(
        flyt["flow_id"],
        {CONF_DSO: "bkk", CONF_POWER_SENSOR: POWER_SENSOR, CONF_ENERGY_SENSOR: ENERGY_SENSOR, **svar},
    )
    await hass.async_block_till_done()
    return resultat


async def test_bytte_beholder_maaneden_lastene_og_entitetene(
    hass: HomeAssistant, ny_maaler: None, oppsett: MockConfigEntry
) -> None:
    dagsmaks = {dt_util.now().date().replace(day=1): 7.5}
    oppsett.runtime_data._regnskap.daily_max_kw = dict(dagsmaks)
    laster = oppsett.data[CONF_LASTER]
    entiteter = set(hass.states.async_entity_ids("sensor"))

    resultat = await _svar(
        hass, oppsett, **{CONF_DSO: "elvia", CONF_POWER_SENSOR: NY_EFFEKT, CONF_ENERGY_SENSOR: NY_ENERGI}
    )

    assert resultat["type"] is FlowResultType.ABORT
    assert resultat["reason"] == "reconfigure_successful"
    assert oppsett.state is ConfigEntryState.LOADED
    assert oppsett.data[CONF_LASTER] == laster
    assert oppsett.unique_id == f"effektvakt_{NY_EFFEKT}"
    ny = oppsett.runtime_data
    assert (ny.trinn_oppsett.dso_noekkel, ny.power_sensor, ny.energy_sensor) == ("elvia", NY_EFFEKT, NY_ENERGI)
    for dato, kw in dagsmaks.items():
        assert ny._regnskap.daily_max_kw[dato] == kw
    assert set(hass.states.async_entity_ids("sensor")) == entiteter


async def test_ny_maalerstand_leses_ikke_som_forbruk(
    hass: HomeAssistant, freezer, ny_maaler: None, oppsett: MockConfigEntry
) -> None:
    """Den nye måleren står tilfeldigvis litt over den gamle. Det er to målere, ikke 12 kWh."""
    freezer.move_to(dt_util.now().replace(minute=5, second=0, microsecond=0) + timedelta(hours=1))
    await oppsett.runtime_data.async_refresh()
    freezer.tick(timedelta(minutes=40))
    hass.states.async_set(NY_ENERGI, "12357", {"unit_of_measurement": "kWh", "device_class": "energy"})
    await _svar(hass, oppsett, **{CONF_ENERGY_SENSOR: NY_ENERGI})
    regnskap = oppsett.runtime_data._regnskap
    assert regnskap.siste_maaler_kwh == 12357
    assert regnskap.current_hour_kwh < 1


async def test_energisensoren_kan_fjernes(hass: HomeAssistant, oppsett: MockConfigEntry) -> None:
    flyt = await oppsett.start_reconfigure_flow(hass)
    await hass.config_entries.flow.async_configure(flyt["flow_id"], {CONF_DSO: "bkk", CONF_POWER_SENSOR: POWER_SENSOR})
    await hass.async_block_till_done()
    assert CONF_ENERGY_SENSOR not in oppsett.data


async def test_egne_trinn_rettes_og_forsvinner_med_et_vanlig_nettselskap(
    hass: HomeAssistant, oppsett: MockConfigEntry
) -> None:
    resultat = await _svar(hass, oppsett, **{CONF_DSO: "custom"})
    assert resultat["step_id"] == "reconfigure_pricing"
    feil = await hass.config_entries.flow.async_configure(resultat["flow_id"], {CONF_KAPASITETSTRINN_CUSTOM: "tull"})
    assert feil["errors"] == {CONF_KAPASITETSTRINN_CUSTOM: "kapasitetstrinn_invalid"}
    ferdig = await hass.config_entries.flow.async_configure(
        resultat["flow_id"], {CONF_KAPASITETSTRINN_CUSTOM: "[[2, 100], [null, 200]]"}
    )
    assert ferdig["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert [kr for _, kr in oppsett.runtime_data.kapasitetstrinn] == [100, 200]

    resultat = await _svar(hass, oppsett, **{CONF_DSO: "custom"})
    (felt,) = resultat["data_schema"].schema
    assert felt.description["suggested_value"] == "[[2.0, 100.0], [null, 200.0]]"
    hass.config_entries.flow.async_abort(resultat["flow_id"])

    await _svar(hass, oppsett)
    assert CONF_KAPASITETSTRINN_CUSTOM not in oppsett.data


async def test_effektsensoren_til_et_annet_oppsett_avvises(
    hass: HomeAssistant, ny_maaler: None, oppsett: MockConfigEntry
) -> None:
    annet = lag_entry(**{CONF_POWER_SENSOR: NY_EFFEKT})
    annet.add_to_hass(hass)
    hass.config_entries.async_update_entry(annet, unique_id=f"effektvakt_{NY_EFFEKT}")
    resultat = await _svar(hass, oppsett, **{CONF_POWER_SENSOR: NY_EFFEKT})
    assert resultat["errors"] == {CONF_POWER_SENSOR: "already_configured"}
    assert oppsett.data[CONF_POWER_SENSOR] == POWER_SENSOR


async def test_toppsensor_maa_bekreftes(hass: HomeAssistant, oppsett: MockConfigEntry) -> None:
    topp = "sensor.max_effekt_peak"
    hass.states.async_set(topp, "2000", {"unit_of_measurement": "W", "device_class": "power"})
    resultat = await _svar(hass, oppsett, **{CONF_POWER_SENSOR: topp})
    assert resultat["errors"] == {CONF_POWER_SENSOR: "peak_sensor_warning"}
    ferdig = await hass.config_entries.flow.async_configure(
        resultat["flow_id"], {CONF_DSO: "bkk", CONF_POWER_SENSOR: topp, CONF_CONFIRM_PEAK_SENSOR: True}
    )
    assert ferdig["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    # Bekreftet én gang er nok.
    assert (await _svar(hass, oppsett, **{CONF_POWER_SENSOR: topp}))["reason"] == "reconfigure_successful"


async def test_ukjent_nettselskap_foreslaas_ikke_som_et_annet(hass: HomeAssistant, maalere: None) -> None:
    entry = lag_entry(**{CONF_DSO: "nedlagt_nett"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    flyt = await entry.start_reconfigure_flow(hass)
    felt = next(f for f in flyt["data_schema"].schema if f == CONF_DSO)
    assert felt.description["suggested_value"] is None


async def test_oppsett_som_ikke_er_lastet_lastes_etter_endringen(
    hass: HomeAssistant, ny_maaler: None, oppsett: MockConfigEntry
) -> None:
    assert await hass.config_entries.async_unload(oppsett.entry_id)
    oppsett.update_listeners.clear()
    await _svar(hass, oppsett, **{CONF_POWER_SENSOR: NY_EFFEKT})
    assert oppsett.state is ConfigEntryState.LOADED


async def test_navn_brukeren_har_satt_staar(hass: HomeAssistant, oppsett: MockConfigEntry) -> None:
    hass.config_entries.async_update_entry(oppsett, title="Hytta")
    await _svar(hass, oppsett, **{CONF_DSO: "elvia"})
    assert oppsett.title == "Hytta"
