"""Diagnostikken limes inn i offentlige saker, og skal ikke si hvem som eier anlegget.

Entitets-id-er, entry-tittelen og navnene brukeren har gitt lastene sine kan
inneholde personnavn, adresser og målepunkt-ID-er. Testene her planter slike
strenger på hvert nivå dumpen henter fra: config entryens data og options,
coordinator.data (også en nøkkel ingen har bedt om), friendly_name på en fremmed
sensor, feilen fra siste oppdatering og lastvernets aktive kutt. Ingen av dem
skal finnes noe sted i resultatet.

Den samme kontrollen mot en ekte nedlasting gjennom HAs eget HTTP-endepunkt
ligger i `tests_ha/test_diagnostics.py`.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import fields
from datetime import date, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.effektvakt import const
from custom_components.effektvakt import diagnostics as diag
from custom_components.effektvakt.coordinator import EffektvaktCoordinator
from custom_components.effektvakt.laster import KuttKilde, LastOppsett
from custom_components.effektvakt.lastvern import DATA_LASTVERN, Lastkutt, Lastvern
from tests.conftest import maalt_fra_timestart, make_hass_with_states, make_state

# Sentinelene. Personnavnet står både som slug (slik det havner i en
# entitets-id) og med stor forbokstav (slik det står i et navn), og
# målepunkt-ID-en har formen Elhub bruker: 18 sifre som begynner på 7070575.
PERSON = "kari_nordmann"
MAALEPUNKT = "707057500012345678"
ADRESSE = "Storgata 7"
EFFEKT = f"sensor.{PERSON}_{MAALEPUNKT}_effekt"
ENERGI = f"sensor.{PERSON}_{MAALEPUNKT}_energi"
LAST_SENSOR = f"sensor.{PERSON}_bereder_effekt"
LAST_BRYTER = f"switch.{PERSON}_bereder"
VARME_BRYTER = f"climate.{PERSON}_stue"
FREMMED_BRYTER = f"switch.{PERSON}_garasje"
EIER = f"automation.{PERSON}_lastvern"
TITTEL = f"Effektvakt Kari Nordmann {ADRESSE} {MAALEPUNKT}"
MANUELT_NAVN = "Varmekabler hos Kari Nordmann"
SENSORNAVN = "Kari Nordmanns bereder"

# Det som ikke skal stå noe sted i dumpen, sjekket uten hensyn til store og
# små bokstaver.
FORBUDT: tuple[str, ...] = ("kari", "nordmann", MAALEPUNKT, "storgata")

NAA = datetime(2026, 6, 15, 14, 30, 0)


def _forbudte_treff(dump: object) -> list[str]:
    tekst = json.dumps(dump, ensure_ascii=False, allow_nan=False).lower()
    return [ord_ for ord_ in FORBUDT if ord_.lower() in tekst]


def _entry_data() -> dict:
    return {
        const.CONF_DSO: "bkk",
        const.CONF_POWER_SENSOR: EFFEKT,
        const.CONF_ENERGY_SENSOR: ENERGI,
        const.CONF_SAFETY_BUFFER_KW: 1.0,
        const.CONF_MIN_RISIKO_FOR_KUTT: "like_under_terskel",
        const.CONF_RISIKO_HOLDETID_MINUTTER: 5,
        const.CONF_BRUK_LASTPROFILER: True,
        const.CONF_LASTER: [
            # Uten navn, så coordinatoren henter friendly_name fra sensoren.
            {
                const.CONF_LAST_EFFEKT_SENSOR: LAST_SENSOR,
                const.CONF_LAST_BRYTER: LAST_BRYTER,
                const.CONF_LAST_TERSKEL_W: 1000.0,
                const.CONF_LAST_PROFIL: "auto",
                const.CONF_LAST_MAKS_KUTT_MIN: 60.0,
            },
            # Manuelt anslag uten sensor: nøkkelen er «manuell:<navn>».
            {
                const.CONF_LAST_NAVN: MANUELT_NAVN,
                const.CONF_LAST_BRYTER: VARME_BRYTER,
                const.CONF_LAST_TERSKEL_W: 100.0,
                const.CONF_LAST_PROFIL: "manuell",
                const.CONF_LAST_NOMINELL_W: 800.0,
                const.CONF_LAST_DUTY_PCT: 50.0,
                const.CONF_LAST_MAKS_KUTT_MIN: 30.0,
            },
        ],
        # Et felt en senere versjon kan ha lagt til. Tillatelseslisten skal
        # holde det ute uten at noen har sett det.
        "fremtidig_felt": f"{TITTEL} {EFFEKT}",
    }


def _tilstander() -> dict:
    return {
        EFFEKT: make_state("2500", unit="W", friendly_name=f"Kari Nordmann {MAALEPUNKT}"),
        ENERGI: make_state("100.0", unit="kWh", friendly_name=f"Kari Nordmann {ADRESSE}"),
        LAST_SENSOR: make_state("1800", unit="W", friendly_name=SENSORNAVN),
        LAST_BRYTER: make_state("on", friendly_name=SENSORNAVN),
        VARME_BRYTER: make_state("heat", friendly_name=MANUELT_NAVN),
    }


def _entry(data: dict | None = None) -> MagicMock:
    entry = MagicMock()
    entry.entry_id = "01JTESTENTRY0000000000000A"
    entry.title = TITTEL
    entry.data = _entry_data() if data is None else data
    entry.options = {"rest_fra_gammel_versjon": EFFEKT}
    entry.version = const.ENTRY_VERSION
    entry.minor_version = 1
    entry.source = "user"
    entry.state = SimpleNamespace(value="loaded")
    entry.runtime_data = None
    return entry


def _vern(hass) -> Lastvern:
    vern = Lastvern(hass)
    vern.kutt[LAST_BRYTER] = Lastkutt(eier=EIER, frist=1_781_536_400.0, min_paatid=300.0, start=1_781_533_800.0)
    # Et kutt på en aktuator dette oppsettet ikke har som last. Vernet er felles
    # for hele HA, så det kan stå der fra et annet oppsett.
    vern.kutt[FREMMED_BRYTER] = Lastkutt(eier=EIER, frist=1_781_536_400.0, min_paatid=300.0, slipp=True)
    vern.tidligst_kutt[VARME_BRYTER] = 1_781_534_100.0
    return vern


async def _lastet_entry(*, effekt_tilgjengelig: bool = True) -> tuple[MagicMock, MagicMock]:
    """Et oppsett som har kjørt én oppdatering mot sensorer med sentinelnavn."""
    entry = _entry()
    tilstander = _tilstander()
    if not effekt_tilgjengelig:
        tilstander[EFFEKT] = make_state("unavailable")
    hass = make_hass_with_states(tilstander)
    hass.data = {}
    hass.data[DATA_LASTVERN] = _vern(hass)
    with patch("custom_components.effektvakt.coordinator.Store"):
        coord = EffektvaktCoordinator(hass, entry)
    coord._store = MagicMock()
    coord._store.async_load = AsyncMock(return_value=None)
    coord._store.async_save = AsyncMock()
    maalt_fra_timestart(coord, NAA)
    # Tre dager bak seg, så topp-3-listen og dagen som ryker har innhold og
    # feltsettet i fingeravtrykket er helt.
    coord._regnskap.daily_max_kw = {date(2026, 6, 10): 4.2, date(2026, 6, 11): 3.9, date(2026, 6, 12): 3.5}
    with patch("custom_components.effektvakt.coordinator.dt_util_now", return_value=NAA):
        coord.data = await coord._async_update_data()
    # Nøkkelen er ikke en coordinatoren lager i dag. Den står for den neste
    # noen legger til uten å tenke på diagnostikken.
    coord.data["ny_nokkel_ingen_har_sett"] = f"{EFFEKT} {SENSORNAVN}"
    coord.last_update_success = False
    coord.last_exception = RuntimeError(f"{EFFEKT} svarte ikke for {TITTEL}")
    entry.runtime_data = coord
    return hass, entry


async def _dump(**kwargs) -> dict:
    hass, entry = await _lastet_entry(**kwargs)
    return await diag.async_get_config_entry_diagnostics(hass, entry)


# ---------------------------------------------------------------------------
# Personvern
# ---------------------------------------------------------------------------


class TestPersonvern:
    @pytest.mark.asyncio
    async def test_ingen_sentinel_noe_sted_i_dumpen(self):
        dump = await _dump()
        assert _forbudte_treff(dump) == []

    @pytest.mark.asyncio
    async def test_ingen_sentinel_naar_beregningen_mangler_grunnlag(self):
        """Den andre grenen i coordinatoren lager en annen data-dict."""
        dump = await _dump(effekt_tilgjengelig=False)
        assert _forbudte_treff(dump) == []

    @pytest.mark.asyncio
    async def test_ingen_sentinel_naar_entryen_ikke_er_lastet(self):
        """Den som ber om en dump har ofte et oppsett som nettopp feilet."""
        hass = make_hass_with_states({})
        hass.data = {DATA_LASTVERN: _vern(hass)}
        dump = await diag.async_get_config_entry_diagnostics(hass, _entry())
        assert dump["lastet"] is False
        assert dump["coordinator"] is None
        assert _forbudte_treff(dump) == []

    @pytest.mark.asyncio
    async def test_ukjent_felt_i_entry_og_coordinator_er_ikke_med(self):
        dump = await _dump()
        assert "fremtidig_felt" not in json.dumps(dump)
        assert "rest_fra_gammel_versjon" not in json.dumps(dump)
        assert "ny_nokkel_ingen_har_sett" not in dump["coordinator"]["data"]
        assert dump["config_entry"]["ukjente_felt_antall"] == 1
        assert dump["config_entry"]["options_felt_antall"] == 1

    @pytest.mark.asyncio
    async def test_feilmeldingen_er_ikke_med_bare_typen(self):
        dump = await _dump()
        assert dump["coordinator"]["siste_oppdatering_vellykket"] is False
        assert dump["coordinator"]["siste_feil_type"] == "RuntimeError"

    @pytest.mark.asyncio
    async def test_en_feiltype_med_ukjent_navn_vises_ikke(self):
        """Navnet på en unntaksklasse er også tekst noen andre har skrevet."""
        hass, entry = await _lastet_entry()
        entry.runtime_data.last_exception = type("KariNordmannFeil", (Exception,), {})("x")
        dump = await diag.async_get_config_entry_diagnostics(hass, entry)
        assert dump["coordinator"]["siste_feil_type"] == "annen"
        assert _forbudte_treff(dump) == []

    @pytest.mark.asyncio
    async def test_fremmed_tekst_i_et_tillatt_felt_blir_markoer(self):
        """Tillatt nøkkel betyr ikke tillatt innhold. Strengverdien vurderes for seg."""
        hass, entry = await _lastet_entry()
        entry.runtime_data.data["maal_status"] = SENSORNAVN
        entry.runtime_data.data["topp_3_dager"] = [{"dato": "2026-06-14", "kw": 3.1, SENSORNAVN: 1}]
        dump = await diag.async_get_config_entry_diagnostics(hass, entry)
        data = dump["coordinator"]["data"]
        assert data["maal_status"] == diag.TEKST_MARKOR
        assert diag.NOKKEL_MARKOR in data["topp_3_dager"][0]
        assert _forbudte_treff(dump) == []


# ---------------------------------------------------------------------------
# Aliasene: sammenhengen skal bestå når navnene er borte
# ---------------------------------------------------------------------------


class TestAliaser:
    @pytest.mark.asyncio
    async def test_samme_entitet_faar_samme_alias_i_alle_seksjoner(self):
        dump = await _dump()
        bereder = dump["laster"][0]
        kutt = dump["lastvern"]["aktive_kutt"]
        kilde = dump["coordinator"]["data"]["kutt_kilder"][0]

        assert bereder["alias"] == "last_1"
        assert kilde["last_alias"] == "last_1"
        assert kilde["bryter_alias"] == bereder["bryter_alias"]
        assert kilde["entitet_alias"] == bereder["effekt_entitet_alias"]
        assert kutt[0]["aktuator_alias"] == bereder["bryter_alias"]
        assert kutt[0]["last_alias"] == "last_1"

    @pytest.mark.asyncio
    async def test_aliaset_beholder_domenet(self):
        dump = await _dump()
        assert dump["inndata"]["effekt"]["entitet_alias"].startswith("sensor.alias_")
        assert dump["inndata"]["energi"]["entitet_alias"].startswith("sensor.alias_")
        assert dump["laster"][0]["bryter_alias"].startswith("switch.alias_")
        assert dump["laster"][1]["bryter_alias"].startswith("climate.alias_")
        assert dump["lastvern"]["aktive_kutt"][0]["eier_alias"].startswith("automation.alias_")

    @pytest.mark.asyncio
    async def test_ulike_entiteter_faar_ulike_aliaser(self):
        dump = await _dump()
        aliaser = [
            dump["inndata"]["effekt"]["entitet_alias"],
            dump["inndata"]["energi"]["entitet_alias"],
            dump["laster"][0]["effekt_entitet_alias"],
            dump["laster"][0]["bryter_alias"],
            dump["laster"][1]["bryter_alias"],
            dump["lastvern"]["aktive_kutt"][1]["aktuator_alias"],
        ]
        assert len(set(aliaser)) == len(aliaser)

    @pytest.mark.asyncio
    async def test_manuell_last_peker_paa_lastaliaset_ikke_navnet(self):
        """Nøkkelen til et manuelt anslag er «manuell:<navn>», og navnet er brukerens."""
        dump = await _dump()
        manuell = dump["laster"][1]
        assert manuell["alias"] == "last_2"
        assert manuell["manuelt_anslag"] is True
        assert manuell["effekt_entitet_alias"] is None
        assert manuell["navn_satt"] is True
        assert dump["coordinator"]["data"]["kutt_kilder"][1]["last_alias"] == "last_2"
        assert set(dump["coordinator"]["data"]["lastprofiler"]) == {"last_1", "last_2"}

    @pytest.mark.asyncio
    async def test_vernet_skiller_egne_laster_fra_andres(self):
        dump = await _dump()
        fremmed = dump["lastvern"]["aktive_kutt"][1]
        assert fremmed["last_alias"] is None
        assert fremmed["slipp"] is True
        sperret = dump["lastvern"]["tidligst_kutt"]
        assert sperret == [
            {
                "last_alias": "last_2",
                "aktuator_alias": dump["laster"][1]["bryter_alias"],
                "tidligst_kutt": 1_781_534_100.0,
            }
        ]

    @pytest.mark.asyncio
    async def test_tittelen_er_et_alias(self):
        dump = await _dump()
        assert dump["config_entry"]["tittel_alias"] == "tittel_1"

    @pytest.mark.asyncio
    async def test_manuell_last_uten_bryter_faar_ingen_entitet(self):
        """Uten sensor og bryter er «manuell:<navn>» det eneste coordinatoren har å vise til."""
        hass, entry = await _lastet_entry()
        entry.data[const.CONF_LASTER][1].pop(const.CONF_LAST_BRYTER)
        entry.runtime_data.data["kutt_kilder"][1]["entity_id"] = f"manuell:{MANUELT_NAVN}"
        entry.runtime_data.data["kutt_kilder"][1]["bryter"] = None
        dump = await diag.async_get_config_entry_diagnostics(hass, entry)
        rad = dump["coordinator"]["data"]["kutt_kilder"][1]
        assert rad["last_alias"] == "last_2"
        assert rad["entitet_alias"] is None
        assert rad["bryter_alias"] is None
        assert _forbudte_treff(dump) == []


def test_rens_gir_bare_json_primitiver():
    """Tider blir ISO-tekst, dataklasser dicter og ukjente typer en markør."""
    assert diag.rens(datetime(2026, 6, 15, 14, 30)) == "2026-06-15T14:30:00"
    assert diag.rens(Lastkutt(eier=EIER, frist=1.0, min_paatid=2.0))["eier"] == EIER
    assert diag.rens((1, float("nan"))) == [1, None]
    assert diag.rens({1, 2}) == "<utelatt: set>"
    assert diag.rens_trygg({"kw": [PERSON]}) == {"kw": [diag.TEKST_MARKOR]}


# ---------------------------------------------------------------------------
# Tillatelseslisten: hvert felt er en beslutning
# ---------------------------------------------------------------------------


def _conf_verdier(*, last: bool) -> set[str]:
    return {
        verdi
        for navn, verdi in vars(const).items()
        if navn.startswith("CONF_") and navn.startswith("CONF_LAST_") is last and isinstance(verdi, str)
    }


class TestTillatelsesliste:
    def test_hvert_konfigfelt_er_tatt_med_eller_utelatt(self):
        behandlet = set(diag.VALG_ALLOWLIST) | set(diag.DATAFELT_UTELATT)
        assert _conf_verdier(last=False) <= behandlet
        assert not set(diag.VALG_ALLOWLIST) & set(diag.DATAFELT_UTELATT)

    def test_hvert_lastfelt_er_tatt_med_eller_utelatt(self):
        behandlet = set(diag.LAST_ALLOWLIST) | set(diag.LAST_UTELATT)
        assert {f.name for f in fields(LastOppsett)} <= behandlet
        assert _conf_verdier(last=True) <= behandlet

    def test_hvert_felt_i_kutt_kildene_er_tatt_med_eller_utelatt(self):
        behandlet = set(diag.KUTTKILDE_ALLOWLIST) | set(diag.KUTTKILDE_UTELATT)
        assert {f.name for f in fields(KuttKilde)} <= behandlet

    def test_hvert_felt_i_et_lastkutt_er_tatt_med_eller_utelatt(self):
        behandlet = set(diag.LASTKUTT_ALLOWLIST) | set(diag.LASTKUTT_UTELATT)
        assert {f.name for f in fields(Lastkutt)} == behandlet

    @pytest.mark.asyncio
    @pytest.mark.parametrize("effekt_tilgjengelig", [True, False])
    async def test_hver_noekkel_coordinatoren_lager_er_behandlet(self, effekt_tilgjengelig):
        """En ny nøkkel i coordinator.data skal kreve en beslutning her.

        Uten denne ville et nytt felt bare manglet i dumpen, og ingen ville
        visst om det var med vilje.
        """
        _, entry = await _lastet_entry(effekt_tilgjengelig=effekt_tilgjengelig)
        data = dict(entry.runtime_data.data)
        data.pop("ny_nokkel_ingen_har_sett")
        behandlet = set(diag.DATA_ALLOWLIST) | set(diag.DATA_SAERBEHANDLET)
        assert set(data) - behandlet == set()

        for rad in data["kutt_kilder"]:
            assert set(rad) - set(diag.KUTTKILDE_ALLOWLIST) - set(diag.KUTTKILDE_UTELATT) - {"lastprofil"} == set()
        for profil in data["lastprofiler"].values():
            assert set(profil) - set(diag.LASTPROFIL_ALLOWLIST) == set()

    @pytest.mark.asyncio
    async def test_en_vanlig_dump_har_ingen_markoerer(self):
        """Vokabularet dekker det coordinatoren faktisk skriver.

        Ellers ville tekstvakten gjort dumpen trygg ved å gjøre den ubrukelig.
        """
        tekst = json.dumps(await _dump(), ensure_ascii=False)
        assert diag.TEKST_MARKOR not in tekst
        assert diag.NOKKEL_MARKOR not in tekst
        assert "<utelatt:" not in tekst

    @pytest.mark.asyncio
    async def test_dumpen_er_ren_json(self):
        """Øverste kapasitetstrinn er uendelig, og JSON har ikke uendelig."""
        dump = await _dump()
        json.dumps(dump, allow_nan=False)
        assert dump["coordinator"]["kapasitetstrinn"][-1][0] is None

    def test_tekstvakten_slipper_bare_kjente_ord_og_formater(self):
        assert diag.tekstvakt("over_terskel")
        assert diag.tekstvakt("2026-06-15T14:30:00+02:00")
        assert diag.tekstvakt("2026-06-15")
        assert not diag.tekstvakt(PERSON)
        assert not diag.tekstvakt(EFFEKT)
        assert not diag.tekstvakt(MAALEPUNKT)


# ---------------------------------------------------------------------------
# Skjemaversjonen og fingeravtrykket av feltsettet
# ---------------------------------------------------------------------------

# Dicter der nøklene er data og ikke skjema: lastaliasene i lastprofilene.
VERDIDICTER: frozenset[str] = frozenset({"coordinator.data.lastprofiler"})


def _feltsett(dump) -> set[str]:
    """Hvert navngitte felt i dumpen, som en sti: «laster[].bryter_alias».

    Bare navn. Verdier og vokabular er ikke med, så en ny DSO eller en annen
    fixture rører ikke fingeravtrykket. Et nytt eller fjernet felt gjør det.
    """
    felt: set[str] = set()

    def gaa(verdi, sti):
        if isinstance(verdi, dict):
            if sti in VERDIDICTER:
                for under in verdi.values():
                    gaa(under, f"{sti}.*")
                return
            for noekkel, under in verdi.items():
                barn = f"{sti}.{noekkel}" if sti else str(noekkel)
                felt.add(barn)
                gaa(under, barn)
        elif isinstance(verdi, list):
            for under in verdi:
                gaa(under, f"{sti}[]")

    gaa(dump, "")
    return felt


def _fingeravtrykk(felt: set[str]) -> str:
    return hashlib.sha256("\n".join(sorted(felt)).encode()).hexdigest()[:16]


# Feltsettet slik det så ut da hver skjemaversjon ble sluppet. Utvides eller
# krympes feltsettet, bump DIAGNOSTICS_SCHEMA_VERSION og legg til en linje her.
# Linjene over er historikk og skal ikke røres.
SKJEMA_FINGERAVTRYKK: dict[int, str] = {
    1: "965ec9dd0ea89499",
    2: "c3c2fd7bf53c5a2a",
}


class TestSkjemaversjon:
    @pytest.mark.asyncio
    async def test_versjonen_staar_i_dumpen(self):
        assert (await _dump())["diagnostics_schema_version"] == diag.DIAGNOSTICS_SCHEMA_VERSION

    @pytest.mark.asyncio
    async def test_feltsettet_er_det_som_er_pinnet_for_versjonen(self):
        felt = _feltsett(await _dump())
        fasit = SKJEMA_FINGERAVTRYKK.get(diag.DIAGNOSTICS_SCHEMA_VERSION)
        assert fasit is not None, f"skjemaversjon {diag.DIAGNOSTICS_SCHEMA_VERSION} mangler i SKJEMA_FINGERAVTRYKK"
        assert _fingeravtrykk(felt) == fasit, (
            "feltsettet i dumpen er ikke det som er pinnet for skjemaversjon "
            f"{diag.DIAGNOSTICS_SCHEMA_VERSION}. Er felt lagt til eller fjernet, bump "
            "DIAGNOSTICS_SCHEMA_VERSION og legg inn fingeravtrykket "
            f"{_fingeravtrykk(felt)} på en ny linje.\nfeltene nå ({len(felt)}):\n" + "\n".join(sorted(felt))
        )

    def test_siste_linje_er_gjeldende_versjon(self):
        assert max(SKJEMA_FINGERAVTRYKK) == diag.DIAGNOSTICS_SCHEMA_VERSION
        assert len(set(SKJEMA_FINGERAVTRYKK.values())) == len(SKJEMA_FINGERAVTRYKK)
