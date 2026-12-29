"""Coordinator for Effektvakt."""

from __future__ import annotations

import logging
from dataclasses import asdict
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util_module

from .avlesning import (
    read_energy_kwh,
    read_friendly_name,
    read_power_kw,
    read_state_timestamp,
    read_switch_on,
)
from .const import (
    CONF_BRUK_LASTPROFILER,
    CONF_DSO,
    CONF_ENERGY_SENSOR,
    CONF_KAPASITETSTRINN_CUSTOM,
    CONF_LASTER,
    CONF_MIN_RISIKO_FOR_KUTT,
    CONF_POWER_SENSOR,
    CONF_RISIKO_HOLDETID_MINUTTER,
    CONF_SAFETY_BUFFER_KW,
    CONF_VALGT_MAAL_KW,
    DEFAULT_AUTOMATIKK_AKTIV,
    DEFAULT_MIN_RISIKO_FOR_KUTT,
    DEFAULT_RISIKO_HOLDETID_MINUTTER,
    DEFAULT_SAFETY_BUFFER_KW,
    DOMAIN,
    LEGACY_RISIKO_MAPPING,
    RISIKO_GOD_MARGIN,
    RISIKO_RANK,
    STORAGE_VERSION,
    TICK_INTERVAL_BY_RISIKO,
    WATCHDOG_STALE_THRESHOLD_SECONDS,
)
from .historikk import hent_dagsmaks
from .hysterese import HystereseState, apply_hysteresis
from .laster import (
    KuttSporing,
    LastAvlesning,
    build_kutt_kilder,
    compute_tilgjengelig_kutt_kw,
    les_laster,
    oppdater_kuttsporing,
)
from .lastprofiler import Lastprofiler
from .lastvern import DATA_LASTVERN, Lastvern
from .modell import (
    KOSTNAD_FELT_NAVN,
    beregn_resten_av_timen,
    beregn_terskel,
    beregn_topp_3_oversikt,
    classify_raw_risk,
    compute_elapsed_h,
    compute_kostnad,
    compute_projected_avg,
    fastledd_innenfor_kildegrunnlag,
    topp_n_sum,
    vurder_kuttkriterium,
)
from .oppsett import TrinnOppsett, les_trinn
from .tid import tidslinje
from .timeregnskap import Timeregnskap

if TYPE_CHECKING:
    from datetime import date

    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

    from .profilhistorikk import Profilhistorikk

_LOGGER = logging.getLogger(__name__)

# Kort nok til at timen overlever et strømbrudd: med omstarten i tillegg må
# hullet holde seg under MAX_INTEGRATION_GAP_H, ellers er rådene ukjente ut timen.
LAGRING_UTSETTELSE_S = 120


def dt_util_now() -> datetime:
    """Wrapper for monkeypatch-vennlig now()."""
    na: datetime = dt_util_module.now()
    return na


def lag_store(hass: HomeAssistant, entry_id: str) -> Store:
    """Lagringen til ett oppsett. Noekkelen er kontrakt: brukerne har data paa den."""
    return Store(hass, STORAGE_VERSION, f"{DOMAIN}_{entry_id}")


def _logg_trinnproblemer(oppsett: TrinnOppsett) -> None:
    """Si fra i loggen naar trinn-tabellen ikke er hel.

    Begge tilfellene feilet stille foer september 2026: sensorene gikk tomme
    eller meldte god margin uansett, og ingenting pekte paa hvorfor.
    `__init__.py` gjoer de samme to tilstandene om til repair-meldinger.
    """
    if oppsett.dso_ukjent:
        _LOGGER.error(
            "Effektvakt kjenner ikke nettselskapet «%s». Det er fjernet eller doept om siden "
            "oppsettet ble laget, og uten kapasitetstrinn kan verken risiko eller kostnad regnes. "
            "Velg nettselskap paa nytt.",
            oppsett.dso_noekkel,
        )
    if oppsett.mangler_topptrinn:
        _LOGGER.warning(
            "Egendefinerte kapasitetstrinn slutter paa %s kW. Effektvakt vet ikke hva et forbruk "
            "over det koster, og melder god margin uansett hvor hoeyt det gaar. Skriv oeverste "
            "trinn med null som terskel for aa gi det uendelig oevre grense.",
            oppsett.hoyeste_terskel_kw,
        )


def rund(verdi: float | None, *, desimaler: int = 3) -> float | None:
    """Avrund et kW-tall for data-dicten, og la None passere som None.

    None betyr «vet ikke» eller «finnes ikke» og skal ut som null i JSON, ikke
    som et tall noen kan regne videre på.
    """
    return None if verdi is None else round(verdi, desimaler)


class EffektvaktCoordinator(DataUpdateCoordinator):
    """Coordinator for Effektvakt."""

    # DataUpdateCoordinator eier feltet, men uten Home Assistant installert ser
    # ikke mypy basen, og et tildelt felt uten kjent type gjør oppslaget under
    # sirkulært. Annoteringen sier hva HA faktisk holder der.
    update_interval: timedelta | None

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=TICK_INTERVAL_BY_RISIKO[RISIKO_GOD_MARGIN]),
        )
        self.entry = entry
        self.power_sensor: str | None = entry.data.get(CONF_POWER_SENSOR)
        self.energy_sensor: str | None = entry.data.get(CONF_ENERGY_SENSOR)
        self.valgt_maal_kw: float | None = entry.data.get(CONF_VALGT_MAAL_KW)
        self.safety_buffer_kw: float = float(entry.data.get(CONF_SAFETY_BUFFER_KW, DEFAULT_SAFETY_BUFFER_KW))
        # Bakoverkompatibilitet for risiko-verdier: en config entry fra før
        # omdøpingen har "medium" lagret, og det er ikke lenger et nivå.
        min_risiko_raw = entry.data.get(CONF_MIN_RISIKO_FOR_KUTT, DEFAULT_MIN_RISIKO_FOR_KUTT)
        self.min_risiko_for_kutt: str = LEGACY_RISIKO_MAPPING.get(min_risiko_raw, min_risiko_raw)
        self.risiko_holdetid: timedelta = timedelta(
            minutes=int(entry.data.get(CONF_RISIKO_HOLDETID_MINUTTER, DEFAULT_RISIKO_HOLDETID_MINUTTER))
        )
        # Kuttbare laster. Tom liste er et gyldig oppsett: da opprettes ikke
        # sensoren for tilgjengelig kutt i det hele tatt, framfor aa vise et
        # anslag ingen har gitt integrasjonen grunnlag for.
        self.laster = les_laster(entry.data.get(CONF_LASTER))
        self.bruk_lastprofiler = bool(entry.data.get(CONF_BRUK_LASTPROFILER, False))
        self._lastprofiler = Lastprofiler()
        self.profilhistorikk: Profilhistorikk | None = None

        self.trinn_oppsett: TrinnOppsett
        self.kapasitetstrinn: list[tuple[float, float]]
        self._trinn_dato: date | None = None
        self._velg_trinn(dt_util_now().date())
        _logg_trinnproblemer(self.trinn_oppsett)

        # Mutable state
        # Hovedbryteren eier denne, ikke beregningen. Den styrer bare om
        # automasjoner faar lov til aa kutte: sensorene regner videre uansett,
        # saa projeksjon, risiko og kostnad er like sanne med vakten av.
        self.automatikk_aktiv: bool = DEFAULT_AUTOMATIKK_AKTIV
        self._regnskap = Timeregnskap(current_month=dt_util_now().strftime("%Y-%m"))
        self._hysterese_state = HystereseState(nivå=RISIKO_GOD_MARGIN)
        self._last_successful_update: datetime | None = None
        # Per last, noeklet paa effektsensoren: hvor bryteren stod forrige
        # tick, og om lasten staar kuttet av oss naa. Se `laster.py`.
        self._kuttsporing: dict[str, KuttSporing] = {}
        self._store = lag_store(hass, entry.entry_id)
        self._store_loaded = False
        self.historikk_status = "ikke_hentet"
        self.historikk_dager = 0
        self._lagring_venter = False
        self._sist_laast_inn: tuple[object, ...] | None = None

    def _velg_trinn(self, dato: date) -> None:
        """Slaa opp trinn-tabellen som gjelder paa den lokale kalenderdagen `dato`.

        Nettselskapene bytter tariff ved midnatt paa gyldighetsdatoen, som
        regel 1. januar, mens Home Assistant kjoerer. Leste vi tabellen bare
        ved oppstart, ville vakten regnet mot fjoraarets trinn til neste
        omstart. Sensorene, diagnostikken og websocket-kommandoen for skiven
        leser feltene her, saa de foelger med i samme tick.
        """
        if dato == self._trinn_dato:
            return
        ny = les_trinn(
            dso_id=self.entry.data.get(CONF_DSO),
            custom=self.entry.data.get(CONF_KAPASITETSTRINN_CUSTOM),
            paa=dato,
        )
        if self._trinn_dato is not None and ny.gyldig_fra != self.trinn_oppsett.gyldig_fra:
            _LOGGER.info("Ny tariff for «%s» gjelder fra %s.", ny.dso_noekkel, ny.gyldig_fra)
            if ny.metode_ikke_stoettet:
                _LOGGER.warning(
                    "Tariffen for «%s» fra %s avregner kapasitetsleddet med %s, som Effektvakt ikke "
                    "stoetter. Risiko og kostnad er ukjent til tariffen er avklart.",
                    ny.dso_noekkel,
                    ny.gyldig_fra,
                    ny.fastledd_metode,
                )
        self._trinn_dato = dato
        self.trinn_oppsett = ny
        self.kapasitetstrinn = ny.trinn

    def nullstill_topp_3(self) -> None:
        """Glem dagsmaksene for inneværende måned. Neste tick skriver det til disk."""
        self._regnskap.nullstill_topp_3(now=dt_util_now())

    async def hent_historikk(self) -> None:
        """Fyll månedens dagsmaks med timene fra før Effektvakt målte selv."""
        vindu = self._regnskap.historikkvindu(now=dt_util_now())
        if vindu is None:
            self.historikk_status = "ikke_noedvendig"
            return
        fra, til = vindu
        dagsmaks = await hent_dagsmaks(
            self.hass, effektsensor=self.power_sensor, energisensor=self.energy_sensor, fra=fra, til=til
        )
        if dagsmaks is None:
            self.historikk_status = "utilgjengelig"
            return
        self.historikk_status = "hentet"
        # Måneden kan ha rullet, eller brukeren ha nullstilt, mens vi ventet på databasen.
        naa = self._regnskap.historikkvindu(now=dt_util_now())
        if naa is None or naa[0] != fra:
            return
        self.historikk_dager = self._regnskap.fyll_fra_historikk(dagsmaks)
        if self.historikk_dager:
            await self.async_request_refresh()

    # --- Store-I/O --------------------------------------------------------

    async def _load_stored_data(self) -> None:
        """Les regnskapet og hysteresen tilbake fra disk, én gang per oppstart."""
        if self._store_loaded:
            return
        stored = await self._store.async_load()
        self._store_loaded = True
        if not stored:
            return
        data = stored.get("data", {})
        self._regnskap = Timeregnskap.fra_lagring(data, now=dt_util_now())
        if data.get("energisensor", self.energy_sensor) != self.energy_sensor:
            self._regnskap.glem_maaler()
        self._hysterese_state = HystereseState.fra_lagring(
            data.get("hysterese_state"), ellers=self._hysterese_state.nivå
        )

    def _til_lagring(self) -> dict[str, object]:
        """Det som skal på disk. Kalles også av Store når en utsatt lagring slår til."""
        self._lagring_venter = False
        return {
            "data": {
                **self._regnskap.til_lagring(),
                "hysterese_state": self._hysterese_state.til_lagring(),
                "energisensor": self.energy_sensor,
            }
        }

    async def _persist(self) -> None:
        """Skriv med en gang når noe er låst inn, ellers samlet.

        Dagsmaks, timeskifte og risikonivå skal overleve et strømbrudd. Resten er
        effektanslaget i timen vi står i, som endrer seg ved hvert tick, og som
        måleren uansett retter. Hvert tick rett på et SD-kort er unødig slitasje.
        """
        laast_inn = (
            self._regnskap.current_hour_start,
            self._regnskap.current_month,
            dict(self._regnskap.daily_max_kw),
            self._hysterese_state.nivå,
        )
        if laast_inn != self._sist_laast_inn:
            await self.lagre_naa()
            self._sist_laast_inn = laast_inn
        elif not self._lagring_venter:
            # async_delay_save skyver fristen ved hvert kall. Tikket ville da
            # utsatt lagringen i det uendelige.
            self._lagring_venter = True
            self._store.async_delay_save(self._til_lagring, LAGRING_UTSETTELSE_S)

    async def lagre_naa(self) -> None:
        """Skriv det som venter. Kalles også når oppsettet lastes ut."""
        if self._store_loaded:
            await self._store.async_save(self._til_lagring())

    # --- ticket -----------------------------------------------------------

    async def _async_update_data(self) -> dict:
        await self._load_stored_data()
        now = dt_util_now()

        power_kw = read_power_kw(self.hass, self.power_sensor, now=now)
        current_kw = power_kw
        energy_now = read_energy_kwh(self.hass, self.energy_sensor)

        self._regnskap.akkumuler(now=now, power_kw=power_kw)
        if energy_now is not None:
            self._regnskap.avstem_mot_maaler(
                energy_now=energy_now,
                now=now,
                maaler_ts_raa=read_state_timestamp(self.hass, self.energy_sensor, now=now),
            )
        # Månedsrulleringen kommer etter avstemmingen med vilje: en avlesning som
        # retter den siste timen i måneden skal telle med i topp-3-en som
        # arkiveres, ikke lande i den ferske måneden.
        self._regnskap.handle_month_rollover(now=now)
        # Trinnene velges etter datoen timen vi står i hører til. Timen som
        # nettopp ble avsluttet er alt låst inn som dagsmaks i sin egen måned,
        # og topp-3 og gulvet er kW, ikke trinn, så de tåler nye grenser.
        self._velg_trinn(now.date())

        avlesninger = self._les_laster()
        tilgjengelig_kutt_kw = compute_tilgjengelig_kutt_kw(avlesninger)

        elapsed_h = compute_elapsed_h(now)
        egne_kutt: set[str] = set()
        sperret: set[str] = set()
        vern = self.hass.data.get(DATA_LASTVERN)
        if isinstance(vern, Lastvern):
            for last in self.laster:
                if last.bryter and last.bryter in vern.kutt:
                    egne_kutt.add(last.noekkel)
                if last.bryter and vern.tidligst_kutt.get(last.bryter, 0) > now.timestamp():
                    sperret.add(last.noekkel)
        profil_felter = self._lastprofiler.beregn(
            avlesninger,
            now=now,
            resttid_s=max(0, 3600 - now.minute * 60 - now.second - now.microsecond / 1e6),
            profiler=self.profilhistorikk.profiler if self.profilhistorikk else {},
            oppdatert=self.profilhistorikk.oppdatert if self.profilhistorikk else None,
            status=self.profilhistorikk.status if self.profilhistorikk else "ikke_hentet",
            egne_kutt=egne_kutt,
            sperret=sperret,
        )
        if current_kw is None or not self.kapasitetstrinn or self._regnskap.har_maalehull():
            # En ugyldig avlesning er ikke null forbruk, og et hull i timen er
            # ikke null energi. Hysteresen får heller ikke bruke målehullet som
            # dokumentasjon på fallende risiko.
            self._hysterese_state.pending_nivå = None
            self._hysterese_state.pending_since = None
            self._last_successful_update = now
            await self._persist()
            return self._uten_beregningsgrunnlag(
                now=now,
                current_kw=current_kw,
                elapsed_h=elapsed_h,
                problem="maalehull_i_timen"
                if current_kw is not None and self.kapasitetstrinn and self._regnskap.har_maalehull()
                else None,
            )
        projected_avg = compute_projected_avg(
            actual_kwh_this_hour=self._regnskap.current_hour_kwh,
            current_kw=current_kw,
            elapsed_h=elapsed_h,
        )

        if not fastledd_innenfor_kildegrunnlag(
            daily_max_kw=self._regnskap.daily_max_kw,
            today=now.date(),
            projected_kw=projected_avg,
            maks_kw=self.trinn_oppsett.kjent_fastledd_maks_kw,
            maks_inkludert=self.trinn_oppsett.kjent_fastledd_maks_kw_inkludert,
        ):
            self._hysterese_state.pending_nivå = None
            self._hysterese_state.pending_since = None
            self._last_successful_update = now
            await self._persist()
            return self._uten_beregningsgrunnlag(
                now=now,
                current_kw=current_kw,
                elapsed_h=elapsed_h,
                problem="fastledd_utenfor_kildegrunnlag",
            )

        terskel = beregn_terskel(
            trinn=self.kapasitetstrinn,
            daily_max_kw=self._regnskap.daily_max_kw,
            today=now.date(),
            projected_kw=projected_avg,
            elapsed_h=elapsed_h,
            valgt_maal_kw=self.valgt_maal_kw,
            forrige_maaned_topp_3_kw=self._regnskap.previous_month_top_3_snitt_kw,
            terskel_inkludert=self.trinn_oppsett.terskel_inkludert,
        )
        kriterium = vurder_kuttkriterium(
            trinn=self.kapasitetstrinn,
            daily_max_kw=self._regnskap.daily_max_kw,
            today=now.date(),
            projected_kw=projected_avg,
            actual_kwh_this_hour=self._regnskap.current_hour_kwh,
            elapsed_h=elapsed_h,
            tilgjengelig_kutt_kw=tilgjengelig_kutt_kw,
            tilgjengelig_kuttenergi_kwh=profil_felter["profilraad_energi_kwh"] if self.bruk_lastprofiler else None,
            valgt_maal_kw=self.valgt_maal_kw,
            forrige_maaned_topp_3_kw=self._regnskap.previous_month_top_3_snitt_kw,
            terskel_inkludert=self.trinn_oppsett.terskel_inkludert,
        )
        resten_av_timen = beregn_resten_av_timen(margin_kw=terskel.margin_kw, elapsed_h=elapsed_h)
        topp_3 = beregn_topp_3_oversikt(self._regnskap.daily_max_kw, today=now.date())
        rå = classify_raw_risk(
            margin_kw=terskel.margin_kw,
            safety_buffer_kw=self.safety_buffer_kw,
            timen_flytter_trinnet=kriterium.oppfylt,
        )
        apply_hysteresis(self._hysterese_state, rå_nivå=rå, now=now, holdetid=self.risiko_holdetid)

        # Kuttsporingen kommer etter hysteresen med vilje: et kutt regnes som
        # vaart bare naar bryteren gikk av mens vi faktisk ba om kutt, og det
        # er den hysteresefulle risikoen binaersensoren melder, ikke den raa.
        kutt_anbefalt = RISIKO_RANK.get(self._hysterese_state.nivå, -1) >= RISIKO_RANK.get(self.min_risiko_for_kutt, 99)
        oppdater_kuttsporing(
            sporing=self._kuttsporing,
            avlesninger=avlesninger,
            kutt_anbefalt=kutt_anbefalt,
            now=now,
        )
        kutt_kilder = build_kutt_kilder(avlesninger=avlesninger, sporing=self._kuttsporing)

        new_interval = timedelta(seconds=TICK_INTERVAL_BY_RISIKO[self._hysterese_state.nivå])
        if self.update_interval != new_interval:
            self.update_interval = new_interval

        self._last_successful_update = now

        kostnad = compute_kostnad(
            trinn=self.kapasitetstrinn,
            daily_max_kw=self._regnskap.daily_max_kw,
            today=now.date(),
            projected_kw=projected_avg,
            forrige_maaned_topp_3_kw=self._regnskap.previous_month_top_3_snitt_kw,
            terskel_inkludert=self.trinn_oppsett.terskel_inkludert,
            valgt_maal_kw=self.valgt_maal_kw,
        )
        # Nøklene er feltnavnene i KostnadInfo. Uten kjente kapasitetstrinn er de alle None.
        kostnad_felter: dict[str, object | None] = (
            asdict(kostnad) if kostnad is not None else dict.fromkeys(KOSTNAD_FELT_NAVN)
        )

        await self._persist()

        return {
            "maalegrunnlag_gyldig": True,
            "beregning_gyldig": True,
            "maalegrunnlag_problem": None,
            "projected_avg_kw": round(projected_avg, 3),
            "current_kw": round(current_kw, 3),
            "actual_kwh_this_hour": round(self._regnskap.current_hour_kwh, 3),
            "kwh_maalt_fra_minutt": self._regnskap.maalt_fra_minutt(),
            "umaalte_minutter": self._regnskap.umaalte_minutter(),
            "elapsed_minutes_in_hour": int(elapsed_h * 60),
            "minutter_igjen_av_timen": resten_av_timen.minutter_igjen,
            "margin_kw": rund(terskel.margin_kw),
            "time_tak_kw": rund(terskel.time_tak_kw),
            "dagstak_kw": rund(terskel.dagstak_kw),
            "maal_terskel_kw": terskel.maal_terskel_kw,
            "maal_trinn_kr": terskel.maal_trinn_kr,
            "dagens_maks_kw": rund(terskel.dagens_maks_kw),
            "topp_2_andre_dager_kw": rund(terskel.topp_2_andre_dager_kw),
            "topp_3_snitt_denne_maned_kw": rund(terskel.minste_mulige_topp_3_kw),
            "kutt_anbefalt_kw": rund(terskel.kutt_anbefalt_kw),
            "kan_legge_paa_kw": rund(terskel.kan_legge_paa_kw),
            "kan_legge_paa_resten_av_timen_kw": rund(resten_av_timen.kan_legge_paa_resten_av_timen_kw),
            "topp_3_dager": [asdict(dag) for dag in topp_3.dager],
            "topp_3_inkluderer_i_dag": topp_3.i_dag_teller_med,
            "dag_som_ryker": None if topp_3.dag_som_ryker is None else asdict(topp_3.dag_som_ryker),
            "risiko_niva": self._hysterese_state.nivå,
            "raw_risiko_niva": rå,
            "timen_flytter_trinnet": kriterium.oppfylt and kriterium.mulig_besparelse_kr > 0,
            "valgt_maal_kw": self.valgt_maal_kw,
            "maal_status": terskel.maal_status,
            "maal_kutt_anbefalt": kriterium.bevarer_maanedsmaal,
            "mulig_besparelse_kr": kriterium.mulig_besparelse_kr,
            "unngaaelig_besparelse_kr": kriterium.unngaaelig_besparelse_kr,
            "kutt_mulig": kriterium.kutt_mulig,
            "varig_projeksjon_kw": round(kriterium.varig_projeksjon_kw, 3),
            "kortvarig_paaslag_kw": round(kriterium.kortvarig_paaslag_kw, 3),
            "last_update": now.isoformat(),
            "tilgjengelig_kutt_kw": rund(tilgjengelig_kutt_kw),
            "kutt_kilder": [
                asdict(k)
                | (
                    {"lastprofil": profil_felter["lastprofiler"][a.oppsett.noekkel]}
                    if a.oppsett.noekkel in profil_felter["lastprofiler"]
                    else {}
                )
                for k, a in zip(kutt_kilder, avlesninger, strict=True)
            ],
            **profil_felter,
            "bruk_lastprofiler": self.bruk_lastprofiler,
            "kuttet_naa_kw": rund(
                sum(s.kuttet_effekt_w or 0.0 for s in self._kuttsporing.values()) / 1000.0,
            ),
            **kostnad_felter,
        }

    def _uten_beregningsgrunnlag(
        self, *, now: datetime, current_kw: float | None, elapsed_h: float, problem: str | None = None
    ) -> dict:
        """Behold kjent energi og historikk, publiser ukjente råd som None."""
        topp_3 = beregn_topp_3_oversikt(self._regnskap.daily_max_kw, today=now.date())
        ukjente = (
            "estimert_kuttenergi_resten_av_timen_kwh",
            "projected_avg_kw",
            "margin_kw",
            "time_tak_kw",
            "dagstak_kw",
            "maal_terskel_kw",
            "maal_trinn_kr",
            "dagens_maks_kw",
            "topp_2_andre_dager_kw",
            "kutt_anbefalt_kw",
            "kan_legge_paa_kw",
            "kan_legge_paa_resten_av_timen_kw",
            "risiko_niva",
            "raw_risiko_niva",
            "timen_flytter_trinnet",
            "varig_projeksjon_kw",
            "kortvarig_paaslag_kw",
            "mulig_besparelse_kr",
            "unngaaelig_besparelse_kr",
            "kutt_mulig",
            "maal_status",
            "maal_kutt_anbefalt",
            "tilgjengelig_kutt_kw",
            "kuttet_naa_kw",
        )
        return {
            **dict.fromkeys((*ukjente, *KOSTNAD_FELT_NAVN)),
            "valgt_maal_kw": self.valgt_maal_kw,
            "maalegrunnlag_gyldig": current_kw is not None,
            "beregning_gyldig": False,
            "kjent_fastledd_maks_kw": self.trinn_oppsett.kjent_fastledd_maks_kw,
            "kjent_fastledd_maks_kw_inkludert": self.trinn_oppsett.kjent_fastledd_maks_kw_inkludert,
            "maalegrunnlag_problem": problem
            or ("effekt_ukjent_eller_utdatert" if current_kw is None else "kapasitetstrinn_mangler"),
            "current_kw": rund(current_kw),
            "actual_kwh_this_hour": round(self._regnskap.current_hour_kwh, 3),
            "kwh_maalt_fra_minutt": self._regnskap.maalt_fra_minutt(),
            "umaalte_minutter": self._regnskap.umaalte_minutter(),
            "elapsed_minutes_in_hour": int(elapsed_h * 60),
            "minutter_igjen_av_timen": (1 - elapsed_h) * 60,
            "topp_3_snitt_denne_maned_kw": rund(topp_n_sum(self._regnskap.daily_max_kw.values(), n=3) / 3),
            "topp_3_dager": [asdict(dag) for dag in topp_3.dager],
            "topp_3_inkluderer_i_dag": topp_3.i_dag_teller_med,
            "dag_som_ryker": None if topp_3.dag_som_ryker is None else asdict(topp_3.dag_som_ryker),
            "kutt_kilder": [],
            "lastprofiler": {},
            "bruk_lastprofiler": self.bruk_lastprofiler,
            "profiler_antall": 0,
            "profiler_ukjente": 0,
            "laster_uten_profil": len(self.laster),
            "last_update": now.isoformat(),
        }

    def _les_laster(self) -> list[LastAvlesning]:
        """Les effekt, navn og bryterstilling for hver konfigurerte last.

        Lasten er med i lista uansett hva sensoren sier. Om den teller med er
        et eget spoersmaal `build_kutt_kilder` svarer paa.
        """
        avlesninger = []
        for last in self.laster:
            kw = read_power_kw(self.hass, last.effekt_sensor, now=dt_util_now()) if last.effekt_sensor else None
            avlesninger.append(
                LastAvlesning(
                    oppsett=last,
                    effekt_w=None if kw is None else kw * 1000.0,
                    bryter_paa=read_switch_on(self.hass, last.bryter)
                    if not (last.bryter or "").startswith("climate.")
                    else None,
                    friendly_name=read_friendly_name(self.hass, last.effekt_sensor)
                    if last.effekt_sensor
                    else last.navn,
                )
            )
        return avlesninger


def is_coordinator_stale(
    *,
    last_successful_update: datetime | None,
    now: datetime,
) -> bool:
    """True hvis siste vellykkede oppdatering er eldre enn watchdog-terskel."""
    if last_successful_update is None:
        return True
    return (tidslinje(now) - tidslinje(last_successful_update)).total_seconds() > WATCHDOG_STALE_THRESHOLD_SECONDS
