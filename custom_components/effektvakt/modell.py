"""Terskelmodellen: ett tak som risiko, margin, kostnad og «kan legge på» regner fra.

Ren modul uten Home Assistant-import, så modellen kan regnes og testes uten
stubber. `coordinator.py` kaller hit og gjør ingen terskelaritmetikk selv.

Nettselskapet fakturerer snittet av de tre høyeste time-snittene fra tre ulike
dager i måneden. Spørsmålet «hvor høy kan timen vi står i bli» har derfor tre
ledd:

1. Hvilket trinn forsvares? Et valgt, fortsatt oppnaaelig maal, ellers det
   billigste trinnet måneden fortsatt kan ende på, med forrige måneds topp-3
   som gulv. Terskelen til det trinnet er T. Uten gulvet ville vakten de
   første dagene forsvart et trinn som bare er oppnåelig fordi dager som ikke
   finnes ennå teller som null.
2. Hvor høy kan dagen i dag bli uten å dra snittet over T? Snittet av de tre
   høyeste er `(a + b + x) / 3`, der `a` og `b` er de to høyeste ANDRE dagene,
   så `x <= 3T - (a + b)`. Jo høyere de andre dagene er, jo mindre tåler dagen
   i dag. Dette er motsatt vei av det integrasjonen regnet fram til september
   2026, og feilen var størst i nettopp den måneden vakten finnes for.
3. Et tak resten av måneden kan gjenta. En dag over T holder seg innenfor bare
   ved å låne av dagene som kommer, så taket er det høyeste x som både i dag og
   hver dag etter kan ha uten at snittet passerer T: `min(T, (3T - a) / 2,
   3T - (a + b))`.

Til slutt: en time under dagens eget dagsmaks flytter ingenting, for dagen
teller bare med sin høyeste time. Taket for timen vi står i er derfor
`max(dagens maks, x*)`.

Hvilket trinn et snitt på nøyaktig en terskel hører til, varierer mellom
nettselskapene. `terskel_inkludert` følger fri-nettleie: True betyr at
grensetreffet koster trinnet over, og da ligger taket ett målesteg under T.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, fields
from typing import TYPE_CHECKING

from .const import (
    KORTVARIG_LAST_KW,
    MAX_POWER_CLAMP_W,
    RISIKO_GOD_MARGIN,
    RISIKO_LIKE_UNDER,
    RISIKO_NAERMER_SEG,
    RISIKO_OVER_TERSKEL,
    RISIKO_RANK,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping
    from datetime import date, datetime

# Kapasitetstrinn slik dso.py leverer dem: (øvre terskel i kW, månedspris i kr),
# sortert stigende. Øverste trinn har float("inf") som terskel.
Trinn = list[tuple[float, float]]

# Dagsmaksene lagres med tre desimaler, så 0,001 kW er det minste steget et
# time-snitt kan ta. Hører grensetreffet til trinnet over, er det høyeste
# snittet som holder trinnet T minus ett slikt steg, og det er det vakten
# sikter på.
GRENSE_STEG_KW: float = 0.001


def topp_n_sum(verdier: Iterable[float], *, n: int) -> float:
    """Sum av de n høyeste verdiene. Finnes det færre, teller resten som null."""
    return sum(sorted(verdier, reverse=True)[:n])


def top_n_average(daily_max_kw: Mapping[date, float], *, n: int) -> float | None:
    """Snitt av de n høyeste dagsmaksene, delt på antallet som faktisk finnes.

    Brukes bare til å arkivere en måned som er gjort opp. Der er antall dager
    et faktum og ikke en antakelse, så delingen på antallet er riktig. Alt som
    ser framover bruker `snitt_av_topp_3`, som alltid deler på tre.

    Returnerer None for en tom måned.
    """
    if not daily_max_kw:
        return None
    take = sorted(daily_max_kw.values(), reverse=True)[:n]
    return sum(take) / len(take)


def snitt_av_topp_3(daily_max_kw: Mapping[date, float]) -> float:
    """Topp-3-snittet slik regningen regner det: sum av inntil tre, alltid delt på tre.

    Dager som ikke finnes ennå teller som null. Tallet er dermed monotont
    gjennom måneden: det kan bare stige, aldri falle fordi en rolig dag ble
    lagt til. Det er samtidig en nedre skranke for hva måneden kan ende på, for
    dagene som er låst inn kan ikke kuttes i ettertid.
    """
    return topp_n_sum(daily_max_kw.values(), n=3) / 3


def topp_2_andre_dager(daily_max_kw: Mapping[date, float], *, today: date) -> float:
    """Sum av de to høyeste dagsmaksene fra andre dager enn i dag.

    Det er disse to dagen i dag må dele topp-3-snittet med, og de bestemmer hvor
    mye den har igjen å gå på.
    """
    return topp_n_sum((kw for dag, kw in daily_max_kw.items() if dag != today), n=2)


def under_terskel(kw: float, terskel: float, *, terskel_inkludert: bool = True) -> bool:
    """Om et topp-3-snitt holder seg i trinnet under `terskel`.

    `terskel_inkludert` er nettselskapets regel for grensetreffet, se
    modul-docstringen. Snittet rundes til seks desimaler først: summen av tre
    dagsmaks med tre desimaler delt på tre kan ellers havne en flyttallsrest
    under en terskel den egentlig treffer.
    """
    avrundet = round(kw, 6)
    return avrundet < terskel if terskel_inkludert else avrundet <= terskel


def trinn_indeks(kw: float, trinn: Trinn, *, terskel_inkludert: bool = True) -> int:
    """Indeks til trinnet en kW-verdi havner i: laveste trinn kw holder seg under.

    Over høyeste terskel returneres øverste trinn. Tomt trinn-sett er ikke
    lovlig her; kallerne sjekker det først.
    """
    for i, (terskel, _) in enumerate(trinn):
        if under_terskel(kw, terskel, terskel_inkludert=terskel_inkludert):
            return i
    return len(trinn) - 1


def dagstak(
    *,
    maal_terskel_kw: float,
    hoyeste_andre_kw: float,
    topp_2_andre_kw: float,
    terskel_inkludert: bool = True,
) -> float:
    """x*: høyeste dagsmaks i dag som holder topp-3-snittet i trinnet til T.

    Tre skranker, én for hvor mange av de andre dagene som ender blant de tre
    høyeste. Lar vi i dag og hver dag etter gå til x, er topp-3-summen den
    største av `3x`, `a + 2x` og `a + b + x`, og alle tre må holde seg under 3T:

    - `x <= T`: ingen av de andre dagene er med.
    - `x <= (3T - a) / 2`: dagen med `a` er med, og to plasser er igjen. Uten
      denne skranken kunne én dag over T bli fulgt av en dag på T, og resten
      av måneden måtte holde seg nær null.
    - `x <= 3T - (a + b)`: begge de andre dagene er med.

    Hører grensetreffet til trinnet over, trekkes ett målesteg fra, så taket
    aldri er et tall som koster det dyrere trinnet. Bunnen på null er en
    sikring: kallerne velger T slik at `a + b` holder seg under 3T.
    """
    tak = min(
        maal_terskel_kw,
        (3 * maal_terskel_kw - hoyeste_andre_kw) / 2,
        3 * maal_terskel_kw - topp_2_andre_kw,
    )
    if terskel_inkludert:
        tak -= GRENSE_STEG_KW
    return max(0.0, tak)


def trinn_er_realistisk(
    *,
    terskel_kw: float,
    daily_max_kw: Mapping[date, float],
    forrige_maaned_topp_3_kw: float | None,
    terskel_inkludert: bool = True,
) -> bool:
    """Har huset belegg for at en måned kan lande under denne terskelen?

    Skranken `snitt_av_topp_3` svarer på om et trinn er innen rekkevidde denne
    måneden. Det er et annet spørsmål enn om noen bolig som denne lander der:
    under BKKs 2 til 5 kW ligger 0 til 2 kW, og dag 1 er det trinnet innen
    rekkevidde for alle, fordi dagene som ikke finnes ennå teller som null.

    Belegget er husets eget forbruk. Enten landet forrige måned under
    terskelen, eller så gjør snittet av de tre roligste dagene i
    `daily_max_kw`: en måned bygget av dagene huset faktisk har, kunne da
    havnet der. Uten dager å måle på svarer vi nei.
    """
    if forrige_maaned_topp_3_kw is not None and under_terskel(
        forrige_maaned_topp_3_kw, terskel_kw, terskel_inkludert=terskel_inkludert
    ):
        return True
    roligste = sorted(daily_max_kw.values())[:3]
    if not roligste:
        return False
    return under_terskel(sum(roligste) / len(roligste), terskel_kw, terskel_inkludert=terskel_inkludert)


def standardmaal_indeks(
    *,
    trinn: Trinn,
    daily_max_kw: Mapping[date, float],
    today: date,
    forrige_maaned_topp_3_kw: float | None,
    terskel_inkludert: bool = True,
) -> int:
    """Trinnet vakten forsvarer uten valgt mål.

    Utgangspunktet er trinnet skranken havner i, det billigste måneden fortsatt
    kan ende på. Tidlig i måneden er det et trinn huset sjelden har noen grunn
    til å forsvare: dag 1 ligger skranken i 0 til 2 kW for alle. Forrige måneds
    topp-3 er derfor et gulv. Vakten forsvarer ikke et trinn under det huset
    landet på sist, med mindre de hele dagene så langt denne måneden viser at
    det går, se `trinn_er_realistisk`.

    Dagen i dag holdes utenfor belegget. Dagsmaksen så langt er bare en nedre
    skranke for dagen, og en rolig natt ville ellers senket gulvet til et trinn
    morgenen ikke holder seg i.

    Uten forrige måned finnes det ikke noe gulv, og skranken gjelder alene.
    Med tre hele dager eller flere er belegget fra dagene aldri strengere enn
    skranken, så gulvet virker bare de første dagene i måneden.
    """
    laveste = trinn_indeks(snitt_av_topp_3(daily_max_kw), trinn, terskel_inkludert=terskel_inkludert)
    if forrige_maaned_topp_3_kw is None:
        return laveste
    hele_dager = {dag: kw for dag, kw in daily_max_kw.items() if dag != today}
    for i in range(laveste, len(trinn)):
        if trinn_er_realistisk(
            terskel_kw=trinn[i][0],
            daily_max_kw=hele_dager,
            forrige_maaned_topp_3_kw=forrige_maaned_topp_3_kw,
            terskel_inkludert=terskel_inkludert,
        ):
            return i
    return len(trinn) - 1


def compute_projected_avg(
    *,
    actual_kwh_this_hour: float,
    current_kw: float,
    elapsed_h: float,
) -> float:
    """Projisert time-snitt-kW.

    actual_kwh_this_hour: hva som er målt så langt denne klokketimen.
    current_kw: instant power-sensor-verdi.
    elapsed_h: hvor langt inn i timen vi er (0.0 til 1.0).
    """
    remaining_h = max(0.0, 1.0 - elapsed_h)
    return actual_kwh_this_hour + current_kw * remaining_h


def compute_elapsed_h(now: datetime) -> float:
    """Andel av klokketimen som er passert."""
    return (now.minute + now.second / 60) / 60


# Taket paa «kan legge paa resten av timen». Formelen deler paa resten av timen
# og gaar mot uendelig de siste sekundene, og et tall som spretter til 3600
# knekker baade grafen og tilliten. Samme absoluttgrense som effektavlesningen
# klampes mot, for ingen bolig trekker mer.
MAKS_PAASLAG_KW: float = MAX_POWER_CLAMP_W / 1000


@dataclass(frozen=True)
class RestenAvTimen:
    """Hva som er igjen av timen, og hvor mye last det er plass til i den.

    `margin_kw` sier hvor mye time-snittet taaler aa stige, og det er ikke det
    samme som hvor mye man kan slaa paa. En last som staar paa i ti av seksti
    minutter flytter time-snittet med en sjettedel av effekten sin, saa
    marginen blir mer tillatende jo naermere timeslutt man kommer: kl. 18:50
    med 1 kW margin er det 6 kW som kan legges paa, ikke 1. Det er nettopp den
    innsikten en effektvakt skal gi, og «margin 1,00 kW» gir den aldri.
    """

    minutter_igjen: int
    kan_legge_paa_resten_av_timen_kw: float | None


def beregn_resten_av_timen(*, margin_kw: float | None, elapsed_h: float) -> RestenAvTimen:
    """Minutter igjen av timen, og kW som kan legges paa uten aa passere taket.

    Utledningen: en last paa P kW som staar resten av timen loefter det
    projiserte snittet med `P * (1 - elapsed_h)`, saa `P <= margin / (1 -
    elapsed_h)`. Det er den samme marginen sensoren viser, bare oversatt til
    noe man kan slaa paa.

    Minuttene teller ned slik `elapsed_minutes_in_hour` teller opp, saa de to
    alltid summerer til 60.
    """
    minutter_igjen = max(0, 60 - int(elapsed_h * 60))
    rest_h = max(0.0, 1.0 - elapsed_h)
    if margin_kw is None:
        return RestenAvTimen(minutter_igjen=minutter_igjen, kan_legge_paa_resten_av_timen_kw=None)
    if margin_kw <= 0:
        return RestenAvTimen(minutter_igjen=minutter_igjen, kan_legge_paa_resten_av_timen_kw=0.0)
    if rest_h <= 0:
        return RestenAvTimen(minutter_igjen=minutter_igjen, kan_legge_paa_resten_av_timen_kw=MAKS_PAASLAG_KW)
    return RestenAvTimen(
        minutter_igjen=minutter_igjen,
        kan_legge_paa_resten_av_timen_kw=min(MAKS_PAASLAG_KW, margin_kw / rest_h),
    )


@dataclass(frozen=True)
class Topp3Dag:
    """En av dagene topp-3-snittet er bygget av. Datoen er ISO-tekst for JSON."""

    dato: str
    kw: float


@dataclass(frozen=True)
class Topp3Oversikt:
    """Hvilke dager som teller, og hva en hoeyere time i dag ville gjort med dem."""

    dager: list[Topp3Dag]
    i_dag_teller_med: bool
    dag_som_ryker: Topp3Dag | None


def beregn_topp_3_oversikt(daily_max_kw: Mapping[date, float], *, today: date) -> Topp3Oversikt:
    """De tre dagene regningen faktisk bygger paa, hoeyest foerst.

    Brukeren ser ellers bare snittet, aldri hva det bestaar av, og det er
    sammensetningen som avgjoer om timen man staar i betyr noe. Teller dagens
    maks alt med, koster en ny time paa samme nivaa ingenting: den bytter bare
    ut sin egen plass. Gjoer den det ikke, er `dag_som_ryker` den laveste av de
    tre, altsaa dagen en hoeyere dagsmaks i dag ville skjoevet ut av regningen.

    Sorteringen er stabil paa dato naar to dager er like hoeye, saa listen ikke
    bytter rekkefoelge mellom to tick.
    """
    sortert = sorted(daily_max_kw.items(), key=lambda par: (-par[1], par[0]))[:3]
    dager = [Topp3Dag(dato=dag.isoformat(), kw=round(kw, 3)) for dag, kw in sortert]
    i_dag_teller_med = any(dag == today for dag, _ in sortert)
    ryker = None if i_dag_teller_med or len(dager) < 3 else dager[-1]
    return Topp3Oversikt(dager=dager, i_dag_teller_med=i_dag_teller_med, dag_som_ryker=ryker)


@dataclass(frozen=True)
class Terskel:
    """Taket timen vi står i måles mot, og tallene det er bygget av.

    Tak og margin er time-snitt, samme enhet som projeksjonen.
    `kutt_anbefalt_kw` er noedvendig lastreduksjon resten av timen.

    Er `maal_terskel_kw` None, finnes det ikke noe dyrere trinn å unngå: enten
    er nettselskapet ukjent, eller så ligger måneden alt på øverste trinn. Da er
    det ingenting å måle mot, og margin og tak er None framfor uendelig.
    """

    maal_terskel_kw: float | None
    maal_trinn_kr: float | None
    dagstak_kw: float | None
    time_tak_kw: float | None
    margin_kw: float | None
    kutt_anbefalt_kw: float
    kan_legge_paa_kw: float | None
    dagens_maks_kw: float
    topp_2_andre_dager_kw: float
    minste_mulige_topp_3_kw: float
    maal_status: str = "ikke_valgt"


def gyldig_maaltrinn(*, trinn: Trinn, valgt_maal_kw: float | None) -> bool:
    """Et eksplisitt maal maa vaere et endelig, prisbelagt katalogtrinn."""
    return (
        valgt_maal_kw is not None
        and isinstance(valgt_maal_kw, float | int)
        and not isinstance(valgt_maal_kw, bool)
        and math.isfinite(valgt_maal_kw)
        and valgt_maal_kw > 0
        and any(terskel == valgt_maal_kw for terskel, _ in trinn[:-1])
    )


def maaltrinn(
    *,
    trinn: Trinn,
    daily_max_kw: Mapping[date, float],
    today: date,
    valgt_maal_kw: float | None,
    forrige_maaned_topp_3_kw: float | None,
    terskel_inkludert: bool = True,
) -> tuple[int, str]:
    """Indeksen til trinnet vakten forsvarer, og statusen til et valgt mål.

    Et gyldig valgt mål forsvares så lenge dagene som er låst inn tillater
    det. Ellers er det `standardmaal_indeks`. Marginen og kostnaden regner fra
    det samme trinnet, så de aldri forsvarer hver sin terskel. Tomt trinn-sett
    er ikke lovlig her; kallerne sjekker det først.
    """
    minste_mulige = snitt_av_topp_3(daily_max_kw)
    maal_status = "ikke_valgt" if valgt_maal_kw is None else "ugyldig"
    if gyldig_maaltrinn(trinn=trinn, valgt_maal_kw=valgt_maal_kw):
        assert valgt_maal_kw is not None
        if under_terskel(minste_mulige, valgt_maal_kw, terskel_inkludert=terskel_inkludert):
            return next(i for i, (terskel, _) in enumerate(trinn) if terskel == valgt_maal_kw), "aktiv"
        maal_status = "tapt"
    return (
        standardmaal_indeks(
            trinn=trinn,
            daily_max_kw=daily_max_kw,
            today=today,
            forrige_maaned_topp_3_kw=forrige_maaned_topp_3_kw,
            terskel_inkludert=terskel_inkludert,
        ),
        maal_status,
    )


def beregn_terskel(
    *,
    trinn: Trinn,
    daily_max_kw: Mapping[date, float],
    today: date,
    projected_kw: float,
    elapsed_h: float = 0.0,
    valgt_maal_kw: float | None = None,
    forrige_maaned_topp_3_kw: float | None = None,
    terskel_inkludert: bool = True,
) -> Terskel:
    """Regn ut taket for timen vi står i, og marginen opp til det.

    Måltrinnet kommer fra `maaltrinn`: et gyldig valgt mål så lenge de låste
    dagsmaksene tillater det, ellers det billigste måneden fortsatt kan ende
    på, med forrige måneds topp-3 som gulv. Det følger ikke projeksjonen, så
    referansen flytter seg ikke under føttene på brukeren i det en enkelt time
    spretter opp: hadde den gjort det, ville varselet forsvunnet i samme
    øyeblikk som terskelen ble passert.
    """
    dagens_maks = daily_max_kw.get(today, 0.0)
    hoyeste_andre = topp_n_sum((kw for dag, kw in daily_max_kw.items() if dag != today), n=1)
    topp_2_andre = topp_2_andre_dager(daily_max_kw, today=today)
    minste_mulige = snitt_av_topp_3(daily_max_kw)
    idx, maal_status = (
        maaltrinn(
            trinn=trinn,
            daily_max_kw=daily_max_kw,
            today=today,
            valgt_maal_kw=valgt_maal_kw,
            forrige_maaned_topp_3_kw=forrige_maaned_topp_3_kw,
            terskel_inkludert=terskel_inkludert,
        )
        if trinn
        else (0, "ikke_valgt" if valgt_maal_kw is None else "ugyldig")
    )

    uten_tak = Terskel(
        maal_terskel_kw=None,
        maal_trinn_kr=None,
        dagstak_kw=None,
        time_tak_kw=None,
        margin_kw=None,
        kutt_anbefalt_kw=0.0,
        kan_legge_paa_kw=None,
        dagens_maks_kw=dagens_maks,
        topp_2_andre_dager_kw=topp_2_andre,
        minste_mulige_topp_3_kw=minste_mulige,
        maal_status=maal_status,
    )
    if not trinn or idx == len(trinn) - 1:
        # Ukjent nettselskap, eller øverste trinn. Det finnes ikke noe dyrere
        # å unngå, så en høy time koster ikke mer enn en lav.
        return uten_tak

    maal_terskel_kw, maal_trinn_kr = trinn[idx]
    x = dagstak(
        maal_terskel_kw=maal_terskel_kw,
        hoyeste_andre_kw=hoyeste_andre,
        topp_2_andre_kw=topp_2_andre,
        terskel_inkludert=terskel_inkludert,
    )
    time_tak = max(dagens_maks, x)
    margin = time_tak - projected_kw

    return Terskel(
        maal_terskel_kw=maal_terskel_kw,
        maal_trinn_kr=maal_trinn_kr,
        dagstak_kw=x,
        time_tak_kw=time_tak,
        margin_kw=margin,
        kutt_anbefalt_kw=max(0.0, -margin) / max(1e-9, 1.0 - elapsed_h) if elapsed_h < 1 else 0.0,
        kan_legge_paa_kw=max(0.0, margin),
        dagens_maks_kw=dagens_maks,
        topp_2_andre_dager_kw=topp_2_andre,
        minste_mulige_topp_3_kw=minste_mulige,
        maal_status=maal_status,
    )


def classify_raw_risk(
    *,
    margin_kw: float | None,
    safety_buffer_kw: float,
    timen_flytter_trinnet: bool,
) -> str:
    """Klassifiser rå risiko ut fra margin, safety_buffer og om timen koster noe.

    Returnerer en av RISIKO_LEVELS. Marginen gir posisjonen:
      god_margin:          margin > 2 x buffer
      naermer_seg_terskel: buffer < margin <= 2 x buffer
      like_under_terskel:  0 < margin <= buffer
      over_terskel:        margin <= 0

    `timen_flytter_trinnet` er vetoet over den tabellen. De to øverste nivåene
    er forbeholdt timer som faktisk koster penger, altså der
    `vurder_kuttkriterium` finner kroner å spare. Gjør timen ikke det, settes
    nivået ned til `naermer_seg_terskel` uansett hvor høyt projeksjonen står.
    Uten vetoet melder en vannkoker ved minutt to kutt på en time som ender
    langt under, fordi projeksjonen der er nesten bare den øyeblikkelige
    effekten.

    Margin None betyr at det ikke finnes noe dyrere trinn å unngå. Da er det
    ingenting å advare mot, og nivået er god_margin.
    """
    if margin_kw is None:
        return RISIKO_GOD_MARGIN
    if margin_kw <= 0:
        nivå = RISIKO_OVER_TERSKEL
    elif margin_kw <= safety_buffer_kw:
        nivå = RISIKO_LIKE_UNDER
    elif margin_kw <= 2 * safety_buffer_kw:
        nivå = RISIKO_NAERMER_SEG
    else:
        nivå = RISIKO_GOD_MARGIN

    if not timen_flytter_trinnet and RISIKO_RANK[nivå] > RISIKO_RANK[RISIKO_NAERMER_SEG]:
        return RISIKO_NAERMER_SEG
    return nivå


@dataclass(frozen=True)
class KostnadInfo:
    """Kostnadsbildet for kapasitetsleddet denne måneden.

    Feltnavnene er også nøklene coordinatoren eksponerer i data-dicten.
    """

    kostnad_neste_trinn_kr: float
    trinn_na_kr: float
    trinn_na_ovre_grense_kw: float | None
    trinn_neste_kr: float | None
    besparelse_trinn_under_kr: float
    trinn_under_terskel_kw: float | None
    trinn_under_oppnaelig: bool
    trinn_under_realistisk: bool
    kostnad_denne_timen_kr: float
    topp_3_projisert_kw: float
    minste_mulige_topp_3_kw: float
    hoyeste_trinn: bool


KOSTNAD_FELT_NAVN: tuple[str, ...] = tuple(f.name for f in fields(KostnadInfo))


def compute_kostnad(
    *,
    trinn: Trinn,
    daily_max_kw: Mapping[date, float],
    today: date,
    projected_kw: float,
    forrige_maaned_topp_3_kw: float | None = None,
    terskel_inkludert: bool = True,
    valgt_maal_kw: float | None = None,
) -> KostnadInfo | None:
    """Hva kapasitetsleddet koster, og hva som står på spill akkurat nå.

    `topp_3_projisert_kw` er topp-3-snittet der dagens dagsmaks erstattes med
    `max(dagens maks så langt, projisert time-snitt nå)`.

    `minste_mulige_topp_3_kw` teller bare dagsmaks som alt er låst inn. Den
    inneværende timen holdes utenfor nettopp fordi den fortsatt kan kuttes, så
    tallet er en nedre skranke for hva måneden kan ende på. Er den under
    terskelen til trinnet under, er trinnet fortsatt innen rekkevidde.

    Begge deler alltid på tre, så de er sammenlignbare og monotone. Tidlig i
    måneden er skranken likevel for optimistisk til å regne kroner fra: dag 1
    ligger den i det laveste trinnet uansett hvordan huset bruker strøm.
    Grunnlaget er derfor trinnet vakten forsvarer, se `maaltrinn`: et aktivt
    valgt mål, ellers det billigste trinnet måneden kan ende på med forrige
    måneds topp-3 som gulv. Trinnet måneden ligger an til er det høyeste av
    grunnlaget og trinnet `topp_3_projisert_kw` havner i, og
    `kostnad_denne_timen_kr` er differansen mellom de to: kronene den
    inneværende timen er i ferd med å låse inn utover det måneden uansett ville
    kostet.

    Tomt trinn-sett (ukjent nettselskap) gir None.
    """
    if not trinn:
        return None

    projiserte_dager = dict(daily_max_kw)
    projiserte_dager[today] = max(daily_max_kw.get(today, 0.0), projected_kw)
    topp_3_projisert = snitt_av_topp_3(projiserte_dager)
    minste_mulige = snitt_av_topp_3(daily_max_kw)

    grunnlag, _ = maaltrinn(
        trinn=trinn,
        daily_max_kw=daily_max_kw,
        today=today,
        valgt_maal_kw=valgt_maal_kw,
        forrige_maaned_topp_3_kw=forrige_maaned_topp_3_kw,
        terskel_inkludert=terskel_inkludert,
    )
    idx = max(grunnlag, trinn_indeks(topp_3_projisert, trinn, terskel_inkludert=terskel_inkludert))
    ovre_grense_kw, trinn_na_kr = trinn[idx]
    er_hoyeste = idx == len(trinn) - 1

    trinn_neste_kr = None if er_hoyeste else trinn[idx + 1][1]
    kostnad_neste_trinn_kr = 0 if trinn_neste_kr is None else trinn_neste_kr - trinn_na_kr

    under_terskel_kw: float | None = None
    if idx > 0:
        under_terskel_kw, under_kr = trinn[idx - 1]
        besparelse_trinn_under_kr = trinn_na_kr - under_kr
        trinn_under_oppnaelig = under_terskel(minste_mulige, under_terskel_kw, terskel_inkludert=terskel_inkludert)
        er_realistisk = trinn_er_realistisk(
            terskel_kw=under_terskel_kw,
            daily_max_kw=daily_max_kw,
            forrige_maaned_topp_3_kw=forrige_maaned_topp_3_kw,
            terskel_inkludert=terskel_inkludert,
        )
    else:
        besparelse_trinn_under_kr = 0
        trinn_under_oppnaelig = False
        er_realistisk = False

    return KostnadInfo(
        kostnad_neste_trinn_kr=kostnad_neste_trinn_kr,
        trinn_na_kr=trinn_na_kr,
        # float("inf") er ugyldig JSON og knekker recorder og websocket
        trinn_na_ovre_grense_kw=None if math.isinf(ovre_grense_kw) else ovre_grense_kw,
        trinn_neste_kr=trinn_neste_kr,
        besparelse_trinn_under_kr=besparelse_trinn_under_kr,
        trinn_under_terskel_kw=under_terskel_kw,
        trinn_under_oppnaelig=trinn_under_oppnaelig,
        trinn_under_realistisk=er_realistisk,
        # Klemmen mot null er en sikring mot egendefinerte trinn-tabeller der
        # prisen ikke stiger med terskelen. Med en sortert tabell er differansen
        # aldri negativ, for trinnet måneden ligger an til er aldri under grunnlaget.
        kostnad_denne_timen_kr=max(0, trinn_na_kr - trinn[grunnlag][1]),
        topp_3_projisert_kw=round(topp_3_projisert, 3),
        minste_mulige_topp_3_kw=round(minste_mulige, 3),
        hoyeste_trinn=er_hoyeste,
    )


def kortvarig_paaslag_kw(*, elapsed_h: float) -> float:
    """Hvor mye av projeksjonen som kan være en last som ikke varer timen ut.

    En last på P kW som slås på ved `e0` løfter projeksjonen med `P * (1 - e0)`
    og holder den der så lenge den går, mens den ekte virkningen på time-snittet
    bare er `P * varigheten`. Ved minutt to er de to nesten like store, ved
    minutt femti er framskrivningen en sjettedel. Fradraget følger derfor samme
    form: `KORTVARIG_LAST_KW * (1 - elapsed_h)`, altså akkurat det en last på
    den størrelsen ville lagt på om den ble slått på nå, og null når timen er
    omme og projeksjonen er målt faktum.

    Kuttets mulighet regnes separat av faktisk tilgjengelig last og energi
    som alt er brukt. Fradraget alene garanterer ikke at kuttet rekker aa
    spare et trinn. Avveiningen står i docs/beregninger.md.
    """
    return KORTVARIG_LAST_KW * max(0.0, 1.0 - elapsed_h)


@dataclass(frozen=True)
class Kuttkriterium:
    """Kan et kutt unngaa kostnad naa eller beskytte et valgt maanedsmaal.

    `oppfylt` gater kutt. Resten er mellomregning og den besparelsen et
    tilgjengelig kutt fortsatt kan gi, eksponert for aa forklare raadet.
    """

    oppfylt: bool
    varig_projeksjon_kw: float
    kortvarig_paaslag_kw: float
    mulig_besparelse_kr: float = 0.0
    unngaaelig_besparelse_kr: float = 0.0
    kutt_mulig: bool = False
    bevarer_maanedsmaal: bool = False


def vurder_kuttkriterium(
    *,
    trinn: Trinn,
    daily_max_kw: Mapping[date, float],
    today: date,
    projected_kw: float,
    actual_kwh_this_hour: float,
    elapsed_h: float,
    tilgjengelig_kutt_kw: float | None = None,
    valgt_maal_kw: float | None = None,
    tilgjengelig_kuttenergi_kwh: float | None = None,
    forrige_maaned_topp_3_kw: float | None = None,
    terskel_inkludert: bool = True,
) -> Kuttkriterium:
    """Kan kutt unngaa et kapasitetstrinn eller beskytte et valgt maanedsmaal?

    Uten valgt maal er kriteriet kroner: `kostnad_denne_timen_kr` er
    prisen timen er i ferd med å låse inn, og er den null, er timen gratis
    uansett hvor dramatisk projeksjonen ser ut. Topp-3-regelen gjør at de fleste
    timer er nettopp det.

    Et aktivt valgt maal tillater ogsaa kutt som begrenser en ny dagsmaks
    over maalet, uten umiddelbar kronegevinst. Det er brukerens eksplisitte
    valg om aa utsette forbruk for aa holde plass til resten av maaneden.
    Tilgjengelig effekt antas aa kunne kuttes resten av timen; varighet og
    gjenoppvarming maa vurderes separat.

    Prisen regnes av `varig_projeksjon_kw`, som er projeksjonen minus
    `kortvarig_paaslag_kw`. Gulvet er kilowattimene timen alt har brukt: de kan
    ikke kuttes bort igjen, så fradraget skal aldri ta oss under dem.
    """
    paaslag = kortvarig_paaslag_kw(elapsed_h=elapsed_h)
    varig = max(actual_kwh_this_hour, projected_kw - paaslag)

    def kostnad_ved(projisert: float) -> KostnadInfo | None:
        return compute_kostnad(
            trinn=trinn,
            daily_max_kw=daily_max_kw,
            today=today,
            projected_kw=projisert,
            forrige_maaned_topp_3_kw=forrige_maaned_topp_3_kw,
            terskel_inkludert=terskel_inkludert,
            valgt_maal_kw=valgt_maal_kw,
        )

    kostnad = kostnad_ved(varig)
    # Allerede brukt energi kan ikke hentes tilbake. Sammenlign utfallet uten
    # kutt med det beste utfallet tilgjengelig lastreduksjon kan gi naa.
    rest_h = max(0.0, 1.0 - elapsed_h)
    etter_kutt = (
        actual_kwh_this_hour
        if tilgjengelig_kutt_kw is None
        else max(actual_kwh_this_hour, projected_kw - max(0.0, tilgjengelig_kutt_kw) * rest_h)
    )
    if tilgjengelig_kuttenergi_kwh is not None:
        # Profilenergi avgjoer bidraget, fysisk kW avgjoer fortsatt om lasten
        # er liten. Kort forventet drift gjoer ikke en stor last til en liten.
        energi = max(0.0, tilgjengelig_kuttenergi_kwh)
        if tilgjengelig_kutt_kw is not None:
            energi = min(energi, max(0.0, tilgjengelig_kutt_kw) * rest_h)
        etter_kutt = max(actual_kwh_this_hour, projected_kw - energi)
    uten = kostnad_ved(projected_kw)
    med = kostnad_ved(etter_kutt)
    mulig = uten.kostnad_denne_timen_kr if uten is not None else 0.0
    unngaaelig = max(0.0, mulig - (med.kostnad_denne_timen_kr if med is not None else 0.0))

    # En liten kuttbar last rekker ikke aa vente paa 1,5 kW-fradraget.
    # Etter ti minutter kreves derfor baade maalt vedvarende overskridelse
    # og et kutt som fortsatt sparer et trinn. Store laster beholder den
    # kortvarige toppen som vern mot vannkoker og gjenoppvarming.
    liten_last = tilgjengelig_kutt_kw is not None and 0 < tilgjengelig_kutt_kw < KORTVARIG_LAST_KW
    vedvarende = False
    if liten_last and elapsed_h >= 10 / 60:
        maalt = kostnad_ved(actual_kwh_this_hour / elapsed_h)
        vedvarende = maalt is not None and maalt.kostnad_denne_timen_kr > 0
    kutt_mulig = unngaaelig > 0 and rest_h > 0
    bevarer_maal = False
    if gyldig_maaltrinn(trinn=trinn, valgt_maal_kw=valgt_maal_kw):
        terskel = beregn_terskel(
            trinn=trinn,
            daily_max_kw=daily_max_kw,
            today=today,
            projected_kw=projected_kw,
            elapsed_h=elapsed_h,
            valgt_maal_kw=valgt_maal_kw,
            forrige_maaned_topp_3_kw=forrige_maaned_topp_3_kw,
            terskel_inkludert=terskel_inkludert,
        )
        # Et valgt maal er en uttrykkelig avveining: kutt kan bevare
        # maanedsbudsjettet selv om timen ikke laaser inn flere kroner naa.
        # Allerede laast dagsmaks og brukt energi kan ikke kuttes bort.
        dagsmaks = daily_max_kw.get(today, 0.0)
        bevarer_maal = (
            terskel.maal_status == "aktiv"
            and terskel.margin_kw is not None
            and terskel.margin_kw < 0
            and tilgjengelig_kutt_kw is not None
            and tilgjengelig_kutt_kw > 0
            and rest_h > 0
            and max(dagsmaks, etter_kutt) < max(dagsmaks, projected_kw)
        )
    return Kuttkriterium(
        oppfylt=bevarer_maal
        or (kutt_mulig and (vedvarende or (kostnad is not None and kostnad.kostnad_denne_timen_kr > 0))),
        varig_projeksjon_kw=varig,
        kortvarig_paaslag_kw=paaslag,
        mulig_besparelse_kr=mulig,
        unngaaelig_besparelse_kr=unngaaelig,
        kutt_mulig=kutt_mulig or bevarer_maal,
        bevarer_maanedsmaal=bevarer_maal,
    )


def fastledd_innenfor_kildegrunnlag(
    *,
    daily_max_kw: Mapping[date, float],
    today: date,
    projected_kw: float,
    maks_kw: float | None,
    maks_inkludert: bool = True,
) -> bool:
    """Sjekk projisert topp-3-grunnlag, ikke enkeltlastens øyeblikkseffekt."""
    if maks_kw is None:
        return True
    projiserte = dict(daily_max_kw)
    projiserte[today] = max(projiserte.get(today, 0.0), projected_kw)
    grunnlag = topp_n_sum(projiserte.values(), n=3) / 3
    return grunnlag <= maks_kw if maks_inkludert else grunnlag < maks_kw
