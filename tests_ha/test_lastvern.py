"""Lastvern og de tre blueprintene i ekte HA, med kontrollerbar klokke."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest
from homeassistant.auth.permissions import PolicyPermissions
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError, Unauthorized
from homeassistant.setup import async_setup_component
from homeassistant.util import yaml

from custom_components.effektvakt import lastvern
from custom_components.effektvakt.lastvern import DATA_LASTVERN, async_setup_lastvern

from .testpakke import async_fire_time_changed

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant, ServiceCall

ROT = Path(__file__).resolve().parents[1]
LAST = "switch.last"
ROM = "climate.rom"
RISIKO = "binary_sensor.risiko"
BRYTER = "switch.automatikk"
EIER = "automation.vern"


@pytest.fixture
async def vern(hass: HomeAssistant, freezer, hass_storage, tmp_path):
    hass.config.config_dir = str(tmp_path)
    freezer.move_to(datetime(2026, 10, 9, 10, 50, tzinfo=UTC))
    hass.states.async_set(LAST, "on")
    hass.states.async_set("switch.ekstra", "on")
    hass.states.async_set(ROM, "heat", {"temperature": 21})
    hass.states.async_set(BRYTER, "on")
    hass.states.async_set(RISIKO, "off")
    hass.states.async_set("sensor.risiko", "god_margin")

    async def bryter(call: ServiceCall):
        hass.states.async_set(call.data["entity_id"], "off" if call.service == "turn_off" else "on")

    async def temperatur(call: ServiceCall):
        hass.states.async_set(call.data["entity_id"], "heat", {"temperature": call.data["temperature"]})

    hass.services.async_register("switch", "turn_off", bryter)
    hass.services.async_register("switch", "turn_on", bryter)
    hass.services.async_register("climate", "set_temperature", temperatur)
    await async_setup_lastvern(hass)
    yield hass.data[DATA_LASTVERN]
    if hass.services.has_service("automation", "turn_off"):
        await hass.services.async_call("automation", "turn_off", {"entity_id": EIER}, blocking=True)
        await hass.async_block_till_done()


async def styr(hass, kutt=True, **data):
    await hass.services.async_call(
        "effektvakt",
        "styr_last",
        {
            "entity_id": LAST,
            "eier": EIER,
            "kutt": kutt,
            "automatikk_switch": BRYTER,
            **data,
        },
        blocking=True,
    )
    await hass.async_block_till_done()


async def tikk(hass, freezer, sekunder):
    freezer.tick(timedelta(seconds=sekunder))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def blueprint(hass, fil):
    ra = yaml.load_yaml(str(ROT / "docs/blueprints" / fil))
    verdier = {k: v["default"] for k, v in ra["blueprint"]["input"].items() if "default" in v}
    verdier.update(
        {
            "automatikk_switch": BRYTER,
            "binary_sensor_entity": RISIKO,
            "risiko_sensor": "sensor.risiko",
            "switch_entity": LAST,
            "switch_high_priority": LAST,
            "switch_medium_priority": "switch.ekstra",
            "climate_entity": ROM,
        }
    )
    data = yaml.substitute(ra, verdier)
    data.pop("blueprint")
    data.update({"id": "vern", "alias": "Vern"})
    assert await async_setup_component(hass, "automation", {"automation": [data]})
    await hass.async_start()
    await hass.async_block_till_done()


async def test_frist_slipper_uten_ny_risikohendelse(hass, freezer, vern):
    await styr(hass)
    assert hass.states.is_state(LAST, "off")
    await tikk(hass, freezer, 600)
    assert hass.states.is_state(LAST, "on")
    assert LAST not in vern.kutt


async def test_max_off_er_tidligere_enn_timeskiftet(hass, freezer, vern):
    await styr(hass, max_off_minutes=2)
    await tikk(hass, freezer, 60)
    await styr(hass, max_off_minutes=60)
    await tikk(hass, freezer, 60)
    assert hass.states.is_state(LAST, "on")


async def test_blink_kan_ikke_omgaa_persistert_minste_paatid(hass, freezer, vern):
    await styr(hass)
    await styr(hass, False)
    for _ in range(3):
        await styr(hass, True)
        assert hass.states.is_state(LAST, "on")
        await styr(hass, False)
    # Last inn igjen fra Store: paatiden maa ikke forsvinne ved HA-restart.
    vern._stopp()
    del hass.data[DATA_LASTVERN]
    await async_setup_lastvern(hass)
    await tikk(hass, freezer, 299)
    await styr(hass)
    assert hass.states.is_state(LAST, "on")
    await tikk(hass, freezer, 1)
    await styr(hass)
    assert hass.states.is_state(LAST, "off")


@pytest.mark.parametrize("entity_id", [LAST, ROM])
async def test_ha_restart_gjenopptar_lagret_ansvar(hass, vern, entity_id):
    await styr(hass, entity_id=entity_id)
    vern._stopp()
    del hass.data[DATA_LASTVERN]
    await async_setup_lastvern(hass)
    await hass.async_block_till_done()
    assert not hass.data[DATA_LASTVERN].kutt
    assert hass.states.is_state(LAST, "on")
    assert hass.states.get(ROM).attributes["temperature"] == 21


async def test_utilgjengelig_aktuator_beholder_ansvaret_til_bekreftet_restore(hass, freezer, vern):
    await styr(hass)
    hass.states.async_set(LAST, "unavailable")
    await tikk(hass, freezer, 600)
    assert LAST in vern.kutt
    hass.states.async_set(LAST, "off")
    await hass.async_block_till_done()
    assert hass.states.is_state(LAST, "on")
    assert LAST not in vern.kutt


async def test_tjenestefeil_ved_restore_proeves_igjen(hass, freezer, vern):
    await styr(hass)

    async def feiler(_call):
        raise HomeAssistantError("ingen forbindelse")

    hass.services.async_register("switch", "turn_on", feiler)
    await styr(hass, False)
    assert LAST in vern.kutt
    assert hass.states.is_state(LAST, "off")

    async def virker(call):
        hass.states.async_set(call.data["entity_id"], "on")

    hass.services.async_register("switch", "turn_on", virker)
    await tikk(hass, freezer, 30)
    assert hass.states.is_state(LAST, "on")
    assert LAST not in vern.kutt


async def test_ingen_restore_foer_tilstanden_bekrefter_handlingen(hass, vern):
    await styr(hass)

    async def ingen_kvittering(_call):
        pass

    hass.services.async_register("switch", "turn_on", ingen_kvittering)
    await styr(hass, False)
    assert LAST in vern.kutt
    hass.states.async_set(LAST, "on")
    await hass.async_block_till_done()
    assert LAST not in vern.kutt


async def test_manuelt_av_og_manuelt_setpunkt_overtas_ikke(hass, vern):
    hass.states.async_set(LAST, "off")
    hass.states.async_set(ROM, "heat", {"temperature": 8})
    await styr(hass)
    await styr(hass, False)
    await styr(hass, entity_id=ROM)
    await styr(hass, False, entity_id=ROM)
    assert not vern.kutt
    assert hass.states.is_state(LAST, "off")
    assert hass.states.get(ROM).attributes["temperature"] == 8


async def test_nytt_manuelt_setpunkt_beholdes(hass, vern):
    await styr(hass, entity_id=ROM)
    hass.states.async_set(ROM, "heat", {"temperature": 19})
    await styr(hass, False, entity_id=ROM)
    assert hass.states.get(ROM).attributes["temperature"] == 19
    assert ROM not in vern.kutt


async def test_to_automasjoner_kan_ikke_overta_samme_aktive_kutt(hass, vern):
    await styr(hass)
    with pytest.raises(ServiceValidationError) as feil:
        await styr(hass, False, eier="automation.annen")
    assert feil.value.translation_domain == "effektvakt"
    assert feil.value.translation_key == "lastvern_opptatt"
    assert feil.value.translation_placeholders == {"entity_id": LAST, "eier": EIER}
    assert LAST in vern.kutt


@pytest.mark.parametrize("fil", ["enkel_lastkutt.yaml", "prioritert_lastkutt.yaml", "climate_min_temp.yaml"])
async def test_blueprint_unknown_on_med_automatikk_av_gjenoppretter(hass, vern, fil):
    await blueprint(hass, fil)
    hass.states.async_set(RISIKO, "on")
    hass.states.async_set("sensor.risiko", "over_terskel")
    await hass.async_block_till_done()
    assert vern.kutt
    hass.states.async_set(BRYTER, "off")
    hass.states.async_set(RISIKO, "unknown")
    hass.states.async_set("sensor.risiko", "unknown")
    await hass.async_block_till_done()
    hass.states.async_set(RISIKO, "on")
    hass.states.async_set("sensor.risiko", "over_terskel")
    await hass.async_block_till_done()
    assert not vern.kutt
    assert hass.states.is_state(LAST, "on")
    assert hass.states.get(ROM).attributes["temperature"] == 21


@pytest.mark.parametrize("fil", ["enkel_lastkutt.yaml", "prioritert_lastkutt.yaml", "climate_min_temp.yaml"])
async def test_automation_reload_under_kutt_beholder_uavhengig_fristslipp(hass, freezer, vern, fil):
    await blueprint(hass, fil)
    hass.states.async_set(RISIKO, "on")
    hass.states.async_set("sensor.risiko", "over_terskel")
    await hass.async_block_till_done()
    assert vern.kutt
    with patch("homeassistant.config.async_hass_config_yaml", return_value={"automation": []}):
        await hass.services.async_call("automation", "reload", {}, blocking=True)
    await hass.async_block_till_done()
    await tikk(hass, freezer, 600)
    assert not vern.kutt
    assert hass.states.is_state(LAST, "on")
    assert hass.states.get(ROM).attributes["temperature"] == 21


@pytest.mark.parametrize("fil", ["enkel_lastkutt.yaml", "prioritert_lastkutt.yaml", "climate_min_temp.yaml"])
async def test_vedvarende_risiko_kutter_igjen_foerst_etter_minste_paatid(hass, freezer, vern, fil):
    await blueprint(hass, fil)
    hass.states.async_set(RISIKO, "on")
    hass.states.async_set("sensor.risiko", "over_terskel")
    await hass.async_block_till_done()
    await tikk(hass, freezer, 600)
    assert not vern.kutt
    await tikk(hass, freezer, 240)
    assert not vern.kutt
    await tikk(hass, freezer, 60)
    assert vern.kutt


@pytest.mark.parametrize("fil", ["enkel_lastkutt.yaml", "prioritert_lastkutt.yaml", "climate_min_temp.yaml"])
async def test_blueprint_blink_under_paatid_kutter_ikke_paa_nytt(hass, freezer, vern, fil):
    await blueprint(hass, fil)
    for _ in range(2):
        hass.states.async_set(RISIKO, "on")
        hass.states.async_set("sensor.risiko", "over_terskel")
        await hass.async_block_till_done()
        hass.states.async_set(RISIKO, "off")
        hass.states.async_set("sensor.risiko", "god_margin")
        await hass.async_block_till_done()
        assert not vern.kutt
    hass.states.async_set(RISIKO, "on")
    hass.states.async_set("sensor.risiko", "over_terskel")
    await hass.async_block_till_done()
    assert not vern.kutt
    await tikk(hass, freezer, 301)
    assert vern.kutt


async def test_entry_unload_avbryter_ikke_aktivt_vern(hass, freezer, vern, oppsett):
    # Oppsettet laster den ekte switch-plattformen, som tar over tjenestene fra `vern`.
    async def bryter(call: ServiceCall):
        hass.states.async_set(call.data["entity_id"], "off" if call.service == "turn_off" else "on")

    hass.services.async_register("switch", "turn_off", bryter)
    hass.services.async_register("switch", "turn_on", bryter)
    await styr(hass)
    assert hass.states.is_state(LAST, "off")
    assert await hass.config_entries.async_unload(oppsett.entry_id)
    await tikk(hass, freezer, 600)
    assert not vern.kutt
    assert hass.states.is_state(LAST, "on")


async def test_feilet_kutt_beholder_restoreansvaret(hass, freezer, vern):
    async def feiler_etter_kutt(call):
        hass.states.async_set(call.data["entity_id"], "off")
        raise HomeAssistantError("kvitteringen uteble")

    hass.services.async_register("switch", "turn_off", feiler_etter_kutt)
    with pytest.raises(HomeAssistantError, match="kvitteringen uteble"):
        await styr(hass)
    await tikk(hass, freezer, 30)
    assert hass.states.is_state(LAST, "on")
    assert not vern.kutt


async def test_tilstand_som_henger_etter_kuttet_gir_likevel_gjeninnkobling(hass, freezer, vern):
    """Svarer bryteren tregt, staar den fortsatt `on` naar vi slipper. Den skal likevel slaas paa."""
    kall: list[str] = []

    async def treg(call):
        kall.append(call.service)

    hass.services.async_register("switch", "turn_off", treg)
    hass.services.async_register("switch", "turn_on", treg)
    await styr(hass)
    assert LAST in vern.kutt
    await styr(hass, False)
    # Kuttet slaar foerst igjennom naa, etter at vi har bedt om slipp.
    hass.states.async_set(LAST, "off")
    await hass.async_block_till_done()
    assert "turn_on" in kall


async def test_termostat_som_henger_etter_kuttet_faar_originalen_tilbake(hass, vern):
    kall: list[float] = []

    async def treg(call: ServiceCall):
        kall.append(call.data["temperature"])

    hass.services.async_register("climate", "set_temperature", treg)
    await styr(hass, entity_id=ROM)
    await styr(hass, False, entity_id=ROM)
    assert kall == [10, 21]


async def test_unntak_paa_en_last_stopper_ikke_slipp_for_de_andre(hass, freezer, vern):
    await styr(hass)
    await styr(hass, entity_id="switch.ekstra")
    assert hass.states.is_state(LAST, "off")
    assert hass.states.is_state("switch.ekstra", "off")

    async def svarer_ikke_for_last(call):
        if call.data["entity_id"] == LAST:
            raise TimeoutError
        hass.states.async_set(call.data["entity_id"], "on")

    hass.services.async_register("switch", "turn_on", svarer_ikke_for_last)
    await tikk(hass, freezer, 600)
    assert hass.states.is_state("switch.ekstra", "on")
    assert "switch.ekstra" not in vern.kutt
    # Lasten som ikke svarte, beholdes til den kan bekreftes.
    assert LAST in vern.kutt


@pytest.mark.parametrize("kutt", [True, False])
async def test_bruker_med_lesetilgang_kan_ikke_styre_lasten(hass, vern, hass_read_only_user, kutt):
    if not kutt:
        await styr(hass)
    foer = hass.states.get(LAST).state
    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            "effektvakt",
            "styr_last",
            {"entity_id": LAST, "eier": EIER, "kutt": kutt},
            blocking=True,
            context=Context(user_id=hass_read_only_user.id),
        )
    assert hass.states.get(LAST).state == foer
    assert (LAST in vern.kutt) is not kutt


async def test_bruker_med_styringstilgang_kan_kutte(hass, vern, hass_admin_user):
    await hass.services.async_call(
        "effektvakt",
        "styr_last",
        {"entity_id": LAST, "eier": EIER, "kutt": True},
        blocking=True,
        context=Context(user_id=hass_admin_user.id),
    )
    assert LAST in vern.kutt


async def _vanlig_bruker(hass, gruppe="system-users"):
    """En bruker som verken er eier eller administrator.

    Den foerste brukeren i Home Assistant blir eier og faar alt, saa den opprettes foerst.
    """
    await hass.auth.async_create_user("Eier", group_ids=["system-admin"])
    bruker = await hass.auth.async_create_user("Vanlig", group_ids=[gruppe])
    assert not bruker.is_owner
    assert not bruker.is_admin
    return bruker


async def test_vanlig_bruker_uten_administratorrett_kan_kutte(hass, vern):
    bruker = await _vanlig_bruker(hass)
    await hass.services.async_call(
        "effektvakt",
        "styr_last",
        {"entity_id": LAST, "eier": EIER, "kutt": True},
        blocking=True,
        context=Context(user_id=bruker.id),
    )
    assert LAST in vern.kutt


async def test_tilgangen_gjelder_lasten_ikke_eieren_av_kuttet(hass, vern):
    """En bruker som bare kan styre en av bryterne, kan ikke kutte den andre."""
    bruker = await _vanlig_bruker(hass, "system-read-only")
    bare_last = PolicyPermissions({"entities": {"entity_ids": {LAST: True, EIER: True}}}, None)
    with patch.object(type(bruker), "permissions", bare_last):
        for entity_id in (LAST, "switch.ekstra"):
            try:
                await hass.services.async_call(
                    "effektvakt",
                    "styr_last",
                    {"entity_id": entity_id, "eier": EIER, "kutt": True},
                    blocking=True,
                    context=Context(user_id=bruker.id),
                )
            except Unauthorized:
                assert entity_id == "switch.ekstra"
    assert set(vern.kutt) == {LAST}


async def test_bruker_som_ikke_finnes_lenger_avvises(hass, vern):
    """Et skript kan fortsatt kjoere for en bruker som er slettet i mellomtiden."""
    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            "effektvakt",
            "styr_last",
            {"entity_id": LAST, "eier": EIER, "kutt": True},
            blocking=True,
            context=Context(user_id="slettet"),
        )
    assert LAST not in vern.kutt


async def test_skript_startet_av_lesebruker_kutter_ikke(hass, vern, hass_read_only_user):
    """Home Assistant lar en lesebruker starte et skript, og skriptet arver brukeren."""
    kall = {"service": "effektvakt.styr_last", "data": {"entity_id": LAST, "eier": EIER, "kutt": True}}
    assert await async_setup_component(hass, "script", {"script": {"kutt": {"sequence": [kall]}}})
    # Kalt som egen handling venter HA paa skriptet og gir feilen tilbake hit.
    # `script.turn_on` kjoerer det i bakgrunnen, der feilen ville felt testen
    # under opprydding naar soeppelsamleren tilfeldigvis rakk innom.
    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            "script",
            "kutt",
            blocking=True,
            context=Context(user_id=hass_read_only_user.id),
        )
    await hass.async_block_till_done()
    assert hass.states.get("script.kutt").attributes["last_triggered"] is not None
    assert hass.states.is_state(LAST, "on")
    assert LAST not in vern.kutt


@pytest.mark.parametrize(
    ("min_temp", "enhetens_min", "rund"),
    [
        # Termostaten runder 9,6 til hele grader.
        (9.6, 5, round),
        # Termostaten godtar ikke under 16 grader.
        (10, 16, float),
    ],
)
async def test_termostat_som_justerer_kuttsetpunktet_gjenopprettes(hass, vern, min_temp, enhetens_min, rund):
    hass.states.async_set(ROM, "heat", {"temperature": 21, "min_temp": enhetens_min})

    async def termostat(call: ServiceCall):
        verdi = max(enhetens_min, rund(call.data["temperature"]))
        hass.states.async_set(call.data["entity_id"], "heat", {"temperature": verdi, "min_temp": enhetens_min})

    hass.services.async_register("climate", "set_temperature", termostat)
    await styr(hass, entity_id=ROM, min_temp=min_temp)
    assert hass.states.get(ROM).attributes["temperature"] != 21
    await styr(hass, False, entity_id=ROM)
    assert hass.states.get(ROM).attributes["temperature"] == 21
    assert ROM not in vern.kutt


async def test_kutt_som_slaar_igjennom_etter_slippet_rettes(hass, freezer, vern):
    """Bryteren viser `on` hele veien, og melder `off` foerst etter at vi har slaatt den paa."""
    kall: list[str] = []

    async def uten_kvittering(call):
        kall.append(call.service)

    hass.services.async_register("switch", "turn_off", uten_kvittering)
    hass.services.async_register("switch", "turn_on", uten_kvittering)
    await styr(hass)
    await styr(hass, False)
    assert kall == ["turn_off", "turn_on"]
    await tikk(hass, freezer, 60)
    assert kall == ["turn_off", "turn_on"], "ventingen skal ikke gi flere kall"

    hass.states.async_set(LAST, "off")
    await hass.async_block_till_done()
    assert kall == ["turn_off", "turn_on", "turn_on"]
    hass.states.async_set(LAST, "on")
    await hass.async_block_till_done()
    assert LAST not in vern.kutt
    # Naa er lasten bekreftet paa, og det brukeren gjoer etterpaa, er brukerens valg.
    kall.clear()
    hass.states.async_set(LAST, "off")
    await tikk(hass, freezer, 600)
    assert kall == []


async def test_setpunkt_som_slaar_igjennom_etter_slippet_rettes(hass, freezer, vern):
    kall: list[float] = []

    async def uten_kvittering(call: ServiceCall):
        kall.append(call.data["temperature"])

    hass.services.async_register("climate", "set_temperature", uten_kvittering)
    await styr(hass, entity_id=ROM)
    await styr(hass, False, entity_id=ROM)
    hass.states.async_set(ROM, "heat", {"temperature": 10})
    await hass.async_block_till_done()
    assert kall == [10, 21, 21]
    hass.states.async_set(ROM, "heat", {"temperature": 21})
    await hass.async_block_till_done()
    assert ROM not in vern.kutt


async def test_bryter_som_aldri_viser_kuttet_slippes_etter_minste_paatid(hass, freezer, vern):
    """Ansvaret varer ikke evig, og ventetiden legges ikke oppaa minste paatid."""

    async def ingenting(_call):
        pass

    hass.services.async_register("switch", "turn_off", ingenting)
    hass.services.async_register("switch", "turn_on", ingenting)
    await styr(hass)
    await styr(hass, False)
    sluppet = datetime.now(UTC).timestamp()
    await tikk(hass, freezer, 270)
    assert LAST in vern.kutt
    await tikk(hass, freezer, 30)
    assert LAST not in vern.kutt
    assert vern.tidligst_kutt[LAST] == sluppet + 300


async def test_lagringen_har_bare_felt_forrige_versjon_kan_lese(hass, vern, hass_storage):
    await styr(hass)
    assert set(hass_storage[DATA_LASTVERN]["data"]["kutt"][LAST]) == {
        "eier",
        "frist",
        "min_paatid",
        "original",
        "kutt_temp",
        "slipp",
        "start",
    }


@pytest.fixture
def henger(hass, monkeypatch):
    """Tjenester der LAST ikke svarer foer hendelsen settes. De andre svarer med en gang."""
    # Klokken staar stille i testene, saa fristen maa alt vaere passert for aa loepe ut.
    monkeypatch.setattr(lastvern, "KALL_FRIST_S", -1)
    svar = asyncio.Event()
    kall: list[tuple[str, str]] = []

    async def bryter(call: ServiceCall):
        entity_id = call.data["entity_id"]
        kall.append((call.service, entity_id))
        if entity_id == LAST:
            await svar.wait()
        hass.states.async_set(entity_id, "off" if call.service == "turn_off" else "on")

    def ta_over(*tjenester):
        for tjeneste in tjenester:
            hass.services.async_register("switch", tjeneste, bryter)

    return SimpleNamespace(svar=svar, kall=kall, ta_over=ta_over)


async def test_enhet_som_ikke_svarer_stopper_ikke_gjeninnkobling_av_de_andre(hass, freezer, vern, henger):
    await styr(hass)
    await styr(hass, entity_id="switch.ekstra")
    henger.ta_over("turn_on")
    await tikk(hass, freezer, 600)
    assert hass.states.is_state("switch.ekstra", "on")
    assert "switch.ekstra" not in vern.kutt
    assert LAST in vern.kutt

    # Ingen nye kall til enheten mens det gamle staar ute, heller ikke paa forespoersel.
    for _ in range(3):
        await tikk(hass, freezer, 30)
    await styr(hass)
    assert henger.kall.count(("turn_on", LAST)) == 1

    henger.svar.set()
    await asyncio.sleep(0)
    await hass.async_block_till_done()
    assert hass.states.is_state(LAST, "on")
    assert LAST not in vern.kutt


async def test_kutt_som_ikke_svarer_slippes_naar_det_er_utfoert(hass, freezer, vern, henger):
    """Kallet avbrytes ikke. Lasten gaar av til slutt, og da skal vi fortsatt eie den."""
    henger.ta_over("turn_off", "turn_on")
    with pytest.raises(HomeAssistantError) as feil:
        await styr(hass)
    assert feil.value.translation_key == "lastvern_svarer_ikke"
    await styr(hass, entity_id="switch.ekstra")
    assert hass.states.is_state("switch.ekstra", "off")
    await tikk(hass, freezer, 600)
    assert hass.states.is_state("switch.ekstra", "on")
    assert LAST in vern.kutt
    assert henger.kall.count(("turn_on", LAST)) == 0

    henger.svar.set()
    await asyncio.sleep(0)
    await hass.async_block_till_done()
    assert henger.kall[-1] == ("turn_on", LAST)
    assert hass.states.is_state(LAST, "on")
    assert LAST not in vern.kutt


async def test_stoppet_automasjon_avbryter_ikke_kallet(hass, vern, henger, monkeypatch):
    monkeypatch.setattr(lastvern, "KALL_FRIST_S", 30)
    henger.ta_over("turn_off", "turn_on")
    automasjon = asyncio.create_task(styr(hass))
    while not henger.kall:
        await asyncio.sleep(0)
    automasjon.cancel()
    with pytest.raises(asyncio.CancelledError):
        await automasjon
    assert LAST in vern.kutt

    henger.svar.set()
    await asyncio.sleep(0)
    await hass.async_block_till_done()
    assert hass.states.is_state(LAST, "off")
    await styr(hass, False)
    assert hass.states.is_state(LAST, "on")
    assert LAST not in vern.kutt


@pytest.mark.parametrize(
    ("modus", "attributter", "kuttes"),
    [
        ("cool", {}, False),
        ("dry", {}, False),
        ("auto", {"hvac_action": "cooling"}, False),
        ("auto", {"hvac_action": "heating"}, True),
        ("auto", {}, True),
        ("heat", {"hvac_action": "idle"}, True),
    ],
)
async def test_termostat_som_kjoeler_kuttes_ikke(hass, vern, modus, attributter, kuttes):
    """Et lavere setpunkt under kjoeling faar varmepumpen til aa bruke mer stroem."""
    hass.states.async_set(ROM, modus, {"temperature": 21, **attributter})
    await styr(hass, entity_id=ROM)
    assert (ROM in vern.kutt) is kuttes
    assert hass.states.get(ROM).attributes["temperature"] == (10 if kuttes else 21)


async def test_kutt_slippes_selv_om_termostaten_er_satt_til_kjoeling_imens(hass, vern):
    await styr(hass, entity_id=ROM)
    hass.states.async_set(ROM, "cool", {"temperature": 10})
    await styr(hass, False, entity_id=ROM)
    assert hass.states.get(ROM).attributes["temperature"] == 21
    assert ROM not in vern.kutt


async def test_de_andre_lastene_kobles_inn_mens_en_enhet_henger(hass, freezer, vern, monkeypatch):
    """Uten fristen holder kallet som henger laasen, og `switch.ekstra` blir staaende av.

    Testen venter ikke paa at alt er ferdig, for det blir det aldri mens enheten
    henger. Den lar loekken gaa et begrenset antall runder og ser saa etter.
    `raising=False` gjoer at den ogsaa kjoerer mot kode uten konstanten, og er
    roed der paa selve paastanden.
    """
    monkeypatch.setattr(lastvern, "KALL_FRIST_S", -1, raising=False)
    svar = asyncio.Event()

    async def bryter(call: ServiceCall):
        if call.data["entity_id"] == LAST:
            await svar.wait()
        hass.states.async_set(call.data["entity_id"], "on")

    await styr(hass)
    await styr(hass, entity_id="switch.ekstra")
    hass.services.async_register("switch", "turn_on", bryter)
    freezer.tick(timedelta(seconds=600))
    async_fire_time_changed(hass)
    try:
        for _ in range(200):
            await asyncio.sleep(0)
        assert hass.states.is_state("switch.ekstra", "on")
        assert "switch.ekstra" not in vern.kutt
        assert LAST in vern.kutt
    finally:
        svar.set()
        await asyncio.sleep(0)
        await hass.async_block_till_done()
    assert hass.states.is_state(LAST, "on")
    assert LAST not in vern.kutt
