"""Timeregnskapet skrives samlet, men ingenting som er låst inn får vente."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING
from unittest.mock import patch

from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from custom_components.effektvakt.coordinator import LAGRING_UTSETTELSE_S

from .testpakke import async_fire_time_changed

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .testpakke import MockConfigEntry


async def _tikk(hass: HomeAssistant, freezer, coordinator, *, antall: int, sekunder: int = 15) -> None:
    for _ in range(antall):
        freezer.tick(timedelta(seconds=sekunder))
        async_fire_time_changed(hass)
        await coordinator.async_refresh()
        await hass.async_block_till_done()


def _tell_skriving(noekkel: str):
    """Tell skrivinger av ett lager, både de som venter og de som går rett ut."""
    skrevet: list[str] = []
    ekte = Store._async_handle_write_data

    async def tell(self, *args):
        if self.key == noekkel:
            skrevet.append(self.key)
        return await ekte(self, *args)

    return skrevet, patch.object(Store, "_async_handle_write_data", tell)


async def test_tikkene_i_en_time_skrives_samlet(hass, freezer, oppsett: MockConfigEntry, hass_storage):
    freezer.move_to(dt_util.now().replace(minute=5, second=0, microsecond=0) + timedelta(hours=1))
    coordinator = oppsett.runtime_data
    await coordinator.async_refresh()
    noekkel = f"effektvakt_{oppsett.entry_id}"
    skrevet, teller = _tell_skriving(noekkel)
    with teller:
        await _tikk(hass, freezer, coordinator, antall=40)  # ti minutter

    # Fristen skal heller ikke skyves av tikkene, for da ble ingenting skrevet.
    assert 3 <= len(skrevet) <= 600 / LAGRING_UTSETTELSE_S + 1


async def test_timeskiftet_skrives_med_en_gang(hass, freezer, oppsett: MockConfigEntry, hass_storage):
    freezer.move_to(dt_util.now().replace(minute=59, second=50, microsecond=0) + timedelta(hours=1))
    coordinator = oppsett.runtime_data
    await coordinator.async_refresh()
    skrevet, teller = _tell_skriving(f"effektvakt_{oppsett.entry_id}")
    with teller:
        freezer.tick(timedelta(seconds=20))
        await coordinator.async_refresh()
    assert len(skrevet) == 1


async def test_utlasting_skriver_det_som_venter(hass, freezer, oppsett: MockConfigEntry, hass_storage):
    freezer.move_to(dt_util.now().replace(minute=5, second=0, microsecond=0) + timedelta(hours=1))
    coordinator = oppsett.runtime_data
    await coordinator.async_refresh()
    await _tikk(hass, freezer, coordinator, antall=2)
    noekkel = f"effektvakt_{oppsett.entry_id}"
    sist = coordinator._regnskap.siste_effekt_ts.isoformat()
    assert hass_storage[noekkel]["data"]["data"]["siste_effekt_ts"] != sist, "tikket skal vente"
    assert await hass.config_entries.async_unload(oppsett.entry_id)
    assert hass_storage[noekkel]["data"]["data"]["siste_effekt_ts"] == sist
