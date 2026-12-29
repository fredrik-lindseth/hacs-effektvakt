"""Effektvakt integration for Home Assistant."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.const import Platform
from homeassistant.core import callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_time_interval

from .const import DOMAIN, ENTRY_VERSION, WATCHDOG_INTERVAL_SECONDS
from .coordinator import EffektvaktCoordinator, dt_util_now, is_coordinator_stale, lag_store
from .frontend import async_register_frontend, async_unregister_frontend
from .laster import migrer_til_laster
from .lastvern import DATA_LASTVERN, async_setup_lastvern
from .modell import gyldig_maaltrinn
from .profilhistorikk import Profilhistorikk
from .reparasjoner import (
    ISSUE_FASTLEDD_METODE,
    ISSUE_MAALTRINN_UGYLDIG,
    ISSUE_MANGLER_TOPPTRINN,
    ISSUE_UKJENT_DSO,
    sett_repair,
    slett_repairs,
)
from .sensorvakt import Sensorvakt
from .services import async_setup_services

if TYPE_CHECKING:
    from asyncio import Task
    from datetime import datetime

    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.typing import ConfigType

    from .oppsett import TrinnOppsett

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.SWITCH]

# Effektvakt settes bare opp gjennom config entries, ingen YAML. Uten denne
# sier hassfest fra om at en integrasjon med async_setup maa ha et skjema.
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


def _meld_oppsettsproblemer(
    hass: HomeAssistant, entry: ConfigEntry, oppsett: TrinnOppsett, *, valgt_maal_kw: float | None
) -> None:
    """Gjoer hullene i trinn-tabellen om til noe brukeren faktisk ser.

    Loggen alene naar ingen. Tilfellene gjoer vakten taus, saa de hoerer
    hjemme i Reparasjoner der HA viser dem uoppfordret. Ingen av dem lar seg
    fikse med en knapp: trinnene velges i oppsettsflyten, saa meldingen sier
    hva brukeren skal gjoere.
    """
    sett_repair(
        hass,
        entry,
        noekkel=ISSUE_UKJENT_DSO,
        aktiv=oppsett.dso_ukjent,
        severity=ir.IssueSeverity.ERROR,
        placeholders={"dso": oppsett.dso_noekkel},
    )
    sett_repair(
        hass,
        entry,
        noekkel=ISSUE_MANGLER_TOPPTRINN,
        aktiv=oppsett.mangler_topptrinn,
        severity=ir.IssueSeverity.WARNING,
        placeholders={"hoyeste_kw": _kw_tekst(oppsett.hoyeste_terskel_kw)},
    )

    sett_repair(
        hass,
        entry,
        noekkel=ISSUE_FASTLEDD_METODE,
        aktiv=oppsett.metode_ikke_stoettet,
        severity=ir.IssueSeverity.ERROR,
        placeholders={"dso": oppsett.dso_noekkel, "metode": oppsett.fastledd_metode},
    )
    # Uten trinn er det en av meldingene over som er forklaringen.
    sett_repair(
        hass,
        entry,
        noekkel=ISSUE_MAALTRINN_UGYLDIG,
        aktiv=valgt_maal_kw is not None
        and bool(oppsett.trinn)
        and not gyldig_maaltrinn(trinn=oppsett.trinn, valgt_maal_kw=valgt_maal_kw),
        severity=ir.IssueSeverity.WARNING,
        placeholders={"maal_kw": _kw_tekst(valgt_maal_kw)},
    )


def _kw_tekst(kw: float | None) -> str:
    """kW-verdien slik den skal staa i en melding: uten desimaler naar den er hel."""
    if kw is None:
        return "-"
    return str(int(kw)) if kw == int(kw) else str(kw)


async def async_setup(hass: HomeAssistant, _config: ConfigType) -> bool:
    """Sett opp det som hoerer til HA-oppstarten, ikke til en enkelt entry.

    Kortet serveres og meldes inn i Lovelace her, saa det ligger paa plass
    ogsaa naar HA starter uten at noen entry er satt opp enda.
    """
    async_setup_services(hass)
    await async_register_frontend(hass)
    await async_setup_lastvern(hass)
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Loeft en config entry til gjeldende format.

    Kroken maa ligge her og ikke i config_flow.py: Home Assistant slaar den opp
    paa integrasjonsmodulen. Selve oversettelsen er ren og bor i `laster.py`.

    1 -> 2: kutt_strategi, vvb_power_sensor og ekstra_power_sensors blir en
    liste over kuttbare laster. Strategien hadde ingen virkning utover hva
    `tilgjengelig_kutt` viste, saa den forsvinner uten erstatning, mens begge
    sensorfeltene blir laster med den terskelen rollen deres hadde.

    En entry fra framtiden avvises framfor aa lastes. Nedgradering er ikke noe
    vi kan gjoere noe fornuftig med, og HA melder det som en feil brukeren ser.
    """
    if entry.version > ENTRY_VERSION:
        return False
    if entry.version < 2:
        hass.config_entries.async_update_entry(entry, data=migrer_til_laster(entry.data), version=2)
        _LOGGER.info("Effektvakt-oppsettet er migrert til lasteliste (entry-versjon 2)")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Sett opp Effektvakt fra en config entry."""
    # Kallet er idempotent og skriver ingenting naar ressursen alt staar
    # riktig. Det maa likevel med: fjerner man oppsettet og legger det inn
    # igjen uten aa starte HA paa nytt, kjoerer async_setup aldri mer, og uten
    # dette ville kortet blitt staaende uten ressursoppfoering.
    await async_register_frontend(hass)

    coordinator = EffektvaktCoordinator(hass, entry)
    meldt = coordinator.trinn_oppsett
    _meld_oppsettsproblemer(hass, entry, meldt, valgt_maal_kw=coordinator.valgt_maal_kw)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator

    @callback
    def _meld_etter_tariffskifte() -> None:
        """Den nye tariffen kan ha andre trinn eller en metode vi ikke stoetter."""
        nonlocal meldt
        if coordinator.trinn_oppsett == meldt:
            return
        meldt = coordinator.trinn_oppsett
        _meld_oppsettsproblemer(hass, entry, meldt, valgt_maal_kw=coordinator.valgt_maal_kw)

    entry.async_on_unload(coordinator.async_add_listener(_meld_etter_tariffskifte))
    # I bakgrunnen: en stor database skal ikke holde igjen oppsettet.
    entry.async_create_background_task(hass, coordinator.hent_historikk(), "effektvakt dagsmaks fra statistikk")

    terskler = {
        last.effekt_sensor: last.terskel_w
        for last in coordinator.laster
        if last.profil == "auto" and last.effekt_sensor
    }
    if terskler:
        historikk = Profilhistorikk(hass)
        coordinator.profilhistorikk = historikk

        async def _oppdater_profiler(_now: datetime | None = None) -> None:
            vern = hass.data.get(DATA_LASTVERN)
            naa = dt_util_now()
            utelatte = {
                last.effekt_sensor: vern.profilvinduer(last.bryter, naa)
                for last in coordinator.laster
                if last.bryter and vern is not None and hasattr(vern, "profilvinduer")
            }
            await historikk.async_oppdater(terskler, naa=naa, utelatte_intervaller=utelatte)
            await coordinator.async_request_refresh()

        # Recorder venter ikke i den adaptive effektticken. Oppstart laster
        # sensorer foerst, saa en stor historikkdatabase ikke blokkerer oppsett.
        oppgave: Task[None] | None = None
        avsluttet = False

        @callback
        def _start_profiloppdatering(_now: datetime | None = None) -> None:
            nonlocal oppgave
            if avsluttet or (oppgave is not None and not oppgave.done()):
                return
            oppgave = entry.async_create_background_task(hass, _oppdater_profiler(), "effektvakt lastprofiler")

        def _stopp_profiler() -> None:
            nonlocal avsluttet
            avsluttet = True
            if oppgave is not None:
                oppgave.cancel()

        entry.async_on_unload(_stopp_profiler)
        entry.async_on_unload(async_track_time_interval(hass, _start_profiloppdatering, timedelta(hours=1)))
        _start_profiloppdatering()

    async def _watchdog_check(_now: datetime) -> None:
        if is_coordinator_stale(
            last_successful_update=coordinator._last_successful_update,
            now=dt_util_now(),
        ):
            _LOGGER.warning("Effektvakt coordinator stale, setter sensorer til unknown")
            coordinator.async_set_updated_data({})

    entry.async_on_unload(
        async_track_time_interval(hass, _watchdog_check, timedelta(seconds=WATCHDOG_INTERVAL_SECONDS))
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    Sensorvakt(hass, entry).start()

    entry.async_on_unload(entry.add_update_listener(_async_options_updated))

    return True


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload integration når options endrer seg."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Ta ned plattformene. Tjenestene staar, se `services.py`."""
    unload_ok: bool = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if not unload_ok:
        return False

    if isinstance(entry.runtime_data, EffektvaktCoordinator):
        await entry.runtime_data.lagre_naa()

    # Tjenestene finner lastede oppsett paa runtime_data. Uten dette ville de
    # skrevet til koordinatoren vi nettopp lastet ut, uten aa si fra.
    entry.runtime_data = None
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Rydd etter et oppsett brukeren sletter.

    Reparasjonene og timeregnskapet hoerer til entry_id-en og kan aldri brukes
    igjen. Lagringen til lastvernet roeres ikke: den kan ha ansvar for en last
    som skal kobles inn igjen, og vernet lever videre uten oppsettet.

    Kortet tas ut av Lovelace-ressursene naar siste oppsett er fjernet.

    Ressursregisteret er brukerens eget og deles med HACS, saa det vi la inn
    der skal ryddes ut igjen. Har brukeren flere Effektvakt-oppsett, blir
    oppfoeringen staaende til det siste er borte.

    Entryen som fjernes filtreres bort framfor aa stole paa at HA har tatt den
    ut av registeret alt. HA 2025.1 kaller denne kroken foer entryen slettes
    fra ``_entries``, 2026.9 etter, saa et raatt ``async_entries``-oppslag ville
    ment at det staar et oppsett igjen paa den eldste versjonen og latt
    oppfoeringen bli liggende for alltid.
    """
    slett_repairs(hass, entry)
    await lag_store(hass, entry.entry_id).async_remove()

    if [e for e in hass.config_entries.async_entries(DOMAIN) if e.entry_id != entry.entry_id]:
        return
    await async_unregister_frontend(hass)
