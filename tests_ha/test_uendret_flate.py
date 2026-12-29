"""Det brukeren har fra foer, staar likt etter en oppdatering.

Tabellen under er lest av 0.5.0 i en ekte Home Assistant. Automasjoner,
dashbord og langtidsstatistikk henger paa disse verdiene, saa en endring her er
et brudd for alle som alt har integrasjonen, ikke en opprydding.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

import pytest
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.icon import async_get_icons

from custom_components.effektvakt.const import CONF_LAST_PROFIL, CONF_LASTER, DOMAIN

from .conftest import LAST, SWITCH_ID, lag_entry, lagre_maalt_time

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .testpakke import MockConfigEntry

MANIFEST = Path(__file__).resolve().parents[1] / "custom_components" / DOMAIN / "manifest.json"


class Entitet(NamedTuple):
    """Det registeret og tilstandsmaskinen har om en entitet."""

    noekkel: str
    navn: str
    device_class: str | None
    enhet: str | None
    state_class: str | None


FLATE_0_5_0: dict[str, Entitet] = {
    "binary_sensor.effektvakt_kutt_ned_anbefalt": Entitet(
        "kutt_ned_anbefalt", "Effektvakt Cut recommended", None, None, None
    ),
    "sensor.effektvakt_estimert_kuttenergi_resten_av_timen": Entitet(
        "estimert_kuttenergi_resten_av_timen",
        "Effektvakt Estimated reduction energy for the rest of the hour",
        None,
        "kWh",
        None,
    ),
    "sensor.effektvakt_kostnad_neste_trinn": Entitet(
        "kostnad_neste_trinn", "Effektvakt Cost of next tier", None, "kr/mnd", "measurement"
    ),
    "sensor.effektvakt_margin_til_neste_trinn": Entitet(
        "margin_til_neste_trinn", "Effektvakt Margin to next tier", "power", "kW", "measurement"
    ),
    "sensor.effektvakt_projisert_time_snitt": Entitet(
        "projisert_time_snitt", "Effektvakt Projected hourly average", "power", "kW", "measurement"
    ),
    "sensor.effektvakt_risiko_niva": Entitet(
        "risiko_niva", "Effektvakt Risk of reaching next tier", "enum", None, None
    ),
    "sensor.effektvakt_tilgjengelig_kutt": Entitet(
        "tilgjengelig_kutt", "Effektvakt Available load to cut", "power", "kW", "measurement"
    ),
    "sensor.effektvakt_topp_3_snitt_denne_maned": Entitet(
        "topp_3_snitt_denne_maned", "Effektvakt Top-3 average this month", "power", "kW", "measurement"
    ),
    "switch.effektvakt_automatikk": Entitet("automatikk", "Effektvakt Automatic load cutting", None, None, None),
}
# Enheten slik 0.5.0 skrev den, foer den ble merket som tjeneste.
ENHET_0_5_0 = {"name": "Effektvakt", "manufacturer": "Effektvakt", "model": "Kapasitetstrinn-styring"}


@pytest.fixture
def entry(hass: HomeAssistant, maalere: None, hass_storage: dict[str, Any]) -> MockConfigEntry:
    """Et oppsett med en last som har profil, saa alle entitetene opprettes."""
    entry = lag_entry(**{CONF_LASTER: [{**LAST, CONF_LAST_PROFIL: "auto"}]})
    lagre_maalt_time(hass_storage, entry)
    entry.add_to_hass(hass)
    return entry


async def _start(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_entitetene_er_de_samme_som_i_0_5_0(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await _start(hass, entry)
    funnet = {}
    for oppfoering in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id):
        attributter = hass.states.get(oppfoering.entity_id).attributes
        assert oppfoering.unique_id.startswith(f"{entry.entry_id}_")
        funnet[oppfoering.entity_id] = Entitet(
            noekkel=oppfoering.unique_id.removeprefix(f"{entry.entry_id}_"),
            navn=attributter["friendly_name"],
            device_class=attributter.get("device_class"),
            enhet=attributter.get("unit_of_measurement"),
            state_class=attributter.get("state_class"),
        )
    assert funnet == FLATE_0_5_0


async def test_enheten_og_brukerens_valg_overlever_oppdateringen(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Registeret har enheten fra 0.5.0, med rom, eget navn og en omdoept sensor."""
    enheter, entiteter = dr.async_get(hass), er.async_get(hass)
    rom = ar.async_get(hass).async_create("Teknisk rom")
    gammel = enheter.async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, entry.entry_id)}, **ENHET_0_5_0
    )
    enheter.async_update_device(gammel.id, area_id=rom.id, name_by_user="Strømvakten")
    foer = {}
    for entity_id, entitet in FLATE_0_5_0.items():
        plattform, objekt = entity_id.split(".")
        oppfoering = entiteter.async_get_or_create(
            plattform,
            DOMAIN,
            f"{entry.entry_id}_{entitet.noekkel}",
            suggested_object_id=objekt,
            config_entry=entry,
            device_id=gammel.id,
        )
        assert oppfoering.entity_id == entity_id
        foer[oppfoering.id] = entity_id
    omdoept = entiteter.async_update_entity("sensor.effektvakt_risiko_niva", new_entity_id="sensor.min_risiko")
    foer[omdoept.id] = omdoept.entity_id

    await _start(hass, entry)

    (enhet,) = dr.async_entries_for_config_entry(enheter, entry.entry_id)
    assert enhet.id == gammel.id
    assert enhet.identifiers == {(DOMAIN, entry.entry_id)}
    assert (enhet.area_id, enhet.name_by_user) == (rom.id, "Strømvakten")
    assert {felt: getattr(enhet, felt) for felt in ENHET_0_5_0} == ENHET_0_5_0
    etter = er.async_entries_for_config_entry(entiteter, entry.entry_id)
    assert {e.id: e.entity_id for e in etter} == foer
    assert {e.device_id for e in etter} == {gammel.id}


async def test_enheten_er_en_tjeneste_med_versjon(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await _start(hass, entry)
    (enhet,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert enhet.entry_type is dr.DeviceEntryType.SERVICE
    assert enhet.sw_version == json.loads(MANIFEST.read_text(encoding="utf-8"))["version"]


async def test_ikonet_til_hovedbryteren_kommer_fra_icons_json(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Samme ikon som foer, men uten aa staa i tilstanden."""
    await _start(hass, entry)
    ikoner = await async_get_icons(hass, "entity", integrations=[DOMAIN])
    noekkel = er.async_get(hass).async_get(SWITCH_ID).translation_key
    assert ikoner[DOMAIN]["switch"][noekkel]["default"] == "mdi:shield-home"
    assert "icon" not in hass.states.get(SWITCH_ID).attributes
