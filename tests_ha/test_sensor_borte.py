"""Meldingen brukeren faar naar effekt- eller energisensoren ikke finnes lenger.

Skillet som testes er mellom borte og taus: en sensor som er ``unavailable``,
eller som kommer sent ved oppstart, er ikke borte.
"""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

import pytest
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CoreState
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.effektvakt.const import CONF_ENERGY_SENSOR, CONF_POWER_SENSOR, DOMAIN

from .conftest import ENERGY_SENSOR, POWER_SENSOR, lag_entry

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from pytest_homeassistant_custom_component.common import MockConfigEntry

EFFEKT = "effektsensor_borte"
ENERGI = "energisensor_borte"


async def _minutter(hass: HomeAssistant, freezer, antall: int) -> None:
    for _ in range(antall):
        freezer.tick(timedelta(minutes=1, seconds=1))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()


def _sak(hass: HomeAssistant, entry: MockConfigEntry, noekkel: str) -> ir.IssueEntry | None:
    return ir.async_get(hass).async_get_issue(DOMAIN, f"{noekkel}_{entry.entry_id}")


def _saker(hass: HomeAssistant) -> list[str]:
    return [issue_id for domene, issue_id in ir.async_get(hass).issues if domene == DOMAIN]


@pytest.mark.parametrize(
    ("entity_id", "noekkel", "alvor"),
    [(POWER_SENSOR, EFFEKT, ir.IssueSeverity.ERROR), (ENERGY_SENSOR, ENERGI, ir.IssueSeverity.WARNING)],
)
async def test_borte_sensor_meldes_og_meldingen_gaar_naar_den_er_tilbake(
    hass: HomeAssistant, freezer, oppsett: MockConfigEntry, entity_id: str, noekkel: str, alvor: ir.IssueSeverity
) -> None:
    tilstand = hass.states.get(entity_id)
    hass.states.async_remove(entity_id)

    await _minutter(hass, freezer, 3)
    assert _saker(hass) == [], "et kort fravaer er ikke en borte sensor"

    await _minutter(hass, freezer, 5)
    sak = _sak(hass, oppsett, noekkel)
    assert sak is not None
    assert sak.severity is alvor
    assert sak.translation_placeholders == {"entity_id": entity_id}
    assert len(_saker(hass)) == 1

    hass.states.async_set(entity_id, tilstand.state, tilstand.attributes)
    await _minutter(hass, freezer, 1)
    assert _saker(hass) == []


async def test_sensor_slettet_fra_registeret_meldes(hass: HomeAssistant, freezer, maalere: None) -> None:
    """Slik ser det ut naar integrasjonen bak sensoren slettes og legges til paa nytt."""
    registry = er.async_get(hass)
    sensor = registry.async_get_or_create("sensor", "tibber", "effekt", suggested_object_id="tibber_effekt")
    hass.states.async_set(sensor.entity_id, "900", {"unit_of_measurement": "W"})
    entry = lag_entry(**{CONF_POWER_SENSOR: sensor.entity_id})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)

    registry.async_remove(sensor.entity_id)
    hass.states.async_remove(sensor.entity_id)
    await _minutter(hass, freezer, 8)

    assert _sak(hass, entry, EFFEKT) is not None


@pytest.mark.parametrize("tilstand", [STATE_UNAVAILABLE, STATE_UNKNOWN])
async def test_en_sensor_uten_verdi_er_ikke_borte(
    hass: HomeAssistant, freezer, oppsett: MockConfigEntry, tilstand: str
) -> None:
    hass.states.async_set(POWER_SENSOR, tilstand)
    hass.states.async_set(ENERGY_SENSOR, tilstand)
    await _minutter(hass, freezer, 15)
    assert _saker(hass) == []


async def test_en_registrert_sensor_uten_tilstand_er_ikke_borte(hass: HomeAssistant, freezer, maalere: None) -> None:
    """Integrasjonen bak kan vaere i ferd med aa starte, eller deaktivert med vilje."""
    sensor = er.async_get(hass).async_get_or_create("sensor", "tibber", "effekt", suggested_object_id="tibber_effekt")
    entry = lag_entry(**{CONF_POWER_SENSOR: sensor.entity_id})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await _minutter(hass, freezer, 15)
    assert _saker(hass) == []


async def test_oppsett_uten_energisensor_gir_ingen_melding(hass: HomeAssistant, freezer, maalere: None) -> None:
    entry = lag_entry(**{CONF_ENERGY_SENSOR: None})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await _minutter(hass, freezer, 15)
    assert _saker(hass) == []


async def test_treg_oppstart_gir_ikke_falsk_alarm(hass: HomeAssistant, freezer) -> None:
    """Tiden foer HA er ferdig startet teller ikke, og maaleren faar litt tid etterpaa."""
    hass.set_state(CoreState.starting)
    entry = lag_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await _minutter(hass, freezer, 15)
    assert _saker(hass) == []

    hass.set_state(CoreState.running)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STARTED)
    await hass.async_block_till_done()
    await _minutter(hass, freezer, 3)
    hass.states.async_set(POWER_SENSOR, "900", {"unit_of_measurement": "W"})
    hass.states.async_set(ENERGY_SENSOR, "12", {"unit_of_measurement": "kWh"})
    await _minutter(hass, freezer, 15)
    assert _saker(hass) == []


async def test_omlasting_beholder_meldingen_og_sletting_fjerner_den(
    hass: HomeAssistant, freezer, oppsett: MockConfigEntry
) -> None:
    hass.states.async_remove(POWER_SENSOR)
    await _minutter(hass, freezer, 8)
    ir.async_get(hass).async_ignore(DOMAIN, f"{EFFEKT}_{oppsett.entry_id}", True)

    assert await hass.config_entries.async_reload(oppsett.entry_id)
    await hass.async_block_till_done()
    await _minutter(hass, freezer, 8)
    sak = _sak(hass, oppsett, EFFEKT)
    assert sak is not None and sak.dismissed_version is not None

    await hass.config_entries.async_remove(oppsett.entry_id)
    await _minutter(hass, freezer, 8)
    assert _saker(hass) == []
