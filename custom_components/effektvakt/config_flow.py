"""Config flow for Effektvakt."""

from __future__ import annotations

import json
import logging
import math
from typing import TYPE_CHECKING, Any

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BRUK_LASTPROFILER,
    CONF_CONFIRM_PEAK_SENSOR,
    CONF_DSO,
    CONF_ENERGY_SENSOR,
    CONF_KAPASITETSTRINN_CUSTOM,
    CONF_LAST_BRYTER,
    CONF_LAST_DUTY_PCT,
    CONF_LAST_EFFEKT_SENSOR,
    CONF_LAST_MAKS_KUTT_MIN,
    CONF_LAST_NAVN,
    CONF_LAST_NOMINELL_W,
    CONF_LAST_PAA_MIN,
    CONF_LAST_PROFIL,
    CONF_LAST_TERSKEL_W,
    CONF_LASTER,
    CONF_MIN_RISIKO_FOR_KUTT,
    CONF_POWER_SENSOR,
    CONF_RISIKO_HOLDETID_MINUTTER,
    CONF_SAFETY_BUFFER_KW,
    CONF_VALGT_MAAL_KW,
    DEFAULT_DSO,
    DEFAULT_LAST_TERSKEL_W,
    DEFAULT_MIN_RISIKO_FOR_KUTT,
    DEFAULT_RISIKO_HOLDETID_MINUTTER,
    DEFAULT_SAFETY_BUFFER_KW,
    DOMAIN,
    ENTRY_VERSION,
    LEGACY_RISIKO_MAPPING,
    MAX_LAST_TERSKEL_W,
    PEAK_SENSOR_FRIENDLY_NAME_KEYWORDS,
    PEAK_SENSOR_NAME_PATTERNS,
    RISIKO_GOD_MARGIN,
    RISIKO_LEVELS,
    VALID_ENERGY_UNITS,
    VALID_POWER_UNITS,
)
from .dso import KAPASITETSTRINN_PER_DSO
from .laster import LastOppsett, last_til_lagring, les_laster
from .modell import gyldig_maaltrinn
from .oppsett import les_trinn

if TYPE_CHECKING:
    from collections.abc import Mapping

    # Nyere Home Assistant bruker probatio i stedet for voluptuous, og sender
    # importen under dit i kjøretid. Typesjekken ser ikke omveien.
    import probatio as vol
    from homeassistant.config_entries import ConfigFlowResult
else:
    import voluptuous as vol

_LOGGER = logging.getLogger(__name__)

# Feltet i skjemaet for en last som betyr «fjern denne». Det ligger ikke i
# const.py fordi det aldri lagres: det er et svar i en dialog, ikke et
# konfigurasjonsfelt.
CONF_SLETT_LAST = "slett"


def looks_like_peak_sensor(entity_id: str, *, friendly_name: str = "") -> bool:
    """True hvis sensor-navn eller friendly_name antyder peak/snitt-aggregat."""
    lower_id = entity_id.lower()
    if any(pat in lower_id for pat in PEAK_SENSOR_NAME_PATTERNS):
        return True
    lower_name = friendly_name.lower()
    return any(kw in lower_name for kw in PEAK_SENSOR_FRIENDLY_NAME_KEYWORDS)


def _risiko_valg() -> list[selector.SelectOptionDict]:
    """Nivåene brukeren kan velge som terskel for kutt.

    Laveste nivå er utelatt: «kutt allerede når marginen er god» er ikke et
    meningsfullt valg. Etikettene kommer fra selector-oversettelsen, så
    dropdownen leser likt som sensoren.
    """
    valgbare = [lvl for lvl in RISIKO_LEVELS if lvl != RISIKO_GOD_MARGIN]
    return [selector.SelectOptionDict(value=lvl, label=lvl) for lvl in valgbare]


def _lagret_risiko(verdi: str | None) -> str:
    """Nivået fra config entryen, oversatt fra de gamle verdiene om nødvendig."""
    if verdi is None:
        return DEFAULT_MIN_RISIKO_FOR_KUTT
    return LEGACY_RISIKO_MAPPING.get(verdi, verdi)


def _dso_options() -> list[selector.SelectOptionDict]:
    options = [
        selector.SelectOptionDict(value=k, label=v["navn"])
        for k, v in sorted(KAPASITETSTRINN_PER_DSO.items(), key=lambda kv: kv[1]["navn"])
        if v["fastledd_metode"] == "TRE_DØGNMAX_MND"
    ]
    options.append(selector.SelectOptionDict(value="custom", label="custom"))
    return options


def _dso_velger() -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=_dso_options(),
            translation_key=CONF_DSO,
            mode=selector.SelectSelectorMode.DROPDOWN,
        ),
    )


def _entry_unique_id(effektsensor: str) -> str:
    """Ett oppsett per effektsensor."""
    return f"{DOMAIN}_{effektsensor}"


def _tittel(dso_id: str) -> str:
    dso = KAPASITETSTRINN_PER_DSO.get(dso_id)
    return dso["navn"] if dso else "Effektvakt"


def sensor_skjema(forrige: Mapping[str, Any], *, vis_bekreftelse: bool) -> vol.Schema:
    """Sensorsteget, forhåndsutfylt med det brukeren alt har skrevet inn.

    Bekreftelsesboksen kommer først når peak-advarselen har slått til. Å be om
    en bekreftelse på en advarsel ingen har sett, er bare forvirrende.
    """
    felter: dict[Any, Any] = {
        vol.Required(
            CONF_POWER_SENSOR,
            description={"suggested_value": forrige.get(CONF_POWER_SENSOR)},
        ): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="sensor", device_class="power"),
        ),
        vol.Optional(
            CONF_ENERGY_SENSOR,
            description={"suggested_value": forrige.get(CONF_ENERGY_SENSOR)},
        ): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="sensor", device_class="energy"),
        ),
    }
    if vis_bekreftelse:
        felter[vol.Optional(CONF_CONFIRM_PEAK_SENSOR, default=False)] = selector.BooleanSelector()
    return vol.Schema(felter)


def innstillinger_skjema(data: Mapping[str, Any]) -> vol.Schema:
    """Skjemaet i Configure, bygget over det som alt er lagret.

    Defaultene her er også det dialogen sender tilbake når brukeren bare
    trykker lagre. Henter de ikke lagret verdi, sletter en tur innom Configure
    det som stod der fra før.
    """
    return vol.Schema(
        {
            vol.Optional(
                CONF_BRUK_LASTPROFILER, default=bool(data.get(CONF_BRUK_LASTPROFILER, False))
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_SAFETY_BUFFER_KW,
                default=data.get(CONF_SAFETY_BUFFER_KW, DEFAULT_SAFETY_BUFFER_KW),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=0.1,
                    max=5,
                    step=0.1,
                    mode=selector.NumberSelectorMode.SLIDER,
                ),
            ),
            vol.Required(
                CONF_MIN_RISIKO_FOR_KUTT,
                default=_lagret_risiko(data.get(CONF_MIN_RISIKO_FOR_KUTT)),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=_risiko_valg(),
                    mode=selector.SelectSelectorMode.DROPDOWN,
                    translation_key=CONF_MIN_RISIKO_FOR_KUTT,
                ),
            ),
            vol.Required(
                CONF_RISIKO_HOLDETID_MINUTTER,
                default=data.get(CONF_RISIKO_HOLDETID_MINUTTER, DEFAULT_RISIKO_HOLDETID_MINUTTER),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(min=1, max=30, mode=selector.NumberSelectorMode.BOX),
            ),
        }
    )


def last_skjema(last: Mapping[str, Any] | None = None, *, kan_slettes: bool = False) -> vol.Schema:
    """Skjemaet for en enkelt kuttbar last.

    Navnet er valgfritt. Står det tomt, bruker integrasjonen sensorens eget
    friendly_name, og da heter lasten det samme her som ellers i Home
    Assistant. Terskelen er per last fordi lastene er ulike: et berederelement
    er enten fullt på eller av og hører hjemme rundt 1000 W, mens varmekabler
    på 550 W aldri ville kommet over den terskelen.
    """
    lagret = last or {}
    felter: dict[Any, Any] = {
        vol.Optional(
            CONF_LAST_EFFEKT_SENSOR,
            description={"suggested_value": lagret.get(CONF_LAST_EFFEKT_SENSOR)},
        ): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="sensor", device_class="power"),
        ),
        vol.Optional(
            CONF_LAST_NAVN,
            description={"suggested_value": lagret.get(CONF_LAST_NAVN)},
        ): selector.TextSelector(),
        vol.Optional(
            CONF_LAST_BRYTER,
            description={"suggested_value": lagret.get(CONF_LAST_BRYTER)},
        ): selector.EntitySelector(
            selector.EntitySelectorConfig(domain=["switch", "input_boolean", "climate"]),
        ),
        vol.Required(
            CONF_LAST_TERSKEL_W,
            default=float(lagret.get(CONF_LAST_TERSKEL_W, DEFAULT_LAST_TERSKEL_W)),
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=0,
                max=MAX_LAST_TERSKEL_W,
                step=10,
                mode=selector.NumberSelectorMode.BOX,
                unit_of_measurement="W",
            ),
        ),
    }
    felter[vol.Required(CONF_LAST_PROFIL, default=lagret.get(CONF_LAST_PROFIL, "av"))] = selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=["av", "auto", "manuell"],
            translation_key=CONF_LAST_PROFIL,
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )
    for key, maks, unit in (
        (CONF_LAST_NOMINELL_W, 100000, "W"),
        (CONF_LAST_DUTY_PCT, 100, "%"),
        (CONF_LAST_PAA_MIN, 1440, "min"),
        (CONF_LAST_MAKS_KUTT_MIN, 240, "min"),
    ):
        felter[vol.Optional(key, description={"suggested_value": lagret.get(key)})] = selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=0, max=maks, step=0.1, unit_of_measurement=unit, mode=selector.NumberSelectorMode.BOX
            )
        )
    if kan_slettes:
        felter[vol.Optional(CONF_SLETT_LAST, default=False)] = selector.BooleanSelector()
    return vol.Schema(felter)


def valider_last(
    svar: Mapping[str, Any],
    *,
    lagrede: list[LastOppsett],
    erstatter: str | None = None,
) -> tuple[LastOppsett | None, dict[str, str]]:
    """Svaret fra lastskjemaet som `LastOppsett`, eller feilene som stoppet det.

    Rent, uten `hass`: enhetsvalideringen av sensoren gjøres av kalleren, som
    har tilstandsmaskinen. Her står bare det som kan avgjøres av svaret og de
    lagrede lastene, altså at to laster ikke deler effektsensor. Delte de den,
    ville `tilgjengelig_kutt` talt den samme effekten to ganger, og
    kuttsporingen hatt to laster med samme nøkkel.
    """
    sensor = str(svar.get(CONF_LAST_EFFEKT_SENSOR) or "").strip()
    navn = str(svar.get(CONF_LAST_NAVN) or "").strip()
    bryter = str(svar.get(CONF_LAST_BRYTER) or "").strip()
    profil = svar.get(CONF_LAST_PROFIL, "av")
    errors: dict[str, str] = {}
    tall: dict[str, float | None] = {}
    for key, maks in (
        (CONF_LAST_NOMINELL_W, 100000),
        (CONF_LAST_DUTY_PCT, 100),
        (CONF_LAST_PAA_MIN, 1440),
        (CONF_LAST_MAKS_KUTT_MIN, 240),
    ):
        verdi = svar.get(key)
        if verdi is None or verdi == "":
            tall[key] = None
            continue
        try:
            nummer = float(verdi)
        except (TypeError, ValueError):
            nummer = float("nan")
        if isinstance(verdi, bool) or not math.isfinite(nummer) or nummer < 0 or nummer > maks:
            errors[key] = "profil_invalid"
        else:
            tall[key] = nummer
    if profil not in ("av", "auto", "manuell"):
        errors[CONF_LAST_PROFIL] = "profil_invalid"
    if not sensor and profil != "manuell":
        errors[CONF_LAST_EFFEKT_SENSOR] = "sensor_not_found"
    if not sensor and not navn:
        errors[CONF_LAST_NAVN] = "profil_navn_kreves"
    if profil == "manuell":
        for key in (CONF_LAST_NOMINELL_W, CONF_LAST_DUTY_PCT):
            if tall.get(key) is None:
                errors[key] = "profil_felt_kreves"
    for key in (CONF_LAST_NOMINELL_W, CONF_LAST_PAA_MIN, CONF_LAST_MAKS_KUTT_MIN):
        if tall.get(key) == 0:
            errors[key] = "profil_invalid"
    noekkel = sensor or f"manuell:{navn}"
    opptatt = {last.noekkel for last in lagrede if last.noekkel != erstatter}
    if noekkel in opptatt:
        errors[CONF_LAST_EFFEKT_SENSOR if sensor else CONF_LAST_NAVN] = "last_finnes_allerede"
    if bryter and any(last.bryter == bryter and last.noekkel != erstatter for last in lagrede):
        errors[CONF_LAST_BRYTER] = "last_finnes_allerede"
    if errors:
        return None, errors
    return LastOppsett(
        effekt_sensor=sensor,
        navn=navn or None,
        bryter=bryter or None,
        terskel_w=float(svar.get(CONF_LAST_TERSKEL_W, DEFAULT_LAST_TERSKEL_W)),
        profil=profil,
        nominell_w=tall.get(CONF_LAST_NOMINELL_W),
        arbeidssyklus_pct=tall.get(CONF_LAST_DUTY_PCT),
        typisk_paa_minutter=tall.get(CONF_LAST_PAA_MIN),
        maks_kutt_minutter=tall.get(CONF_LAST_MAKS_KUTT_MIN) or 60.0,
    ), {}


def _last_valg(laster: list[LastOppsett]) -> list[selector.SelectOptionDict]:
    """Lastene som en dropdown, med effektsensoren som verdi.

    Sensoren og ikke indeksen er verdien: en indeks ville pekt på feil last i
    det noen fjernet en annen i et annet nettleservindu.
    """
    return [selector.SelectOptionDict(value=last.noekkel, label=last.navn or last.effekt_sensor) for last in laster]


def parse_kapasitetstrinn(raa: str) -> list[tuple[float | None, float]]:
    """Egendefinerte trinn fra tekstfeltet, som `[kW, kr]`-par sortert stigende.

    `null` som terskel er det oeverste trinnet, det uten oevre grense, slik de
    innebygde tabellene slutter paa `(inf, pris)`. Uten den muligheten var alt
    over det hoeyeste tallet brukeren skrev prisfritt land: terskelen ble
    uendelig og risikoen `god_margin` for alltid, uten at noe sa fra.

    Uendelig lagres som `null` og ikke som `float("inf")`, fordi entry-data
    skal vaere gyldig JSON. `oppsett.les_trinn` oversetter tilbake.
    Sorteringskravet holder det aapne trinnet der det hoerer hjemme, sist.

    Kaster `ValueError` paa alt som ikke er en stigende liste av par.
    """
    raw = json.loads(raa)
    if not isinstance(raw, list) or not raw:
        raise ValueError("kapasitetstrinn maa vaere en ikke-tom liste")

    trinn: list[tuple[float | None, float]] = []
    forrige_kw = -1.0
    for rad in raw:
        if not (isinstance(rad, list | tuple) and len(rad) == 2):
            raise ValueError("hvert trinn maa vaere et [kW, kr]-par")
        terskel = None if rad[0] is None else float(rad[0])
        kw = math.inf if terskel is None else terskel
        if kw <= forrige_kw:
            raise ValueError("trinnene maa sorteres stigende, og bare det siste kan vaere null")
        trinn.append((terskel, float(rad[1])))
        forrige_kw = kw
    return trinn


def flettet_data(lagret: Mapping[str, Any], user_input: Mapping[str, Any]) -> dict[str, Any]:
    """Lagret konfigurasjon med svarene fra Configure lagt over."""
    ny = {**lagret, **user_input}
    if CONF_RISIKO_HOLDETID_MINUTTER in ny:
        # NumberSelector svarer med desimaltall også der steget er en hel.
        ny[CONF_RISIKO_HOLDETID_MINUTTER] = int(ny[CONF_RISIKO_HOLDETID_MINUTTER])
    if not ny.get(CONF_BRUK_LASTPROFILER):
        ny.pop(CONF_BRUK_LASTPROFILER, None)
    return ny


class EffektvaktConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):  # type: ignore[call-arg, unused-ignore]
    VERSION = ENTRY_VERSION

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._peak_advart = False

    @staticmethod
    def _nettselskapfeil(dso_id: str) -> dict[str, str]:
        tariff = les_trinn(dso_id=dso_id, custom=None, paa=dt_util.now().date())
        return {CONF_DSO: "fastledd_metode_ikke_stoettet"} if tariff.metode_ikke_stoettet else {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = self._nettselskapfeil(user_input[CONF_DSO])
            if not errors:
                self._data.update(user_input)
                return await self.async_step_sensors()

        return self.async_show_form(
            step_id="user",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_DSO, default=DEFAULT_DSO): _dso_velger(),
                }
            ),
        )

    def _sensorfeil(self, svar: Mapping[str, Any], *, kjent_effektsensor: str | None = None) -> dict[str, str]:
        """Sensorene brukeren valgte, målt mot tilstandsmaskinen.

        `kjent_effektsensor` er den oppsettet alt bruker. Den er godtatt før, og
        brukeren skal ikke bekrefte den på nytt for å bytte nettselskap.
        """
        errors: dict[str, str] = {}
        power_id = svar[CONF_POWER_SENSOR]
        power_state = self.hass.states.get(power_id)
        if power_state is None:
            errors[CONF_POWER_SENSOR] = "sensor_not_found"
        elif power_state.attributes.get("unit_of_measurement") not in VALID_POWER_UNITS:
            errors[CONF_POWER_SENSOR] = "power_unit_invalid"
        elif (
            power_id != kjent_effektsensor
            and looks_like_peak_sensor(power_id, friendly_name=power_state.attributes.get("friendly_name", ""))
            and not svar.get(CONF_CONFIRM_PEAK_SENSOR, False)
        ):
            errors[CONF_POWER_SENSOR] = "peak_sensor_warning"
            self._peak_advart = True

        if energy_id := svar.get(CONF_ENERGY_SENSOR):
            energy_state = self.hass.states.get(energy_id)
            if energy_state is None:
                errors[CONF_ENERGY_SENSOR] = "sensor_not_found"
            elif energy_state.attributes.get("unit_of_measurement") not in VALID_ENERGY_UNITS:
                errors[CONF_ENERGY_SENSOR] = "energy_unit_invalid"
        return errors

    async def async_step_sensors(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            errors = self._sensorfeil(user_input)
            if not errors:
                await self.async_set_unique_id(_entry_unique_id(user_input[CONF_POWER_SENSOR]))
                self._abort_if_unique_id_configured()
                self._data.update(user_input)
                if self._data[CONF_DSO] == "custom":
                    return await self.async_step_pricing()
                return self._opprett_entry()

        return self.async_show_form(
            step_id="sensors",
            data_schema=sensor_skjema(user_input or {}, vis_bekreftelse=self._peak_advart),
            errors=errors,
        )

    async def async_step_pricing(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                self._data[CONF_KAPASITETSTRINN_CUSTOM] = parse_kapasitetstrinn(user_input[CONF_KAPASITETSTRINN_CUSTOM])
                return self._opprett_entry()
            except (ValueError, TypeError, json.JSONDecodeError):
                errors[CONF_KAPASITETSTRINN_CUSTOM] = "kapasitetstrinn_invalid"

        return self.async_show_form(
            step_id="pricing",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_KAPASITETSTRINN_CUSTOM): str,
                }
            ),
            errors=errors,
        )

    def _opprett_entry(self) -> ConfigFlowResult:
        """Siste steg i oppsettet: nettselskap og sensorer holder.

        Sikkerhetsmargin, holdetid, minste risikonivå og strategi spørres det
        ikke om her. Ingen kan svare på dem før integrasjonen har kjørt en uke,
        og defaultene gjelder til brukeren endrer dem under Configure.
        """
        return self.async_create_entry(title=_tittel(self._data[CONF_DSO]), data=self._data)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Bytt nettselskap, sensorer eller egne trinn uten å miste måneden.

        Timeregnskapet er lagret på entry_id, så dagsmaksene følger oppsettet.
        Innstillinger, laster og månedsmål hører til Configure og røres ikke.
        """
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = self._nettselskapfeil(user_input[CONF_DSO]) | self._sensorfeil(
                user_input, kjent_effektsensor=entry.data.get(CONF_POWER_SENSOR)
            )
            unique_id = _entry_unique_id(user_input[CONF_POWER_SENSOR])
            if any(e.unique_id == unique_id and e.entry_id != entry.entry_id for e in self._async_current_entries()):
                errors[CONF_POWER_SENSOR] = "already_configured"
            if not errors:
                self._data = dict(user_input)
                if user_input[CONF_DSO] == "custom":
                    return await self.async_step_reconfigure_pricing()
                return self._oppdater_entry()

        forrige = user_input or entry.data
        dso = forrige.get(CONF_DSO)
        # Et nettselskap som ikke kan velges lenger, skal ikke bli til et annet i det stille.
        kjent = any(valg["value"] == dso for valg in _dso_options())
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(
                {vol.Required(CONF_DSO, description={"suggested_value": dso if kjent else None}): _dso_velger()}
            ).extend(sensor_skjema(forrige, vis_bekreftelse=self._peak_advart).schema),
            errors=errors,
        )

    async def async_step_reconfigure_pricing(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """De egne trinnene, forhåndsutfylt med dem som gjelder nå."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                self._data[CONF_KAPASITETSTRINN_CUSTOM] = parse_kapasitetstrinn(user_input[CONF_KAPASITETSTRINN_CUSTOM])
                return self._oppdater_entry()
            except (ValueError, TypeError):
                errors[CONF_KAPASITETSTRINN_CUSTOM] = "kapasitetstrinn_invalid"

        lagret = self._get_reconfigure_entry().data.get(CONF_KAPASITETSTRINN_CUSTOM)
        foreslaatt = user_input[CONF_KAPASITETSTRINN_CUSTOM] if user_input else lagret and json.dumps(lagret)
        return self.async_show_form(
            step_id="reconfigure_pricing",
            data_schema=vol.Schema(
                {vol.Required(CONF_KAPASITETSTRINN_CUSTOM, description={"suggested_value": foreslaatt}): str}
            ),
            errors=errors,
        )

    def _oppdater_entry(self) -> ConfigFlowResult:
        """Skriv svarene over det de erstatter, og last oppsettet på nytt."""
        entry = self._get_reconfigure_entry()
        styrt_her = (
            CONF_DSO,
            CONF_POWER_SENSOR,
            CONF_ENERGY_SENSOR,
            CONF_CONFIRM_PEAK_SENSOR,
            CONF_KAPASITETSTRINN_CUSTOM,
        )
        beholdt = {k: v for k, v in entry.data.items() if k not in styrt_her}
        # Et navn brukeren har satt selv, skal stå.
        hadde_standardnavn = entry.title == _tittel(entry.data.get(CONF_DSO, ""))
        self.hass.config_entries.async_update_entry(
            entry,
            data={**beholdt, **self._data},
            unique_id=_entry_unique_id(self._data[CONF_POWER_SENSOR]),
            title=_tittel(self._data[CONF_DSO]) if hadde_standardnavn else entry.title,
        )
        # Lytteren i __init__ laster på nytt ved endring. Den finnes ikke når
        # oppsettet ikke er lastet, for eksempel etter en feil ved oppstart.
        if not entry.update_listeners:
            self.hass.config_entries.async_schedule_reload(entry.entry_id)
        return self.async_abort(reason="reconfigure_successful")

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> EffektvaktOptionsFlow:
        """Flyten bak Configure. Entryen sendes inn av HA, men skal ikke lagres.

        `OptionsFlow.config_entry` er en property uten setter fra HA 2025.12,
        og flytmotoren setter `handler` til entry_id-en rett etter at flyten er
        laget. Tar vi imot entryen her og setter den selv, kaster konstruktoeren
        og Configure-dialogen aapner ikke i det hele tatt.
        """
        return EffektvaktOptionsFlow()


class EffektvaktOptionsFlow(config_entries.OptionsFlow):
    """Configure-dialogen. `self.config_entry` kommer fra HA, se over.

    Dialogen aapner paa en meny framfor et skjema, fordi de kuttbare lastene er
    en liste og en liste ikke kan redigeres i ett skjema. Hvert valg skriver
    til config entryen med en gang og kommer tilbake til menyen, saa ingenting
    gaar tapt om brukeren lukker dialogen uten aa gaa veien ut.
    """

    def __init__(self) -> None:
        self._rediger: str | None = None

    @property
    def _laster(self) -> list[LastOppsett]:
        return les_laster(self.config_entry.data.get(CONF_LASTER))

    def _skriv(self, data: dict[str, Any]) -> None:
        self.hass.config_entries.async_update_entry(self.config_entry, data=data)

    def _skriv_laster(self, laster: list[LastOppsett]) -> None:
        ny = dict(self.config_entry.data)
        if laster:
            ny[CONF_LASTER] = [last_til_lagring(last) for last in laster]
        else:
            ny.pop(CONF_LASTER, None)
        self._skriv(ny)

    def _sensorfeil(self, entity_id: str) -> dict[str, str]:
        """Effektsensoren for en last, maalt mot tilstandsmaskinen."""
        if not entity_id:
            return {}
        state = self.hass.states.get(entity_id)
        if state is None:
            return {CONF_LAST_EFFEKT_SENSOR: "sensor_not_found"}
        if state.attributes.get("unit_of_measurement") not in VALID_POWER_UNITS:
            return {CONF_LAST_EFFEKT_SENSOR: "power_unit_invalid"}
        return {}

    async def async_step_init(self, _user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        valg = ["innstillinger", "maaltrinn", "legg_til_last"]
        if self._laster:
            valg.append("velg_last")
        valg.append("ferdig")
        return self.async_show_menu(step_id="init", menu_options=valg)

    async def async_step_innstillinger(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self._skriv(flettet_data(self.config_entry.data, user_input))
            return await self.async_step_init()
        return self.async_show_form(
            step_id="innstillinger",
            data_schema=innstillinger_skjema(self.config_entry.data),
        )

    async def async_step_maaltrinn(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Valgfritt maanedsmaal, uten aa endre standardmodus for eksisterende oppsett."""
        data = self.config_entry.data
        trinn = les_trinn(
            dso_id=data.get(CONF_DSO),
            custom=data.get(CONF_KAPASITETSTRINN_CUSTOM),
            paa=dt_util.now().date(),
        ).trinn
        errors: dict[str, str] = {}
        if user_input is not None:
            verdi = user_input.get(CONF_VALGT_MAAL_KW, "av")
            ny = dict(data)
            if verdi == "av":
                ny.pop(CONF_VALGT_MAAL_KW, None)
            else:
                # Velgeren slipper bare gjennom trinnene som sto i skjemaet, men
                # tariffen kan ha skiftet mens det var aapent.
                kw = float(verdi)
                if not gyldig_maaltrinn(trinn=trinn, valgt_maal_kw=kw):
                    errors[CONF_VALGT_MAAL_KW] = "maaltrinn_invalid"
                else:
                    ny[CONF_VALGT_MAAL_KW] = kw
            if not errors:
                self._skriv(ny)
                return await self.async_step_init()
        lagret = data.get(CONF_VALGT_MAAL_KW)
        valgt = "av"
        if lagret is not None and gyldig_maaltrinn(trinn=trinn, valgt_maal_kw=lagret):
            valgt = str(float(lagret))
        valg = [selector.SelectOptionDict(value="av", label="av")]
        valg.extend(
            selector.SelectOptionDict(value=str(float(kw)), label=f"{kw:g} kW ({kr:g} NOK)")
            for kw, kr in trinn[:-1]
            if math.isfinite(kw) and kw > 0
        )
        return self.async_show_form(
            step_id="maaltrinn",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_VALGT_MAAL_KW, default=valgt): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=valg,
                            mode=selector.SelectSelectorMode.DROPDOWN,
                            translation_key=CONF_VALGT_MAAL_KW,
                        ),
                    ),
                }
            ),
        )

    async def async_step_legg_til_last(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = self._sensorfeil(user_input.get(CONF_LAST_EFFEKT_SENSOR, ""))
            if not errors:
                last, errors = valider_last(user_input, lagrede=self._laster)
                if last is not None:
                    self._skriv_laster([*self._laster, last])
                    return await self.async_step_init()
        return self.async_show_form(
            step_id="legg_til_last",
            data_schema=last_skjema(user_input),
            errors=errors,
        )

    async def async_step_velg_last(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        laster = self._laster
        if user_input is not None:
            self._rediger = str(user_input[CONF_LAST_EFFEKT_SENSOR])
            return await self.async_step_rediger_last()
        return self.async_show_form(
            step_id="velg_last",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_LAST_EFFEKT_SENSOR): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=_last_valg(laster),
                            mode=selector.SelectSelectorMode.DROPDOWN,
                        ),
                    ),
                }
            ),
        )

    async def async_step_rediger_last(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        laster = self._laster
        valgt = next((last for last in laster if last.noekkel == self._rediger), None)
        if valgt is None:
            return await self.async_step_init()

        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input.get(CONF_SLETT_LAST):
                self._skriv_laster([last for last in laster if last.noekkel != valgt.noekkel])
                return await self.async_step_init()
            errors = self._sensorfeil(user_input.get(CONF_LAST_EFFEKT_SENSOR, ""))
            if not errors:
                ny, errors = valider_last(user_input, lagrede=laster, erstatter=valgt.noekkel)
                if ny is not None:
                    self._skriv_laster([ny if last is valgt else last for last in laster])
                    return await self.async_step_init()

        return self.async_show_form(
            step_id="rediger_last",
            data_schema=last_skjema(user_input or last_til_lagring(valgt), kan_slettes=True),
            errors=errors,
            description_placeholders={"navn": valgt.navn or valgt.effekt_sensor},
        )

    async def async_step_ferdig(self, _user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Lukk dialogen. Alt er alt skrevet, saa her lages bare en tom entry."""
        return self.async_create_entry(title="", data={})
