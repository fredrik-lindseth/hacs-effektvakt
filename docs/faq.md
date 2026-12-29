# Ofte stilte spørsmål

## Er det trygt å skru varmtvannstanken av og på automatisk?

Bare med koblingsutstyr som tåler effekten og tidsgrenser som passer berederen. [Lastvernet](blueprints.md#gjeninnkoblingsvern) sørger for gjeninnkobling og minste påtid, men måler ikke vanntemperaturen. Stopper Home Assistant under et kutt, står berederen av til Home Assistant er oppe igjen.

## Får jeg legionella av dette?

Effektvakt gir ingen hygienegaranti. Behold produsentens temperaturinnstillinger og hygienefunksjoner, og ikke senk dem på grunn av kuttene.

## Sliter elementet av at det slås av og på?

Minste påtid og hysterese begrenser rask av og på. Effektvakt kjenner ikke levetiden til komponentene, så følg koblingsgrensene til apparatet.

## Sløser jeg strøm på å varme opp igjen?

Varmen må som regel tas igjen, og det kan lage en ny topp. Et lavere kapasitetstrinn kan derfor spare kroner uten å spare kWh. Se [simuleringen](sparepotensial.md#regneeksempel-og-simulert-styring).

## Hvor lenge kan tanken stå av før jeg merker det?

Det avhenger av tanken, temperaturen og hvor mye dere tapper. Kuttet slippes ved neste hele time, men et nytt kan komme etter minste påtid. Sett en kortere grense i blueprinten hvis dere merker det.

## Hvor mye sparer jeg egentlig på dette?

Hos BKK er ett trinn ned, fra 5–10 til 2–5 kW, verdt 165 kr per måned med 2026-prisene. Du sparer bare i måneder der det fakturerte trinnet faktisk blir lavere, så et høyt årsforbruk betyr ikke at det er mye å hente. Norgespris endrer ikke beløpet. Se [årsregnestykket](sparepotensial.md#hva-kan-det-bli-på-et-år).

## Hvor mye effekt får jeg faktisk kuttet ved å slå av VVB?

Det effektsensoren viser mens elementet varmer. [Lastprofilen](lastprofiler.md) anslår hvor lenge det ellers ville fortsatt.

## Hva med elbil-lader?

En halvtime på 7,4 kW legger 3,7 kWh på timen. Flytt ladingen til timer med plass, og bruk laderens egen styring. Effektvakt planlegger ikke lading.

Flytter du 3 000 kWh fra BKKs dagtariff til natt og helg, sparer du omtrent 685 kr/år i energiledd med 2026-satser. Se [tidsflytting](scenario-nattvask.md).

## Påvirker solceller dette?

Ja. Bruker du 6 kW mens solcellene gir 2 kW, henter du 4 kW fra nettet. Kapasitetstrinnet blir bare lavere hvis produksjonen kommer i topptimene, så sommersol hjelper ikke mot vintertopper etter solnedgang. Effektsensoren må måle [nettuttaket](input-sensorer.md#solceller).

## Hvilke laster bør jeg kutte, i prioritert rekkefølge?

Begynn med det som gir minst ulempe og som er på når toppene kommer. Kutt aldri [noe som må stå på](laster.md), og ikke avbryt apparatprogrammer som ikke tåler det.

## Hvordan finne ut hva ditt eget hus drar

Mål det. Typeskiltet viser nominell effekt, ikke hva lasten faktisk trekker over tid. Du kan [analysere din egen historikk](lastprofiler.md#eksporter-historikken-fra-home-assistant).
