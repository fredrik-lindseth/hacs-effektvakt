"""Pytest configuration, shared helpers og fixtures for Effektvakt-tester.

Mocker hele Home Assistant-stacken slik at vi slipper å installere HA
i CI. Følger samme mønster som strømkalkulator.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "custom_components"))

# Fra en worktree setter git GIT_DIR og GIT_INDEX_FILE for pre-push-hooken.
# Arver testene dem, skriver de som lager egne prøverepoer i det ekte repoet.
for _navn in [n for n in os.environ if n.startswith("GIT_")]:
    del os.environ[_navn]

# Mock Home Assistant-moduler før vi importerer vår kode
sys.modules["homeassistant"] = MagicMock()


class _HomeAssistantError(Exception):
    """Tjenestefeil i enhetstester; ekte HA testes separat."""


class _ServiceValidationError(_HomeAssistantError):
    """Valideringsfeil fra en tjeneste."""


_exceptions_mod = MagicMock()
_exceptions_mod.HomeAssistantError = _HomeAssistantError
_exceptions_mod.ServiceValidationError = _ServiceValidationError
_exceptions_mod.Unauthorized = type("Unauthorized", (_HomeAssistantError,), {})
sys.modules["homeassistant.exceptions"] = _exceptions_mod


_const_mod = MagicMock()
_const_mod.STATE_OFF = "off"
_const_mod.STATE_ON = "on"
sys.modules["homeassistant.const"] = _const_mod
sys.modules["homeassistant.core"] = MagicMock()
sys.modules["homeassistant.auth"] = MagicMock()
sys.modules["homeassistant.auth.permissions"] = MagicMock()
_policy_mod = MagicMock()
_policy_mod.POLICY_CONTROL = "control"
sys.modules["homeassistant.auth.permissions.const"] = _policy_mod
sys.modules["homeassistant.config_entries"] = MagicMock()
sys.modules["homeassistant.data_entry_flow"] = MagicMock()
sys.modules["homeassistant.loader"] = MagicMock()

_helpers_mod = MagicMock()
sys.modules["homeassistant.helpers"] = _helpers_mod
sys.modules["homeassistant.helpers.device_registry"] = MagicMock()
sys.modules["homeassistant.helpers.event"] = MagicMock()
sys.modules["homeassistant.helpers.start"] = MagicMock()
sys.modules["homeassistant.helpers.storage"] = MagicMock()

# entity_registry og issue_registry hentes som `from homeassistant.helpers import
# ...`, saa stubbene maa ligge som attributter paa helpers-pakken og ikke bare i
# sys.modules. Ellers gir MagicMock-pakken fra seg et nytt objekt per oppslag, og
# testene kan ikke se hva koden kalte.
_entity_registry_mod = MagicMock()
_helpers_mod.entity_registry = _entity_registry_mod
sys.modules["homeassistant.helpers.entity_registry"] = _entity_registry_mod

_issue_registry_mod = MagicMock()
_helpers_mod.issue_registry = _issue_registry_mod
sys.modules["homeassistant.helpers.issue_registry"] = _issue_registry_mod


# DataUpdateCoordinator must be a real class so subclasses work with normal
# __setattr__ semantics. A MagicMock base intercepts attribute assignments.
class _DataUpdateCoordinatorStub:
    update_interval = None

    def __init__(self, hass, logger, *, name, update_interval=None):
        self.hass = hass
        self.logger = logger
        self.name = name
        self.update_interval = update_interval

    def async_add_listener(self, _update_callback, _context=None):
        return lambda: None


class _EntityStub:
    """Ekte klasse, ellers kan ikke entity.py arve fra den."""


class _CoordinatorEntityStub(_EntityStub):
    """Minimal stub for CoordinatorEntity so subclasses can use normal __setattr__."""

    def __class_getitem__(cls, _coordinator):
        return cls

    def __init__(self, coordinator) -> None:
        self.coordinator = coordinator


class _SensorEntityStub:
    """Minimal stub for SensorEntity. Mirrors HA's _attr_* property pattern."""

    @property
    def native_unit_of_measurement(self) -> str | None:
        return getattr(self, "_attr_native_unit_of_measurement", None)

    @property
    def state_class(self):
        return getattr(self, "_attr_state_class", None)

    @property
    def device_class(self):
        return getattr(self, "_attr_device_class", None)


class _BinarySensorEntityStub:
    """Minimal stub for BinarySensorEntity."""


class _SwitchEntityStub:
    """Minimal stub for SwitchEntity."""

    @property
    def is_on(self) -> bool | None:
        return getattr(self, "_attr_is_on", None)

    def async_write_ha_state(self) -> None:
        """HA skriver til state machine her. Testene leser is_on direkte."""


class _RestoreEntityStub:
    """Minimal stub for RestoreEntity. Tester overstyrer async_get_last_state."""

    async def async_added_to_hass(self) -> None:
        """Ingen plattform aa melde seg inn i under test."""

    async def async_get_last_state(self):
        return None


_update_coordinator_mod = MagicMock()
_update_coordinator_mod.DataUpdateCoordinator = _DataUpdateCoordinatorStub
_update_coordinator_mod.CoordinatorEntity = _CoordinatorEntityStub
sys.modules["homeassistant.helpers.update_coordinator"] = _update_coordinator_mod

_entity_mod = MagicMock()
_entity_mod.Entity = _EntityStub
sys.modules["homeassistant.helpers.entity"] = _entity_mod
sys.modules["homeassistant.helpers.selector"] = MagicMock()

_sensor_mod = MagicMock()
_sensor_mod.SensorEntity = _SensorEntityStub
_sensor_mod.SensorDeviceClass = MagicMock()
_sensor_mod.SensorStateClass = MagicMock()
# Ekte verdi, ikke MagicMock: entitetene bygger entity_id av den, og en
# MagicMock ville gjort testen av id-ene innholdslos.
_sensor_mod.ENTITY_ID_FORMAT = "sensor.{}"
sys.modules["homeassistant.components.sensor"] = _sensor_mod

_binary_sensor_mod = MagicMock()
_binary_sensor_mod.BinarySensorEntity = _BinarySensorEntityStub
_binary_sensor_mod.BinarySensorDeviceClass = MagicMock()
_binary_sensor_mod.ENTITY_ID_FORMAT = "binary_sensor.{}"
sys.modules["homeassistant.components.binary_sensor"] = _binary_sensor_mod

_switch_mod = MagicMock()
_switch_mod.SwitchEntity = _SwitchEntityStub
_switch_mod.ENTITY_ID_FORMAT = "switch.{}"
sys.modules["homeassistant.components.switch"] = _switch_mod

_restore_state_mod = MagicMock()
_restore_state_mod.RestoreEntity = _RestoreEntityStub
sys.modules["homeassistant.helpers.restore_state"] = _restore_state_mod


class StaticPathConfigStub:
    """Speiler HA sin StaticPathConfig slik at testene kan lese feltene."""

    def __init__(self, url_path: str, path: str, cache_headers: bool = True) -> None:
        self.url_path = url_path
        self.path = path
        self.cache_headers = cache_headers


_http_mod = MagicMock()
_http_mod.StaticPathConfig = StaticPathConfigStub
sys.modules["homeassistant.components.http"] = _http_mod

_frontend_mod = MagicMock()
sys.modules["homeassistant.components.frontend"] = _frontend_mod


def _identity(func):
    return func


def _identity_decorator(*_args, **_kwargs):
    """websocket_command(schema) skal gi tilbake handleren uroert."""
    return _identity


_websocket_api_mod = MagicMock()
_websocket_api_mod.websocket_command = _identity_decorator
_websocket_api_mod.async_response = _identity
_websocket_api_mod.ERR_NOT_FOUND = "not_found"
sys.modules["homeassistant.components.websocket_api"] = _websocket_api_mod

# `from homeassistant.components import frontend, websocket_api` slaar opp
# attributter paa pakken, ikke i sys.modules, saa de maa settes eksplisitt.
_components_mod = MagicMock()
_components_mod.sensor = _sensor_mod
_components_mod.binary_sensor = _binary_sensor_mod
_components_mod.switch = _switch_mod
_components_mod.http = _http_mod
_components_mod.frontend = _frontend_mod
_components_mod.websocket_api = _websocket_api_mod
sys.modules["homeassistant.components"] = _components_mod

_dt_util_mock = MagicMock()
_dt_util_mock.now.return_value = datetime(2026, 6, 15, 12, 0, 0)
# Testene kjører i naiv tid. as_local skal da la tidsstempelet stå som det er,
# ikke gi tilbake en MagicMock koden ikke kan sammenligne noe med.
_dt_util_mock.as_local = lambda tid: tid
_ha_util_mock = MagicMock()
_ha_util_mock.dt = _dt_util_mock
sys.modules["homeassistant.util"] = _ha_util_mock
sys.modules["homeassistant.util.dt"] = _dt_util_mock


def make_state(
    value,
    *,
    unit: str | None = None,
    state_class: str | None = None,
    friendly_name: str | None = None,
    last_changed: datetime | None = None,
):
    """Mock HA state-objekt.

    last_changed er None som standard, altså en MagicMock coordinatoren ikke
    kjenner igjen som en datetime. Da faller den tilbake på tidspunktet for
    ticket, slik den gjør mot en integrasjon som ikke setter tidsstempel.
    """
    state = MagicMock()
    state.state = str(value)
    state.attributes = {}
    if last_changed is not None:
        state.last_changed = last_changed
    if unit is not None:
        state.attributes["unit_of_measurement"] = unit
    if state_class is not None:
        state.attributes["state_class"] = state_class
    if friendly_name is not None:
        state.attributes["friendly_name"] = friendly_name
    return state


def make_entry(
    entry_id: str = "test_entry",
    dso: str = "bkk",
    power_sensor: str = "sensor.power",
    energy_sensor: str | None = "sensor.energy",
    safety_buffer_kw: float = 1.0,
    min_risiko_for_kutt: str = "like_under_terskel",
    risiko_holdetid_minutter: int = 5,
    kapasitetstrinn_custom: list | None = None,
):
    """Mock config entry med Effektvakt-defaults."""
    entry = MagicMock()
    entry.entry_id = entry_id
    entry.data = {
        "dso": dso,
        "power_sensor": power_sensor,
        "energy_sensor": energy_sensor,
        "safety_buffer_kw": safety_buffer_kw,
        "min_risiko_for_kutt": min_risiko_for_kutt,
        "risiko_holdetid_minutter": risiko_holdetid_minutter,
    }
    if kapasitetstrinn_custom is not None:
        entry.data["kapasitetstrinn_custom"] = kapasitetstrinn_custom
    return entry


def maalt_fra_timestart(coord, naa: datetime) -> None:
    """La timen `naa` ligger i være målt sammenhengende fra timestart, uten energi brukt.

    Første tick for en fersk coordinator midt i timen gir et hull fra
    timestart, og et hull på mer enn fem minutter gjør rådene ukjente. Tester
    som handler om noe annet enn målehull, starter derfor her.
    """
    regnskap = coord._regnskap
    regnskap.current_hour_start = naa.replace(minute=0, second=0, microsecond=0)
    regnskap.dekket_fra = regnskap.current_hour_start
    regnskap.siste_effekt_ts = naa
    regnskap.siste_dekket_ts = naa


def make_hass_with_states(states: dict[str, object]):
    """Mock hass-objekt med states.get som leter i en gitt dict."""
    hass = MagicMock()
    hass.states.get = lambda entity_id: states.get(entity_id)
    return hass


@pytest.fixture
def hass():
    """Default hass-mock."""
    return make_hass_with_states({})


@pytest.fixture
def entry():
    """Default config entry."""
    return make_entry()
