"""Binary sensor for Effektvakt."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.binary_sensor import ENTITY_ID_FORMAT, BinarySensorEntity

from .const import RISIKO_RANK
from .entity import EffektvaktCoordinatorEntity

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from . import EffektvaktConfigEntry
    from .coordinator import EffektvaktCoordinator

# Entiteten leser bare fra koordinatoren, så det er ingenting å begrense.
PARALLEL_UPDATES = 0

# Inngår i unique_id, så den er låst av entitetsregisteret.
BINARY_SENSOR_KEY = "kutt_ned_anbefalt"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EffektvaktConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities([EffektvaktKuttNedAnbefaltBinarySensor(entry.runtime_data)])


class EffektvaktKuttNedAnbefaltBinarySensor(EffektvaktCoordinatorEntity, BinarySensorEntity):
    """`on` når hysteresefull risiko >= min_risiko_for_kutt.

    Hovedbryteren rører ikke denne. Sensoren sier «dette burde kuttes», ikke
    «dette blir kuttet»: lar vi den følge bryteren, lyver historikken om hvor
    ofte det faktisk var grunn til å kutte, og et dashboard ville vist alt
    grønt i en time som er på vei over trinnet. Hvorvidt noen gjør noe med
    anbefalingen ligger i attributtet automatikk_aktiv i stedet.
    """

    def __init__(self, coordinator: EffektvaktCoordinator) -> None:
        super().__init__(coordinator, noekkel=BINARY_SENSOR_KEY, id_format=ENTITY_ID_FORMAT)

    @property
    def is_on(self) -> bool | None:
        if not self.coordinator.data:
            return None
        nivå = self.coordinator.data.get("risiko_niva")
        if nivå is None:
            return None
        threshold = self.coordinator.min_risiko_for_kutt
        return RISIKO_RANK.get(nivå, -1) >= RISIKO_RANK.get(threshold, 99)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Bryterens stilling, slik at et dashboard slipper å slå opp
        entitets-id-en til en switch som avhenger av config entryen."""
        data = self.coordinator.data or {}
        return {
            "automatikk_aktiv": self.coordinator.automatikk_aktiv,
            "maalegrunnlag_gyldig": data.get("maalegrunnlag_gyldig"),
            "beregning_gyldig": data.get("beregning_gyldig"),
            "maalegrunnlag_problem": data.get("maalegrunnlag_problem"),
        }
