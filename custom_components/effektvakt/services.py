"""Domenetjenestene for sikkerhetsmargin og topp-3.

Registreres i ``async_setup`` og staar saa lenge Home Assistant kjoerer. Da
kan en automasjon som kaller dem, valideres ogsaa naar oppsettet er lastet ut,
og kallet svarer med hva som er galt i stedet for at tjenesten er borte.
``styr_last`` eies av `lastvern.py`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.exceptions import ServiceValidationError

from .const import DOMAIN, MAX_SAFETY_BUFFER_KW, MIN_SAFETY_BUFFER_KW
from .tilgang import async_krev_styring

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant, ServiceCall

    from .coordinator import EffektvaktCoordinator

    # Nyere Home Assistant bruker probatio i stedet for voluptuous, og sender
    # importen under dit i kjoeretid. Typesjekken ser ikke omveien.
    import probatio as vol  # isort: skip
else:
    import voluptuous as vol

SERVICE_SET_SAFETY_BUFFER = "set_safety_buffer"
SERVICE_RESET_TOPP_3 = "reset_topp_3"

# Range avviser ogsaa nan: ingen sammenligning med nan er sann.
SKJEMA_SET_SAFETY_BUFFER = vol.Schema(
    {vol.Required("kw"): vol.All(vol.Coerce(float), vol.Range(min=MIN_SAFETY_BUFFER_KW, max=MAX_SAFETY_BUFFER_KW))}
)


def _lastede_koordinatorer(hass: HomeAssistant) -> list[EffektvaktCoordinator]:
    """Koordinatorene som er lastet akkurat naa. Feiler naar det ikke er noen."""
    koordinatorer = [
        koordinator
        for entry in hass.config_entries.async_entries(DOMAIN)
        if (koordinator := getattr(entry, "runtime_data", None)) is not None
    ]
    if not koordinatorer:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="ingen_oppsett_lastet")
    return koordinatorer


async def _async_set_safety_buffer(call: ServiceCall) -> None:
    await async_krev_styring(call)
    for koordinator in _lastede_koordinatorer(call.hass):
        koordinator.safety_buffer_kw = call.data["kw"]
        await koordinator.async_request_refresh()


async def _async_reset_topp_3(call: ServiceCall) -> None:
    await async_krev_styring(call)
    for koordinator in _lastede_koordinatorer(call.hass):
        koordinator.nullstill_topp_3()
        await koordinator.async_request_refresh()


def async_setup_services(hass: HomeAssistant) -> None:
    """Registrer tjenestene en gang per Home Assistant.

    De er domenetjenester uten maal og virker paa alle lastede oppsett.
    """
    hass.services.async_register(
        DOMAIN, SERVICE_SET_SAFETY_BUFFER, _async_set_safety_buffer, schema=SKJEMA_SET_SAFETY_BUFFER
    )
    hass.services.async_register(DOMAIN, SERVICE_RESET_TOPP_3, _async_reset_topp_3)
