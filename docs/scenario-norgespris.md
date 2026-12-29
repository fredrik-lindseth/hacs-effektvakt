# Uten Norgespris – eller med høyere Norgespris

Ved 16 000 kWh i året betyr 10 øre høyere Norgespris **1 600 kr mer i året**. Uten Norgespris avhenger forskjellen av prisene akkurat når strømmen brukes, etter strømstøtte.

## Samme forbruk, ulike priser

Eksempelet er tenkt: spotavtale, 25 % mva og under 5 000 kWh hver måned, med samme forbruk til samme klokkeslett. Tabellen viser bare kraftkostnaden. Nettleie, elavgift, Enovaavgift og leverandørens påslag og fastbeløp er utelatt på begge sider, og tallene er ikke sparing fra Effektvakt.

Norgespris er 50 øre/kWh inkludert mva ut 2026. Uten Norgespris dekker strømstøtten i 2026 90 % av timeprisen over 77 øre uten mva, tilsvarende 96,25 øre med mva. Ordningene kombineres ikke. [NVE om strømstøtte](https://www.nve.no/reguleringsmyndigheten/kunde/stroem/dette-er-stroemstoetteordningen/), [Regjeringen om Norgespris og forbrukstak](https://www.regjeringen.no/no/tema/energi/strom/sporsmal-og-svar-om-norgespris/id3089310/).

Hver rad antar samme spotpris i **alle timer**, ikke et årsgjennomsnitt. Alle priser er med mva. Positiv forskjell betyr at spot er dyrere enn Norgespris på 50 øre.

| Spotpris (øre/kWh) | Etter støtte (øre/kWh) | Kraft per år (kr) | Forskjell fra Norgespris 50 øre (kr/år) |
| ---: | ---: | ---: | ---: |
| 30 | 30 | 4 800 | −3 200 |
| 50 | 50 | 8 000 | 0 |
| 75 | 75 | 12 000 | +4 000 |
| 100 | 96,625 | 15 460 | +7 460 |
| 150 | 101,625 | 16 260 | +8 260 |
| 200 | 106,625 | 17 060 | +9 060 |

Med spotpris `P` i øre inkludert mva betaler du `P − 0,90 × maks(0, P − 96,25)` for hver time. Støtten må regnes time for time: Går halve forbruket til 50 øre og halve til 150 øre, blir årskostnaden **12 130 kr**. Gjennomsnittsprisen på 100 øre ville feilaktig gitt 15 460 kr.

## Hvis Norgespris blir dyrere

| Norgespris med mva | Kraft per år | Mer enn ved 50 øre |
| ---: | ---: | ---: |
| 50 øre/kWh | 8 000 kr | 0 kr |
| 60 øre/kWh | 9 600 kr | 1 600 kr |
| 70 øre/kWh | 11 200 kr | 3 200 kr |

60 og 70 øre er tenkte priser, ikke en prognose. Regjeringen oppgir at prisen skal justeres fra 2027. [Offisiell prisperiode](https://www.regjeringen.no/no/tema/energi/strom/sporsmal-og-svar-om-norgespris/id3089310/).

## Hva kan Effektvakt påvirke?

Et lavere kapasitetstrinn gir samme kronebeløp med begge ordningene. Høyere Norgespris gjør hver sparte kWh mer verdt, men oppvarming som bare utsettes, er ikke spart. Innenfor forbrukstaket er kraftprisen med Norgespris lik hele døgnet, så å flytte forbruk påvirker bare nettleien.

Effektvakt styrer ikke etter spotpris, og [Strømkalkulator](https://github.com/fredrik-lindseth/Stromkalkulator) tar seg av avregning og støtte. Hva et lavere trinn er verdt, står i [sparepotensialet](sparepotensial.md).
