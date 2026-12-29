# Input-sensorer

| Sensor | Krav | Grunnlag |
| --- | --- | --- |
| Effekt, W/kW | Påkrevd | AMS/HAN eller annen målt øyeblikkseffekt |
| Energi, Wh/kWh | Anbefalt | Kumulativ teller med `total_increasing` |
| Effekt per last | Valgfri | Faktisk forbruk i lasten |
| Aktuator per last | Valgfri | Samme switch eller climate-entitet som styringen bruker |

## Power-sensor (påkrevd)

Velg øyeblikkseffekt i `W` eller `kW`, helst rapportert hvert 2.–10. sekund. Den kan komme fra Tibber Pulse, Pow-U, ESPHome eller HAN/MQTT.

Rådene blir ukjente når sensoren er `unknown` eller `unavailable`, viser et ugyldig tall eller mer enn 100 kW, eller ikke har rapportert på 120 sekunder. En verdi som står stille, er fortsatt fersk så lenge sensoren rapporterer.[^fersk] Står rådene som ukjente, sier [feilsøkingen](feilsoking.md#alle-rådene-er-ukjente) hva du gjør.

### Unngå peak-sensorer

Maks- og snittsensorer viser ikke øyeblikkseffekt og gir feil råd. Oppsettet advarer når navnet inneholder peak, max eller average, og ber deg bekrefte.

## Energy-sensor (anbefalt)

Velg en kumulativ `Wh`- eller `kWh`-teller med `state_class: total_increasing`, for eksempel målerens importenergi (OBIS 1.8.0).

### Hvorfor energy-sensor gir bedre projeksjon

Uten energimåler må Effektvakt anslå timens forbruk fra effekten. Energimåleren retter anslaget, fyller hull i målingen og kan korrigere forrige time etter timeskiftet. Se [timeregnskapet](beregninger.md#actual_kwh_this_hour).

## Sensorer for kuttbare laster (valgfrie)

Bruk én effektsensor per fysisk last. Terskler, aktuator og eksempler står i [Kuttbare laster](laster.md).

## Validering ved oppsett

Sensoren må finnes og ha riktig enhet for at oppsettet skal kunne lagres. Verdien kontrolleres ikke, så du kan velge en sensor som er `unknown` eller `unavailable`. Rådene er ukjente til den viser et tall.

## Når en sensor forsvinner

Slettes effekt- eller energisensoren, eller får den en ny entitets-ID, kommer det en melding i Reparasjoner etter fem minutter. Den sier hva du kan gjøre, og forsvinner når sensoren er tilbake. En sensor som finnes, men er `unavailable` eller `unknown`, gir ingen melding.

## Solceller

Effektsensoren skal vise uttak fra nettet etter egenproduksjon, ikke husets bruttoforbruk. Er produksjonen allerede med i nettmålingen, skal den ikke trekkes fra igjen.

Bruk en egen teller for importert energi. En nettoteller som synker ved eksport, passer ikke som `total_increasing`. Hva solceller betyr for kapasitetstrinnet, står i [FAQ](faq.md#påvirker-solceller-dette).

[^fersk]: Alderen regnes fra `last_reported`, eller fra `last_updated` når den første mangler.
