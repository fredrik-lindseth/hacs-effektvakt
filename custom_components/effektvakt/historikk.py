"""Månedens dagsmaks fra recorderens langtidsstatistikk.

Ansvar i en setning: gjør timestatistikk om til høyeste timesnitt per dag, for
timene før Effektvakt begynte å måle selv.

Utvelgelsen er ren. Bare `hent_dagsmaks` rører Home Assistant, og den spør på
recorderens egen tråd.
"""

from __future__ import annotations

import logging
import math
from datetime import datetime, timedelta
from functools import partial
from typing import TYPE_CHECKING

from .const import MAX_POWER_CLAMP_W

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping
    from datetime import date
    from typing import Any

    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)
_TIME_S = 3600


def _gyldig(kw: object) -> float | None:
    """Timesnittet i kW, eller None når tallet ikke kan være en bolig."""
    if not isinstance(kw, int | float) or not math.isfinite(kw):
        return None
    return float(kw) if 0 <= kw <= MAX_POWER_CLAMP_W / 1000 else None


def timesnitt(*, energi: Iterable[Mapping[str, Any]], effekt: Iterable[Mapping[str, Any]]) -> dict[float, float]:
    """kW per time, med timens start i sekunder som nøkkel.

    Energimåleren går foran, for nettselskapet avregner kWh per time. Raden for
    en time teller bare når timen før også har en rad: har Home Assistant vært
    nede, ligger alt som ble brukt imens på den første timen etterpå.
    """
    ut = {rad["start"]: kw for rad in effekt if (kw := _gyldig(rad.get("mean"))) is not None}
    rader = {rad["start"]: rad for rad in energi}
    for start, rad in rader.items():
        kw = _gyldig(rad.get("change"))
        if kw is not None and start - _TIME_S in rader:
            ut[start] = kw
    return ut


def dagsmaks(timer: Mapping[float, float], *, fra: datetime, til: datetime) -> dict[date, float]:
    """Høyeste timesnitt per lokal dag, for hele timer i [fra, til)."""
    ut: dict[date, float] = {}
    for start, kw in timer.items():
        if fra.timestamp() <= start and start + _TIME_S <= til.timestamp():
            dag = datetime.fromtimestamp(start, fra.tzinfo).date()
            ut[dag] = max(ut.get(dag, 0.0), round(kw, 3))
    return {dag: kw for dag, kw in ut.items() if kw > 0}


async def hent_dagsmaks(
    hass: HomeAssistant, *, effektsensor: str | None, energisensor: str | None, fra: datetime, til: datetime
) -> dict[date, float] | None:
    """Dagsmaksene fra statistikken, eller None når recorder ikke kan svare."""
    if "recorder" not in hass.config.components:
        return None
    try:
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period

        rader = await get_instance(hass).async_add_executor_job(
            partial(
                statistics_during_period,
                hass,
                fra - timedelta(hours=1),
                til,
                {sensor for sensor in (effektsensor, energisensor) if sensor},
                "hour",
                {"energy": "kWh", "power": "kW"},
                {"mean", "change"},
            )
        )
    except Exception:  # Recorder kan være på vei opp eller stengt under utlasting.
        _LOGGER.warning("Kunne ikke lese månedens dagsmaks fra statistikken", exc_info=True)
        return None
    return dagsmaks(
        timesnitt(energi=rader.get(energisensor or "", []), effekt=rader.get(effektsensor or "", [])), fra=fra, til=til
    )
