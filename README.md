# Effektvakt

Norsk · [English](README.en.md)

<!-- ha-marketplace:exclude-start -->
<p align="center">
  <a href="https://www.home-assistant.io/integrations/marketplace/"><img src="https://img.shields.io/badge/Marketplace-Add_from_link-41BDF5.svg" alt="Marketplace: Add from link"></a>
  <a href="https://github.com/fredrik-lindseth/hacs-effektvakt/releases/latest"><img src="https://img.shields.io/github/v/release/fredrik-lindseth/hacs-effektvakt" alt="Release"></a>
  <a href="https://github.com/fredrik-lindseth/hacs-effektvakt/actions/workflows/ci.yml"><img src="https://github.com/fredrik-lindseth/hacs-effektvakt/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/fredrik-lindseth/hacs-effektvakt/actions/workflows/codeql.yml"><img src="https://github.com/fredrik-lindseth/hacs-effektvakt/actions/workflows/codeql.yml/badge.svg" alt="CodeQL"></a>
  <a href="https://scorecard.dev/viewer/?uri=github.com/fredrik-lindseth/hacs-effektvakt"><img src="https://api.scorecard.dev/projects/github.com/fredrik-lindseth/hacs-effektvakt/badge" alt="OpenSSF Scorecard"></a>
  <a href="https://app.codecov.io/gh/fredrik-lindseth/hacs-effektvakt"><img src="https://codecov.io/gh/fredrik-lindseth/hacs-effektvakt/branch/main/graph/badge.svg" alt="Codecov"></a>
</p>
<!-- ha-marketplace:exclude-end -->

Effektvakt regner ut hvor høyt time-snittet ditt ender, og sier fra i tide hvis timen er på vei til å dytte deg opp i et dyrere kapasitetstrinn i nettleien. Integrasjon for Home Assistant, laget for norske strømkunder.

## Hva kan du spare?

Hos BKK er ett lavere kapasitetstrinn, fra 5–10 til 2–5 kW, verdt **225 kr per måned** fra 1. januar 2027. To til fire slike måneder gir 450–900 kr/år, omtrent 2–4 % av kraft og nettleie i et eksempelhus med 16 000 kWh/år. Du sparer bare når snittet faktisk havner i et lavere trinn. [Regnestykket](docs/sparepotensial.md).

<p align="center">
  <img src="docs/bilder/skive-gossen.png" alt="Effektvakt-kortet: en gjenskapt analog effektvakt med kW-skala, kapasitetstrinn med månedspris, og tre visere" width="420">
</p>

## Hvordan det virker

Nettselskapet regner kapasitetsleddet av månedens tre høyeste timer fra ulike dager. Effektvakt viser hvor timen er på vei og hvor mye den tåler. Du kan nøye deg med varsler, eller la en blueprint kutte laster. Lastvernet kobler dem inn igjen, også etter en omstart.

Effektvakt planlegger ikke etter spotpris. [Strømkalkulator](https://github.com/fredrik-lindseth/Stromkalkulator) beregner nettleie, avgifter og støtte.

## Hva du trenger

- Home Assistant 2025.1.0 eller nyere.
- En sensor for effekten huset henter fra nettet akkurat nå, for eksempel fra AMS/HAN.
- Et nettselskap som bruker snittet av de tre høyeste timene. Det gjør 69 av de 71 i listen.

En energimåler gjør rådene bedre. [Sensorkrav](docs/input-sensorer.md).

## Installasjon

<!-- ha-marketplace:exclude-start -->
### Fra Marketplace

Effektvakt er ikke i Marketplace-katalogen, så du legger den til med lenke. Da må Marketplace være koblet til GitHub-kontoen din. Uten den koblingen får du heller ikke oppdateringer.

[![Åpne Effektvakt i Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=fredrik-lindseth&repository=hacs-effektvakt&category=integration)

1. Bruk knappen, eller gå til **Settings → Marketplace**, velg **Add from link** og lim inn `https://github.com/fredrik-lindseth/hacs-effektvakt`.
2. Koble til GitHub hvis Marketplace ber om det.
3. Velg **Install** på siden til Effektvakt, og start Home Assistant på nytt.

Har du en eldre Home Assistant enn 2026.11, bruker du [HACS](https://www.hacs.xyz/). Den samme knappen virker der, eller du kan legge til adressen under **Custom repositories** med typen **Integration**.

### Manuell installasjon

Last ned `effektvakt.zip` fra [siste release](https://github.com/fredrik-lindseth/hacs-effektvakt/releases/latest) og pakk den ut i `/config/custom_components/effektvakt`. Start Home Assistant på nytt.

### Legg til integrasjonen
<!-- ha-marketplace:exclude-end -->

Når Effektvakt er installert og Home Assistant er startet på nytt, legger du den til under **Settings → Devices & Services → Add Integration → Effektvakt**. Velg nettselskap og effektsensor. [Oppsett](docs/oppsett.md).

[![Legg til Effektvakt](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=effektvakt)

Koden har samme tilgang som Home Assistant selv. [Sikkerhet](SECURITY.md) sier hva du stoler på når du installerer, hvilke enheter Effektvakt kan styre, og hvordan du kontrollerer det selv.

Skal du ta den bort igjen, står rekkefølgen i [Fjerne Effektvakt](docs/fjerning.md).

## Dashbord og laststyring

Legg `custom:effektvakt-card` til i dashbordet. [Kortoppsett og visere](docs/dashboard-kort.md).

<p align="center">
  <img src="docs/bilder/dashboard.png" alt="Dashbord med effektskive, kort for resten av timen og ukesgraf" width="900">
</p>

Registrer [laster](docs/laster.md) under Konfigurer, og importer [blueprints](docs/blueprints.md) for varsling eller kutt.

**Ikke la Effektvakt kutte noe som må stå på, som fryser, medisinsk utstyr eller alarm.** Stopper Home Assistant under et kutt, står lasten av til Home Assistant er oppe igjen.

## Dokumentasjon

- Bruk: [sensorer](docs/sensorer.md), [lastprofiler](docs/lastprofiler.md), [handlinger](docs/handlinger.md) og [nettselskap](docs/dso.md)
- Sparing: [vask i lavpristiden](docs/scenario-nattvask.md) og [Norgespris eller spotpris](docs/scenario-norgespris.md)
- Hjelp: [spørsmål og svar](docs/faq.md), [feilsøking](docs/feilsoking.md) og [begrensninger](docs/begrensninger.md)
- Utvikling: [bidra](docs/contributing.md), [utviklerguide](docs/development.md), [testing](docs/testing.md), [formler](docs/beregninger.md) og [skisse til fysisk panel](docs/fysisk-panel.md)

Oppsett, sensorer og kort finnes på norsk og engelsk.

## Lisens

MIT. Se [LICENSE](LICENSE).
