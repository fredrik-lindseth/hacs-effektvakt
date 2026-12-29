# Sensorer

Entitetene deler én enhet. Navnene følger språket i Home Assistant, mens entitets-ID-ene er like på norsk og engelsk. Uten ferske målinger og en støttet tariff er rådene ukjente, og [feilsøkingen](feilsoking.md#alle-rådene-er-ukjente) sier hva du gjør. Regnestykkene står i [beregninger](beregninger.md).

## Oversikt

| Sensor                                       | Enhet  | State class |
| -------------------------------------------- | ------ | ----------- |
| `sensor.effektvakt_projisert_time_snitt`     | kW     | measurement |
| `sensor.effektvakt_margin_til_neste_trinn`   | kW     | measurement |
| `sensor.effektvakt_topp_3_snitt_denne_maned` | kW     | measurement |
| `sensor.effektvakt_risiko_niva`              | enum   | -           |
| `sensor.effektvakt_tilgjengelig_kutt`        | kW     | measurement |
| `sensor.effektvakt_estimert_kuttenergi_resten_av_timen` | kWh | - |
| `sensor.effektvakt_kostnad_neste_trinn`      | kr/mnd | measurement |
| `binary_sensor.effektvakt_kutt_ned_anbefalt` | on/off | -           |
| `switch.effektvakt_automatikk`               | on/off | -           |

Tilgjengelig kutt finnes bare når minst én last har effektsensor, og estimert kuttenergi bare når minst én last har profil.

## `sensor.effektvakt_projisert_time_snitt`

Timegjennomsnittet du ender på hvis effekten fortsetter som nå. Tidlig i timen er tallet mest framskrivning. Det oppdateres hvert 60. sekund ved lav risiko, hvert 30. like under terskelen og hvert 15. over.

## `sensor.effektvakt_margin_til_neste_trinn`

Hvor mye timesnittet tåler å stige: `time_tak_kw − projisert_time_snitt`. Er tallet negativt, ligger timen an til å passere taket. Det betyr ikke alltid dyrere nettleie, se [terskelmodellen](beregninger.md#terskelmodellen).

Marginen er også ukjent på øverste kapasitetstrinn, der det ikke finnes noe dyrere trinn. Da er `beregning_gyldig` sann.

[Strømkalkulator](https://github.com/fredrik-lindseth/Stromkalkulator) har en sensor med samme navn, «Margin til neste trinn» (`margin_neste_trinn`), men den er trinngrensen minus topp-3-snittet. Den sier hvor langt måneden er fra neste trinn, ikke hva denne timen tåler, så de to tallene er sjelden like.[^margin]

## `sensor.effektvakt_topp_3_snitt_denne_maned`

Summen av de inntil tre høyeste timegjennomsnittene fra ulike dager, alltid delt på tre. Dager som mangler, teller som null, så tallet er det laveste måneden kan ende på. Det nullstilles ved månedsskiftet.

Strømkalkulator deler på antall dager som finnes, og viser derfor et høyere tall de første to dagene: 7 kW på dag 1 er 2,33 her og 7 der. Trinnet måneden ligger an til, står i `trinn_na_kr` på kostnadssensoren.

| Attributt                 | Type  | Beskrivelse                                                             |
| ------------------------- | ----- | ----------------------------------------------------------------------- |
| `topp_3_dager`            | liste | De tre dagene snittet består av, `{dato, kw}`, høyest først             |
| `topp_3_inkluderer_i_dag` | bool  | Om dagens egen dagsmaks alt er en av de tre                             |
| `dag_som_ryker`           | dict  | Dagen en høyere dagsmaks i dag ville skjøvet ut, eller `null`           |

`dag_som_ryker` er `null` når dagens topp allerede teller med eller færre enn tre dager er registrert.

## `sensor.effektvakt_risiko_niva`

Nivået følger marginen og sikkerhetsmarginen fra oppsettet. Bruk kodene i venstre kolonne i automasjoner.

| Nivå                  | Vises som             | Betingelse                                        |
| --------------------- | --------------------- | ------------------------------------------------- |
| `god_margin`          | God margin            | Margin > 2 × sikkerhetsbuffer                     |
| `naermer_seg_terskel` | Nærmer seg terskelen  | Sikkerhetsbuffer < margin <= 2 × sikkerhetsbuffer |
| `like_under_terskel`  | Like under terskelen  | 0 < margin <= sikkerhetsbuffer                    |
| `over_terskel`        | Over terskelen        | Margin <= 0 (terskelen er overskredet)            |

De to høyeste nivåene krever i tillegg at et kutt fortsatt kan unngå dyrere nettleie eller beskytte et aktivt månedsmål, se [kuttkriteriet](beregninger.md#kuttkriteriet-flytter-denne-timen-trinnet). Derfor ser du `like_under_terskel` mest på vei ned. Risikoen stiger med en gang, men synker ett trinn om gangen med holdetid, som standard er fem minutter.

## `sensor.effektvakt_tilgjengelig_kutt`

Effekten du kan kutte nå, i kW: summen av målte laster som ligger strengt over sin egen terskel. `kuttet_naa_kw` er lasten Effektvakt alt har kuttet. Se [lastoppsett](laster.md).

### `kutt_kilder`

Én oppføring per konfigurert last, også når den ikke bidrar nå:

| Nøkkel         | Beskrivelse                                                                         |
| -------------- | ----------------------------------------------------------------------------------- |
| `entity_id`    | Effektsensoren lasten leses fra                                                     |
| `navn`         | Navnet du gav lasten, ellers sensorens `friendly_name`. `null` hvis ingen av delene  |
| `effekt_w`     | Effekten akkurat nå. `null` når sensoren er `unavailable`, `unknown` eller ulesbar   |
| `teller_med`   | Om lasten faktisk bidrar til tilstanden akkurat nå                                  |
| `terskel_w`    | Lastens egen terskel for «på». Standard 100 W                                       |
| `bryter`       | Bryteren som slår lasten av, eller `null` når lasten ikke har en kjent bryter        |
| `bryter_paa`   | Om bryteren står på. `null` uten bryter, og når bryteren ikke svarer                |
| `kuttet`       | Om lasten står kuttet av Effektvakt akkurat nå                                      |
| `kuttet_siden` | ISO 8601-tidspunktet kuttet begynte, eller `null`                                   |

`null` betyr ukjent, ikke null watt eller at bryteren er av.

## `sensor.effektvakt_kostnad_neste_trinn`

Hvor mye timen er i ferd med å legge til nettleien for måneden. Ligger timen an til å flytte deg fra trinnet til 325 kr til trinnet til 550 kr, viser sensoren 225.[^bkk] Bekrefter timen bare trinnet huset uansett lander på, er tallet 0. Enheten er `kr/mnd`, ikke en timepris.[^kr]

Tallet er forskjellen mellom trinnet måneden ligger an til og trinnet vakten forsvarer. Det siste er månedsmålet ditt, ellers det billigste trinnet måneden kan ende på, med forrige måneds topp-3 som gulv. Se [regnestykket](beregninger.md#kostnad-for-neste-trinn).

| Attributt                   | Enhet  | Beskrivelse                                                                             |
| --------------------------- | ------ | --------------------------------------------------------------------------------------- |
| `kostnad_neste_trinn_kr`    | kr/mnd | Hoppet fra trinnet måneden ligger an til, opp til neste. 0 på øverste trinn             |
| `trinn_na_kr`               | kr/mnd | Månedsprisen for trinnet måneden ligger an til, aldri under trinnet vakten forsvarer    |
| `trinn_na_ovre_grense_kw`   | kW     | Øvre terskel for det trinnet. `null` på øverste trinn, som ikke har noen øvre grense    |
| `trinn_neste_kr`            | kr/mnd | Månedsprisen for trinnet over. `null` når du alt er på øverste trinn                    |
| `besparelse_trinn_under_kr` | kr/mnd | Hva du sparer på å komme ned et trinn. 0 på laveste trinn                               |
| `trinn_under_terskel_kw`    | kW     | Terskelen til trinnet under. `null` på laveste trinn                                    |
| `trinn_under_oppnaelig`     | bool   | Om trinnet under fortsatt er innen rekkevidde denne måneden                             |
| `trinn_under_realistisk`    | bool   | Om trinnet under er noe boligen kunne siktet på i det hele tatt                          |
| `kostnad_denne_timen_kr`    | kr/mnd | Samme tall som tilstanden, beholdt som attributt for automasjoner som leser det         |
| `topp_3_projisert_kw`       | kW     | Topp-3-snittet med dagens projeksjon regnet inn, delt på tre                            |
| `minste_mulige_topp_3_kw`   | kW     | Nedre skranke: sum av inntil tre høyeste låste dagsmaks delt på 3                       |
| `kapasitetstrinn`           | liste  | Hele trinn-tabellen som `[kW, kr]`-par                                                  |

Hvert par i `kapasitetstrinn` er `[øvre_kW_grense, månedspris]`, med `null` som grense på øverste trinn.

## `binary_sensor.effektvakt_kutt_ned_anbefalt`

`on` når risikoen er på eller over nivået du har valgt, som standard `like_under_terskel`. `off` betyr ingen anbefaling, og `unknown` betyr at Effektvakt ikke vet. Velger du `naermer_seg_terskel`, kan du få kutt som ikke påvirker nettleien.

`automatikk_aktiv` viser om hovedbryteren er på. Anbefalingen kommer også når den er av.

## `switch.effektvakt_automatikk`

Hovedbryteren for automasjoner der den er valgt i `automatikk_switch`. Den er på som standard. Slår du den av, kommer det ingen nye kutt, og laster som er kuttet, kobles inn igjen innen ett minutt. Beregninger og varsler fortsetter. Se [blueprintene](blueprints.md#hovedbryteren).

## Felles attributter

| Attributt                     | Enhet    | Beskrivelse                                                       |
| ----------------------------- | -------- | ----------------------------------------------------------------- |
| `elapsed_minutes_in_hour`     | min      | Antall hele minutter passert i inneværende klokketime             |
| `minutter_igjen_av_timen`     | min      | Minutter igjen av klokketimen. Summerer alltid til 60 med raden over |
| `actual_kwh_this_hour`        | kWh      | Energi målt hittil denne timen (fra energy-sensor eller estimert) |
| `current_kw`                  | kW       | Øyeblikkelig effekt fra power-sensor                              |
| `maal_terskel_kw`             | kW       | Terskelen til det aktive månedsmålet, ellers det billigste oppnåelige trinnet, med forrige måneds topp-3 som gulv |
| `maal_trinn_kr`               | kr/mnd   | Månedsprisen for det trinnet                                      |
| `dagstak_kw`                  | kW       | Høyeste dagsmaks i dag, og hver dag etter, som holder måneden i det trinnet |
| `time_tak_kw`                 | kW       | `max(dagens_maks_kw, dagstak_kw)`: det marginen måles mot         |
| `dagens_maks_kw`              | kW       | Høyeste ferdige time i dag                                        |
| `topp_2_andre_dager_kw`       | kW       | Sum av de to høyeste dagsmaksene fra andre dager enn i dag        |
| `kutt_anbefalt_kw`            | kW       | Momentant kutt: `max(0, -margin) / gjenstående timer`                     |
| `kan_legge_paa_kw`            | kW       | `max(0, margin)`: hvor mye time-snittet tåler å stige             |
| `kan_legge_paa_resten_av_timen_kw` | kW  | Hvor mye last du kan slå på nå og la stå timen ut                 |
| `last_update`                 | ISO 8601 | Tidspunkt for siste coordinator-oppdatering; ikke bevis på fersk måling |
| `maalegrunnlag_gyldig`        | bool | Om effektsensoren har en gyldig, fersk verdi |
| `beregning_gyldig`            | bool | Om både målegrunnlag og støttet tariffgrunnlag finnes |
| `maalegrunnlag_problem`       | tekst | Årsak til at beregningen ikke kan gi råd, ellers `null`: `effekt_ukjent_eller_utdatert`, `maalehull_i_timen`, `kapasitetstrinn_mangler` eller `fastledd_utenfor_kildegrunnlag` |

`kan_legge_paa_kw` er hvor mye hele timegjennomsnittet tåler, mens `kan_legge_paa_resten_av_timen_kw` er lasten du kan slå på nå. Med ti minutter igjen og 1 kW margin er det siste tallet 6 kW. Uten terskel eller gyldig grunnlag er begge `null`.

En attributt leses for eksempel med `{{ state_attr('sensor.effektvakt_projisert_time_snitt', 'kutt_anbefalt_kw') }}`.

## Valgt månedsmål

Alle sensorene har `valgt_maal_kw` (terskel eller `null`), `maal_status` (`ikke_valgt`, `aktiv`, `tapt`, `ugyldig`) og `maal_kutt_anbefalt`, som sier om et kutt kan begrense en ny dagsmaks. De to siste er `null` uten gyldig grunnlag. Se [månedsmålet](sparepotensial.md#et-mål-for-måneden).

## Lastprofiler og estimert kuttenergi

`sensor.effektvakt_estimert_kuttenergi_resten_av_timen` anslår hvor mye energi et kutt kan ta ut av timen, innenfor tillatt kuttvarighet. Ikke bruk den som målt forbruk eller spart energi i Energy-dashbordet.[^anslag]

Hver profilert last får `lastprofil` i `kutt_kilder`:

| Felt | Grunnlag |
| --- | --- |
| `kilde` | Automatisk eller manuell profil |
| `datagrunnlag` | Forklaring på målt, antatt eller manglende grunnlag |
| `arbeidssyklus_pct` | Påandel i prosent |
| `aktiv_effekt_w` | Målt eller antatt effekt når aktiv |
| `dekning_pct` | Andel kjent tid i målevinduet, ikke bevis på fersk sensor |
| `hele_sykluser` | Antall hele observerte påperioder |
| `oppdatert` | Tidspunkt for profiloppdateringen |
| `periode_start`, `periode_slutt` | Målevinduet for automatisk profil |
| `estimert_kuttenergi_kwh` | Lastens estimerte bidrag til resten av timen |
| `forventet_drift_minutter` | Forventet drift innenfor vurdert tidsvindu |
| `stoette_antall` | Historiske sykluser som støtter restvarighetsanslaget |
| `maks_kutt_minutter` | Lastens konfigurerte grense for estimatet |

[Lastprofiler](lastprofiler.md) forklarer metoden og hvordan anslagene kan brukes i kuttvurderingen.

[^margin]: Etter høye topper på andre dager kan marginen her være negativ mens Strømkalkulator viser god avstand til neste trinn.

[^bkk]: BKKs priser fra 1. januar 2027, med mva. [BKKs prisliste](https://www.bkk.no/alt-om-nettleie/nettleiepriser/priser-privatkunder), kontrollert 29. desember 2026.

[^kr]: Prisen gjelder hele måneden og fordeles ikke på dagene. Sensoren har ingen `device_class`, fordi `monetary` krever en valutakode som enhet.

[^anslag]: Tallet er et anslag og ikke en teller, og sensoren har derfor verken `device_class` eller `state_class`.
