# Uten Norgespris – eller med høyere Norgespris

Ved 16 000 kWh i året betyr 10 øre høyere Norgespris **1 600 kr mer i året**. Uten Norgespris avhenger forskjellen av prisene akkurat når strømmen brukes, etter strømstøtte.

## Samme forbruk, ulike priser

Eksempelet er tenkt: spotavtale, 25 % mva og under 5 000 kWh hver måned,[^tak] med samme forbruk til samme klokkeslett. Tabellen viser bare kraftkostnaden. Nettleie, elavgift, Enovaavgift og leverandørens påslag og fastbeløp er utelatt på begge sider, og tallene er ikke sparing fra Effektvakt.

Fra 1. januar 2027 er Norgespris 45 øre/kWh uten mva, altså 56,25 øre med mva.[^norgespris] Uten Norgespris dekker strømstøtten 90 % av timeprisen over 79 øre uten mva, altså 98,75 øre med mva.[^stotte] Du kan ikke ha begge ordningene samtidig.[^begge]

Hver rad antar samme spotpris i **alle timer**, ikke et årsgjennomsnitt. Alle priser er med mva. Positiv forskjell betyr at spot er dyrere enn Norgespris.

| Spotpris (øre/kWh) | Etter støtte (øre/kWh) | Kraft per år (kr) | Forskjell fra Norgespris (kr/år) |
| ---: | ---: | ---: | ---: |
| 30 | 30 | 4 800 | −4 200 |
| 50 | 50 | 8 000 | −1 000 |
| 75 | 75 | 12 000 | +3 000 |
| 100 | 98,875 | 15 820 | +6 820 |
| 150 | 103,875 | 16 620 | +7 620 |
| 200 | 108,875 | 17 420 | +8 420 |

I 2026 var både Norgespris og terskelen for støtte lavere.[^regler2026]

Med spotpris `P` i øre inkludert mva betaler du `P − 0,90 × maks(0, P − 98,75)` for hver time. Støtten må regnes time for time: Går halve forbruket til 50 øre og halve til 150 øre, blir årskostnaden **12 310 kr**.[^halvt] Gjennomsnittsprisen på 100 øre ville feilaktig gitt 15 820 kr.

## Hvis Norgespris blir dyrere

Norgespris var 50 øre/kWh med mva i 2026.[^pris2026] Økningen til 56,25 øre er 1 000 kr mer i året ved 16 000 kWh. Blir den enda dyrere, ser det slik ut:

| Norgespris med mva | Kraft per år | Mer enn i 2027 |
| ---: | ---: | ---: |
| 56,25 øre/kWh | 9 000 kr | 0 kr |
| 66,25 øre/kWh | 10 600 kr | 1 600 kr |
| 76,25 øre/kWh | 12 200 kr | 3 200 kr |

De to siste er tenkte priser, ikke en prognose.

## Hva kan Effektvakt påvirke?

Et lavere kapasitetstrinn gir samme kronebeløp med begge ordningene. Høyere Norgespris gjør hver sparte kWh mer verdt, men oppvarming som bare utsettes, er ikke spart. Innenfor forbrukstaket er kraftprisen med Norgespris lik hele døgnet, så å flytte forbruk påvirker bare nettleien.

Effektvakt styrer ikke etter spotpris, og [Strømkalkulator](https://github.com/fredrik-lindseth/Stromkalkulator) tar seg av avregning og støtte. Hva et lavere trinn er verdt, står i [sparepotensialet](sparepotensial.md).

[^tak]: Begge ordningene gjelder de første 5 000 kWh per måned for husholdninger: [Norgespris-forskriften](https://lovdata.no/dokument/SF/forskrift/2025-09-08-1790/KAPITTEL_3), § 13, og [forskriften om strømstøtte for 2027](https://lovdata.no/dokument/LTI/forskrift/2026-12-15-2909), § 5. For fritidsboliger er taket i Norgespris 1 000 kWh.

[^norgespris]: [Forskriften for 2027](https://lovdata.no/dokument/LTI/forskrift/2026-12-15-2868), § 10. [NVE](https://www.nve.no/reguleringsmyndigheten/kunde/stroem/dette-er-norgespris/) oppgir også 56,25 øre med mva.

[^stotte]: [Forskriften for 2027](https://lovdata.no/dokument/LTI/forskrift/2026-12-15-2909), § 5. [NVEs side om strømstøtte](https://www.nve.no/reguleringsmyndigheten/kunde/stroem/dette-er-stroemstoetteordningen/) viste fortsatt terskelen for 2026, 77 øre, da den ble kontrollert 29. desember 2026.

[^begge]: [NVE om Norgespris](https://www.nve.no/reguleringsmyndigheten/kunde/stroem/dette-er-norgespris/).

[^halvt]: `8 000 × 0,50 + 8 000 × 1,03875 = 12 310 kr`.

[^regler2026]: Norgespris var 50 øre med mva og terskelen 77 øre uten mva, altså 96,25 øre med. Med de reglene ble kraften 15 460 kr ved 100 øre spot, 16 260 kr ved 150 øre og 17 060 kr ved 200 øre, mot 8 000 kr med Norgespris. Halvt om halvt på 50 og 150 øre ble 12 130 kr.

[^pris2026]: 40 øre uten mva fra 1. oktober 2025 og ut 2026. [Regjeringen om Norgespris](https://www.regjeringen.no/no/tema/energi/strom/sporsmal-og-svar-om-norgespris/id3089310/).
