"""Diagnostikk lastet ned gjennom HAs eget endepunkt, slik brukeren gjør det.

`tests/test_diagnostics.py` kaller vår funksjon direkte med en stubbet HA.
Her settes Effektvakt opp i en ekte Home Assistant med entitets-id-er,
friendly_name, entry-tittel, lastnavn og et enhetsnavn som alle bærer et
personnavn og en målepunkt-ID, lastvernet overtar en last for en automasjon
med samme slags navn, og filen hentes fra `/api/diagnostics`. Teksten som
kommer tilbake er det brukeren limer inn i en offentlig sak, med HAs egen
innpakning rundt, og ingen av sentinelene skal stå i den.
"""

from __future__ import annotations

import json
from http import HTTPStatus
from typing import TYPE_CHECKING, Any

from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.effektvakt.const import (
    CONF_BRUK_LASTPROFILER,
    CONF_DSO,
    CONF_ENERGY_SENSOR,
    CONF_LAST_BRYTER,
    CONF_LAST_DUTY_PCT,
    CONF_LAST_EFFEKT_SENSOR,
    CONF_LAST_NAVN,
    CONF_LAST_NOMINELL_W,
    CONF_LAST_PROFIL,
    CONF_LAST_TERSKEL_W,
    CONF_LASTER,
    CONF_POWER_SENSOR,
    DOMAIN,
    ENTRY_VERSION,
)
from custom_components.effektvakt.lastvern import DATA_LASTVERN

from .conftest import lagre_maalt_time

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant, ServiceCall

PERSON = "kari_nordmann"
MAALEPUNKT = "707057500012345678"
EFFEKT = f"sensor.{PERSON}_{MAALEPUNKT}_effekt"
ENERGI = f"sensor.{PERSON}_{MAALEPUNKT}_energi"
LAST_SENSOR = f"sensor.{PERSON}_bereder_effekt"
LAST_BRYTER = f"switch.{PERSON}_bereder"
VARME_BRYTER = f"climate.{PERSON}_stue"
EIER = f"automation.{PERSON}_lastvern"
TITTEL = f"Effektvakt Kari Nordmann Storgata 7 {MAALEPUNKT}"
MANUELT_NAVN = "Varmekabler hos Kari Nordmann"
ENHETSNAVN = f"Kari Nordmanns hus {MAALEPUNKT}"

FORBUDT: tuple[str, ...] = ("kari", "nordmann", MAALEPUNKT, "storgata")


def _tilstander(hass: HomeAssistant) -> None:
    hass.states.async_set(
        EFFEKT, "2500", {"unit_of_measurement": "W", "device_class": "power", "friendly_name": f"Kari {MAALEPUNKT}"}
    )
    hass.states.async_set(
        ENERGI,
        "12345.0",
        {
            "unit_of_measurement": "kWh",
            "device_class": "energy",
            "state_class": "total_increasing",
            "friendly_name": "Kari Nordmann Storgata 7",
        },
    )
    hass.states.async_set(
        LAST_SENSOR, "1800", {"unit_of_measurement": "W", "device_class": "power", "friendly_name": "Karis bereder"}
    )
    hass.states.async_set(LAST_BRYTER, "on", {"friendly_name": "Karis bereder"})
    hass.states.async_set(VARME_BRYTER, "heat", {"temperature": 21, "friendly_name": MANUELT_NAVN})


def _falske_brytertjenester(hass: HomeAssistant) -> None:
    """Bryteren finnes bare som tilstand. Registreres etter oppsettet, for
    switch-komponenten Effektvakt drar inn registrerer sine egne tjenester."""

    async def bryter(call: ServiceCall) -> None:
        hass.states.async_set(call.data["entity_id"], "off" if call.service == "turn_off" else "on")

    hass.services.async_register("switch", "turn_off", bryter)
    hass.services.async_register("switch", "turn_on", bryter)


def _entry(*, version: int = ENTRY_VERSION) -> MockConfigEntry:
    data: dict[str, Any] = {
        CONF_DSO: "bkk",
        CONF_POWER_SENSOR: EFFEKT,
        CONF_ENERGY_SENSOR: ENERGI,
        CONF_BRUK_LASTPROFILER: True,
        CONF_LASTER: [
            # Uten navn: coordinatoren henter friendly_name fra sensoren.
            {CONF_LAST_EFFEKT_SENSOR: LAST_SENSOR, CONF_LAST_BRYTER: LAST_BRYTER, CONF_LAST_TERSKEL_W: 1000.0},
            {
                CONF_LAST_NAVN: MANUELT_NAVN,
                CONF_LAST_BRYTER: VARME_BRYTER,
                CONF_LAST_TERSKEL_W: 100.0,
                CONF_LAST_PROFIL: "manuell",
                CONF_LAST_NOMINELL_W: 800.0,
                CONF_LAST_DUTY_PCT: 50.0,
            },
        ],
    }
    return MockConfigEntry(
        domain=DOMAIN,
        title=TITTEL,
        data=data,
        options={"rest_fra_gammel_versjon": EFFEKT},
        version=version,
        unique_id=f"{DOMAIN}_{EFFEKT}",
    )


async def _last_ned(hass: HomeAssistant, hass_client, entry: MockConfigEntry) -> str:
    assert await async_setup_component(hass, "diagnostics", {})
    await hass.async_block_till_done()
    klient = await hass_client()
    svar = await klient.get(f"/api/diagnostics/config_entry/{entry.entry_id}")
    assert svar.status == HTTPStatus.OK
    return await svar.text()


async def test_nedlastingen_har_ingen_personopplysninger(
    hass: HomeAssistant, hass_client, hass_storage: dict[str, Any]
) -> None:
    _tilstander(hass)
    entry = _entry()
    lagre_maalt_time(hass_storage, entry)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # Navnet brukeren har gitt enheten i HA.
    enheter = dr.async_get(hass)
    enhet_liste = dr.async_entries_for_config_entry(enheter, entry.entry_id)
    assert len(enhet_liste) == 1
    enheter.async_update_device(enhet_liste[0].id, name_by_user=ENHETSNAVN)

    # Lastvernet overtar bereder-bryteren for en automasjon med personnavn.
    _falske_brytertjenester(hass)
    await hass.services.async_call(
        DOMAIN, "styr_last", {"entity_id": LAST_BRYTER, "eier": EIER, "kutt": True}, blocking=True
    )
    hass.data[DATA_LASTVERN].tidligst_kutt[VARME_BRYTER] = 1_781_534_100.0
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    tekst = await _last_ned(hass, hass_client, entry)

    funn = [ord_ for ord_ in FORBUDT if ord_ in tekst.lower()]
    assert funn == [], f"nedlastingen inneholder {funn}"

    # Filen skal fortsatt forklare oppsettet, ellers er den trygg fordi den er tom.
    data = json.loads(tekst)["data"]
    assert data["lastet"] is True
    assert data["config_entry"]["tittel_alias"] == "tittel_1"
    assert data["config_entry"]["options_felt_antall"] == 1
    bereder = data["laster"][0]
    kutt = data["lastvern"]["aktive_kutt"]
    assert len(kutt) == 1
    assert kutt[0]["last_alias"] == "last_1"
    assert kutt[0]["aktuator_alias"] == bereder["bryter_alias"]
    assert kutt[0]["eier_alias"].startswith("automation.alias_")
    assert data["lastvern"]["tidligst_kutt"][0]["last_alias"] == "last_2"
    kilder = data["coordinator"]["data"]["kutt_kilder"]
    assert kilder[0]["bryter_alias"] == bereder["bryter_alias"]
    assert kilder[0]["bryter_paa"] is False
    assert data["inndata"]["effekt"]["entitet_alias"].startswith("sensor.alias_")


async def test_nedlasting_fra_et_oppsett_som_ikke_er_lastet(hass: HomeAssistant, hass_client) -> None:
    """Den som ber om filen har ofte et oppsett som nettopp feilet.

    En entry fra en nyere versjon avvises av migreringen, så integrasjonen er
    satt opp mens entryen står uten coordinator.
    """
    _tilstander(hass)
    entry = _entry(version=ENTRY_VERSION + 1)
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    tekst = await _last_ned(hass, hass_client, entry)

    assert [ord_ for ord_ in FORBUDT if ord_ in tekst.lower()] == []
    data = json.loads(tekst)["data"]
    assert data["lastet"] is False
    assert data["coordinator"] is None
    assert [last["alias"] for last in data["laster"]] == ["last_1", "last_2"]
