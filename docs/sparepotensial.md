# Sparepotensial

## Regnestykket fra BKK

Du sparer når månedens topp-3-snitt havner i et lavere trinn. Hos BKK koster trinnet fra 5 til 10 kW 550 kr per måned med mva fra 1. januar 2027, og trinnet under koster 325 kr. Forskjellen er 225 kr.

Toppene under er målt i 2025 og 2026. Kronene viser hva de samme toppene betyr med de nye prisene.

| Topp-3-snitt | Desember 2025 | Februar 2026 | Spart til sammen |
| --- | ---: | ---: | ---: |
| Målt | 5,823 kW | 5,702 kW | |
| 1 kW lavere | 4,823 kW | 4,702 kW | 450 kr |
| 600 W lavere | 5,223 kW | 5,102 kW | 0 kr |

Timesdataene er beskrevet i [fixtur-dokumentasjonen](../tests/fixtures/README.md).

## Hva kan det bli på et år?

Eksempelet er et tenkt hus hos BKK med fem måneder i 5–10 kW-trinnet og sju i 2–5 kW. Kapasitetsleddet er da `5 × 550 + 7 × 325 = 5 025 kr/år`.

| Måneder flyttet til billigere trinn | Spart per år | Andel av kapasitetsleddet |
| ---: | ---: | ---: |
| 2 | 450 kr | 9,0 % |
| 4 | 900 kr | 17,9 % |
| 5 | 1 125 kr | 22,4 % |

Bruker huset 16 000 kWh/år, halvparten i hver tariffperiode, blir kraft og nettleie 21 225 kr/år: `16 000 × 0,5625 + 8 000 × (0,60 + 0,30) + 5 025`. Det er Norgespris på 56,25 øre/kWh og BKKs energiledd på 60 og 30 øre/kWh, alt med avgifter og mva. Leverandørens påslag og fastbeløp er ikke med, og forbruket må være innenfor Norgespris-taket hver måned. 450–900 kr er omtrent 2,1–4,2 % av dette.

Gang ikke én måneds sparing med tolv, med mindre alle månedene ellers ville vært i det dyre trinnet. Lager gjeninnkoblingen nye topper, kan sparingen bli null. [BKKs priser](https://www.bkk.no/alt-om-nettleie/nettleiepriser/priser-privatkunder).

Se også [elbil og solceller](faq.md#hva-med-elbil-lader), [tidsflytting](scenario-nattvask.md) og [prisordninger](scenario-norgespris.md).

## Et mål for måneden

Velg **Mål for månedens kapasitetstrinn** under **Konfigurer**, for eksempel 5 kW. Effektvakt forsvarer målet fra første dag. Det kan gi tidligere og flere kutt, også før timen gir dyrere nettleie. **Av** gir de vanlige rådene.

Har dagsmaksene alt gjort målet umulig, får det status `tapt`, og de vanlige rådene gjelder til neste måned. Mens målet er aktivt, regner kostnadssensoren kroner fra måltrinnet, og vakten prøver ikke å holde et billigere trinn enn det du har valgt. Status og anbefaling står i [sensorene](sensorer.md#valgt-månedsmål).

## Hva et lastkutt kan bidra med

Et kutt på 600 W gir 0,6 kWh mindre over en hel time, men bare 0,1 kWh på ti minutter. Hvor lenge lasten ellers ville stått på, avgjør altså mye. [Lastprofiler](lastprofiler.md) anslår det.

## Regneeksempel og simulert styring

Regnestykket øverst trekker fra i ettertid. `scripts/simuler_sparing.py` prøver i stedet å styre underveis, uten å kjenne framtiden. En tenkt last utsettes, og energien føres tilbake etterpå. Timesforbruket behandles som jevn effekt, og modellen regner ikke på temperatur.

Med 600 W og 1 kW ga modellen **ingen reduksjon i kapasitetsleddet**, verken med vanlig vurdering eller et mål på 5 kW, når utsatt energi ble ført tilbake straks med samme effekt. I noen måneder økte topp-3-snittet uten å endre trinnet. Når lasten tar igjen forbruket, betyr altså like mye som kuttet. Det fastslår ikke at styring i et ekte hus er uten nytte. Januar 2026 mangler 105 timer og er ikke med.

Simuleringen kjøres fra repo-roten:

```bash
uv run --group unit python scripts/simuler_sparing.py
```

Skal du dokumentere sparing hos deg selv, trenger du målinger av kuttet, gjeninnkoblingen og forbruket etterpå. Se [eksempelrapporten](research/lastprofil-rapport.md).
