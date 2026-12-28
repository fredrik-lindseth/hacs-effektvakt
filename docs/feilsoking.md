# Feilsøking

Problemer med kortet står i [kortveiledningen](dashboard-kort.md#feilsøking). Oppfører noe seg annerledes enn ventet uten å være feil, se [begrensningene](begrensninger.md).

## Alle rådene er ukjente

Åpne `sensor.effektvakt_projisert_time_snitt` under **Developer tools → States**, og les attributtet `maalegrunnlag_problem`.

| Verdi | Betydning | Gjør dette |
| --- | --- | --- |
| `effekt_ukjent_eller_utdatert` | Effektsensoren mangler, viser ikke et gyldig tall i W eller kW, viser over 100 kW eller har ikke rapportert på to minutter. | Sjekk at sensoren finnes og oppdateres. Er den [omdøpt eller borte](#sensoren-er-omdøpt-eller-borte), må den tilbake. |
| `maalehull_i_timen` | Mer enn fem minutter av timen mangler måling. | Vent til neste hele time. Med energimåler kan rådene komme tilbake før. Skjer det ofte, faller effektsensoren ut. |
| `kapasitetstrinn_mangler` | Nettselskapet finnes ikke i tabellen lenger, eller bruker en tariffmetode Effektvakt ikke støtter. | Les meldingen under **Settings → System → Repairs**. |
| `fastledd_utenfor_kildegrunnlag` | Snittet er høyere enn prislisten til nettselskapet dekker. | Sjekk at effektsensoren viser riktig enhet. Stemmer forbruket, finnes det ingen kjent pris å regne med. Se [øvre kildegrense](dso.md#øvre-kildegrense). |

Er sensorene ukjente uten at attributtet har en verdi, har beregningen stoppet. Se etter `effektvakt` i loggen, og last inn oppsettet på nytt.

## Rådene er ukjente etter omstart

Var Home Assistant nede i mer enn fem minutter, vet ikke Effektvakt hva du brukte imens. Uten energimåler er rådene ukjente resten av timen. Med energimåler kommer de tilbake når måleren har meldt en ny stand. Det samme gjelder når du setter opp Effektvakt midt i en time. Se [målehull](beregninger.md#målehull-i-timen).

## Sensoren er omdøpt eller borte

Effektvakt følger entitets-ID-en. Endres den på effekt- eller energisensoren, får ikke Effektvakt lenger målingene. Etter fem minutter kommer det en melding under **Settings → System → Repairs**. Gi sensoren tilbake den gamle ID-en under **Settings → Devices & Services → Entities**. Da beholder du dagsmaksene for måneden. Det andre valget er å slette oppsettet og legge det inn på nytt med den nye sensoren, men da starter måneden på nytt i Effektvakt.

Dette kan skje når en annen integrasjon må settes opp på nytt. Tibber-oppsett fra før Home Assistant 2026.1 som aldri er logget inn på nytt, [må slettes og legges til igjen](https://github.com/home-assistant/core/pull/199015) fra 2027.1. Sjekk ID-ene etterpå.

Sensoren til en kuttbar last bytter du under **Konfigurer → Endre eller fjern en kuttbar last**.

## Beløpene stemmer ikke med nettselskapet

- Beløpene gjelder bare kapasitetsleddet, ikke energiledd, avgifter eller strøm.
- Sammenlign attributtet `kapasitetstrinn` på `sensor.effektvakt_kostnad_neste_trinn` med prislisten. Er prisene gamle, oppdater Effektvakt. Nye tariffer følger med [nye versjoner](dso.md#tariffer-med-senere-startdato).
- Sjekk at riktig nettselskap er valgt. Fritidsboliger kan ha en annen tariff enn husholdninger.
- Ble Effektvakt satt opp midt i måneden, mangler toppene fra før det i topp-3-snittet.

## Kutt anbefales, men ingenting slår seg av

Effektvakt gir råd. Selve kuttet gjøres av en automasjon fra en [blueprint](blueprints.md), og «Kun varsel» slår ikke av noe. Sjekk dette:

- Automasjonen er på og bruker riktig bryter eller termostat.
- `switch.effektvakt_automatikk` er på, hvis den er valgt i automasjonen.
- Lasten sto på da kuttet ble anbefalt. En termostat må stå høyere enn `min_temp`.
- Lasten har stått på lenge nok siden forrige kutt. Standard er fem minutter.
- Ingen annen automasjon har alt kuttet den samme lasten. Da står det en feil i sporingen av automasjonen (**Traces**).

«Prioritert lastkutt» følger risikosensoren, ikke anbefalingen, og kutter den andre lasten først når risikoen er over terskelen.

## Last ned diagnostikk

Åpne **Settings → Devices & Services → Effektvakt**, og velg **Download diagnostics** i menyen med tre prikker. Entitets-ID-er og navn er byttet ut, så filen kan legges ved en [feilrapport](https://github.com/fredrik-lindseth/hacs-effektvakt/issues) som den er.
