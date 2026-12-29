"""Domenetjenestene mot ekte skjemavalidering og oversettelser.

Tjenestene registreres i ``async_setup`` og finnes saa lenge Home Assistant
kjoerer. ``tests/`` stubber tjenesteregisteret og kan ikke se at et kall med
ugyldig verdi blir stoppet foer det naar koordinatoren.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING, Any

import pytest
import voluptuous as vol
from homeassistant.core import Context
from homeassistant.exceptions import ServiceValidationError, Unauthorized
from homeassistant.setup import async_setup_component

from custom_components.effektvakt.const import DOMAIN

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .testpakke import MockConfigEntry

KALL: tuple[tuple[str, dict[str, Any]], ...] = (("set_safety_buffer", {"kw": 2.5}), ("reset_topp_3", {}))


@pytest.mark.parametrize(
    "data",
    [{"kw": -5}, {"kw": 0}, {"kw": 5.1}, {"kw": "nan"}, {"kw": float("nan")}, {"kw": "inf"}, {"kw": "mye"}, {}],
)
async def test_ugyldig_sikkerhetsmargin_avvises(
    hass: HomeAssistant, oppsett: MockConfigEntry, data: dict[str, Any]
) -> None:
    """En negativ eller ikke-tallfestet margin gjoer risikonivaaene meningsloese."""
    foer = oppsett.runtime_data.safety_buffer_kw

    with pytest.raises(vol.Invalid):
        await hass.services.async_call(DOMAIN, "set_safety_buffer", data, blocking=True)

    assert oppsett.runtime_data.safety_buffer_kw == foer


@pytest.mark.parametrize("kw", [0.1, 5, "1.5"])
async def test_grensene_i_skjemaet_er_de_samme_som_i_oppsettet(
    hass: HomeAssistant, oppsett: MockConfigEntry, kw: Any
) -> None:
    """0,1 til 5 kW, og en mal som gir tallet som tekst virker fortsatt."""
    await hass.services.async_call(DOMAIN, "set_safety_buffer", {"kw": kw}, blocking=True)
    assert oppsett.runtime_data.safety_buffer_kw == float(kw)


async def test_reset_toemmer_dagsmaksene(hass: HomeAssistant, oppsett: MockConfigEntry) -> None:
    regnskap = oppsett.runtime_data._regnskap
    regnskap.daily_max_kw = {date(2026, 1, 2): 7.0}

    await hass.services.async_call(DOMAIN, "reset_topp_3", {}, blocking=True)

    assert date(2026, 1, 2) not in regnskap.daily_max_kw


@pytest.mark.parametrize(("tjeneste", "data"), KALL)
async def test_bruker_med_lesetilgang_avvises(
    hass: HomeAssistant, oppsett: MockConfigEntry, hass_read_only_user: Any, tjeneste: str, data: dict[str, Any]
) -> None:
    koordinator = oppsett.runtime_data
    koordinator._regnskap.daily_max_kw = {date(2026, 1, 2): 7.0}
    foer = koordinator.safety_buffer_kw

    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            DOMAIN, tjeneste, data, blocking=True, context=Context(user_id=hass_read_only_user.id)
        )

    assert koordinator.safety_buffer_kw == foer
    assert koordinator._regnskap.daily_max_kw == {date(2026, 1, 2): 7.0}


@pytest.mark.parametrize(("tjeneste", "data"), KALL)
async def test_uten_noe_oppsett_svarer_tjenesten_med_en_forklaring(
    hass: HomeAssistant, tjeneste: str, data: dict[str, Any]
) -> None:
    assert await async_setup_component(hass, DOMAIN, {})
    await hass.async_block_till_done()

    with pytest.raises(ServiceValidationError) as feil:
        await hass.services.async_call(DOMAIN, tjeneste, data, blocking=True)

    assert feil.value.translation_domain == DOMAIN
    assert feil.value.translation_key == "ingen_oppsett_lastet"


@pytest.mark.parametrize(("tjeneste", "data"), KALL)
async def test_utlastet_oppsett_gir_samme_forklaring(
    hass: HomeAssistant, oppsett: MockConfigEntry, tjeneste: str, data: dict[str, Any]
) -> None:
    """Foer forsvant tjenesten, og automasjonen feilet med «Action not found»."""
    assert await hass.config_entries.async_unload(oppsett.entry_id)
    await hass.async_block_till_done()

    with pytest.raises(ServiceValidationError) as feil:
        await hass.services.async_call(DOMAIN, tjeneste, data, blocking=True)
    assert feil.value.translation_key == "ingen_oppsett_lastet"


async def test_lastvernets_feil_vises_paa_brukerens_spraak(hass: HomeAssistant, oppsett: MockConfigEntry) -> None:
    """En fast norsk tekst i feilen skygger for oversettelsen."""
    with pytest.raises(ServiceValidationError) as feil:
        await hass.services.async_call(
            DOMAIN,
            "styr_last",
            {"entity_id": "light.stue", "eier": "automation.kutt", "kutt": True},
            blocking=True,
        )
    assert feil.value.translation_key == "lastvern_ugyldig_last"
    assert "switch and climate" in str(feil.value)
