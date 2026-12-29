# Begrensninger

## 60-sekunders tick i lav-risiko-modus

Rolig drift sjekkes hvert 60. sekund, høy risiko hvert 15.–30. sekund. En brå effektøkning nær timeskiftet kan oppdages for sent til å kutte.

## Et kutt uten effektmåling er et sjansespill

Nominell effekt sier ikke om lasten varmer nå eller hvor lenge den ellers ville fortsatt. Bruk [målt effekt](laster.md) for tilgjengelig kutt og [lastprofiler](lastprofiler.md) for et energianslag. Manuelle profiler uten wattmåling gir bare planleggingsanslag.

## Lastkutt virker ikke på kjøling

Et kutt senker temperaturen på termostaten, og under kjøling gir det mer forbruk. Effektvakt lar derfor en termostat som kjøler eller avfukter, være i fred. Står den i automatisk modus uten å melde hva den gjør, regnes den som oppvarming. Slå da av automasjonen mens du kjøler.

## En enhet som aldri svarer, blir ikke koblet inn før den svarer

Lastvernet styrer én last om gangen og venter høyst 30 sekunder på svar. Svarer en bryter eller termostat verken med suksess eller feil, går lastvernet videre til de andre lastene. Kommandoen avbrytes ikke, for enheten kan utføre den senere likevel, og den samme enheten får ingen ny kommando før den har svart. Svarer den aldri, tas lasten opp igjen neste gang Home Assistant starter.

## Den første måneden er vakten streng i starten

Standardmålet er billigste trinn måneden fortsatt kan ende på, med forrige måneds topp-3 som gulv. Den første måneden etter oppsett finnes ikke noe gulv, og de første dagene kan vakten da forsvare et trinn huset aldri lander på, for eksempel 0 til 2 kW. Et valgt [månedsmål](sparepotensial.md#et-mål-for-måneden) gir et relevant tak fra første dag. Gulvet er husets eget forbruk, ikke en prognose: var forrige måned uvanlig høy, sikter vakten de første dagene høyere enn nødvendig til en rolig dag viser at det går lavere.

## Topp-3-snittet viser noe annet enn Strømkalkulator tidlig i måneden

`sensor.effektvakt_topp_3_snitt_denne_maned` deler alltid på tre, så dager som ikke finnes ennå teller som null. Det er den laveste verdien måneden kan ende på. [Strømkalkulator](https://github.com/fredrik-lindseth/Stromkalkulator) deler på antall dager som finnes og viser et anslag. Dag 1 med 7 kW viser Effektvakt 2,33 kW og Strømkalkulator 7 kW. Fra den tredje dagen er tallene like. Trinnet måneden ligger an til, `trinn_na_kr` på kostnadssensoren, bruker forrige måneds gulv og havner i samme trinn som Strømkalkulator når huset bruker strøm som forrige måned.

## Målehull gir ukjente råd resten av timen

Mangler mer enn fem minutter av timen måling, for eksempel etter førstegangsoppsett midt i en time eller en lengre omstart, blir rådene ukjente til en energiavlesning har dekket hullet eller timen er over. Uten energimåler varer det ut timen. Se [målehull](beregninger.md#målehull-i-timen).

## Tariffene er de som var publisert da versjonen ble laget

Innebygde tariffer følger versjonen av [fri-nettleie](https://github.com/kraftsystemet/fri-nettleie) som repoet har hentet, og for noen få nettselskap deres egen prisliste eller NVEs tariffoversikt. En tariff som var publisert med senere startdato, slår inn av seg selv ved midnatt på datoen. Versjon 0.5.0 har 2027-tariffen for 43 av 71 nettselskap. For de andre fant vi ingen nye priser 29. desember 2026, og de beholder prisene de har til en ny versjon av Effektvakt. Klive har varslet høyere nettleie fra 1. januar 2027 uten å oppgi prisene, så kronebeløpene der blir feil fra den datoen. Egendefinerte trinn må du vedlikeholde selv. Se [tariffgrunnlaget](dso.md#tariffer-med-senere-startdato).

## HA-restart mister hysterese-pending-state

Risikonivået lagres, men nedtelling for ventende nedgang starter på nytt etter restart. Et høyt nivå kan derfor bli stående lenger. Lastvernets gjeninnkoblingsansvar lagres separat.

## Energy-sensor mangler: dårligere nøyaktighet tidlig i timen

Uten energimåler bygger timeregnskapet bare på effektintegrasjon. Projeksjonen er særlig følsom for kortvarige laster tidlig i timen. En [energimåler](input-sensorer.md#energy-sensor-anbefalt) korrigerer anslaget.

## Månedens dagsmaks før oppsettet kommer fra statistikken

Setter du opp Effektvakt midt i en måned, hentes de tidligere dagene fra [Home Assistants langtidsstatistikk](beregninger.md#dager-før-effektvakt-ble-satt-opp). Har sensoren ingen statistikk, starter måneden på null, og topp-3 blir for lav til den er over.

## Lastprofil er et anslag for planlegging

Profilen bruker siste uke eller manuelle antakelser. Tilstandsdekning beviser ikke ferske eller korrekte sensorer. Den kan valgfritt brukes i kuttvurderingen for målte aktive laster, men velger ikke enkeltlaster eller planlegger gjenoppvarming. Se [metodikken](lastprofiler.md).
