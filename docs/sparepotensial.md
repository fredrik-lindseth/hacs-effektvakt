# Sparepotensial

## Regnestykket fra BKK

Du sparer når månedens topp-3-snitt havner i et lavere trinn. Hos BKK koster trinnet fra 5 til 10 kW 415 kr per måned i 2026, og trinnet under koster 250 kr.

| Topp-3-snitt | Desember 2025 | Februar 2026 | Spart til sammen |
| --- | ---: | ---: | ---: |
| Målt | 5,823 kW | 5,702 kW | |
| 1 kW lavere | 4,823 kW | 4,702 kW | 330 kr |
| 600 W lavere | 5,223 kW | 5,102 kW | 0 kr |

Timesdataene er beskrevet i [fixtur-dokumentasjonen](../tests/fixtures/README.md).

## Hva kan det bli på et år?

Eksempelet er et tenkt hus hos BKK med fem måneder i 5–10 kW-trinnet og sju i 2–5 kW. Kapasitetsleddet er da `5 × 415 + 7 × 250 = 3 825 kr/år`.

| Måneder flyttet til billigere trinn | Spart per år | Andel av kapasitetsleddet |
| ---: | ---: | ---: |
| 2 | 330 kr | 8,6 % |
| 4 | 660 kr | 17,3 % |
| 5 | 825 kr | 21,6 % |

Bruker huset 16 000 kWh/år, halvparten i hver tariffperiode, blir kraft og nettleie omtrent 17 379 kr/år med Norgespris på 50 øre/kWh og BKKs 2026-energiledd: `8 000 + 8 000 × (0,4613 + 0,2329) + 3 825`. Leverandørens påslag og fastbeløp er ikke med, og forbruket må være innenfor Norgespris-taket hver måned. 330–660 kr er omtrent 1,9–3,8 % av dette.

Gang ikke én måneds sparing med tolv, med mindre alle månedene ellers ville vært i det dyre trinnet. Lager gjeninnkoblingen nye topper, kan sparingen bli null. [BKK-satser](https://www.bkk.no/en/grid-tariffs-for-private-customers).

Se også [elbil og solceller](faq.md#hva-med-elbil-lader), [tidsflytting](scenario-nattvask.md) og [prisordninger](scenario-norgespris.md).

## Et mål for måneden

Velg **Mål for månedens kapasitetstrinn** under **Konfigurer**, for eksempel 5 kW. Effektvakt forsvarer målet fra første dag. Det kan gi tidligere og flere kutt, også før timen gir dyrere nettleie. **Av** gir de vanlige rådene.

Har dagsmaksene alt gjort målet umulig, får det status `tapt`, og de vanlige rådene gjelder til neste måned. Mens målet er aktivt, regner kostnadssensoren kroner fra måltrinnet, og vakten prøver ikke å holde et billigere trinn enn det du har valgt. Status og anbefaling står i [sensorene](sensorer.md#valgt-månedsmål).

## Hva et lastkutt kan bidra med

Et kutt på 600 W gir 0,6 kWh mindre over en hel time, men bare 0,1 kWh på ti minutter. Hvor lenge lasten ellers ville stått på, avgjør altså mye. [Lastprofiler](lastprofiler.md) anslår det.

## Regneeksempel og simulert styring

Regnestykket øverst trekker fra i ettertid. `scripts/simuler_sparing.py` prøver i stedet å styre underveis, uten å kjenne framtiden. En tenkt last utsettes, og energien føres tilbake etterpå. Timesforbruket behandles som jevn effekt, og modellen regner ikke på temperatur.

Med 600 W og 1 kW ga modellen **ingen reduksjon i kapasitetsleddet**, verken med vanlig vurdering eller et mål på 5 kW, når utsatt energi ble ført tilbake straks med samme effekt. I noen måneder økte topp-3-snittet uten å endre trinnet. Når lasten tar igjen forbruket, betyr altså like mye som kuttet. Det fastslår ikke at styring i et ekte hus er uten nytte. Januar 2026 mangler 105 timer og er ikke med.

Kjør analysene fra repo-roten:

```bash
uv run --group unit python scripts/simuler_sparing.py
uv run --group unit python scripts/analyser_lastprofil.py profil.json --start 2026-01-01T00:00:00+01:00 --slutt 2026-01-08T00:00:00+01:00 --terskel-w 100
```

Skal du dokumentere sparing hos deg selv, trenger du målinger av kuttet, gjeninnkoblingen og forbruket etterpå. Se [eksempelrapporten](research/lastprofil-rapport.md).
