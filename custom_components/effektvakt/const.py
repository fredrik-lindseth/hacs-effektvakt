"""Constants for Effektvakt integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final[str] = "effektvakt"

# Versjonen av formatet i config entryen. 2 er lastelisten; 1 hadde
# kutt_strategi, vvb_power_sensor og ekstra_power_sensors.
# `async_migrate_entry` i __init__.py loefter 1 til 2. Bump denne og
# migreringen i samme commit, aldri hver for seg.
ENTRY_VERSION: Final[int] = 2

# Config keys
CONF_DSO: Final[str] = "dso"
CONF_POWER_SENSOR: Final[str] = "power_sensor"
CONF_ENERGY_SENSOR: Final[str] = "energy_sensor"
CONF_KAPASITETSTRINN_CUSTOM: Final[str] = "kapasitetstrinn_custom"
CONF_SAFETY_BUFFER_KW: Final[str] = "safety_buffer_kw"
CONF_VALGT_MAAL_KW: Final[str] = "valgt_maal_kw"
CONF_MIN_RISIKO_FOR_KUTT: Final[str] = "min_risiko_for_kutt"
CONF_RISIKO_HOLDETID_MINUTTER: Final[str] = "risiko_holdetid_minutter"
CONF_CONFIRM_PEAK_SENSOR: Final[str] = "confirm_peak_sensor"

# Kuttbare laster. Lista ligger under CONF_LASTER i config entryen, og hver
# oppføring er en dict med de fire nøklene under. Integrasjonen kjenner ingen
# apparattyper: en bereder, en varmepumpe og en billader er den samme saken,
# de har bare ulike terskler. `laster.py` eier tolkningen av formatet.
CONF_LASTER: Final[str] = "laster"
CONF_LAST_NAVN: Final[str] = "navn"
CONF_LAST_EFFEKT_SENSOR: Final[str] = "effekt_sensor"
CONF_LAST_BRYTER: Final[str] = "bryter"
CONF_LAST_TERSKEL_W: Final[str] = "terskel_w"

# Over denne regnes lasten som «varmer nå», og teller med i tilgjengelig kutt.
# Hver last har sin egen: et berederelement er enten fullt på (~2 kW) eller av,
# så der hører terskelen hjemme rundt 1000 W, mens et sett varmekabler på 550 W
# aldri ville kommet over den. Defaulten er lav nok til å skille «på» fra
# standby uten å måtte stilles for de fleste laster.
DEFAULT_LAST_TERSKEL_W: Final[float] = 100.0
MAX_LAST_TERSKEL_W: Final[float] = 20_000.0

# Risiko-nivåer (sortert: lavest til høyest)
#
# Verdiene sier hvor nær neste kapasitetstrinn projeksjonen ligger, ikke et
# abstrakt risikonivå. En automasjon som sammenligner mot "over_terskel" er
# lesbar uten oppslagstabell, og verdien står seg i loggen og i
# utviklerverktøyene der oversettelsen ikke rendres.
#
# Rekkefølgen i RISIKO_LEVELS er ordningen min_risiko_for_kutt sammenlignes
# etter. Flytter du en verdi, flytter du terskelen for alle som har valgt den.
RISIKO_GOD_MARGIN: Final[str] = "god_margin"
RISIKO_NAERMER_SEG: Final[str] = "naermer_seg_terskel"
RISIKO_LIKE_UNDER: Final[str] = "like_under_terskel"
RISIKO_OVER_TERSKEL: Final[str] = "over_terskel"

RISIKO_LEVELS: Final[list[str]] = [
    RISIKO_GOD_MARGIN,
    RISIKO_NAERMER_SEG,
    RISIKO_LIKE_UNDER,
    RISIKO_OVER_TERSKEL,
]
RISIKO_RANK: Final[dict[str, int]] = {nivå: idx for idx, nivå in enumerate(RISIKO_LEVELS)}

# Bakoverkompatibilitet for risiko-verdier. De gamle verdiene ligger lagret i
# config entryen som min_risiko_for_kutt og i hysterese-tilstanden på disk. Uten
# denne ville et lagret "medium" falt utenfor RISIKO_RANK, og binary-sensoren
# aldri slått på igjen.
LEGACY_RISIKO_MAPPING: Final[dict[str, str]] = {
    "none": RISIKO_GOD_MARGIN,
    "low": RISIKO_NAERMER_SEG,
    "medium": RISIKO_LIKE_UNDER,
    "high": RISIKO_OVER_TERSKEL,
}

# Default values
DEFAULT_DSO: Final[str] = "bkk"
DEFAULT_SAFETY_BUFFER_KW: Final[float] = 1.0
# Samme grenser som i oppsettet og i services.yaml.
MIN_SAFETY_BUFFER_KW: Final[float] = 0.1
MAX_SAFETY_BUFFER_KW: Final[float] = 5.0
DEFAULT_MIN_RISIKO_FOR_KUTT: Final[str] = RISIKO_LIKE_UNDER
DEFAULT_RISIKO_HOLDETID_MINUTTER: Final[int] = 5

# Hvor stor en kortvarig last kan være før projeksjonen skal tas på ordet.
#
# Projeksjonen ganger den øyeblikkelige effekten med resten av timen, så en
# vannkoker som slås på ved minutt to løfter den med nesten hele sine 2 kW selv
# om den er ferdig etter fire minutter. `kortvarig_paaslag_kw` i modell.py
# trekker derfor fra så mye som en last på denne størrelsen ville ha lagt på,
# og fradraget krymper mot null utover i timen i takt med at projeksjonen blir
# målt faktum framfor framskrivning.
#
# Tallet er samtidig en nedre grense for hvor mye kuttbar last som må til for
# at varselet skal komme tidsnok: et kutt som er minst så stort rekker alltid å
# hente inn en overskridelse før timen er omme. Fredriks bereder er 2 kW, så
# 1,5 kW gir margin. Utledningen står i docs/beregninger.md.
KORTVARIG_LAST_KW: Final[float] = 1.5

# Tick-intervaller per risiko-nivå (sekunder)
TICK_INTERVAL_BY_RISIKO: Final[dict[str, int]] = {
    RISIKO_GOD_MARGIN: 60,
    RISIKO_NAERMER_SEG: 60,
    RISIKO_LIKE_UNDER: 30,
    RISIKO_OVER_TERSKEL: 15,
}

# Hovedbryter: én switch per config entry som slår all Effektvakt-automatikk av.
# Nøkkelen inngår i unique_id, så den er låst av entitetsregisteret og kan ikke
# endres uten å gi brukeren en ny entitet.
SWITCH_KEY_AUTOMATIKK: Final[str] = "automatikk"
DEFAULT_AUTOMATIKK_AKTIV: Final[bool] = True

# Watchdog
WATCHDOG_INTERVAL_SECONDS: Final[int] = 60
WATCHDOG_STALE_THRESHOLD_SECONDS: Final[int] = 120

# Storage
STORAGE_VERSION: Final[int] = 1

# Frontend: kortet serveres av integrasjonen selv, ingen HACS-plugin.
# Katalogen heter www/ etter HA-konvensjonen, og maa ikke hete frontend/:
# da ville den skygget for modulen frontend.py i samme pakke.
FRONTEND_URL_BASE: Final[str] = "/effektvakt-static"
FRONTEND_DIR_NAME: Final[str] = "www"
FRONTEND_CARD_FILENAME: Final[str] = "effektvakt-card.js"
WS_TYPE_FACEPLATE: Final[str] = "effektvakt/faceplate"

# Peak-sensor-detection mønstre
PEAK_SENSOR_NAME_PATTERNS: Final[list[str]] = [
    "_max_power",
    "_peak_",
    "_peak",
    "_max_per_hour",
    "_average_",
    "_avg_",
]
PEAK_SENSOR_FRIENDLY_NAME_KEYWORDS: Final[list[str]] = ["max", "peak", "average"]

# Validation
VALID_POWER_UNITS: Final[frozenset[str]] = frozenset({"W", "kW"})
VALID_ENERGY_UNITS: Final[frozenset[str]] = frozenset({"Wh", "kWh"})

MAX_POWER_CLAMP_W: Final[int] = 100_000  # 100 kW absolutt øvre grense
MAX_ENERGY_DELTA_KWH: Final[float] = 50.0  # ingen 50+ kWh delta per minutt

# Valgfrie lastprofiler. Gamle oppsett mangler feltene og beholder raadene.
CONF_LAST_PROFIL = "profil"
CONF_LAST_NOMINELL_W = "nominell_w"
CONF_LAST_DUTY_PCT = "arbeidssyklus_pct"
CONF_LAST_PAA_MIN = "typisk_paa_minutter"
CONF_LAST_MAKS_KUTT_MIN = "maks_kutt_minutter"
CONF_BRUK_LASTPROFILER = "bruk_lastprofiler"
