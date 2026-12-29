# Hva sparer du på å flytte vask og oppvask?

Omtrent 115 kr i året hos BKK, hvis du flytter all vask og oppvask i eksemplet under fra hverdag dagtid til lavpristid. Helg på dagtid gir samme gevinst som natt.

## Regnestykket

Fra 1. januar 2027 er BKKs satser 60 øre/kWh på dagtid og 30 øre/kWh natt/helg, inkludert avgifter og mva. Lavpristiden er hverdager 20–08, hele helgen og helligdager.[^bkk]

Forbruket under er valgte eksempelverdier, ikke målinger eller typiske tall:

| Maskin | Energi per vask | Vasker per uke | kWh per år | Mulig reduksjon i energiledd |
| --- | ---: | ---: | ---: | ---: |
| Vaskemaskin | 0,6 kWh | 4 | 124,8 | 37,44 kr |
| Oppvaskmaskin | 1,0 kWh | 5 | 260,0 | 78,00 kr |
| Sum | | | 384,8 | 115,44 kr |

```text
(0,6 × 4 + 1,0 × 5) × 52 uker × 0,30 kr/kWh = 115,44 kr/år
```

Med prisene for 2026 var svaret 87,89 kr.[^satser2026] Går halvparten av vasken alt i lavpristiden, er det rundt 58 kr/år igjen å hente. Bruk målt energi for dine egne programmer. Krysser et program klokken 20, sparer du bare på den delen som havner etter.

## Hva kommer i tillegg?

Med Norgespris er kraftprisen lik hele døgnet for forbruk som omfattes av ordningen, så gevinsten er bare nettleien.[^norgespris] Med spotavtale kan prisen gi ekstra gevinst eller tap. Sammenlign da prisen etter strømstøtte, ikke rå spotpris.[^stotte]

Går begge maskinene samtidig med annet nattforbruk, kan de lage en ny topp og et høyere kapasitetsledd. Ett høyere BKK-trinn i én måned, fra 325 til 550 kr, koster 225 kr. Det er mer enn hele årsgevinsten over.

Har du solceller, kan dagtid være bedre, fordi egen strøm erstatter både kjøpt strøm og nettleie. Trekk fra eksportinntekten du gir avkall på før du sammenligner.[^sol]

## Velg lavpristid når du er hjemme og våken

DSB anbefaler at vaskemaskin og oppvaskmaskin brukes mens du er hjemme og våken.[^dsb] Lavpristiden begynner alt klokken 20 på hverdager og varer hele helgen, så du trenger ikke kjøre dem mens du sover.

Effektvakt viser om timen har plass, men starter ikke maskinene for deg.

[^bkk]: [BKKs prisliste](https://www.bkk.no/alt-om-nettleie/nettleiepriser/priser-privatkunder), kontrollert 29. desember 2026. BKK skriver mer om [de nye klokkeslettene](https://www.bkk.no/nyheter/bkk-gjor-natten-lengre-halv-pris-pa-nettleien-fra-20-08).

[^satser2026]: `384,8 × (0,4613 − 0,2329)`. Dagtariffen var da 46,13 øre/kWh og gjaldt 06–22 på hverdager, og lavpristiden kostet 23,29 øre/kWh. Tallene står på samme prisliste.

[^norgespris]: Opptil 5 000 kWh per måned for husholdninger. [NVE om Norgespris](https://www.nve.no/reguleringsmyndigheten/kunde/stroem/dette-er-norgespris/).

[^stotte]: [NVE om strømstøtte](https://www.nve.no/reguleringsmyndigheten/kunde/stroem/dette-er-stroemstoetteordningen/). Terskelen for 2027 er forklart i [prisordningene](scenario-norgespris.md#samme-forbruk-ulike-priser).

[^sol]: Du betaler ikke nettleie for strøm du produserer og bruker selv. [NVE om prosumenter og plusskunder](https://www.nve.no/reguleringsmyndigheten/kunde/stroemnettet/prosumenter-og-plusskunder/).

[^dsb]: [DSB: trygg og smart strømstyring](https://www.dsb.no/sikkerhverdag/strom/trygg-og-smart-stromstyring/).
