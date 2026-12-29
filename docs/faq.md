# Ofte stilte spørsmål

## Er det trygt å skru varmtvannstanken av og på automatisk?

Bare med koblingsutstyr som tåler effekten og tidsgrenser som passer berederen. [Lastvernet](blueprints.md#gjeninnkoblingsvern) sørger for gjeninnkobling og minste påtid, men måler ikke vanntemperaturen. Stopper Home Assistant under et kutt, står berederen av til Home Assistant er oppe igjen.

## Får jeg legionella av dette?

Effektvakt gir ingen hygienegaranti. Behold produsentens temperaturinnstillinger og hygienefunksjoner, og ikke senk dem på grunn av kuttene.

## Sliter elementet av at det slås av og på?

Minste påtid og hysterese begrenser rask av og på, men følg koblingsgrensene til apparatet.

## Sløser jeg strøm på å varme opp igjen?

Varmen må som regel tas igjen, og det kan lage en ny topp. Et lavere kapasitetstrinn kan derfor spare kroner uten å spare kWh. Se [simuleringen](sparepotensial.md#regneeksempel-og-simulert-styring).

## Hvor lenge kan tanken stå av før jeg merker det?

Det avhenger av tanken, temperaturen og hvor mye dere tapper. Kuttet slippes ved neste hele time, men et nytt kan komme etter minste påtid. Sett en kortere grense i blueprinten hvis dere merker det.

## Hvor mye sparer jeg egentlig på dette?

Hos BKK er ett trinn ned, fra 5–10 til 2–5 kW, verdt 225 kr per måned fra 1. januar 2027.[^trinn] Du sparer bare i måneder der det fakturerte trinnet faktisk blir lavere, så et høyt årsforbruk betyr ikke at det er mye å hente. Norgespris endrer ikke beløpet. [Årsregnestykket](sparepotensial.md#hva-kan-det-bli-på-et-år).

## Hvor mye effekt får jeg faktisk kuttet ved å slå av VVB?

Det effektsensoren viser mens elementet varmer. [Lastprofilen](lastprofiler.md) anslår hvor lenge det ellers ville fortsatt.

## Hva med elbil-lader?

En halvtime på 7,4 kW legger 3,7 kWh på timen. Flytt ladingen til timer med plass, og bruk laderens egen styring. Effektvakt planlegger ikke lading.

Flytter du 3 000 kWh fra BKKs dagtariff til natt og helg, sparer du omtrent 900 kr/år i energiledd med avgifter og mva.[^flytting] Se [tidsflytting](scenario-nattvask.md).

## Påvirker solceller dette?

Ja. Bruker du 6 kW mens solcellene gir 2 kW, henter du 4 kW fra nettet. Det hjelper bare når produksjonen kommer i topptimene, ikke mot vintertopper etter solnedgang.[^sol] Effektsensoren må måle [nettuttaket](input-sensorer.md#solceller).

## Hvilke laster bør jeg kutte, i prioritert rekkefølge?

Det som gir minst ulempe og er på når toppene kommer. Kutt aldri [noe som må stå på](laster.md), og ikke avbryt apparatprogrammer som ikke tåler det.

## Hvordan finne ut hva ditt eget hus drar

Mål det, for typeskiltet viser bare nominell effekt. Du kan også [analysere historikken](lastprofiler.md#kjør-analysen-selv).

[^trinn]: 550 − 325 kr, med mva. [BKKs prisliste](https://www.bkk.no/alt-om-nettleie/nettleiepriser/priser-privatkunder), kontrollert 29. desember 2026. Med prisene for 2026 var forskjellen 415 − 250 = 165 kr.

[^flytting]: `3 000 × (0,60 − 0,30) = 900 kr`, fra samme prisliste. Med 2026-satsene, 46,13 og 23,29 øre/kWh, ble det omtrent 685 kr.

[^sol]: Strøm du produserer og bruker selv, betaler du [ikke nettleie for](https://www.nve.no/reguleringsmyndigheten/kunde/stroemnettet/prosumenter-og-plusskunder/). Til gjengjeld mister du det du kunne fått for å selge den.
