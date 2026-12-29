"""Vedvarende eierskap og fristslipp for lastkutt fra blueprintene.

Automasjoner kan avbrytes og lastes paa nytt. Derfor eier denne vakten
originaltilstand, frist og minste paatid, og skriver dem foer lasten kuttes.
Vakten lever til HA stopper, ogsaa ved reload/fjerning av et config entry:
et allerede overtatt ansvar for gjeninnkobling maa fullfoeres.
"""

from __future__ import annotations

import asyncio
import logging
import math
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.const import EVENT_HOMEASSISTANT_STOP, EVENT_STATE_CHANGED
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_point_in_utc_time, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .tilgang import async_krev_styring

if TYPE_CHECKING:
    from collections.abc import Callable

    from homeassistant.core import Event, EventStateChangedData, HomeAssistant, ServiceCall, State

    # Nyere Home Assistant bruker probatio i stedet for voluptuous, og sender
    # importen under dit i kjoeretid. Typesjekken ser ikke omveien.
    import probatio as vol  # isort: skip
else:
    import voluptuous as vol

_LOGGER = logging.getLogger(__name__)
DATA_LASTVERN = f"{DOMAIN}_lastvern"
SERVICE_STYR_LAST = "styr_last"

# Alt Effektvakt kan be en enhet om. `_kall` er det eneste stedet i pakken som
# kaller en tjeneste, og avviser resten. SECURITY.md lover det samme, og
# tests/test_sikkerhetspaastander.py holder de to like.
TILLATTE_KALL: frozenset[tuple[str, str]] = frozenset(
    {("switch", "turn_off"), ("switch", "turn_on"), ("climate", "set_temperature")}
)

# Saa lenge venter vi paa svar fra en enhet foer de andre lastene slipper til.
KALL_FRIST_S = 30.0

SKJEMA = vol.Schema(
    {
        vol.Required("entity_id"): cv.entity_id,
        vol.Required("eier"): cv.entity_id,
        vol.Required("kutt"): cv.boolean,
        vol.Optional("automatikk_switch", default=""): vol.Any("", cv.entity_id),
        vol.Optional("max_off_minutes", default=60): vol.All(vol.Coerce(float), vol.Range(min=1, max=240)),
        vol.Optional("min_on_minutes", default=5): vol.All(vol.Coerce(float), vol.Range(min=1, max=30)),
        vol.Optional("min_temp", default=10): vol.All(vol.Coerce(float), vol.Range(min=5, max=30)),
    }
)


@dataclass
class Lastkutt:
    """Ett overtatt ansvar. Fristene er UTC-sekunder, ogsaa rundt sommertid."""

    eier: str
    frist: float
    min_paatid: float
    original: float | None = None
    kutt_temp: float | None = None
    slipp: bool = False
    start: float | None = None
    # De to under lagres ikke. Etter en omstart vet vi ikke hva enheten viste
    # imens, og da er det tryggest aa begynne paa nytt.
    #
    # Om aktuatoren har vist noe annet enn foer kuttet. Til da kan tilstanden
    # vaere den gamle, og `on` sier ikke at lasten er paa.
    virkning_sett: bool = False
    # Da vi ba om gjeninnkobling uten aa ha sett virkningen av kuttet.
    sluppet: float | None = None

    def til_lagring(self) -> dict[str, Any]:
        """Radene i lagringen. Et ukjent felt faar en eldre versjon til aa kaste ansvaret."""
        rad = asdict(self)
        del rad["virkning_sett"], rad["sluppet"]
        return rad


class Lastvern:
    """Serialiser forespoersler, og behold eierskap til restore er bekreftet."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.store = Store[dict[str, Any]](hass, 1, DATA_LASTVERN)
        self.kutt: dict[str, Lastkutt] = {}
        self.tidligst_kutt: dict[str, float] = {}
        self._profilkutt: dict[str, list[tuple[float, float]]] = {}
        self._laas = asyncio.Lock()
        # Kall enheten ikke har svart paa. Hoeyst ett per last.
        self._utestaaende: dict[str, asyncio.Task[Any]] = {}
        self._avmeld: list[Callable[[], None]] = []
        self._avmeld_frist: Callable[[], None] | None = None
        self._avmeld_stopp: Callable[[], None] | None = None

    async def async_start(self) -> None:
        """Les eierskap fra disk; etter HA-start slipper vi alle gamle kutt."""
        lagret = await self.store.async_load() or {}
        for entity_id, rad in lagret.get("kutt", {}).items():
            try:
                kutt = Lastkutt(**rad)
                if not math.isfinite(kutt.frist) or not math.isfinite(kutt.min_paatid):
                    raise ValueError("ugyldig frist")
                if kutt.start is not None and not math.isfinite(kutt.start):
                    raise ValueError("ugyldig kuttstart")
                if not entity_id.startswith(("switch.", "climate.")):
                    raise ValueError("ugyldig last")
                kutt.slipp = True
                self.kutt[entity_id] = kutt
            except (TypeError, ValueError):
                _LOGGER.warning("Ignorerer ugyldig lagret lastkutt for %s", entity_id)
        self.tidligst_kutt = {
            entity_id: float(verdi)
            for entity_id, verdi in lagret.get("tidligst_kutt", {}).items()
            if isinstance(verdi, (int, float)) and math.isfinite(verdi)
        }
        for entity_id, vinduer in lagret.get("profilkutt", {}).items():
            if not entity_id.startswith(("switch.", "climate.")) or not isinstance(vinduer, list):
                continue
            for vindu in vinduer:
                if not isinstance(vindu, (list, tuple)) or len(vindu) != 2:
                    continue
                fra, til = vindu
                if (
                    all(isinstance(t, (int, float)) and not isinstance(t, bool) and math.isfinite(t) for t in vindu)
                    and fra < til
                ):
                    self._noter_profilkutt(entity_id, fra, til)
        self._rydd_profilkutt(dt_util.utcnow().timestamp())
        self._avmeld = [
            async_track_time_interval(self.hass, self.async_sjekk, timedelta(seconds=30)),
            self.hass.bus.async_listen(EVENT_STATE_CHANGED, self._async_endret),
        ]
        self._avmeld_stopp = self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, self._stopp)
        await self.async_sjekk()

    def _stopp(self, _event: Event | None = None) -> None:
        """Fjern callbacks, men behold lagret ansvar til neste oppstart."""
        if self._avmeld_stopp is not None and _event is None:
            self._avmeld_stopp()
        self._avmeld_stopp = None
        for avmeld in self._avmeld:
            avmeld()
        self._avmeld.clear()
        if self._avmeld_frist:
            self._avmeld_frist()
            self._avmeld_frist = None

    def _planlegg_frist(self) -> None:
        if self._avmeld_frist:
            self._avmeld_frist()
            self._avmeld_frist = None
        framtid = [k.frist for k in self.kutt.values() if not k.slipp]
        if framtid:
            self._avmeld_frist = async_track_point_in_utc_time(
                self.hass, self.async_sjekk, datetime.fromtimestamp(min(framtid), UTC)
            )

    def _rydd_profilkutt(self, naa: float) -> None:
        grense = naa - timedelta(days=7).total_seconds()
        self._profilkutt = {
            aktuator: [(max(fra, grense), til) for fra, til in vinduer if til > grense]
            for aktuator, vinduer in self._profilkutt.items()
            if any(til > grense for _, til in vinduer)
        }

    def _noter_profilkutt(self, aktuator: str, start: float, slutt: float) -> None:
        if slutt <= start:
            return
        vinduer = sorted([*self._profilkutt.get(aktuator, []), (start, slutt)])
        sammenslaatt: list[tuple[float, float]] = []
        for fra, til in vinduer:
            if sammenslaatt and fra <= sammenslaatt[-1][1]:
                sammenslaatt[-1] = (sammenslaatt[-1][0], max(til, sammenslaatt[-1][1]))
            else:
                sammenslaatt.append((fra, til))
        self._profilkutt[aktuator] = sammenslaatt

    def profilvinduer(self, aktuator: str, naa: datetime) -> list[tuple[datetime, datetime]]:
        """Egne kutt til profilinnleseren, inkludert uavklart restore.

        Gamle lagrede ansvar mangler start. Da utelates konservativt hele
        syvdagersvinduet fram til restore; fristen brukes aldri som kuttstart.
        """
        if naa.tzinfo is None:
            raise ValueError("Profilvinduer krever tidssone")
        slutt = naa.timestamp()
        self._rydd_profilkutt(slutt)
        grense = slutt - timedelta(days=7).total_seconds()
        vinduer = list(self._profilkutt.get(aktuator, []))
        if (kutt := self.kutt.get(aktuator)) is not None:
            start = max(grense, kutt.start if kutt.start is not None else grense)
            if start < slutt:
                vinduer.append((start, slutt))
        return [
            (datetime.fromtimestamp(fra, UTC), datetime.fromtimestamp(min(til, slutt), UTC))
            for fra, til in vinduer
            if fra < min(til, slutt)
        ]

    async def _lagre(self) -> None:
        self._rydd_profilkutt(dt_util.utcnow().timestamp())
        await self.store.async_save(
            {
                "kutt": {entity_id: kutt.til_lagring() for entity_id, kutt in self.kutt.items()},
                "tidligst_kutt": self.tidligst_kutt,
                "profilkutt": self._profilkutt,
            }
        )
        self._planlegg_frist()

    async def _async_endret(self, event: Event[EventStateChangedData]) -> None:
        kutt = self.kutt.get(event.data.get("entity_id", ""))
        if kutt is not None:
            _noter_virkning(kutt, event.data.get("new_state"))
            await self.async_sjekk()

    async def async_sjekk(self, _now: datetime | None = None) -> None:
        """Fristslipp og nye forsoek naar en utilgjengelig aktuator kommer tilbake."""
        async with self._laas:
            for entity_id, kutt in list(self.kutt.items()):
                if kutt.slipp or dt_util.utcnow().timestamp() >= kutt.frist:
                    kutt.slipp = True
                    await self._slipp(entity_id, kutt)

    async def _kall(self, service: str, data: dict[str, Any]) -> None:
        """Send ett av de tillatte kallene til en last, og vent en begrenset tid paa svar.

        Et kall som gaar over fristen, avbrytes ikke: en synkron integrasjon kan
        utfoere det senere likevel, og da ville lasten staatt av uten eier. Vi
        slutter bare aa vente. Til svaret kommer, sendes ingen nye kall til den
        samme lasten, og ansvaret beholdes.
        """
        entity_id = data["entity_id"]
        domain = entity_id.split(".")[0]
        if (domain, service) not in TILLATTE_KALL:
            raise ValueError(f"Effektvakt kaller ikke {domain}.{service}")
        oppgave = self.hass.async_create_background_task(
            self.hass.services.async_call(domain, service, data, blocking=True), f"effektvakt {service} {entity_id}"
        )
        self._utestaaende[entity_id] = oppgave
        try:
            ferdig, _ = await asyncio.wait({oppgave}, timeout=KALL_FRIST_S)
        except asyncio.CancelledError:
            # Automasjonen ble stoppet. Enheten holder fortsatt paa med kallet.
            self._foelg_opp(entity_id, oppgave)
            raise
        if not ferdig:
            self._foelg_opp(entity_id, oppgave)
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="lastvern_svarer_ikke",
                translation_placeholders={"entity_id": entity_id, "sekunder": f"{KALL_FRIST_S:g}"},
            )
        del self._utestaaende[entity_id]
        oppgave.result()

    def _foelg_opp(self, entity_id: str, oppgave: asyncio.Task[Any]) -> None:
        """Ta lasten opp igjen naar et kall vi sluttet aa vente paa, er ferdig."""

        def _besvart(oppgave: asyncio.Task[Any]) -> None:
            del self._utestaaende[entity_id]
            if oppgave.cancelled():
                return
            if (feil := oppgave.exception()) is not None:
                _LOGGER.warning("%s svarte til slutt med en feil: %s", entity_id, feil)
            if self._avmeld:
                self.hass.async_create_task(self.async_sjekk())

        oppgave.add_done_callback(_besvart)

    async def _slipp(self, entity_id: str, kutt: Lastkutt) -> None:
        if entity_id in self._utestaaende:
            return
        state = self.hass.states.get(entity_id)
        if state is None or state.state in ("unknown", "unavailable"):
            return
        _noter_virkning(kutt, state)
        if kutt.sluppet is not None and not kutt.virkning_sett:
            # Kuttet kan fortsatt slaa igjennom. Vi eier lasten til minste
            # paatid er ute, saa et sent `off` blir rettet og ikke staaende.
            if dt_util.utcnow().timestamp() >= kutt.sluppet + kutt.min_paatid:
                await self._gi_fra_seg(entity_id, kutt, paa_siden=kutt.sluppet)
            return
        domain = entity_id.split(".")[0]
        if domain == "switch":
            # Tilstanden kan henge etter kuttet, saa `on` her beviser ikke at
            # lasten er paa igjen. turn_on paa en bryter som alt staar paa er
            # ufarlig, og det er bare en kvittert turn_on som gir ansvaret fra seg.
            ferdig = False
            service = "turn_on"
            data: dict[str, Any] = {"entity_id": entity_id}
        else:
            temperatur = state.attributes.get("temperature")
            if not isinstance(temperatur, (int, float)) or not math.isfinite(temperatur):
                return
            # Et nytt manuelt setpunkt er brukerens valg, ikke noe vi skal angre.
            # Originalen sendes likevel paa nytt: staar den der fortsatt, kan
            # det vaere fordi kuttet ennaa ikke har slaatt igjennom.
            ferdig = temperatur != kutt.original and not _er_kuttsetpunkt(
                temperatur, kutt=kutt, attributter=state.attributes
            )
            service = "set_temperature"
            data = {"entity_id": entity_id, "temperature": kutt.original}
        if not ferdig:
            try:
                await self._kall(service, data)
            except Exception:
                # Hvilken som helst feil, ogsaa tidsavbrudd fra en integrasjon som
                # ikke pakker dem inn, skal bare utsette denne lasten. Slipper
                # feilen ut, stopper den gjeninnkoblingen av alle lastene etter.
                _LOGGER.warning("Kan ikke gjenopprette %s, proever igjen", entity_id, exc_info=True)
                return
            state = self.hass.states.get(entity_id)
            ferdig = (
                state is not None
                and state.state not in ("unknown", "unavailable")
                and (
                    state.state == "on" if domain == "switch" else state.attributes.get("temperature") == kutt.original
                )
            )
        if not ferdig:
            return
        naa = dt_util.utcnow().timestamp()
        # Kallet kan ha gitt oss virkningen og gjeninnkoblingen i samme slengen.
        _noter_virkning(kutt, self.hass.states.get(entity_id))
        if kutt.virkning_sett:
            await self._gi_fra_seg(entity_id, kutt, paa_siden=naa)
        else:
            kutt.sluppet = naa

    async def _gi_fra_seg(self, entity_id: str, kutt: Lastkutt, *, paa_siden: float) -> None:
        """Gjeninnkoblingen er bekreftet. Minste paatid regnes fra `paa_siden`."""
        start = kutt.start if kutt.start is not None else paa_siden - timedelta(days=7).total_seconds()
        self._noter_profilkutt(entity_id, start, paa_siden)
        self.tidligst_kutt[entity_id] = paa_siden + kutt.min_paatid
        del self.kutt[entity_id]
        await self._lagre()

    async def async_styr(self, call: ServiceCall) -> None:
        """Be om kutt eller slipp. Gjentatte kutt forlenger aldri fristen."""
        await async_krev_styring(call, call.data["entity_id"])
        async with self._laas:
            data = call.data
            entity_id = data["entity_id"]
            eier = data["eier"]
            domain = entity_id.split(".")[0]
            if domain not in ("switch", "climate"):
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="lastvern_ugyldig_last",
                )
            if not eier.startswith("automation."):
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="lastvern_ugyldig_eier",
                )
            kutt = self.kutt.get(entity_id)
            if kutt is not None and kutt.eier != eier:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="lastvern_opptatt",
                    translation_placeholders={"entity_id": entity_id, "eier": kutt.eier},
                )
            automatikk = data["automatikk_switch"]
            skal_kutte = data["kutt"] and (not automatikk or self.hass.states.is_state(automatikk, "on"))
            naa = dt_util.utcnow()
            if kutt is not None:
                if not skal_kutte or kutt.slipp or naa.timestamp() >= kutt.frist:
                    kutt.slipp = True
                    await self._lagre()
                    await self._slipp(entity_id, kutt)
                return
            if not skal_kutte or naa.timestamp() < self.tidligst_kutt.get(entity_id, 0):
                return
            state = self.hass.states.get(entity_id)
            if state is None or state.state in ("unknown", "unavailable", "off"):
                return
            original = None
            kutt_temp = None
            if domain == "switch" and state.state != "on":
                return
            if domain == "climate" and _kjoeler(state):
                return
            if domain == "climate":
                original = state.attributes.get("temperature")
                kutt_temp = data["min_temp"]
                if not isinstance(original, (int, float)) or not math.isfinite(original) or original <= kutt_temp:
                    return
            frist = min(
                naa.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1),
                naa + timedelta(minutes=data["max_off_minutes"]),
            )
            kutt = Lastkutt(
                eier, frist.timestamp(), data["min_on_minutes"] * 60, original, kutt_temp, start=naa.timestamp()
            )
            self.kutt[entity_id] = kutt
            # Ansvar foer handling: ogsaa stroembrudd rett etter turn_off maa kunne rettes.
            await self._lagre()
            service = "turn_off" if domain == "switch" else "set_temperature"
            service_data: dict[str, Any] = {"entity_id": entity_id}
            if domain == "climate":
                service_data["temperature"] = kutt_temp
            try:
                await self._kall(service, service_data)
            except Exception:
                # Utfallet kan vaere uvisst selv om tjenesten feilet, ogsaa ved
                # tidsavbrudd. Behold ansvaret og slipp med en gang.
                kutt.slipp = True
                await self._lagre()
                raise


def _kjoeler(state: State) -> bool:
    """Om termostaten kjoeler. Et lavere setpunkt gir da mer forbruk, ikke mindre.

    I `auto` og `heat_cool` sier modusen ingenting om hva den gjoer naa, og da
    er det `hvac_action` som avgjoer. Oppgir termostaten den ikke, regner vi
    med varme, som foer.
    """
    return state.state in ("cool", "dry") or state.attributes.get("hvac_action") in ("cooling", "drying")


def _noter_virkning(kutt: Lastkutt, state: State | None) -> None:
    """Husk om aktuatoren har vist at noe skjedde etter kuttet."""
    if state is None or state.state in ("unknown", "unavailable"):
        return
    if kutt.original is None:
        virket = state.state != "on"
    else:
        virket = state.attributes.get("temperature") != kutt.original
    kutt.virkning_sett = kutt.virkning_sett or virket


def _er_kuttsetpunkt(temperatur: float, *, kutt: Lastkutt, attributter: Any) -> bool:
    """Om setpunktet fortsatt er det vi satte, slik termostaten gjengir det.

    Mange termostater runder til halve eller hele grader, og mange godtar ikke
    under sin egen `min_temp`. Svaret paa et kutt til 9,6 grader kan derfor bli
    10, og et kutt til 10 kan bli 16. Begge er vaart kutt, ikke et manuelt
    valg. Alt utenfor ett temperatursteg fra det termostaten kunne gitt oss,
    er brukerens setpunkt og beholdes.
    """
    if kutt.kutt_temp is None:
        return False
    forventet = float(kutt.kutt_temp)
    enhetens_min = attributter.get("min_temp")
    if isinstance(enhetens_min, (int, float)) and math.isfinite(enhetens_min):
        forventet = max(forventet, float(enhetens_min))
    oppgitt = attributter.get("target_temp_step")
    # Uten oppgitt steg antar vi hele grader, den groveste vanlige oppløsningen.
    steg = 1.0
    if isinstance(oppgitt, (int, float)) and math.isfinite(oppgitt) and oppgitt > 0:
        steg = float(oppgitt)
    return abs(temperatur - forventet) < steg


async def async_setup_lastvern(hass: HomeAssistant) -> None:
    """En vakt per HA, uavhengig av blueprint- og config-entry-reload."""
    if DATA_LASTVERN in hass.data:
        return
    vern = Lastvern(hass)
    hass.data[DATA_LASTVERN] = vern
    await vern.async_start()
    hass.services.async_register(DOMAIN, SERVICE_STYR_LAST, vern.async_styr, schema=SKJEMA)
