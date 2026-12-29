"""Diagnostikk for Effektvakt, laget for å limes inn i en offentlig sak.

Entitets-id-er, entry-tittelen og navnene brukeren gir lastene sine er valgt
av brukeren, og de bærer ofte personnavn, adresse eller målepunkt-ID. Filen
skal kunne deles som den er. Fire regler sørger for det:

1. **Tillatelsesliste på nøklene.** Ingenting kommer med fordi det tilfeldigvis
   ligger i `entry.data`, `entry.options`, `coordinator.data` eller lastvernet.
   Hvert felt står oppført her, og `tests/test_diagnostics.py` feller oss når
   coordinatoren, lastoppsettet eller vernet får et felt som verken er tatt med
   eller uttrykkelig utelatt. En svarteliste ville lekket det neste feltet noen
   la til, fordi den må kjenne alt farlig på forhånd.
2. **Tillatelsesliste på strengverdiene.** En tillatt nøkkel sier ingenting om
   hva som står under den. Tall og bool bærer ikke navn, men en streng bærer
   det den blir matet med. Hver streng fra entryen og coordinatoren går derfor
   gjennom `tekstvakt` og må stå i et kjent vokabular eller treffe et kjent
   format (ISO-dato og -tid). Alt annet blir en markør.
3. **Aliaser.** Entitets-id-er og tittelen byttes med tellere som er stabile
   innenfor én nedlasting. Samme entitet får samme alias overalt, så man ser at
   bryteren lastvernet holder er den samme som lasten i oppsettet. HA-domenet
   beholdes når det er et domene integrasjonen faktisk bruker, så leseren ser
   om det er en sensor, en bryter eller en termostat. Lastene heter `last_1`,
   `last_2` i den rekkefølgen de står i oppsettet.
4. **Bare JSON-primitiver.** Alt går gjennom `rens()`, så `json.dumps` lykkes
   med `allow_nan=False`. Øverste kapasitetstrinn er uendelig, og uendelig
   finnes ikke i JSON.

Skjemaet er versjonert med `DIAGNOSTICS_SCHEMA_VERSION`, og testene binder
versjonen til et fingeravtrykk av feltsettet. Legger du til eller fjerner et
felt, bump versjonen.
"""

from __future__ import annotations

import builtins
import math
import re
from dataclasses import asdict, is_dataclass
from datetime import date, datetime
from typing import TYPE_CHECKING, Any

from .const import (
    CONF_BRUK_LASTPROFILER,
    CONF_CONFIRM_PEAK_SENSOR,
    CONF_DSO,
    CONF_ENERGY_SENSOR,
    CONF_KAPASITETSTRINN_CUSTOM,
    CONF_LASTER,
    CONF_MIN_RISIKO_FOR_KUTT,
    CONF_POWER_SENSOR,
    CONF_RISIKO_HOLDETID_MINUTTER,
    CONF_SAFETY_BUFFER_KW,
    CONF_VALGT_MAAL_KW,
    DOMAIN,
    LEGACY_RISIKO_MAPPING,
    RISIKO_LEVELS,
)
from .dso import KAPASITETSTRINN_PER_DSO
from .laster import LastOppsett, les_laster
from .lastvern import DATA_LASTVERN, Lastvern

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

DIAGNOSTICS_SCHEMA_VERSION: int = 2

# Valgene brukeren har tatt i oppsettet. Tall, bool og våre egne ord: de sier
# hva vakten regnet med, ikke hvem den regnet for.
VALG_ALLOWLIST: tuple[str, ...] = (
    CONF_DSO,
    CONF_SAFETY_BUFFER_KW,
    CONF_VALGT_MAAL_KW,
    CONF_MIN_RISIKO_FOR_KUTT,
    CONF_RISIKO_HOLDETID_MINUTTER,
    CONF_CONFIRM_PEAK_SENSOR,
    CONF_BRUK_LASTPROFILER,
)

# Feltene i entry.data som er behandlet, men ikke vises rått.
DATAFELT_UTELATT: dict[str, str] = {
    CONF_POWER_SENSOR: "aliaseres under inndata.effekt",
    CONF_ENERGY_SENSOR: "aliaseres under inndata.energi",
    CONF_LASTER: "vises felt for felt under laster, med aliaser",
    CONF_KAPASITETSTRINN_CUSTOM: "tallene står i coordinator.kapasitetstrinn",
}

INNDATA_ROLLER: dict[str, str] = {
    "effekt": CONF_POWER_SENSOR,
    "energi": CONF_ENERGY_SENSOR,
}

# Feltene på en last i oppsettet. Navnet og entitetene er brukerens og vises
# bare som alias, eller som at de finnes.
LAST_ALLOWLIST: tuple[str, ...] = (
    "terskel_w",
    "profil",
    "nominell_w",
    "arbeidssyklus_pct",
    "typisk_paa_minutter",
    "maks_kutt_minutter",
)
LAST_UTELATT: dict[str, str] = {
    "effekt_sensor": "aliaseres til effekt_entitet_alias",
    "bryter": "aliaseres til bryter_alias",
    "navn": "brukerens eget navn på lasten, vises bare som navn_satt",
}

# Nøklene fra coordinator.data som vises med verdien sin, etter tekstvakten.
# Hver nøkkel står alltid i dumpen, også når coordinatoren ikke satte den, så
# feltsettet er det samme om beregningen hadde grunnlag eller ikke.
DATA_ALLOWLIST: tuple[str, ...] = (
    "maalegrunnlag_gyldig",
    "beregning_gyldig",
    "maalegrunnlag_problem",
    "kjent_fastledd_maks_kw",
    "kjent_fastledd_maks_kw_inkludert",
    "projected_avg_kw",
    "current_kw",
    "actual_kwh_this_hour",
    "kwh_maalt_fra_minutt",
    "umaalte_minutter",
    "elapsed_minutes_in_hour",
    "minutter_igjen_av_timen",
    "margin_kw",
    "time_tak_kw",
    "dagstak_kw",
    "maal_terskel_kw",
    "maal_trinn_kr",
    "dagens_maks_kw",
    "topp_2_andre_dager_kw",
    "topp_3_snitt_denne_maned_kw",
    "kutt_anbefalt_kw",
    "kan_legge_paa_kw",
    "kan_legge_paa_resten_av_timen_kw",
    "topp_3_dager",
    "topp_3_inkluderer_i_dag",
    "dag_som_ryker",
    "risiko_niva",
    "raw_risiko_niva",
    "timen_flytter_trinnet",
    "valgt_maal_kw",
    "maal_status",
    "maal_kutt_anbefalt",
    "mulig_besparelse_kr",
    "unngaaelig_besparelse_kr",
    "kutt_mulig",
    "varig_projeksjon_kw",
    "kortvarig_paaslag_kw",
    "last_update",
    "tilgjengelig_kutt_kw",
    "estimert_kuttenergi_resten_av_timen_kwh",
    "profiler_antall",
    "profiler_ukjente",
    "laster_uten_profil",
    "profilraad_energi_kwh",
    "bruk_lastprofiler",
    "kuttet_naa_kw",
    # Kostnadsfeltene fra KostnadInfo. Listet for hånd framfor å hentes fra
    # dataklassen: et nytt felt der skal også kreve en beslutning her.
    "kostnad_neste_trinn_kr",
    "trinn_na_kr",
    "trinn_na_ovre_grense_kw",
    "trinn_neste_kr",
    "besparelse_trinn_under_kr",
    "trinn_under_terskel_kw",
    "trinn_under_oppnaelig",
    "trinn_under_realistisk",
    "kostnad_denne_timen_kr",
    "topp_3_projisert_kw",
    "minste_mulige_topp_3_kw",
    "hoyeste_trinn",
)

# Nøkler i coordinator.data som bærer entitets-id-er eller navn, og derfor
# bygges felt for felt med aliaser.
DATA_SAERBEHANDLET: dict[str, str] = {
    "kutt_kilder": "radene bygges fra KUTTKILDE_ALLOWLIST, entitetene aliaseres",
    "lastprofiler": "nøklet på lastalias, feltene fra LASTPROFIL_ALLOWLIST",
}

# Feltene på en rad i `kutt_kilder` (dataklassen KuttKilde).
KUTTKILDE_ALLOWLIST: tuple[str, ...] = (
    "effekt_w",
    "teller_med",
    "terskel_w",
    "bryter_paa",
    "kuttet",
    "kuttet_siden",
)
KUTTKILDE_UTELATT: dict[str, str] = {
    "entity_id": "aliaseres til entitet_alias, og lasten står som last_alias",
    "bryter": "aliaseres til bryter_alias",
    "navn": "brukerens navn på lasten eller friendly_name fra en fremmed sensor",
}

# Feltene i en lastprofil. Alle er tall, tider eller våre egne ord.
LASTPROFIL_ALLOWLIST: tuple[str, ...] = (
    "profil",
    "kilde",
    "datagrunnlag",
    "planleggingsestimat",
    "arbeidssyklus_pct",
    "aktiv_effekt_w",
    "dekning_pct",
    "hele_sykluser",
    "oppdatert",
    "historikk_status",
    "periode_start",
    "periode_slutt",
    "estimert_kuttenergi_kwh",
    "forventet_drift_minutter",
    "stoette_antall",
    "sensurerte_antall",
    "maks_kutt_minutter",
)

# Feltene på et overtatt kutt i lastvernet (dataklassen Lastkutt).
LASTKUTT_ALLOWLIST: tuple[str, ...] = ("frist", "min_paatid", "original", "kutt_temp", "slipp", "start")
LASTKUTT_UTELATT: dict[str, str] = {
    "virkning_sett": "flyktig, lagres ikke og er borte etter en omstart",
    "sluppet": "flyktig, lagres ikke og er borte etter en omstart",
    "eier": "automasjonen som eier kuttet, aliaseres til eier_alias",
}

# HA-domenene integrasjonen selv peker på: målerne, lastenes sensorer og
# aktuatorer, og automasjonen som eier et kutt. Domenet sier hva slags entitet
# det er uten å si noe om hvem. Står det noe annet foran punktumet, er det ikke
# et domene vi kjenner, og da kan det like gjerne være et navn.
ENTITET_DOMENER: frozenset[str] = frozenset({"sensor", "switch", "input_boolean", "climate", "automation"})

# Tilstandene og kildene på et config entry. HA definerer dem, de er få og
# faste, og et entry som melder noe annet skal ikke få skrive fritt i dumpen.
ENTRY_TILSTANDER: frozenset[str] = frozenset(
    {
        "loaded",
        "not_loaded",
        "setup_error",
        "setup_retry",
        "setup_in_progress",
        "migration_error",
        "failed_unload",
    }
)
ENTRY_KILDER: frozenset[str] = frozenset({"user", "import", "reconfigure", "ignore", "system"})

# Ordene coordinatoren, modellen og lastprofilene skriver i strengfeltene.
# Kopiene er vaktet av testen som krever at en vanlig dump ikke har en eneste
# markør: et nytt ord der viser seg som en rød test, ikke som en tom dump.
MAALEGRUNNLAG_PROBLEMER: frozenset[str] = frozenset(
    {
        "maalehull_i_timen",
        "fastledd_utenfor_kildegrunnlag",
        "effekt_ukjent_eller_utdatert",
        "kapasitetstrinn_mangler",
    }
)
MAAL_STATUSER: frozenset[str] = frozenset({"ikke_valgt", "ugyldig", "aktiv", "tapt"})
PROFILVALG: frozenset[str] = frozenset({"av", "auto", "manuell"})
PROFIL_KILDER: frozenset[str] = frozenset(
    {
        "egen_kuttet",
        "ingen_tid",
        "maalt_av",
        "manuell_duty",
        "historisk_duty",
        "ukjent",
        "empirisk_ukjent_alder",
        "empirisk",
        "manuell_paatid_ukjent_alder",
        "manuell_paatid",
        "ukjent_varighet",
    }
)
PROFIL_DATAGRUNNLAG: frozenset[str] = frozenset(
    {"eierskap", "tidsgrense", "maalt", "manuelt", "lavt", "beskrivende", "ukjent"}
)
HISTORIKK_STATUSER: frozenset[str] = frozenset(
    {
        "ikke_hentet",
        "ingen_sensorer",
        "recorder_mangler",
        "historikk_feilet",
        "klar",
        "historikk_utdatert",
        "manuell",
        # Månedens dagsmaks fra statistikken.
        "ikke_noedvendig",
        "utilgjengelig",
        "hentet",
    }
)

# Nøkler som står inne i verdiene, ikke på dem: dagene i topp-3.
NESTEDE_NOKLER: frozenset[str] = frozenset({"dato", "kw"})

TEKST_MARKOR = "<tekst utelatt>"
NOKKEL_MARKOR = "<nøkkel utelatt>"

# Hver streng fra entryen og coordinatoren må stå her eller treffe et format
# under. Nøklene i dso.py er nettselskap, ikke personer.
TEKST_VOKABULAR: frozenset[str] = frozenset(
    {"", "custom", DOMAIN}
    | set(KAPASITETSTRINN_PER_DSO)
    | {str(info["fastledd_metode"]) for info in KAPASITETSTRINN_PER_DSO.values()}
    | set(RISIKO_LEVELS)
    | set(LEGACY_RISIKO_MAPPING)
    | MAALEGRUNNLAG_PROBLEMER
    | MAAL_STATUSER
    | PROFILVALG
    | PROFIL_KILDER
    | PROFIL_DATAGRUNNLAG
    | HISTORIKK_STATUSER
    | ENTRY_TILSTANDER
    | ENTRY_KILDER
    | NESTEDE_NOKLER
)

# Strengene som ikke er et fast ord, men et format koden selv lager.
TEKST_FORMATER: tuple[re.Pattern[str], ...] = (
    # ISO-dato og -tidspunkt, med eller uten sone og brøkdelssekunder.
    re.compile(r"\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})?)?"),
    re.compile(r"<utelatt: \w+>"),  # rens() sin markør for ukjent type
)

# Feiltypene vi navngir. Meldingen fra siste feil er aldri med, for den
# siterer gjerne entiteten som ikke svarte. Typen sier nok til å skille et
# tidsavbrudd fra en regnefeil. Navnet på en klasse vi ikke kjenner er tekst
# noen andre har skrevet, og blir «annen».
FEILTYPER: frozenset[str] = frozenset(
    {navn for navn, verdi in vars(builtins).items() if isinstance(verdi, type) and issubclass(verdi, BaseException)}
    | {
        "HomeAssistantError",
        "ServiceValidationError",
        "UpdateFailed",
        "ConfigEntryNotReady",
        "ConfigEntryError",
        "ConfigEntryAuthFailed",
    }
)

# Hva som aldri er med, og hvorfor. Følger dumpen, så den som leser den vet at
# hullene er med vilje og slipper å be om «hele» filen.
UTELATT_MED_VILJE: tuple[str, ...] = (
    "entitets-id-er og entry-tittel i klartekst (aliasert)",
    "navnene brukeren har gitt lastene, og friendly_name fra andre integrasjoner",
    "rå entry.data og entry.options (bare tillatelseslisten)",
    "meldingsteksten fra siste feil (bare typen)",
    "felt coordinatoren har fått siden denne skjemaversjonen",
)


def tekstvakt(tekst: str) -> bool:
    """Om en streng er kjent nok til å stå i en fil som limes inn offentlig."""
    return tekst in TEKST_VOKABULAR or any(m.fullmatch(tekst) for m in TEKST_FORMATER)


def rens(verdi: Any) -> Any:
    """Gjør en verdi om til JSON-primitiver.

    Ikke-endelige tall blir None, siden JSON ikke har dem, og ukjente typer blir
    en markørstreng framfor å velte serialiseringen.
    """
    if verdi is None or isinstance(verdi, (bool, int, str)):
        return verdi
    if isinstance(verdi, float):
        return verdi if math.isfinite(verdi) else None
    if isinstance(verdi, (datetime, date)):
        return verdi.isoformat()
    if is_dataclass(verdi) and not isinstance(verdi, type):
        return rens(asdict(verdi))
    if isinstance(verdi, dict):
        return {str(noekkel): rens(v) for noekkel, v in verdi.items()}
    if isinstance(verdi, (list, tuple)):
        return [rens(v) for v in verdi]
    return f"<utelatt: {type(verdi).__name__}>"


def _filtrer_tekst(verdi: Any) -> Any:
    """Bytt ut hver ukjent streng, i nøkler og verdier, med en markør."""
    if isinstance(verdi, str):
        return verdi if tekstvakt(verdi) else TEKST_MARKOR
    if isinstance(verdi, dict):
        return {(n if tekstvakt(n) else NOKKEL_MARKOR): _filtrer_tekst(v) for n, v in verdi.items()}
    if isinstance(verdi, list):
        return [_filtrer_tekst(v) for v in verdi]
    return verdi


def rens_trygg(verdi: Any) -> Any:
    """`rens()` pluss tekstvakten, for alt som kommer fra entryen eller coordinatoren."""
    return _filtrer_tekst(rens(verdi))


class Aliaser:
    """Bytter brukervalgte navn med tellere som er stabile i én nedlasting.

    Aliasene er tellere, ikke hasher av navnet. En hash kunne vært slått opp
    igjen av den som gjetter navnet, og målepunkt-ID-er og vanlige navn er lette
    å gjette.
    """

    def __init__(self) -> None:
        self._kjente: dict[tuple[str, str], str] = {}
        self._tellere: dict[str, int] = {}

    def alias(self, verdi: Any, sort: str) -> str | None:
        """Aliaset for `verdi`. None eller tom streng inn gir None ut."""
        if verdi is None or verdi == "":
            return None
        tekst = str(verdi)
        noekkel = (sort, tekst)
        if noekkel in self._kjente:
            return self._kjente[noekkel]
        self._tellere[sort] = self._tellere.get(sort, 0) + 1
        nummer = self._tellere[sort]
        domene = tekst.split(".", 1)[0] if "." in tekst else ""
        alias = f"{domene}.alias_{nummer}" if sort == "entitet" and domene in ENTITET_DOMENER else f"{sort}_{nummer}"
        self._kjente[noekkel] = alias
        return alias


class _Laster:
    """Lastene i oppsettet, med aliasene de får i denne nedlastingen.

    Coordinatoren og vernet viser til en last med effektsensoren, bryteren
    eller «manuell:<navn>». Alle tre slås opp her, så hver rad kan si hvilken
    last den gjelder uten å gjengi noen av dem.
    """

    def __init__(self, laster: list[LastOppsett], aliaser: Aliaser) -> None:
        self._aliaser = aliaser
        self._last_alias: dict[str, str] = {}
        self.rader: list[dict[str, Any]] = []
        for nummer, last in enumerate(laster, start=1):
            alias = f"last_{nummer}"
            self._last_alias.setdefault(last.noekkel, alias)
            for ref in (last.effekt_sensor, last.bryter):
                if ref:
                    self._last_alias.setdefault(ref, alias)
            rad: dict[str, Any] = {
                "alias": alias,
                "effekt_entitet_alias": aliaser.alias(last.effekt_sensor, "entitet"),
                "bryter_alias": aliaser.alias(last.bryter, "entitet"),
                "navn_satt": last.navn is not None,
                "manuelt_anslag": not last.effekt_sensor,
            }
            rad.update({felt: rens_trygg(getattr(last, felt, None)) for felt in LAST_ALLOWLIST})
            self.rader.append(rad)

    def last_alias(self, ref: Any) -> str | None:
        return self._last_alias.get(ref) if isinstance(ref, str) else None

    def entitet_alias(self, ref: Any) -> str | None:
        """Aliaset for en entitet. «manuell:<navn>» er ingen entitet, bare et navn."""
        if not isinstance(ref, str) or not ref or ref.startswith("manuell:"):
            return None
        return self._aliaser.alias(ref, "entitet")


def _config_entry_seksjon(entry: ConfigEntry, aliaser: Aliaser) -> dict[str, Any]:
    data = dict(getattr(entry, "data", None) or {})
    options = dict(getattr(entry, "options", None) or {})
    tilstand = getattr(entry, "state", None)
    kjente = set(VALG_ALLOWLIST) | set(DATAFELT_UTELATT)
    return {
        "tittel_alias": aliaser.alias(getattr(entry, "title", None), "tittel"),
        "version": rens_trygg(getattr(entry, "version", None)),
        "minor_version": rens_trygg(getattr(entry, "minor_version", None)),
        "source": rens_trygg(getattr(entry, "source", None)),
        "state": rens_trygg(getattr(tilstand, "value", tilstand)),
        "valg": {noekkel: rens_trygg(data.get(noekkel)) for noekkel in VALG_ALLOWLIST},
        "kapasitetstrinn_egendefinert": bool(data.get(CONF_KAPASITETSTRINN_CUSTOM)),
        # Antallet, ikke navnene: et felt fra en annen versjon er verdt å vite
        # om, men navnet og innholdet er ikke vurdert.
        "ukjente_felt_antall": len(set(data) - kjente),
        "options_felt_antall": len(options),
    }


def _inndata_seksjon(entry: ConfigEntry, aliaser: Aliaser) -> dict[str, Any]:
    data = dict(getattr(entry, "data", None) or {})
    return {
        rolle: {
            "konfigurert": bool(data.get(conf)),
            "entitet_alias": aliaser.alias(data.get(conf), "entitet"),
        }
        for rolle, conf in INNDATA_ROLLER.items()
    }


def _profil_rad(profil: Any) -> dict[str, Any] | None:
    if not isinstance(profil, dict):
        return None
    return {felt: rens_trygg(profil.get(felt)) for felt in LASTPROFIL_ALLOWLIST}


def _kuttkilde_rad(rad: dict[str, Any], laster: _Laster) -> dict[str, Any]:
    ut: dict[str, Any] = {
        "last_alias": laster.last_alias(rad.get("entity_id")),
        "entitet_alias": laster.entitet_alias(rad.get("entity_id")),
        "bryter_alias": laster.entitet_alias(rad.get("bryter")),
    }
    ut.update({felt: rens_trygg(rad.get(felt)) for felt in KUTTKILDE_ALLOWLIST})
    ut["lastprofil"] = _profil_rad(rad.get("lastprofil"))
    return ut


def _data_seksjon(data: dict[str, Any], laster: _Laster) -> dict[str, Any]:
    ut: dict[str, Any] = {noekkel: rens_trygg(data.get(noekkel)) for noekkel in DATA_ALLOWLIST}
    ut["kutt_kilder"] = [_kuttkilde_rad(rad, laster) for rad in data.get("kutt_kilder") or [] if isinstance(rad, dict)]
    profiler = data.get("lastprofiler")
    ut["lastprofiler"] = {}
    if isinstance(profiler, dict):
        for nummer, (ref, profil) in enumerate(profiler.items(), start=1):
            # En profil for en last som ikke står i oppsettet lenger, får et
            # nummer framfor nøkkelen sin, som er en entitet eller et navn.
            ut["lastprofiler"][laster.last_alias(ref) or f"ukjent_last_{nummer}"] = _profil_rad(profil)
    return ut


def _feiltype(coordinator: Any) -> str | None:
    feil = getattr(coordinator, "last_exception", None)
    if not isinstance(feil, BaseException):
        return None
    navn = type(feil).__name__
    return navn if navn in FEILTYPER else "annen"


def _coordinator_seksjon(coordinator: Any, laster: _Laster) -> dict[str, Any]:
    data = getattr(coordinator, "data", None)
    regnskap = getattr(coordinator, "_regnskap", None)
    hysterese = getattr(coordinator, "_hysterese_state", None)
    oppsett = getattr(coordinator, "trinn_oppsett", None)
    vellykket = getattr(coordinator, "last_update_success", None)
    return {
        "data": _data_seksjon(data, laster) if isinstance(data, dict) else None,
        "siste_oppdatering_vellykket": vellykket if isinstance(vellykket, bool) else None,
        "siste_feil_type": _feiltype(coordinator),
        "daily_max_kw_count": len(getattr(regnskap, "daily_max_kw", None) or {}),
        "historikk_status": rens_trygg(getattr(coordinator, "historikk_status", None)),
        "historikk_dager": rens_trygg(getattr(coordinator, "historikk_dager", None)),
        "previous_month_top_3_snitt_kw": rens_trygg(getattr(regnskap, "previous_month_top_3_snitt_kw", None)),
        "hysterese_state": {
            "nivå": rens_trygg(getattr(hysterese, "nivå", None)),
            "pending_nivå": rens_trygg(getattr(hysterese, "pending_nivå", None)),
        },
        "kapasitetstrinn": rens_trygg([list(t) for t in getattr(coordinator, "kapasitetstrinn", None) or []]),
        "fastledd_metode": rens_trygg(getattr(oppsett, "fastledd_metode", None)),
        "metode_ikke_stoettet": bool(getattr(oppsett, "metode_ikke_stoettet", False)),
        "dso_ukjent": bool(getattr(oppsett, "dso_ukjent", False)),
        "mangler_topptrinn": bool(getattr(oppsett, "mangler_topptrinn", False)),
    }


def _lastvern_seksjon(vern: Lastvern, laster: _Laster, aliaser: Aliaser) -> dict[str, Any]:
    """Kuttene vernet eier nå, og fristene for neste kutt.

    Vernet er felles for hele HA, så det kan holde laster fra et annet oppsett.
    De står med `last_alias` None.
    """
    aktive = []
    for entity_id, kutt in vern.kutt.items():
        rad: dict[str, Any] = {
            "last_alias": laster.last_alias(entity_id),
            "aktuator_alias": aliaser.alias(entity_id, "entitet"),
            "eier_alias": aliaser.alias(getattr(kutt, "eier", None), "entitet"),
        }
        rad.update({felt: rens_trygg(getattr(kutt, felt, None)) for felt in LASTKUTT_ALLOWLIST})
        aktive.append(rad)
    tidligst = [
        {
            "last_alias": laster.last_alias(entity_id),
            "aktuator_alias": aliaser.alias(entity_id, "entitet"),
            "tidligst_kutt": rens_trygg(tidspunkt),
        }
        for entity_id, tidspunkt in vern.tidligst_kutt.items()
    ]
    return {"aktive_kutt": aktive, "tidligst_kutt": tidligst}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    """Diagnostikk for et config entry, uten navn, entitets-id-er eller tittel.

    Virker også når entryet ikke er lastet. Det er ofte da noen ber om filen.
    """
    aliaser = Aliaser()
    coordinator = getattr(entry, "runtime_data", None)
    vern = hass.data.get(DATA_LASTVERN)
    # Rekkefølgen bestemmer aliasnumrene: målerne først, så lastene i den
    # rekkefølgen de står i oppsettet.
    config_entry = _config_entry_seksjon(entry, aliaser)
    inndata = _inndata_seksjon(entry, aliaser)
    laster = _Laster(les_laster((getattr(entry, "data", None) or {}).get(CONF_LASTER)), aliaser)
    return {
        "diagnostics_schema_version": DIAGNOSTICS_SCHEMA_VERSION,
        "config_entry": config_entry,
        "inndata": inndata,
        "laster": laster.rader,
        "lastet": coordinator is not None,
        "coordinator": _coordinator_seksjon(coordinator, laster) if coordinator is not None else None,
        "lastvern": _lastvern_seksjon(vern, laster, aliaser) if isinstance(vern, Lastvern) else None,
        "utelatt_med_vilje": list(UTELATT_MED_VILJE),
    }
