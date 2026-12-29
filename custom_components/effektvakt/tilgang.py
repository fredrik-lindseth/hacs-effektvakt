"""Tilgangskontroll for handlingene.

HA sjekker selv rettighetene for handlinger som gaar rett til en entitet, men
ikke for domenetjenester som vaare. Uten dette kunne en bruker med bare
lesetilgang kuttet en last gjennom Effektvakt.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.exceptions import Unauthorized

if TYPE_CHECKING:
    from homeassistant.core import ServiceCall


async def async_krev_styring(call: ServiceCall, entity_id: str | None = None) -> None:
    """Avvis brukere som ikke kan styre entiteten, eller alle entiteter uten entity_id.

    Automasjoner som utloeses av seg selv, har ingen bruker og slipper gjennom,
    som ellers i Home Assistant.
    """
    if call.context.user_id is None:
        return
    bruker = await call.hass.auth.async_get_user(call.context.user_id)
    if bruker is not None:
        rettigheter = bruker.permissions
        if entity_id is None:
            tillatt = rettigheter.access_all_entities(POLICY_CONTROL)
        else:
            tillatt = rettigheter.check_entity(entity_id, POLICY_CONTROL)
        if tillatt:
            return
    raise Unauthorized(context=call.context, entity_id=entity_id, permission=POLICY_CONTROL)
