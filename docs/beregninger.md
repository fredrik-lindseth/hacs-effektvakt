# Beregninger

Formlene bak [sensorene](sensorer.md). Koden ligger i [modell.py](../custom_components/effektvakt/modell.py), [timeregnskap.py](../custom_components/effektvakt/timeregnskap.py), [hysterese.py](../custom_components/effektvakt/hysterese.py) og [laster.py](../custom_components/effektvakt/laster.py).

Kort fortalt: Effektvakt framskriver timen du står i, finner taket den tåler ut fra månedens tre høyeste dager, og anbefaler kutt når det fortsatt kan unngå dyrere nettleie.

## Projisert time-snitt

```text
projected_avg = actual_kwh_this_hour + current_kw × remaining_h
remaining_h  = 1 − elapsed_h
```

For en klokketime er kWh numerisk lik gjennomsnittlig kW. Klokken 18:45 med 2,4 kWh brukt og 3,2 kW nå blir projeksjonen `2,4 + 3,2 × 0,25 = 3,2 kW`.

### `actual_kwh_this_hour`

Effekt integreres med trapesregelen og faktisk tid mellom avlesningene:

```text
kwh = (forrige_kw + na_kw) / 2 × timer_mellom_ticks
```

Intervaller over fem minutter integreres ikke. Siste effekt lagres, så en kortere omstart kommer med i anslaget. Energimåleren retter det som er anslått siden forrige avlesning, og bare det:

```text
actual_kwh_this_hour = actual_kwh_this_hour − estimert_siden_maaler + maalerens_andel
```

Uten energimåler, eller når måleren står stille, brukes bare effektintegrasjonen. Noen avlesninger hoppes over eller gir nytt utgangspunkt:

- Er standen lavere enn forrige, men over 90 % av den, er det en glipp. Den hoppes over, og måleren fortsetter fra forrige stand. Home Assistant bruker samme grense for `total_increasing`.
- Faller standen mer, er måleren nullstilt eller byttet, og tellingen starter fra den nye standen.
- Det samme gjelder en økning på over 50 kWh, eller mer enn 100 kW rekker å bruke siden forrige avlesning.

Energi som alt er registrert, beholdes.

### kWh som kommer etter timeskiftet

Målerens `last_changed` er tidspunktet for avlesningen. Forrige time beholdes som `VentendeTime` og kan rettes opp og ned til måleren har passert timeskiftet. Målerenergien fordeles mellom timene etter målt snitteffekt og varighet, eller bare varighet når effekten mangler.

En rettet time sammenlignes med dagsmaksen slik den var før timen ble lagt inn.[^retting]

Rekker avlesningen lenger tilbake enn de to timene som kan rettes, tas bare den delen som kan plasseres, med. Eldre forbruk legges ikke på timen du står i. Er den ventende timen månedens siste, rettes den i måneden den hører til, og forrige måneds topp-3 regnes på nytt.

### Målehull i timen

Tid uten lesbar effekt er et hull i timen: oppsett midt i en time, en omstart på mer enn fem minutter, eller en effektsensor som er ukjent eller utdatert. En energiavlesning fyller hullene siden forrige avlesning.

Mangler mer enn fem minutter[^fem] av timen, ville projeksjonen blitt for lav. Rådene er da ukjente med `maalegrunnlag_problem: maalehull_i_timen` til måleren har fylt hullet eller timen er over.

`umaalte_minutter` er summen av hullene. `kwh_maalt_fra_minutt` er minuttet sammenhengende dekning begynner. Begge finnes i coordinator-data og diagnostikk.

## NVE-modellen for kapasitetstrinn

Med `TRE_DØGNMAX_MND` lagres én dagsmaks per dato: dagens høyeste fullførte timegjennomsnitt, med tre desimaler. Summen av de inntil tre høyeste deles alltid på tre, og dager som mangler, teller som null. Tallet er derfor det laveste måneden kan ende på. `MND_MAX` og ukjent tariffmetode gir ingen råd.

### Dager før Effektvakt ble satt opp

Ved hver oppstart leses månedens timer fra Home Assistants langtidsstatistikk. Energisensoren går foran effektsensoren. En dag får den høyeste verdien av egen måling og statistikk, så ingenting telles dobbelt. Har Home Assistant vært nede en time, brukes ikke energien i timen etter, for den kan inneholde forbruket fra hele pausen.

Kjører du «Nullstill topp-3-buffer», hentes ikke timene før nullstillingen tilbake.

### Snitt på nøyaktig en terskel

De fleste nettselskap legger et snitt på nøyaktig 5,000 kW i trinnet over. Noen skriver trinnene «til og med» og holder det i trinnet under. `terskel_inkludert` i [tariffdataene](satsvedlikehold.md#formatet) sier hva som gjelder.[^grensetreff] Egendefinerte trinn regnes som det vanlige, altså trinnet over.

## Terskelmodellen

Risiko, margin, kostnad og tilgjengelig påslag bruker samme modell.

### Måltrinnet: T

```text
minste_mulige_topp_3_kw = sum(inntil tre høyeste registrerte dagsmaks) / 3
T = øvre grense for trinnet denne skranken havner i
```

Bare avsluttede timer er med. Et aktivt [månedsmål](sparepotensial.md#et-mål-for-måneden) erstatter standardmålet.

De første dagene havner skranken i et trinn huset sjelden lander på, for dag 1 ligger alle i 0 til 2 kW. Forrige måneds topp-3 er derfor et gulv for standardmålet:

```text
T = laveste trinn fra skrankens trinn og oppover der
    forrige_maaned_topp_3_kw holder seg under terskelen, eller
    snittet av de inntil tre roligste hele dagene denne måneden gjør det
```

Landet forrige måned på 7 kW, forsvarer vakten 5 til 10 kW fra dag 1. Holdt gårsdagen seg på 4 kW, er 2 til 5 kW realistisk igjen. Dagen i dag teller ikke som rolig, for den er ikke ferdig.[^gulv] Den første måneden etter oppsett finnes ikke noe gulv, og T er skrankens trinn.

### Dagstaket: x*

Med `a` og `b` som de to høyeste dagsmaksene fra andre dager:

```text
(a + b + x) / 3 < T
dagstak_kw = min(T, (3T − a) / 2, 3T − (a + b))
```

Taket er den høyeste dagsmaksen både i dag og hver dag etter kan ha uten at snittet passerer `T`.[^ledd] Høyere topper på andre dager gir mindre rom i dag. Med `T = 5`, `a = 6,0` og `b = 5,8` blir dagstaket 3,2 kW.

Midtleddet hindrer at én dag bruker opp plassen til resten av måneden. Med `T = 5` og én dag på 9 kW ville `3T − (a + b)` gitt 5,0 kW i dag og bare 1,0 kW hver dag etter. `(15 − 9) / 2 = 3,0` kan holdes hver dag ut måneden.

Koster et snitt på nøyaktig `T` trinnet over, trekkes ett målesteg på 0,001 kW fra taket.[^maalesteg] Dagstaket i det første eksempelet er da 3,199 kW.

### Timetaket: det marginen måles mot

```text
time_tak_kw = max(dagens_maks_kw, dagstak_kw)
margin_kw   = time_tak_kw − projected_avg
```

En ny time på eller under dagens registrerte topp øker ikke dagsmaksen og flytter ikke månedens trinn.

### Resten av timen

```text
kan_legge_paa_resten_av_timen_kw = max(0, margin_kw) / remaining_h
kutt_anbefalt_kw = max(0, −margin_kw) / remaining_h
```

Ti minutter igjen og 1 kW margin gir 6 kW mulig påslag. Påslaget begrenses til 100 kW.

### Ingen terskel å måle mot

På øverste trinn er terskel og margin `null`, risikoen `god_margin` og anbefalt kutt 0. Mangler målingene eller en støttet tariff, er risikoen ukjent og `beregning_gyldig: false`. Dagsmaksene beholdes.

## Kostnad for neste trinn

Dagens verdi erstattes med det høyeste av registrert dagsmaks og projeksjonen. Snittet av de tre høyeste er `topp_3_projisert_kw`. Forventet trinn er det høyeste av trinnet dette snittet havner i og trinnet vakten forsvarer, `T` over.[^dag1]

```text
kostnad_neste_trinn_kr = pris(neste trinn) − pris(forventet trinn)
besparelse_trinn_under_kr = pris(forventet trinn) − pris(trinnet under)
```

Prisene gjelder hele måneden. Finnes det ikke noe trinn over eller under, er beløpet 0.

### `minste_mulige_topp_3_kw`

```text
trinn_under_oppnaelig = minste_mulige_topp_3_kw < terskel(trinnet under)
```

Er trinnene [«til og med»](#snitt-på-nøyaktig-en-terskel), gjelder `≤`. Den pågående timen er ikke med, fordi den fortsatt kan påvirkes.

### Er trinnet under realistisk?

`trinn_under_realistisk` er sann når forrige måneds topp-3-snitt eller snittet av de tre laveste registrerte dagsmaksene er innenfor trinnet under. Uten historikk er den falsk.

### `kostnad_denne_timen_kr`

```text
kostnad_denne_timen_kr = max(0, pris(forventet trinn) − pris(trinnet vakten forsvarer))
```

Dette er kostnadssensorens tilstand. En time som bare bekrefter trinnet måneden uansett lander på, koster ingenting.

### Kostnaden og marginen sier ikke det samme, men de motsier hverandre ikke

Er marginen positiv, koster timen ikke noe ekstra. Er den negativ, kan kostnaden likevel være 0, fordi dagstaket slår inn før det fakturerte trinnet øker.

### Uendelig øverste terskel

Øverste trinngrense er `inf` internt og `null` i sensorene, fordi uendelig er ugyldig JSON. Et egendefinert oppsett uten åpent topptrinn gir en melding i Reparasjoner.

### Ukjent nettselskap

Finnes ikke nettselskapet i tabellen, er kostnadsfeltene ukjente, og det kommer en melding i Reparasjoner.

## Kuttkriteriet: flytter denne timen trinnet?

Med standardinnstillingene anbefales et kutt bare når det fortsatt kan unngå dyrere nettleie. Med et valgt månedsmål kan også en ny dagsmaks over målet være grunn nok.

En vannkoker skal ikke utløse kutt, så kortvarige topper dempes først:

```text
kortvarig_paaslag_kw = KORTVARIG_LAST_KW × remaining_h
varig_projeksjon_kw = max(actual_kwh_this_hour, projected_avg − kortvarig_paaslag_kw)
```

Med konstanten 1,5 kW er fradraget 1,5 kW ved timestart, 0,75 halvveis og 0 ved timeslutt. Resultatet er aldri lavere enn energien timen alt har brukt.

### Avveiningen

Sene kutt gir lite: 2 kW fra minutt 10 senker timegjennomsnittet med 1,67 kW, fra minutt 50 bare med 0,33 kW.[^senekutt] `mulig_besparelse_kr` er det timen koster uten kutt, og `unngaaelig_besparelse_kr` er det kuttet fortsatt kan unngå. Er den siste 0, kommer det ingen standardanbefaling.

Laster under 1,5 kW ville sjelden kommet gjennom fradraget. Fra minutt 10 holder det derfor at målt snitt hittil gir dyrere tariff, og at kuttet fortsatt kan senke den. Med 5,2 kW forbruk og 0,3 kW kutt fra minutt 10 ender timen på 4,95 kWh.[^smaalast]

## Risikoklassifisering

| Margin før kuttkriterium | Rå risiko |
| --- | --- |
| `margin > 2 × buffer` | `god_margin` |
| `buffer < margin ≤ 2 × buffer` | `naermer_seg_terskel` |
| `0 < margin ≤ buffer` | `like_under_terskel` |
| `margin ≤ 0` | `over_terskel` |

Bufferen er sikkerhetsmarginen fra oppsettet, som standard 1 kW. Er kuttkriteriet ikke oppfylt, stopper den rå risikoen på `naermer_seg_terskel`.

## Hysterese

Risikoen stiger med en gang. Den synker ett trinn om gangen, med ny holdetid per trinn (standard fem minutter), så veien fra `over_terskel` til `god_margin` tar minst 15 minutter. Holdetiden måler hvor lenge den rå risikoen har ligget under nivået som gjelder. Spretter den mellom to lavere nivåer, løper tiden videre, og nivået stopper på det høyeste av dem.

## Adaptiv tick-frekvens

| Risiko | Intervall |
| --- | --- |
| `god_margin`, `naermer_seg_terskel` | 60 sekunder |
| `like_under_terskel` | 30 sekunder |
| `over_terskel` | 15 sekunder |

## Tilgjengelig kutt

```text
tilgjengelig_kutt_kw = sum(effekt_w der effekt_w > lastens_terskel_w) / 1000
```

Bare gyldige målinger teller. [Lastprofiler](lastprofiler.md) gir et eget energianslag.

## DST-håndtering

De to timene som heter 02 ved høstskiftet, holdes adskilt med UTC-offset, og varighet regnes i faktisk tid. Dagsmaks og månedsskifte følger lokal kalender.

[^retting]: Ellers ville timen konkurrert med seg selv, og en retting nedover ville blitt stående som dagens topp.

[^fem]: Effektintegrasjonen bygger bro over like lange hull.

[^grensetreff]: [fri-nettleie](https://github.com/kraftsystemet/fri-nettleie) oppgir det for hver tariff.

[^gulv]: Fra tre hele dager er snittet av de tre roligste aldri høyere enn skranken. Da faller gulvet bort, så det virker bare de første dagene.

[^ledd]: De tre leddene gjelder når henholdsvis ingen, én og to av de andre dagene ender blant de tre høyeste: `3x / 3`, `(a + 2x) / 3` og `(a + b + x) / 3`.

[^maalesteg]: Uten fradraget ville den som legger på nøyaktig det `kan_legge_paa_kw` sier, havnet i det dyrere trinnet.

[^dag1]: Eksempel: 7 kW på dag 1 gir `topp_3_projisert_kw` på 2,33. Endte forrige måned på 7 kW, ligger måneden likevel an til trinnet 5 til 10 kW.

[^senekutt]: `2 × 50/60 = 1,67` og `2 × 10/60 = 0,33`.

[^smaalast]: `5,2 − 0,3 × 50/60 = 4,95`. Det forutsetter at lasten ellers ville stått på timen ut.
