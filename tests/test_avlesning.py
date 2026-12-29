"""Tester for sensoravlesningen i avlesning.py."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from custom_components.effektvakt.avlesning import (
    power_report_is_current,
    read_energy_kwh,
    read_power_kw,
    read_state_timestamp,
    read_switch_on,
)
from tests.conftest import make_hass_with_states, make_state

NAA = datetime(2026, 6, 15, 12, 0, 0)


def test_read_power_kw_fra_watt():
    hass = MagicMock()
    hass.states.get.return_value = make_state("2500", unit="W")
    assert read_power_kw(hass, "sensor.p") == 2.5


def test_read_power_kw_fra_kw():
    hass = MagicMock()
    hass.states.get.return_value = make_state("3.2", unit="kW")
    assert read_power_kw(hass, "sensor.p") == 3.2


def test_read_power_kw_ukjent_unit_returnerer_none():
    hass = MagicMock()
    hass.states.get.return_value = make_state("1", unit="VA")
    assert read_power_kw(hass, "sensor.p") is None


def test_read_power_kw_unavailable_returnerer_none():
    hass = MagicMock()
    hass.states.get.return_value = make_state("unavailable", unit="W")
    assert read_power_kw(hass, "sensor.p") is None


def test_read_power_kw_ingen_sensor_returnerer_none():
    hass = MagicMock()
    assert read_power_kw(hass, None) is None


def test_read_energy_kwh_fra_kwh():
    hass = MagicMock()
    hass.states.get.return_value = make_state("124523.105", unit="kWh")
    assert read_energy_kwh(hass, "sensor.e") == 124523.105


def test_read_energy_kwh_fra_wh():
    hass = MagicMock()
    hass.states.get.return_value = make_state("124523105", unit="Wh")
    assert read_energy_kwh(hass, "sensor.e") == 124523.105


@pytest.mark.parametrize("verdi", ["", "to kilowatt", "nan", "inf", "-inf", "unknown"])
def test_effekt_som_ikke_er_et_tall_er_ukjent(verdi):
    assert read_power_kw(make_hass_with_states({"sensor.p": make_state(verdi, unit="W")}), "sensor.p") is None


@pytest.mark.parametrize(("verdi", "enhet"), [("100001", "W"), ("100.1", "kW"), ("-100.1", "kW")])
def test_urimelig_hoey_effekt_er_ukjent(verdi, enhet):
    assert read_power_kw(make_hass_with_states({"sensor.p": make_state(verdi, unit=enhet)}), "sensor.p") is None


@pytest.mark.parametrize("verdi", ["", "mange", "nan", "inf", "-0.1", "unavailable", "unknown"])
def test_maalerstand_som_ikke_er_et_gyldig_tall_er_ukjent(verdi):
    assert read_energy_kwh(make_hass_with_states({"sensor.e": make_state(verdi, unit="kWh")}), "sensor.e") is None


def test_maalerstand_med_feil_enhet_er_ukjent():
    """MWh lest som kWh ville gitt en time tusen ganger for liten."""
    assert read_energy_kwh(make_hass_with_states({"sensor.e": make_state("124", unit="MWh")}), "sensor.e") is None


@pytest.mark.parametrize("entity_id", [None, "", "sensor.finnes_ikke"])
def test_uten_entitet_er_alt_ukjent(entity_id):
    hass = make_hass_with_states({})
    assert read_energy_kwh(hass, entity_id) is None
    assert read_switch_on(hass, entity_id) is None
    assert read_state_timestamp(hass, entity_id, now=NAA) is None


def test_tidsstempelet_er_da_verdien_ble_endret():
    endret = NAA - timedelta(seconds=13)
    hass = make_hass_with_states({"sensor.e": make_state("1", last_changed=endret)})
    assert read_state_timestamp(hass, "sensor.e", now=NAA) == endret


def test_manglende_tidsstempel_er_ukjent():
    assert read_state_timestamp(make_hass_with_states({"sensor.e": make_state("1")}), "sensor.e", now=NAA) is None


def test_tidsstempel_som_ikke_kan_sammenlignes_med_naa_er_ukjent():
    hass = make_hass_with_states({"sensor.e": make_state("1", last_changed=NAA.replace(tzinfo=UTC))})
    assert read_state_timestamp(hass, "sensor.e", now=NAA) is None


def test_tidsstempel_som_ikke_kan_gjoeres_lokalt_er_ukjent(monkeypatch):
    monkeypatch.setattr("custom_components.effektvakt.avlesning.dt_util_module.as_local", lambda _tid: None)
    hass = make_hass_with_states({"sensor.e": make_state("1", last_changed=NAA)})
    assert read_state_timestamp(hass, "sensor.e", now=NAA) is None


@pytest.mark.parametrize(
    ("rapport", "fersk"),
    [
        ({"last_reported": NAA - timedelta(seconds=120)}, True),
        ({"last_reported": NAA - timedelta(seconds=121)}, False),
        ({"last_reported": NAA + timedelta(seconds=1)}, False),
        # Uten last_reported avgjoer last_updated.
        ({"last_updated": NAA - timedelta(seconds=121)}, False),
        ({"last_reported": NAA - timedelta(seconds=1), "last_updated": NAA - timedelta(hours=1)}, True),
        # Alderen er ukjent. Verdien valideres likevel av read_power_kw.
        ({}, True),
        # Kan ikke sammenlignes med naa.
        ({"last_reported": NAA.replace(tzinfo=UTC)}, False),
    ],
)
def test_rapporten_er_fersk_i_to_minutter(rapport, fersk):
    assert power_report_is_current(SimpleNamespace(**rapport), now=NAA) is fersk
