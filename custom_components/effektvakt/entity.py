"""Felles grunnlag for entitetene: enheten, unique_id-en og entitets-id-en."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.loader import async_get_loaded_integration

from .const import DOMAIN

if TYPE_CHECKING:
    from .coordinator import EffektvaktCoordinator


class EffektvaktEntity(Entity):
    """En entitet på enheten til oppsettet.

    `noekkel` er siste ledd i unique_id-en og låst av entitetsregisteret.
    Endres den, får brukeren en ny entitet og mister historikken.
    """

    _attr_has_entity_name = True

    def __init__(self, coordinator: EffektvaktCoordinator, *, noekkel: str, id_format: str) -> None:
        self.coordinator = coordinator
        self._attr_translation_key = noekkel
        # Entitets-id-en settes eksplisitt fordi HA ellers utleder object_id-en
        # fra det engelske entitetsnavnet, og da ville en fersk installasjon
        # fått sensor.effektvakt_projected_hourly_average. Docs, blueprintene og
        # kortet navngir de norske id-ene, og de skal stå likt på alle språk.
        # Eksisterende entiteter beholder id-en sin uansett, den er låst av
        # entitetsregisteret gjennom unique_id.
        self.entity_id = id_format.format(f"{DOMAIN}_{noekkel}")
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{noekkel}"
        # Enheten kjennes igjen på identifiers. Endres de, får brukeren en ny
        # enhet og mister rom og eget navn på den gamle.
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.entry.entry_id)},
            entry_type=DeviceEntryType.SERVICE,
            name="Effektvakt",
            manufacturer="Effektvakt",
            model="Kapasitetstrinn-styring",
            sw_version=str(async_get_loaded_integration(coordinator.hass, DOMAIN).version),
        )


class EffektvaktCoordinatorEntity(EffektvaktEntity, CoordinatorEntity["EffektvaktCoordinator"]):
    """En entitet som i tillegg følger tikkene til koordinatoren."""

    def __init__(self, coordinator: EffektvaktCoordinator, *, noekkel: str, id_format: str) -> None:
        CoordinatorEntity.__init__(self, coordinator)
        EffektvaktEntity.__init__(self, coordinator, noekkel=noekkel, id_format=id_format)
