"""Hovedbryteren for Effektvakt-automatikken."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.switch import ENTITY_ID_FORMAT, SwitchEntity
from homeassistant.const import STATE_OFF
from homeassistant.core import callback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import DEFAULT_AUTOMATIKK_AKTIV, SWITCH_KEY_AUTOMATIKK
from .entity import EffektvaktEntity

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from . import EffektvaktConfigEntry
    from .coordinator import EffektvaktCoordinator

# Bryteren er et flagg i minnet og kaller ingen enhet, så det er ingenting å
# begrense.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EffektvaktConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Sett opp hovedbryteren for denne config entryen."""
    async_add_entities([EffektvaktAutomatikkSwitch(entry.runtime_data)])


class EffektvaktAutomatikkSwitch(EffektvaktEntity, SwitchEntity, RestoreEntity):
    """Ett sted å slå av all lastkutting.

    Bryteren gjør ingenting med beregningen. Den er et flagg blueprintene
    leser før de kutter, slik at man slipper å huske hvilke automasjoner som
    finnes den dagen man vil ha varmt vann uansett hva det koster. Sensorene,
    og dermed historikken, går videre som før.
    """

    def __init__(self, coordinator: EffektvaktCoordinator) -> None:
        # Ikke en CoordinatorEntity: tilstanden kommer fra brukeren, ikke fra
        # pollen, så det er ingenting å abonnere på.
        super().__init__(coordinator, noekkel=SWITCH_KEY_AUTOMATIKK, id_format=ENTITY_ID_FORMAT)
        self._attr_is_on = DEFAULT_AUTOMATIKK_AKTIV
        self._hentet_tilbake = False

    async def async_added_to_hass(self) -> None:
        """Hent tilbake tilstanden fra før omstart.

        Alt annet enn et lagret `off` gir på: første oppstart, tapt historikk
        og `unavailable` skal lande på vakt, ikke på fri flyt. Glemmer vi
        hvorfor vakten var av, er det billigere å vekke den enn å la den sove.
        """
        await super().async_added_to_hass()
        # Foer HA 2026.11 fjernes og legges entiteten til paa nytt naar noen
        # doeper den om. Det finnes ingen lagret tilstand paa den nye id-en, og
        # uten dette ville en avslaatt vakt slaatt seg paa av omdoepingen.
        if self._hentet_tilbake:
            return
        self._hentet_tilbake = True
        forrige = await self.async_get_last_state()
        self._sett_aktiv(not (forrige is not None and forrige.state == STATE_OFF), skriv_state=False)

    @callback
    def async_entity_id_changed(self, old_entity_id: str) -> None:
        """Entiteten er doept om paa stedet. Vi har ingenting aa flytte.

        Stillingen ligger i objektet og i koordinatoren, ikke paa entitets-id-en.
        Metoden maa likevel finnes: uten den fjerner HA entiteten og legger den
        til paa nytt, en overgangsloesning som forsvinner i 2027.11.
        """
        super().async_entity_id_changed(old_entity_id)

    async def async_turn_on(self, **_kwargs: Any) -> None:
        """Slå automatikken på igjen."""
        self._sett_aktiv(True)

    async def async_turn_off(self, **_kwargs: Any) -> None:
        """Slå automatikken av. Laster som alt er kuttet, kommer tilbake av
        failsafe-timeren i blueprintet, ikke av dette kallet."""
        self._sett_aktiv(False)

    def _sett_aktiv(self, aktiv: bool, *, skriv_state: bool = True) -> None:
        self._attr_is_on = aktiv
        # Coordinatoren holder flagget så binary_sensor-en kan vise det uten
        # å måtte slå opp entitets-id-en vår.
        self.coordinator.automatikk_aktiv = aktiv
        if not skriv_state:
            return
        self.async_write_ha_state()
        # Uten dette skriver binary_sensor-en først attributtet ved neste tikk,
        # og et dashboard ville vist feil stilling i opptil et minutt etter at
        # noen vippet bryteren. Målt til 60 sekunder på ekte oppsett.
        self.coordinator.async_update_listeners()
