"""Maanedsmaal i ekte HA: options, reload, entiteter og ukjent grunnlag."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import issue_registry as ir

from custom_components.effektvakt.const import CONF_VALGT_MAAL_KW, DOMAIN
from custom_components.effektvakt.dso import KAPASITETSTRINN_PER_DSO

from .conftest import POWER_SENSOR, lag_entry
from .test_config_flow import _meny

OSLO = ZoneInfo("Europe/Oslo")


async def test_velg_og_slaa_av_maal_beholder_resten_av_oppsettet(hass, maalere):
    entry = lag_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    foer = dict(entry.data)
    res = await _meny(hass, entry, "maaltrinn")
    assert res["step_id"] == "maaltrinn"
    res = await hass.config_entries.options.async_configure(res["flow_id"], {CONF_VALGT_MAAL_KW: "5.0"})
    assert res["type"] is FlowResultType.MENU
    await hass.async_block_till_done()
    assert dict(entry.data) == {**foer, CONF_VALGT_MAAL_KW: 5.0}
    assert entry.runtime_data.valgt_maal_kw == 5.0
    res = await _meny(hass, entry, "maaltrinn")
    await hass.config_entries.options.async_configure(res["flow_id"], {CONF_VALGT_MAAL_KW: "av"})
    await hass.async_block_till_done()
    assert dict(entry.data) == foer
    assert entry.runtime_data.valgt_maal_kw is None


async def test_proaktivt_maal_er_synlig_uten_fiktive_sparekroner(hass, maalere, freezer):
    now = datetime(2026, 10, 1, 12, 0, tzinfo=ZoneInfo("Europe/Oslo"))
    freezer.move_to(now)
    for state in hass.states.async_all():
        hass.states.async_set(state.entity_id, state.state, state.attributes)
    hass.states.async_set(POWER_SENSOR, "6000", {"unit_of_measurement": "W", "device_class": "power"})
    entry = lag_entry(valgt_maal_kw=5.0)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    data = entry.runtime_data.data
    assert data["maal_status"] == "aktiv"
    assert data["maal_kutt_anbefalt"]
    assert not data["timen_flytter_trinnet"]
    assert data["unngaaelig_besparelse_kr"] == 0
    s = hass.states.get("sensor.effektvakt_projisert_time_snitt")
    assert s.attributes["valgt_maal_kw"] == 5.0
    assert s.attributes["maal_status"] == "aktiv"
    hass.states.async_set(POWER_SENSOR, "unavailable", {"unit_of_measurement": "W"})
    await entry.runtime_data.async_request_refresh()
    assert entry.runtime_data.data["maal_status"] is None
    assert entry.runtime_data.data["maal_kutt_anbefalt"] is None


def _med_nye_grenser(monkeypatch, *, metode: str = "TRE_DØGNMAX_MND") -> None:
    """BKK bytter 5 kW-trinnet mot 6 kW ved nyttår."""
    monkeypatch.setitem(
        KAPASITETSTRINN_PER_DSO,
        "bkk",
        {
            **KAPASITETSTRINN_PER_DSO["bkk"],
            "kapasitetstrinn": [(2.0, 100.0), (5.0, 200.0), (float("inf"), 500.0)],
            "kommende_tariffer": [
                {
                    "gyldig_fra": "2027-01-01",
                    "fastledd_metode": metode,
                    "terskel_inkludert": True,
                    "kapasitetstrinn": [(2.0, 110.0), (6.0, 210.0), (float("inf"), 510.0)],
                }
            ],
        },
    )


@pytest.mark.parametrize(
    ("dag", "etiketter"),
    [
        (datetime(2026, 12, 31, 23, 59, tzinfo=OSLO), ["av", "2 kW (100 NOK)", "5 kW (200 NOK)"]),
        (datetime(2027, 1, 1, 0, 1, tzinfo=OSLO), ["av", "2 kW (110 NOK)", "6 kW (210 NOK)"]),
    ],
)
async def test_maalene_foelger_tariffen_som_gjelder_i_dag(hass, maalere, freezer, monkeypatch, dag, etiketter):
    _med_nye_grenser(monkeypatch)
    await hass.config.async_set_time_zone("Europe/Oslo")
    freezer.move_to(dag)
    entry = lag_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    res = await _meny(hass, entry, "maaltrinn")
    velger = next(iter(res["data_schema"].schema.values()))
    assert [valg["label"] for valg in velger.config["options"]] == etiketter

    nytt = etiketter[-1].split()[0]
    res = await hass.config_entries.options.async_configure(res["flow_id"], {CONF_VALGT_MAAL_KW: f"{nytt}.0"})
    assert res["type"] is FlowResultType.MENU
    assert entry.data[CONF_VALGT_MAAL_KW] == float(nytt)


async def test_maal_som_forsvinner_mens_skjemaet_er_aapent_avvises(hass, maalere, freezer, monkeypatch):
    """Skjemaet ble vist før nyttår og sendt inn etter. 5 kW finnes ikke i den nye tariffen."""
    _med_nye_grenser(monkeypatch)
    await hass.config.async_set_time_zone("Europe/Oslo")
    freezer.move_to(datetime(2026, 12, 31, 23, 59, tzinfo=OSLO))
    entry = lag_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    res = await _meny(hass, entry, "maaltrinn")
    freezer.move_to(datetime(2027, 1, 1, 0, 1, tzinfo=OSLO))
    res = await hass.config_entries.options.async_configure(res["flow_id"], {CONF_VALGT_MAAL_KW: "5.0"})
    assert res["type"] is FlowResultType.FORM
    assert res["errors"] == {CONF_VALGT_MAAL_KW: "maaltrinn_invalid"}
    assert CONF_VALGT_MAAL_KW not in entry.data

    res = await hass.config_entries.options.async_configure(res["flow_id"], {CONF_VALGT_MAAL_KW: "6.0"})
    assert res["type"] is FlowResultType.MENU
    assert entry.data[CONF_VALGT_MAAL_KW] == 6.0


@pytest.mark.parametrize(
    ("metode", "noekkel"),
    [("TRE_DØGNMAX_MND", "maaltrinn_ugyldig"), ("MND_MAX", "fastledd_metode_ikke_stoettet")],
)
async def test_tariffskiftet_sier_fra_i_reparasjoner_uten_omstart(hass, maalere, freezer, monkeypatch, metode, noekkel):
    """Uten meldingen byttet vakten stille til standardmålet, eller sluttet å gi råd."""
    _med_nye_grenser(monkeypatch, metode=metode)
    await hass.config.async_set_time_zone("Europe/Oslo")
    freezer.move_to(datetime(2026, 12, 31, 23, 59, 30, tzinfo=OSLO))
    entry = lag_entry(valgt_maal_kw=5.0)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    issues = ir.async_get(hass)
    assert not [i for d, i in issues.issues if d == DOMAIN]

    freezer.move_to(datetime(2027, 1, 1, 0, 0, 30, tzinfo=OSLO))
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert [i for d, i in issues.issues if d == DOMAIN] == [f"{noekkel}_{entry.entry_id}"]


async def test_nytt_maal_rydder_meldingen_om_ugyldig_maal(hass, maalere):
    entry = lag_entry(valgt_maal_kw=3.0)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    sak = ir.async_get(hass).async_get_issue(DOMAIN, f"maaltrinn_ugyldig_{entry.entry_id}")
    assert sak is not None
    assert sak.translation_placeholders == {"maal_kw": "3"}

    res = await _meny(hass, entry, "maaltrinn")
    await hass.config_entries.options.async_configure(res["flow_id"], {CONF_VALGT_MAAL_KW: "5.0"})
    await hass.async_block_till_done()
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"maaltrinn_ugyldig_{entry.entry_id}") is None
