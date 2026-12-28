"""Rekkefoelgen docs/fjerning.md gir for aa fjerne Effektvakt.

Automasjonen slaas av foerst, saa slettes oppsettet. En last som er kuttet naar
det skjer, skal komme paa igjen uten hjelp fra noen av dem.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from custom_components.effektvakt.const import DOMAIN

from .test_lastvern import LAST, RISIKO, blueprint, tikk, vern  # noqa: F401  (vern er en fixture)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant, ServiceCall

    from .testpakke import MockConfigEntry


async def test_kuttet_last_kommer_paa_etter_at_oppsettet_er_slettet(
    hass: HomeAssistant,
    freezer,
    vern,  # noqa: F811
    oppsett: MockConfigEntry,
) -> None:
    # Oppsettet har lastet den ekte switch-integrasjonen, som tok over tjenestene
    # `vern` la inn. Den kjenner ikke testlasten, saa de legges inn paa nytt.
    async def bryter(call: ServiceCall) -> None:
        hass.states.async_set(LAST, "off" if call.service == "turn_off" else "on")

    hass.services.async_register("switch", "turn_off", bryter)
    hass.services.async_register("switch", "turn_on", bryter)

    await blueprint(hass, "enkel_lastkutt.yaml")
    hass.states.async_set(RISIKO, "on")
    await hass.async_block_till_done()
    assert hass.states.is_state(LAST, "off")

    (automasjon,) = hass.states.async_entity_ids("automation")
    await hass.services.async_call("automation", "turn_off", {"entity_id": automasjon}, blocking=True)
    assert await hass.config_entries.async_remove(oppsett.entry_id)
    await hass.async_block_till_done()
    assert not hass.config_entries.async_entries(DOMAIN)
    assert hass.states.is_state(LAST, "off")

    await tikk(hass, freezer, 601)  # forbi neste hele time
    assert hass.states.is_state(LAST, "on")
    assert not vern.kutt
