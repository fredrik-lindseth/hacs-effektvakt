# Beregninger

Regnestykkene ligger i [modell.py](../custom_components/effektvakt/modell.py), [timeregnskap.py](../custom_components/effektvakt/timeregnskap.py), [hysterese.py](../custom_components/effektvakt/hysterese.py) og [laster.py](../custom_components/effektvakt/laster.py), uten HA-import. Coordinatoren leser målinger og kaller dem. [Sensoroversikten](sensorer.md) beskriver utdata.

## Projisert time-snitt

```text
projected_avg = actual_kwh_this_hour + current_kw × remaining_h
remaining_h  = 1 − elapsed_h
```

For en klokketime er kWh numerisk lik gjennomsnittlig kW. Klokken 18:45 med 2,4 kWh brukt og 3,2 kW nå blir projeksjonen `2,4 + 3,2 × 0,25 = 3,2 kW`. Tidlig i timen dominerer framskrivningen.

### `actual_kwh_this_hour`

Effekt integreres med trapesregelen og faktisk tid mellom avlesningene:

```text
kwh = (forrige_kw + na_kw) / 2 × timer_mellom_ticks
```

Intervaller over fem minutter integreres ikke. Siste effekt lagres, slik at kortere omstarter kan inngå som anslag. Energimåleren korrigerer uten dobbelttelling:

```text
actual_kwh_this_hour = actual_kwh_this_hour − estimert_siden_maaler + maalerens_andel
```

Bare ubekreftet energi erstattes. Stillestående måler gir ingen korreksjon. En avlesning som er lavere enn forrige, men over 90 % av den, er en glipp og hoppes over; måleren fortsetter fra forrige stand. Det er samme grense Home Assistant bruker for å skille en glipp fra en nullstilt `total_increasing`-sensor. Faller standen mer, er måleren nullstilt eller byttet. Det gir nytt anker, det samme som en differanse over 50 kWh eller mer energi enn 100 kW rekker å bruke siden forrige avlesning. Allerede registrert energi beholdes. Uten energimåler brukes bare effektintegrasjon.

### kWh som kommer etter timeskiftet

Målerens `last_changed` bestemmer avlesningstidspunktet. Effektintegrasjonen deles ved timeskiftet. Forrige time beholdes som `VentendeTime` og kan korrigeres både opp og ned til måleren har bekreftet tiden forbi skiftet.

Målerenergi fordeles mellom timene etter målt snitteffekt og overlappende varighet; uten effektgrunnlag brukes tid. Avlesninger som rekker lenger bakover enn de to timene vi kan korrigere, begrenses til den plasserbare andelen. Eldre forbruk legges ikke på dagens time.

Er den ventende timen månedens siste, kan avlesningen komme etter at måneden er arkivert. Dagene i den arkiverte måneden beholdes til timen er gjort opp, og rettingen skrives inn der. Forrige måneds topp-3 regnes da på nytt, og den nye måneden får bare sin egen tid.

### Målehull i timen

Tid uten lesbar effekt og uten integrasjon føres som hull i timen: førstegangsoppsett midt i en time, en omstart på mer enn fem minutter, eller en effektsensor som er ukjent eller utdatert. En energiavlesning dekker tiden siden forrige avlesning og fyller hullene i det vinduet.

Mangler mer enn fem minutter av timen måling, er energien i hullet ukjent, og projeksjonen blir for lav. Da blir rådene ukjente med `maalegrunnlag_problem: maalehull_i_timen` til måleren har fylt hullet eller timen er over. Fem minutter er samme grense som effektintegrasjonen bygger bro over. Uten energimåler varer hullet ut timen.

`umaalte_minutter` er summen av hullene. `kwh_maalt_fra_minutt` er minuttet sammenhengende dekning begynner. Begge finnes i coordinator-data og diagnostikk.

## NVE-modellen for kapasitetstrinn

For støttet `TRE_DØGNMAX_MND` lagres én dagsmaks per dato: dagens høyeste fullførte timegjennomsnitt, med tre desimaler. Summen av de inntil tre høyeste deles alltid på tre; manglende dager teller som null. Dette gir en nedre skranke for månedens endelige topp-3-snitt. Sene målerkorreksjoner sammenlignes med dagsmaksen før den aktuelle timen, så timen ikke konkurrerer med seg selv.

### Snitt på nøyaktig en terskel

Nettselskapene skriver trinnene ulikt. De fleste legger et snitt på nøyaktig 5,000 kW i trinnet over, noen skriver trinnene «til og med» og holder det i trinnet under. [fri-nettleie](https://github.com/kraftsystemet/fri-nettleie) oppgir dette per tariff som `terskel_inkludert`, og tabellen i `dso.py` tar det med. Egendefinerte trinn regnes som det vanlige: grensetreffet koster trinnet over.

`MND_MAX` og ukjent tariffmetode gir ingen operative råd.

## Terskelmodellen

Risiko, margin, kostnad og tilgjengelig påslag bruker samme modell.

### Måltrinnet: T

```text
minste_mulige_topp_3_kw = sum(inntil tre høyeste registrerte dagsmaks) / 3
T = øvre grense for trinnet denne skranken havner i
```

Grunnlaget inneholder avsluttede timer, ikke dagens pågående projeksjon. Et aktivt valgt månedsmål erstatter standardmålet; se [månedsmål](sparepotensial.md#et-mål-for-måneden).

Tidlig i måneden er skranken et trinn huset sjelden lander på: dag 1 ligger den i 0 til 2 kW for alle, fordi dagene som ikke finnes ennå teller som null. Forrige måneds topp-3 er derfor et gulv for standardmålet:

```text
T = laveste trinn fra skrankens trinn og oppover der
    forrige_maaned_topp_3_kw holder seg under terskelen, eller
    snittet av de inntil tre roligste hele dagene denne måneden gjør det
```

Landet forrige måned på 7 kW, forsvarer vakten 5 til 10 kW fra dag 1, ikke 0 til 2. Holdt gårsdagen seg på 4 kW, er 2 til 5 kW realistisk igjen. Dagen i dag er ikke belegg: dagsmaksen så langt er bare en nedre skranke for dagen. Fra tre hele dager er dagene selv aldri strengere enn skranken, så gulvet virker bare de første dagene. Den første måneden etter oppsett finnes ikke noe gulv, og T er skrankens trinn.

### Dagstaket: x*

Med `a` og `b` som de to høyeste dagsmaksene fra andre dager:

```text
(a + b + x) / 3 < T
dagstak_kw = min(T, (3T − a) / 2, 3T − (a + b))
```

Taket er det høyeste dagsmakset både i dag og hver dag etter kan ha uten at snittet passerer `T`. De tre leddene svarer til hvor mange av de andre dagene som ender blant de tre høyeste. Høyere topper på andre dager gir mindre rom i dag. Med `T = 5`, `a = 6,0` og `b = 5,8` blir dagstaket 3,2 kW.

Midtleddet stopper én dag over `T` fra å låne av resten av måneden. Med `T = 5` og én dag på 9 kW ville `3T − (a + b)` latt neste dag gå til 5,0, og da var det 1,0 kW igjen til hver dag etter. `(15 − 9) / 2 = 3,0` kan holdes hver dag ut måneden.

Koster et snitt på nøyaktig `T` trinnet over, trekkes ett målesteg på 0,001 kW fra taket. Dagstaket i eksemplet er da 3,199 kW, og den som legger på nøyaktig det `kan_legge_paa_kw` sier, lander i trinnet vakten forsvarer.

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

Ti minutter igjen og 1 kW margin gir 6 kW mulig påslag. Tilsvarende overskridelse krever 6 kW reduksjon resten av timen. Påslaget begrenses til 100 kW; etter timeslutt kan forbruket ikke kuttes bort.

### Ingen terskel å måle mot

På øverste trinn er terskel og margin `null`, risiko `god_margin` og anbefalt kutt 0. Manglende/utdatert måling, [målehull i timen](#målehull-i-timen) eller sperret tariff gir derimot ukjent risiko og `beregning_gyldig: false`. Historikken beholdes. `null` brukes fordi uendelig er ugyldig JSON.

## Kostnad for neste trinn

Dagens verdi erstattes med det høyeste av registrert dagsmaks og projeksjonen. Snittet av de tre høyeste gir `topp_3_projisert_kw`. Forventet kapasitetstrinn er det høyeste av trinnet det snittet havner i og trinnet vakten forsvarer, `T` over. Dag 1 med 7 kW og forrige måned på 7 kW ligger måneden an til 5 til 10 kW, selv om `topp_3_projisert_kw` er 2,33.

```text
kostnad_neste_trinn_kr = pris(neste trinn) − pris(forventet trinn)
besparelse_trinn_under_kr = pris(forventet trinn) − pris(trinnet under)
```

Prisene gjelder hele måneden uten pro rata. Ingen trinn over gir 0 i neste-trinn-kostnad; ingen trinn under gir 0 i mulig reduksjon.

### `minste_mulige_topp_3_kw`

```text
trinn_under_oppnaelig = minste_mulige_topp_3_kw ≤ terskel(trinnet under)
```

Den pågående timen holdes utenfor fordi den fortsatt kan påvirkes.

### Er trinnet under realistisk?

`trinn_under_realistisk` er sann når forrige måneds topp-3-snitt eller snittet av de tre laveste registrerte dagsmaksene er innenfor trinnet under. Uten historikk er svaret falskt. Dette er en historisk vurdering, ikke en garanti.

### `kostnad_denne_timen_kr`

```text
kostnad_denne_timen_kr = max(0, pris(forventet trinn) − pris(trinnet vakten forsvarer))
```

Dette er kostnadssensorens tilstand: beløpet timen er i ferd med å legge til månedens kapasitetsledd utover det måneden uansett ligger an til. Trinnet vakten forsvarer er det aktive månedsmålet, ellers standardmålet med forrige måneds gulv. En time som bare bekrefter det trinnet huset uansett lander på, koster derfor ingenting.

### Kostnaden og marginen sier ikke det samme, men de motsier hverandre ikke

Positiv eller manglende margin gir ingen ekstra timekostnad med gyldig tariff. Negativ margin kan forekomme uten ekstra kostnad, fordi dagstaket begrenser dagens andel før fakturert trinn øker.

### Uendelig øverste terskel

Øverste trinngrense lagres internt som `inf` og sendes som `null`. Egendefinerte trinn bruker `[[2, 155], [5, 250], [null, 415]]`. Manglende åpent topptrinn utløser repair.

### Ukjent nettselskap

Tom tabell gir ukjente kostnadsfelt og repair. Eksisterende DSO-nøkler må beholdes; de ligger i brukernes oppsett.

## Kuttkriteriet: flytter denne timen trinnet?

Standardkriteriet krever at tilgjengelig kutt fortsatt kan redusere tariffkostnaden. Et valgt månedsmål kan begrunne tidligere kutt for å begrense en ny dagsmaks.

Kortvarige topper dempes før tariffen vurderes:

```text
kortvarig_paaslag_kw = KORTVARIG_LAST_KW × remaining_h
varig_projeksjon_kw = max(actual_kwh_this_hour, projected_avg − kortvarig_paaslag_kw)
```

Med konstanten 1,5 kW er fradraget 1,5 kW ved timestart, 0,75 halvveis og 0 ved timeslutt. Allerede brukt energi er alltid gulvet.

### Avveiningen

Senere kutt gir mindre bidrag: 2 kW fra minutt 10 reduserer timegjennomsnittet med 1,67 kW; fra minutt 50 bare 0,33 kW. `mulig_besparelse_kr` beskriver kostnadsøkningen fra avsluttede dager, mens `unngaaelig_besparelse_kr` beskriver det tilgjengelig kutt fortsatt kan unngå. Samme trinn etter kutt gir ingen standardanbefaling.

For laster under 1,5 kW finnes også et signal fra minutt 10: målt snitt hittil må gi dyrere tariff, og tilgjengelig kutt må fortsatt senke tariffen. Med 5,2 kW forbruk og 0,3 kW kutt fra minutt 10 blir resultatet 4,95 kWh. Forutsetningen er at lasten ellers ville fortsatt.

## Risikoklassifisering

| Margin før kuttkriterium | Rå risiko |
| --- | --- |
| `margin > 2 × buffer` | `god_margin` |
| `buffer < margin ≤ 2 × buffer` | `naermer_seg_terskel` |
| `0 < margin ≤ buffer` | `like_under_terskel` |
| `margin ≤ 0` | `over_terskel` |

Bufferen er standard 1 kW. Uten oppfylt kuttkriterium begrenses høy rå risiko til `naermer_seg_terskel`. `like_under_terskel` oppstår normalt på vei ned gjennom hysterese.

## Hysterese

Oppgang er umiddelbar. Nedgang skjer ett trinn av gangen, med ny holdetid per trinn (standard fem minutter). Fra `over_terskel` til `god_margin` tar det dermed minst 15 minutter hvis rå risiko holder seg lav. Holdetiden måler hvor lenge rå risiko har ligget under nivået som gjelder. Spretter den mellom to lavere nivåer, løper tiden videre; nivået blir stående på det høyeste rå nivået som fortsatt dukker opp.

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

Bare gyldige målinger bidrar. Uten målte laster opprettes ikke sensoren. [Lastprofiler](lastprofiler.md) gir et separat energianslag.

## DST-håndtering

Klokketime identifiseres med time og UTC-offset; varighet regnes i faktisk tid. De to lokale 02-timene ved høstskiftet holdes adskilt. Dagsmaks og månedsskifte følger lokal kalender.
