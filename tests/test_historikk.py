"""Dagsmaks fra timestatistikk: hvilke timer som teller, og hva de gjør med regnskapet."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.effektvakt.historikk import dagsmaks, timesnitt
from custom_components.effektvakt.timeregnskap import Timeregnskap, VentendeTime

OSLO = ZoneInfo("Europe/Oslo")
MAANED = datetime(2026, 11, 1, tzinfo=OSLO)


def _ts(dag: int, time: int) -> float:
    return datetime(2026, 11, dag, time, tzinfo=OSLO).timestamp()


def test_energimaaleren_gaar_foran_effekten():
    timer = timesnitt(
        energi=[{"start": _ts(2, 9), "change": 1.0}, {"start": _ts(2, 10), "change": 4.2}],
        effekt=[{"start": _ts(2, 9), "mean": 1.1}, {"start": _ts(2, 10), "mean": 4.0}],
    )
    assert timer == {_ts(2, 9): 1.1, _ts(2, 10): 4.2}


def test_timen_etter_en_pause_bruker_ikke_energien_fra_hele_pausen():
    """Uten rad for timen før kan 14 kWh være fem timers forbruk."""
    timer = timesnitt(
        energi=[{"start": _ts(2, 4), "change": 1.0}, {"start": _ts(2, 10), "change": 14.0}],
        effekt=[{"start": _ts(2, 10), "mean": 2.5}],
    )
    assert timer == {_ts(2, 10): 2.5}


@pytest.mark.parametrize("verdi", [None, -1.0, float("nan"), 5000.0])
def test_umulige_verdier_hoppes_over(verdi):
    assert timesnitt(energi=[], effekt=[{"start": _ts(2, 9), "mean": verdi}]) == {}


def test_dagen_er_lokal_og_timer_utenfor_vinduet_teller_ikke():
    timer = {
        MAANED.timestamp() - 3600: 9.0,  # siste time i oktober
        _ts(1, 0): 3.0,  # 23.00 UTC dagen før
        _ts(1, 18): 5.12345,
        _ts(3, 12): 4.0,
        _ts(3, 13): 8.0,  # timen Effektvakt selv holder på med
    }
    assert dagsmaks(timer, fra=MAANED, til=datetime(2026, 11, 3, 13, tzinfo=OSLO)) == {
        date(2026, 11, 1): 5.123,
        date(2026, 11, 3): 4.0,
    }


def _regnskap(naa: datetime) -> Timeregnskap:
    regnskap = Timeregnskap(current_month=naa.strftime("%Y-%m"))
    regnskap.current_hour_start = naa.replace(minute=0)
    return regnskap


def test_egen_maaling_senkes_aldri_og_andre_maaneder_roeres_ikke():
    naa = datetime(2026, 11, 5, 14, 30, tzinfo=OSLO)
    regnskap = _regnskap(naa)
    regnskap.daily_max_kw = {date(2026, 11, 2): 6.0, date(2026, 11, 3): 2.0}
    fra_statistikk = {date(2026, 11, 2): 5.0, date(2026, 11, 3): 4.0, date(2026, 11, 4): 3.0, date(2026, 10, 31): 9.0}
    assert regnskap.fyll_fra_historikk(fra_statistikk) == 2
    assert regnskap.daily_max_kw == {date(2026, 11, 2): 6.0, date(2026, 11, 3): 4.0, date(2026, 11, 4): 3.0}
    assert regnskap.fyll_fra_historikk(fra_statistikk) == 0


def test_en_time_som_venter_paa_maaleren_faller_tilbake_til_statistikken():
    naa = datetime(2026, 11, 5, 14, 1, tzinfo=OSLO)
    regnskap = _regnskap(naa)
    regnskap.ventende_time = VentendeTime(
        hour_start=naa.replace(hour=13, minute=0), kwh=5.0, estimat_kwh=5.0, dagsmaks_foer=0.0
    )
    assert regnskap.historikkvindu(now=naa) == (MAANED, naa.replace(hour=13, minute=0))
    regnskap.fyll_fra_historikk({naa.date(): 4.0})
    assert regnskap.ventende_time.dagsmaks_foer == 4.0


def test_vinduet_gaar_ikke_forbi_en_nullstilling():
    naa = datetime(2026, 11, 5, 14, 30, tzinfo=OSLO)
    regnskap = _regnskap(naa)
    nullstilt = naa - timedelta(days=1)
    regnskap.nullstill_topp_3(now=nullstilt)
    lest = Timeregnskap.fra_lagring(regnskap.til_lagring(), now=naa)
    assert lest.historikkvindu(now=naa) == (nullstilt, naa.replace(minute=0))
    lest.nullstilt = naa
    assert lest.historikkvindu(now=naa) is None
    # Nullstillingen gjelder måneden den ble gjort i.
    lest.nullstilt = MAANED - timedelta(days=3)
    assert lest.historikkvindu(now=naa) == (MAANED, naa.replace(minute=0))


def test_uten_en_time_i_gang_er_det_ingenting_aa_hente():
    naa = datetime(2026, 11, 5, 14, 30, tzinfo=OSLO)
    assert Timeregnskap(current_month="2026-11").historikkvindu(now=naa) is None
    assert _regnskap(datetime(2026, 11, 1, 0, 10, tzinfo=OSLO)).historikkvindu(now=naa.replace(day=1, hour=0)) is None
