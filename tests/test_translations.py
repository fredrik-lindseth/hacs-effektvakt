"""Tester for strings.json og oversettelsesfilene.

Filene driver fra hverandre saa snart noen legger til en noekkel i bare den ene,
og hassfest kjoerer bare i CI. Testene her er den lokale fangsten.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import yaml

from custom_components.effektvakt.binary_sensor import BINARY_SENSOR_KEY
from custom_components.effektvakt.config_flow import CONF_SLETT_LAST
from custom_components.effektvakt.const import (
    CONF_BRUK_LASTPROFILER,
    CONF_LAST_BRYTER,
    CONF_LAST_DUTY_PCT,
    CONF_LAST_EFFEKT_SENSOR,
    CONF_LAST_MAKS_KUTT_MIN,
    CONF_LAST_NAVN,
    CONF_LAST_NOMINELL_W,
    CONF_LAST_PAA_MIN,
    CONF_LAST_PROFIL,
    CONF_LAST_TERSKEL_W,
    CONF_MIN_RISIKO_FOR_KUTT,
    CONF_RISIKO_HOLDETID_MINUTTER,
    CONF_SAFETY_BUFFER_KW,
    RISIKO_GOD_MARGIN,
    RISIKO_LEVELS,
    SWITCH_KEY_AUTOMATIKK,
)

PAKKE = Path(__file__).parent.parent / "custom_components" / "effektvakt"
STRINGS = PAKKE / "strings.json"
SPRAAK = {
    "strings.json": STRINGS,
    "en.json": PAKKE / "translations" / "en.json",
    "nb.json": PAKKE / "translations" / "nb.json",
}

SENSOR_NOEKLER = {
    "projisert_time_snitt",
    "margin_til_neste_trinn",
    "topp_3_snitt_denne_maned",
    "risiko_niva",
    "tilgjengelig_kutt",
    "kostnad_neste_trinn",
    "estimert_kuttenergi_resten_av_timen",
}


def _last(sti: Path) -> dict:
    return json.loads(sti.read_text(encoding="utf-8"))


def _noekkelsti(data: object, prefiks: str = "") -> set[str]:
    """Alle loevnoekler som punktseparerte stier, saa strukturen kan sammenlignes."""
    if not isinstance(data, dict):
        return {prefiks}
    stier: set[str] = set()
    for noekkel, verdi in data.items():
        stier |= _noekkelsti(verdi, f"{prefiks}.{noekkel}" if prefiks else noekkel)
    return stier


@pytest.mark.parametrize("navn", sorted(SPRAAK))
def test_filen_er_gyldig_json(navn):
    assert isinstance(_last(SPRAAK[navn]), dict)


@pytest.mark.parametrize("navn", ["en.json", "nb.json"])
def test_samme_noekkelstruktur_som_strings(navn):
    fasit = _noekkelsti(_last(STRINGS))
    faktisk = _noekkelsti(_last(SPRAAK[navn]))
    assert faktisk == fasit, f"{navn} mangler {sorted(fasit - faktisk)}, har ekstra {sorted(faktisk - fasit)}"


@pytest.mark.parametrize("navn", sorted(SPRAAK))
def test_alle_sensorer_har_navn(navn):
    sensorer = _last(SPRAAK[navn])["entity"]["sensor"]
    assert set(sensorer) == SENSOR_NOEKLER
    assert all(s.get("name") for s in sensorer.values())


@pytest.mark.parametrize("navn", sorted(SPRAAK))
def test_binary_sensor_og_switch_har_navn(navn):
    entity = _last(SPRAAK[navn])["entity"]
    assert entity["binary_sensor"][BINARY_SENSOR_KEY]["name"]
    assert entity["switch"][SWITCH_KEY_AUTOMATIKK]["name"]


@pytest.mark.parametrize("navn", sorted(SPRAAK))
def test_risiko_sensoren_har_tekst_for_hvert_niva(navn):
    """Uten dette viser sensoren den raa verdien, som var hele grunnen til jobben."""
    tilstander = _last(SPRAAK[navn])["entity"]["sensor"]["risiko_niva"]["state"]
    assert set(tilstander) == set(RISIKO_LEVELS)
    assert all(tilstander.values())


@pytest.mark.parametrize("navn", sorted(SPRAAK))
def test_selectoren_dekker_nivaaene_brukeren_kan_velge(navn):
    """Dropdownen utelater laveste nivaa, resten maa ha etikett."""
    valg = _last(SPRAAK[navn])["selector"]["min_risiko_for_kutt"]["options"]
    assert set(valg) == {lvl for lvl in RISIKO_LEVELS if lvl != RISIKO_GOD_MARGIN}


@pytest.mark.parametrize("navn", sorted(SPRAAK))
def test_binary_sensoren_har_tekst_for_paa_og_av(navn):
    tilstander = _last(SPRAAK[navn])["entity"]["binary_sensor"][BINARY_SENSOR_KEY]["state"]
    assert set(tilstander) == {"on", "off"}


def test_nb_er_identisk_med_strings():
    """strings.json er den norske kilden. Spriker de, er en av dem glemt."""
    assert _last(SPRAAK["nb.json"]) == _last(STRINGS)


@pytest.mark.parametrize("navn", sorted(SPRAAK))
def test_oppsettet_har_bare_stegene_flyten_viser(navn):
    """Innstillingene ble flyttet til Configure, og teksten deres foelger med."""
    steg = _last(SPRAAK[navn])["config"]["step"]
    assert set(steg) == {"user", "sensors", "pricing", "reconfigure", "reconfigure_pricing"}


@pytest.mark.parametrize("navn", sorted(SPRAAK))
def test_configure_har_etikett_for_hver_innstilling(navn):
    felt = _last(SPRAAK[navn])["options"]["step"]["innstillinger"]["data"]
    assert set(felt) == {
        CONF_BRUK_LASTPROFILER,
        CONF_SAFETY_BUFFER_KW,
        CONF_MIN_RISIKO_FOR_KUTT,
        CONF_RISIKO_HOLDETID_MINUTTER,
    }
    assert all(felt.values())


@pytest.mark.parametrize("navn", sorted(SPRAAK))
def test_menyen_i_configure_har_etikett_for_hvert_valg(navn):
    """Meny-valgene er step-id-er i config_flow.py, og uten etikett vises de raa."""
    valg = _last(SPRAAK[navn])["options"]["step"]["init"]["menu_options"]
    assert set(valg) == {"innstillinger", "maaltrinn", "legg_til_last", "velg_last", "ferdig"}
    assert all(valg.values())


@pytest.mark.parametrize("navn", sorted(SPRAAK))
@pytest.mark.parametrize("steg", ["legg_til_last", "rediger_last"])
def test_lastskjemaet_har_etikett_for_hvert_felt(navn, steg):
    felt = _last(SPRAAK[navn])["options"]["step"][steg]["data"]
    forventet = {
        CONF_LAST_EFFEKT_SENSOR,
        CONF_LAST_NAVN,
        CONF_LAST_BRYTER,
        CONF_LAST_TERSKEL_W,
        CONF_LAST_PROFIL,
        CONF_LAST_NOMINELL_W,
        CONF_LAST_DUTY_PCT,
        CONF_LAST_PAA_MIN,
        CONF_LAST_MAKS_KUTT_MIN,
    }
    if steg == "rediger_last":
        forventet.add(CONF_SLETT_LAST)
    assert set(felt) == forventet
    assert all(felt.values())


@pytest.mark.parametrize("navn", sorted(SPRAAK))
def test_hvert_felt_har_hjelpetekst(navn):
    """Etiketten alene sier ikke hva feltet betyr, eller hva som skjer om det staar tomt."""
    filen = _last(SPRAAK[navn])
    for flyt in ("config", "options"):
        for steg, tekst in filen[flyt]["step"].items():
            hjelp = tekst.get("data_description", {})
            assert set(hjelp) == set(tekst.get("data", {})), f"{navn}: {flyt}.{steg}"
            assert all(verdi.strip() for verdi in hjelp.values()), f"{navn}: tom hjelpetekst i {flyt}.{steg}"


@pytest.mark.parametrize("navn", sorted(SPRAAK))
def test_strategi_begrepet_er_borte_fra_oversettelsene(navn):
    """Ingen «strategi» og ingen VVB: lasten kan vaere hva som helst."""
    tekst = SPRAAK[navn].read_text(encoding="utf-8").lower()
    assert "strategi" not in tekst
    assert "vvb" not in tekst


def test_binaersensoren_heter_kutt_anbefalt_paa_norsk():
    """Entitets-id-en er laast i binary_sensor.py, navnet er det oversettelsen sier."""
    assert _last(STRINGS)["entity"]["binary_sensor"][BINARY_SENSOR_KEY]["name"] == "Kutt anbefalt"


@pytest.mark.parametrize("navn", sorted(SPRAAK))
def test_tjenester_og_alle_felt_har_oversettelse(navn):
    tjenester = yaml.safe_load((PAKKE / "services.yaml").read_text())
    tekster = _last(SPRAAK[navn])["services"]
    assert set(tekster) == set(tjenester)
    for tjeneste, skjema in tjenester.items():
        tekst = tekster[tjeneste]
        assert tekst["name"] and tekst["description"]
        assert set(tekst.get("fields", {})) == set(skjema.get("fields", {}))
        for felt in skjema.get("fields", {}):
            assert tekst["fields"][felt]["name"]
            assert tekst["fields"][felt]["description"]
        if navn == "strings.json":
            assert tekst["name"] == skjema["name"]
            assert tekst["description"] == skjema["description"]
            for felt in skjema.get("fields", {}):
                for egenskap in ("name", "description"):
                    assert tekst["fields"][felt][egenskap] == skjema["fields"][felt][egenskap]


@pytest.mark.parametrize("navn", ["nb.json", "en.json"])
def test_plassholdere_i_oversettelser_er_de_samme(navn):
    def tekster(data, sti=""):
        for key, verdi in data.items():
            if isinstance(verdi, dict):
                yield from tekster(verdi, sti + "." + key)
            else:
                yield sti + "." + key, set(re.findall(r"\{([^{}]+)\}", verdi))

    assert dict(tekster(_last(SPRAAK[navn]))) == dict(tekster(_last(STRINGS)))
