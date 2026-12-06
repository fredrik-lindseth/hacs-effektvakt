"""BKKs 2027-tariff slår inn ved lokal midnatt med HA sine egne timere, uten reload.

``tests/test_trinn_per_dato.py`` eier regnestykket. Her er spørsmålet om
ledningen holder: at coordinatoren som ble satt opp i 2026 bytter tabell når
HA sin egen intervalltimer går etter midnatt i HAs tidssone, og at
kostnadssensoren viser den nye tabellen uten at entryen lastes på nytt.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

from pytest_homeassistant_custom_component.common import async_fire_time_changed

from .conftest import ENERGY_SENSOR, LAST_SENSOR, POWER_SENSOR, lag_entry, lagre_maalt_time

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

OSLO = ZoneInfo("Europe/Oslo")
KOSTNAD = "sensor.effektvakt_kostnad_neste_trinn"
PRISER_2026 = [155.0, 250.0, 415.0, 600.0, 770.0, 940.0, 1800.0, 2650.0, 3500.0, 6900.0]
PRISER_2027 = [200.0, 325.0, 550.0, 1000.0, 1350.0, 1700.0, 2050.0, 3975.0, 5950.0, 9000.0]


def _priser(hass: HomeAssistant) -> list[float]:
    return [kr for _, kr in hass.states.get(KOSTNAD).attributes["kapasitetstrinn"]]


async def test_bkk_bytter_til_2027_trinn_ved_midnatt_mens_ha_kjoerer(
    hass: HomeAssistant, maalere: None, hass_storage: dict[str, Any], freezer
) -> None:
    await hass.config.async_set_time_zone("Europe/Oslo")
    freezer.move_to(datetime(2026, 12, 31, 23, 58, 0, tzinfo=OSLO))
    entry = lag_entry()
    lagre_maalt_time(hass_storage, entry)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    assert _priser(hass) == PRISER_2026

    # Ett minutt fram og tilbake over midnatt i små steg, med ferske
    # avlesninger, slik at det er coordinatorens egen timer som tar skiftet.
    for _ in range(8):
        freezer.tick(timedelta(seconds=30))
        for sensor in (POWER_SENSOR, ENERGY_SENSOR, LAST_SENSOR):
            state = hass.states.get(sensor)
            hass.states.async_set(sensor, state.state, state.attributes)
        async_fire_time_changed(hass)
        await hass.async_block_till_done()

    naa = datetime.now(UTC)
    assert naa.astimezone(OSLO).date().isoformat() == "2027-01-01"
    assert naa.date().isoformat() == "2026-12-31"
    assert _priser(hass) == PRISER_2027
    assert entry.runtime_data is coordinator
    assert coordinator.trinn_oppsett.gyldig_fra == "2027-01-01"
    assert coordinator.data["last_update"].startswith("2027-01-01T00:0")
