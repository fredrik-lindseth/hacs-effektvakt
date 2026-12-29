"""Oppgradering fra 0.4.0 med lagringen slik 0.4.0 skrev den.

Timeregnskapet under er skrevet av koden på taggen v0.4.0, ikke av dagens
`til_lagring`. Det mangler derfor alle felt som har kommet til siden, og
lastkuttet mangler `start`. Spørsmålet er om et oppsett som har gått en måned
på 0.4.0, kommer opp med måneden i behold og kobler inn lasten det eide, uten
at brukeren gjør noe.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

import pytest
from homeassistant.helpers import issue_registry as ir

from custom_components.effektvakt.const import DOMAIN
from custom_components.effektvakt.lastvern import DATA_LASTVERN

from .conftest import ALLE_ENTITETER, ENERGY_SENSOR, LAST_BRYTER, LAST_SENSOR, POWER_SENSOR, lag_entry
from .testpakke import async_fire_time_changed

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant, ServiceCall

OSLO = ZoneInfo("Europe/Oslo")
NAA = datetime(2026, 12, 30, 14, 31, tzinfo=OSLO)
TOPP_3 = "sensor.effektvakt_topp_3_snitt_denne_maned"
KOSTNAD = "sensor.effektvakt_kostnad_neste_trinn"

TIMEREGNSKAP_0_4_0: dict[str, Any] = {
    "current_month": "2026-12",
    "daily_max_kw": {
        "2026-12-03": 4.812,
        "2026-12-11": 5.304,
        "2026-12-19": 3.95,
        "2026-12-28": 2.0,
        "2026-12-29": 5.98,
        "2026-12-30": 2.0,
    },
    "current_hour_kwh": 0.9999999999999991,
    "current_hour_start": "2026-12-30T14:00:00+01:00",
    "estimert_siden_maaler_kwh": 0.0,
    "siste_maaler_kwh": 23573.01,
    "siste_maaler_ts": "2026-12-30T14:30:00+01:00",
    "siste_effekt_kw": 2.0,
    "siste_effekt_ts": "2026-12-30T14:30:00+01:00",
    "dekket_fra": "2026-12-30T14:00:00+01:00",
    "ventende_time": None,
    "previous_month_top_3_snitt_kw": 4.2,
    "previous_month_name": "2026-11",
    "hysterese_state": {"nivå": "god_margin", "pending_nivå": None, "pending_since": None},
}
DAGER = {date.fromisoformat(dag): kw for dag, kw in TIMEREGNSKAP_0_4_0["daily_max_kw"].items()}


def _lager(noekkel: str, data: dict[str, Any]) -> dict[str, Any]:
    return {"version": 1, "minor_version": 1, "key": noekkel, "data": data}


@pytest.fixture
async def fra_0_4_0(hass: HomeAssistant, maalere: None, hass_storage: dict[str, Any], freezer, request) -> Any:
    """Et oppsett fra 0.4.0 som eide et kutt da Home Assistant ble startet på nytt.

    Starter ett minutt etter siste lagring, om testen ikke ber om noe annet.
    """
    await hass.config.async_set_time_zone("Europe/Oslo")
    freezer.move_to(getattr(request, "param", NAA))
    for sensor in (POWER_SENSOR, ENERGY_SENSOR, LAST_SENSOR):
        state = hass.states.get(sensor)
        verdi = "23573.02" if sensor == ENERGY_SENSOR else state.state
        hass.states.async_set(sensor, verdi, state.attributes, force_update=True)
    hass.states.async_set(LAST_BRYTER, "off")
    entry = lag_entry()
    hass_storage[f"{DOMAIN}_{entry.entry_id}"] = _lager(f"{DOMAIN}_{entry.entry_id}", {"data": TIMEREGNSKAP_0_4_0})
    hass_storage[DATA_LASTVERN] = _lager(
        DATA_LASTVERN,
        {
            "kutt": {
                LAST_BRYTER: {
                    "eier": "automation.kutt_bereder",
                    "frist": NAA.replace(hour=15, minute=0).timestamp(),
                    "min_paatid": 300.0,
                    "original": None,
                    "kutt_temp": None,
                    "slipp": False,
                }
            },
            "tidligst_kutt": {},
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_maaneden_og_entitetene_er_i_behold(hass: HomeAssistant, fra_0_4_0: Any) -> None:
    regnskap = fra_0_4_0.runtime_data._regnskap
    assert regnskap.daily_max_kw == DAGER
    assert regnskap.previous_month_top_3_snitt_kw == 4.2
    assert regnskap.current_hour_kwh == pytest.approx(1.0, abs=0.02), (
        "timen vi står i skal fortsette, ikke begynne på null"
    )
    for entitet in ALLE_ENTITETER:
        assert hass.states.get(entitet) is not None, entitet
    assert float(hass.states.get(TOPP_3).state) == pytest.approx((5.98 + 5.304 + 4.812) / 3, abs=0.001)
    assert hass.states.get("sensor.effektvakt_risiko_niva").state not in ("unknown", "unavailable")
    assert not [sak for sak in ir.async_get(hass).issues.values() if sak.domain == DOMAIN]


async def test_kuttet_0_4_0_eide_kobles_inn_etter_omstarten(hass: HomeAssistant, fra_0_4_0: Any, freezer) -> None:
    # Oppsettet laster den ekte switch-plattformen. Lasten her er ingen ekte entitet.
    async def bryter(call: ServiceCall) -> None:
        hass.states.async_set(call.data["entity_id"], "on" if call.service == "turn_on" else "off")

    hass.services.async_register("switch", "turn_on", bryter)
    freezer.tick(timedelta(seconds=30))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.is_state(LAST_BRYTER, "on")
    assert LAST_BRYTER not in hass.data[DATA_LASTVERN].kutt


@pytest.mark.parametrize("fra_0_4_0", [datetime(2026, 12, 31, 23, 59, 30, tzinfo=OSLO)], indirect=True)
async def test_nyttaar_arkiverer_desember_og_bytter_tariff(hass: HomeAssistant, fra_0_4_0: Any, freezer) -> None:
    """Oppgradert på nyttårsaften: desember slik 0.4.0 målte den, blir gulvet januar starter med."""
    assert hass.states.get(KOSTNAD).attributes["kapasitetstrinn"][0][1] == 155.0
    for _ in range(4):
        freezer.tick(timedelta(seconds=20))
        for sensor in (POWER_SENSOR, ENERGY_SENSOR, LAST_SENSOR):
            state = hass.states.get(sensor)
            hass.states.async_set(sensor, state.state, state.attributes, force_update=True)
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    assert datetime.now(UTC).astimezone(OSLO).date() == date(2027, 1, 1)
    regnskap = fra_0_4_0.runtime_data._regnskap
    assert regnskap.current_month == "2027-01"
    assert regnskap.previous_month_name == "2026-12"
    assert regnskap.previous_month_top_3_snitt_kw == pytest.approx((5.98 + 5.304 + 4.812) / 3, abs=0.001)
    assert fra_0_4_0.runtime_data.trinn_oppsett.gyldig_fra == "2027-01-01"
    assert hass.states.get(KOSTNAD).attributes["kapasitetstrinn"][0][1] == 200.0
