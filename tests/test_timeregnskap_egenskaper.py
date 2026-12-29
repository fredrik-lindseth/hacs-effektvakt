"""Egenskapstester for det timeregnskapet leser inn: lagringen og måleren.

Lagringsfilen kan være skrevet av en eldre versjon, redigert for hånd eller
avbrutt halvveis, og måleren kan melde hva som helst. Uansett skal regnskapet
la seg lese, telle videre og skrive en fil det kan lese igjen, og ingen verdi
skal bli noe annet enn et endelig tall.
"""

from __future__ import annotations

import json
import math
from datetime import date, datetime, timedelta

from hypothesis import given
from hypothesis import strategies as st

from custom_components.effektvakt.timeregnskap import Timeregnskap

NAA = datetime(2026, 12, 1, 10, 21, 0)
NOEKLER = sorted(Timeregnskap(current_month="2026-12").til_lagring())

TIDER = st.datetimes(min_value=datetime(2026, 11, 28), max_value=datetime(2026, 12, 3)).map(datetime.isoformat)
TALL = st.one_of(st.integers(-(10**6), 10**6), st.floats(-1e6, 1e6), st.sampled_from(["nan", "inf", "3.5", ""]))
SKALAR = st.one_of(st.none(), st.booleans(), TALL, TIDER, st.text(max_size=8))
DAGER = st.dictionaries(st.one_of(st.dates().map(str), st.text(max_size=8)), SKALAR, max_size=4)
VERDI = st.one_of(
    SKALAR,
    DAGER,
    st.lists(st.one_of(SKALAR, st.lists(TIDER, min_size=2, max_size=2)), max_size=4),
    st.fixed_dictionaries({"hour_start": TIDER}, optional={"kwh": SKALAR, "estimat_kwh": SKALAR, "dekket_fra": SKALAR}),
)
LAGRING = st.dictionaries(st.sampled_from([*NOEKLER, "energy_at_hour_start"]), VERDI, max_size=len(NOEKLER) + 1)


def _tall_i(verdi: object) -> list[float]:
    if isinstance(verdi, dict):
        return [tall for v in verdi.values() for tall in _tall_i(v)]
    if isinstance(verdi, list):
        return [tall for v in verdi for tall in _tall_i(v)]
    return [verdi] if isinstance(verdi, float) else []


def _krev_brukbar_lagring(regnskap: Timeregnskap, naa: datetime) -> None:
    lagret = regnskap.til_lagring()
    assert all(math.isfinite(tall) for tall in _tall_i(lagret))
    assert isinstance(lagret["previous_month_top_3_snitt_kw"], float | None)
    fra_disk = json.loads(json.dumps(lagret, allow_nan=False))
    assert Timeregnskap.fra_lagring(fra_disk, now=naa).til_lagring() == fra_disk


def test_dagsmaks_som_ikke_er_et_endelig_tall_hoppes_over() -> None:
    lagret = {"daily_max_kw": {"2026-12-01": "nan", "2026-12-02": "inf", "2026-12-03": 4.5}}
    assert Timeregnskap.fra_lagring(lagret, now=NAA).daily_max_kw == {date(2026, 12, 3): 4.5}


@given(raa=LAGRING)
def test_all_lagring_lar_seg_lese_og_skrive_igjen(raa: dict) -> None:
    _krev_brukbar_lagring(Timeregnskap.fra_lagring(raa, now=NAA), NAA)


@given(
    raa=LAGRING,
    runder=st.lists(
        st.tuples(
            st.integers(0, 7200),
            st.one_of(st.none(), st.floats(-50, 100)),
            st.one_of(st.none(), st.floats(0, 1e6)),
        ),
        max_size=6,
    ),
)
def test_regnskapet_teller_videre_fra_all_lagring(raa: dict, runder: list) -> None:
    regnskap = Timeregnskap.fra_lagring(raa, now=NAA)
    naa = NAA
    for sekunder, effekt_kw, maaler_kwh in runder:
        naa += timedelta(seconds=sekunder)
        regnskap.handle_month_rollover(now=naa)
        regnskap.akkumuler(now=naa, power_kw=effekt_kw)
        if maaler_kwh is not None:
            regnskap.avstem_mot_maaler(energy_now=maaler_kwh, now=naa, maaler_ts_raa=None)
    _krev_brukbar_lagring(regnskap, naa)
