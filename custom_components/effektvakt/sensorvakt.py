"""Sier fra naar effekt- eller energisensoren i oppsettet ikke finnes lenger.

Oppsettet peker paa sensorene med entitets-ID. Doepes en sensor om eller
slettes, gaar raadene til ukjent og blir der, og ingenting i Home Assistant
peker paa hvorfor. En sensor som finnes, men er `unavailable`, er noe annet:
den kommer tilbake av seg selv og gir ingen melding.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.start import async_at_started
from homeassistant.util import dt as dt_util

from .const import CONF_ENERGY_SENSOR, CONF_POWER_SENSOR
from .reparasjoner import ISSUE_EFFEKTSENSOR_BORTE, ISSUE_ENERGISENSOR_BORTE, sett_repair

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

SJEKK_INTERVALL = timedelta(minutes=1)
# Sammenhengende fravaer foer brukeren faar beskjed, regnet tidligst fra HA er
# ferdig startet. Sensorer uten unique_id finnes ikke i registeret og er helt
# borte til integrasjonen deres har svart, baade ved oppstart og omlasting.
BORTE_GRENSE = timedelta(minutes=5)


class Sensorvakt:
    """Foelger med paa om sensorene til ett oppsett finnes."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self._hass = hass
        self._entry = entry
        self._borte_siden: dict[str, datetime] = {}
        self._meldt: set[str] = set()

    def start(self) -> None:
        """Begynn naar HA er ferdig startet, og stopp naar oppsettet lastes ut."""
        self._entry.async_on_unload(async_at_started(self._hass, self._start_sjekk))

    @callback
    def _start_sjekk(self, _hass: HomeAssistant) -> None:
        self._entry.async_on_unload(async_track_time_interval(self._hass, self._sjekk, SJEKK_INTERVALL))
        self._sjekk(dt_util.utcnow())

    @callback
    def _sjekk(self, naa: datetime) -> None:
        self._sjekk_sensor(CONF_POWER_SENSOR, ISSUE_EFFEKTSENSOR_BORTE, ir.IssueSeverity.ERROR, naa=naa)
        self._sjekk_sensor(CONF_ENERGY_SENSOR, ISSUE_ENERGISENSOR_BORTE, ir.IssueSeverity.WARNING, naa=naa)

    def _sjekk_sensor(self, felt: str, noekkel: str, severity: ir.IssueSeverity, *, naa: datetime) -> None:
        entity_id: str | None = self._entry.data.get(felt)
        borte = bool(entity_id) and not self._finnes(str(entity_id))
        if borte and naa - self._borte_siden.setdefault(noekkel, naa) < BORTE_GRENSE:
            # For tidlig aa si noe. En melding fra foer en omlasting faar staa.
            return
        if not borte:
            self._borte_siden.pop(noekkel, None)
            self._meldt.discard(noekkel)
        elif noekkel not in self._meldt:
            self._meldt.add(noekkel)
            _LOGGER.warning("Finner ikke %s, som Effektvakt-oppsettet bruker. Se Reparasjoner", entity_id)
        sett_repair(
            self._hass,
            self._entry,
            noekkel=noekkel,
            aktiv=borte,
            severity=severity,
            placeholders={"entity_id": str(entity_id)},
        )

    def _finnes(self, entity_id: str) -> bool:
        return self._hass.states.get(entity_id) is not None or er.async_get(self._hass).async_get(entity_id) is not None
