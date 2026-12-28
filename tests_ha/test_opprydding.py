"""Det som skal vekk, og det som skal bli, naar et oppsett slettes."""

from __future__ import annotations

import copy
from typing import TYPE_CHECKING, Any

import pytest
from homeassistant.helpers import issue_registry as ir

from custom_components.effektvakt.const import CONF_DSO, CONF_KAPASITETSTRINN_CUSTOM, DOMAIN
from custom_components.effektvakt.lastvern import DATA_LASTVERN

from .conftest import LAST_BRYTER, lag_entry

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from pytest_homeassistant_custom_component.common import MockConfigEntry

UKJENT = {CONF_DSO: "nedlagt_nett"}


async def _sett_opp(hass: HomeAssistant, **overstyr: Any) -> MockConfigEntry:
    entry = lag_entry(**overstyr)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _saker(hass: HomeAssistant) -> set[str]:
    return {issue_id for domene, issue_id in ir.async_get(hass).issues if domene == DOMAIN}


@pytest.mark.parametrize(
    ("noekkel", "overstyr"),
    [
        ("ukjent_dso", UKJENT),
        ("mangler_topptrinn", {CONF_DSO: "custom", CONF_KAPASITETSTRINN_CUSTOM: [[2, 155], [5, 250]]}),
        ("fastledd_metode_ikke_stoettet", {CONF_DSO: "sor_aurdal_energi"}),
    ],
)
async def test_sletting_tar_med_reparasjonen_og_lagringsfilen(
    hass: HomeAssistant, hass_storage: dict[str, Any], maalere: None, noekkel: str, overstyr: dict[str, Any]
) -> None:
    """Teksten ber brukeren slette oppsettet. Da kan ikke meldingen bli staaende."""
    entry = await _sett_opp(hass, **overstyr)
    assert _saker(hass) == {f"{noekkel}_{entry.entry_id}"}
    assert f"{DOMAIN}_{entry.entry_id}" in hass_storage

    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()

    assert _saker(hass) == set()
    assert f"{DOMAIN}_{entry.entry_id}" not in hass_storage


async def test_sletting_roerer_ikke_det_andre_oppsettet(
    hass: HomeAssistant, hass_storage: dict[str, Any], maalere: None
) -> None:
    hass.states.async_set("sensor.hytte_effekt", "800", {"unit_of_measurement": "W", "device_class": "power"})
    borte = await _sett_opp(hass, **UKJENT)
    igjen = await _sett_opp(hass, **UKJENT, power_sensor="sensor.hytte_effekt")

    await hass.config_entries.async_remove(borte.entry_id)
    await hass.async_block_till_done()

    assert _saker(hass) == {f"ukjent_dso_{igjen.entry_id}"}
    assert f"{DOMAIN}_{igjen.entry_id}" in hass_storage


async def test_ignorert_reparasjon_er_fortsatt_ignorert_etter_omlasting(hass: HomeAssistant, maalere: None) -> None:
    entry = await _sett_opp(hass, **UKJENT)
    issue_id = f"ukjent_dso_{entry.entry_id}"
    ir.async_get(hass).async_ignore(DOMAIN, issue_id, True)

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    sak = ir.async_get(hass).async_get_issue(DOMAIN, issue_id)
    assert sak is not None and sak.active
    assert sak.dismissed_version is not None
    # Feltet finnes fra HA 2026.11, og skjuler meldingen mens oppsettet er deaktivert.
    assert getattr(sak, "config_entry_id", entry.entry_id) == entry.entry_id


async def test_lastvernets_ansvar_overlever_at_oppsettet_slettes(
    hass: HomeAssistant, hass_storage: dict[str, Any], oppsett: MockConfigEntry
) -> None:
    """En last vi har slaatt av, skal paa igjen ogsaa etter at oppsettet er borte."""

    async def av(_call: Any) -> None:
        hass.states.async_set(LAST_BRYTER, "off")

    hass.services.async_register("switch", "turn_off", av)
    await hass.services.async_call(
        DOMAIN, "styr_last", {"entity_id": LAST_BRYTER, "eier": "automation.kutt", "kutt": True}, blocking=True
    )
    foer = copy.deepcopy(hass_storage[DATA_LASTVERN])
    assert LAST_BRYTER in foer["data"]["kutt"]

    await hass.config_entries.async_remove(oppsett.entry_id)
    await hass.async_block_till_done()

    assert hass_storage[DATA_LASTVERN] == foer
    assert LAST_BRYTER in hass.data[DATA_LASTVERN].kutt
