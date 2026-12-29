# Oppsett

[Installer Effektvakt](../README.md#installasjon), og åpne **Settings → Devices & Services → Add Integration → Effektvakt**.

## Steg 1: Nettselskap

Velg nettselskapet ditt, eller **Egendefinert** for å skrive inn [egne kapasitetstrinn](dso.md#egendefinert-dso). Sør Aurdal Energi og Tinfos er sperret, fordi avregningsmetoden deres er en annen eller ikke bekreftet.

## Steg 2: Sensorer

| Sensor | Krav |
| --- | --- |
| Effekt | Påkrevd: målt øyeblikkseffekt i W eller kW. |
| Energi | Anbefalt: kumulativ Wh/kWh-teller med `total_increasing`. |

Tyder navnet på en topp- eller snittsensor, må du bekrefte valget. Har du solceller, les [sensorkravene](input-sensorer.md#solceller) først.

## Bytte nettselskap eller sensor

Åpne menyen med tre prikker på Effektvakt-oppsettet og velg **Reconfigure**. Der bytter du nettselskap, effektsensor og energisensor, og retter egne kapasitetstrinn. Månedens dagsmaks, laster og innstillinger følger med.

Er sensoren til en ny strømmåler, begynner timen du står i, fra den nye måleren. Månedsmålet må velges på nytt hvis det nye nettselskapet ikke har samme trinn. Da får du en melding i Reparasjoner.

## Innstillingene: Configure

Under **Konfigurer** endrer du innstillinger, laster og månedsmål. Alt lagres med en gang.

| Innstilling | Standard | Virkning |
| --- | --- | --- |
| Sikkerhetsmargin (kW) | 1 kW | Hvor nær terskelen timen kan komme før du får forvarsel. |
| Kutt fra og med dette nivået | Like under terskelen | Laveste risiko som gir kuttanbefaling. |
| Holdetid på risiko-sensor ved nedgang (min) | 5 minutter | Ventetid per trinn ned i risiko. Oppgang er umiddelbar. |

Se an noen dager med standardverdiene før du endrer dem. En større margin gir ikke høy risiko alene, for timen må også [kunne gjøre nettleien dyrere](beregninger.md#kuttkriteriet-flytter-denne-timen-trinnet).

## Kuttbare laster

Velg **Legg til en kuttbar last** for hver last. Selve kuttet krever i tillegg en automasjon fra en [blueprint](blueprints.md). Feltene er forklart i [Kuttbare laster](laster.md).

## Mål for måneden

**Mål for månedens kapasitetstrinn** er valgfritt og står på **Av**. Et mål kan gi tidligere og flere kutt. [Slik virker månedsmålet](sparepotensial.md#et-mål-for-måneden).

## Lastprofil per last

En profil anslår hvor mye et kutt gir resten av timen. Også den er valgfri. Se [lastprofiler](lastprofiler.md#profiler-inne-i-home-assistant).
