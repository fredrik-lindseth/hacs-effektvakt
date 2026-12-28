"""Hovedbryteren gjennom en omdoeping i entitetsregisteret."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import patch

from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import Entity

from custom_components.effektvakt.switch import EffektvaktAutomatikkSwitch

from .conftest import BINARY_SENSOR_ID, SWITCH_ID

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from pytest_homeassistant_custom_component.common import MockConfigEntry

NY_ID = "switch.vakta"


def test_bryteren_melder_seg_klar_for_omdoeping_paa_stedet() -> None:
    """Fra HA 2027.11 antas dette. Fram til da er metoden det HA ser etter."""
    assert "async_entity_id_changed" in vars(EffektvaktAutomatikkSwitch)


async def test_omdoeping_beholder_avslaatt_vakt(hass: HomeAssistant, oppsett: MockConfigEntry) -> None:
    await hass.services.async_call("switch", "turn_off", {"entity_id": SWITCH_ID}, blocking=True)
    foer = hass.states.get(BINARY_SENSOR_ID).attributes["automatikk_aktiv"]
    assert foer is False

    lagt_til = EffektvaktAutomatikkSwitch.async_added_to_hass
    with patch.object(EffektvaktAutomatikkSwitch, "async_added_to_hass", autospec=True, side_effect=lagt_til) as mock:
        er.async_get(hass).async_update_entity(SWITCH_ID, new_entity_id=NY_ID)
        await hass.async_block_till_done()
        if hasattr(Entity, "async_entity_id_changed"):
            mock.assert_not_called()

    assert hass.states.get(SWITCH_ID) is None
    assert hass.states.is_state(NY_ID, "off")
    assert oppsett.runtime_data.automatikk_aktiv is False
    assert hass.states.get(BINARY_SENSOR_ID).attributes["automatikk_aktiv"] is False

    await hass.services.async_call("switch", "turn_on", {"entity_id": NY_ID}, blocking=True)
    assert oppsett.runtime_data.automatikk_aktiv is True
