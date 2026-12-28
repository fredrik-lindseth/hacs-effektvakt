"""Feltene dialogene faktisk viser, mot tekstene de skal ha.

``tests/test_translations.py`` sammenligner oversettelsesfilene med seg selv.
Her kommer feltlisten fra flytene, saa et nytt felt uten etikett eller
hjelpetekst feller testen selv om ingen har roert oversettelsene.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from homeassistant import config_entries

from custom_components.effektvakt.const import (
    CONF_DSO,
    CONF_LAST_EFFEKT_SENSOR,
    CONF_POWER_SENSOR,
    DOMAIN,
)

from .conftest import LAST_SENSOR, POWER_SENSOR

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .testpakke import MockConfigEntry

STRINGS = Path(__file__).resolve().parents[1] / "custom_components/effektvakt/strings.json"


def _sjekk(flyt: str, resultat: dict[str, Any], steg: str) -> None:
    assert resultat["step_id"] == steg
    tekst = json.loads(STRINGS.read_text(encoding="utf-8"))[flyt]["step"][steg]
    felter = {str(felt) for felt in resultat["data_schema"].schema}
    assert felter <= set(tekst["data"]), steg
    assert felter <= set(tekst["data_description"]), steg


async def test_feltene_i_oppsettet_har_tekst(hass: HomeAssistant) -> None:
    flyt = hass.config_entries.flow
    hass.states.async_set("sensor.hus_peak", "1500", {"unit_of_measurement": "W", "device_class": "power"})
    hass.states.async_set(POWER_SENSOR, "1500", {"unit_of_measurement": "W", "device_class": "power"})

    resultat = await flyt.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    _sjekk("config", resultat, "user")
    resultat = await flyt.async_configure(resultat["flow_id"], {CONF_DSO: "custom"})
    # Bekreftelsesfeltet vises foerst naar navnet paa sensoren ligner en topp.
    resultat = await flyt.async_configure(resultat["flow_id"], {CONF_POWER_SENSOR: "sensor.hus_peak"})
    assert len(resultat["data_schema"].schema) == 3
    _sjekk("config", resultat, "sensors")
    resultat = await flyt.async_configure(resultat["flow_id"], {CONF_POWER_SENSOR: POWER_SENSOR})
    _sjekk("config", resultat, "pricing")


@pytest.mark.parametrize("steg", ["innstillinger", "maaltrinn", "legg_til_last", "velg_last"])
async def test_feltene_i_configure_har_tekst(hass: HomeAssistant, oppsett: MockConfigEntry, steg: str) -> None:
    flyt = hass.config_entries.options
    resultat = await flyt.async_init(oppsett.entry_id)
    resultat = await flyt.async_configure(resultat["flow_id"], {"next_step_id": steg})
    _sjekk("options", resultat, steg)
    if steg == "velg_last":
        resultat = await flyt.async_configure(resultat["flow_id"], {CONF_LAST_EFFEKT_SENSOR: LAST_SENSOR})
        _sjekk("options", resultat, "rediger_last")
