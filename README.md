# Effektvakt

Norsk · [English](README.en.md)

<!-- ha-marketplace:exclude-start -->
<p align="center">
  <a href="https://www.home-assistant.io/integrations/marketplace/"><img src="https://img.shields.io/badge/Marketplace-Add_from_link-41BDF5.svg" alt="Marketplace: Add from link"></a>
  <a href="https://github.com/fredrik-lindseth/hacs-effektvakt/releases/latest"><img src="https://img.shields.io/github/v/release/fredrik-lindseth/hacs-effektvakt" alt="Release"></a>
  <a href="https://github.com/fredrik-lindseth/hacs-effektvakt/actions/workflows/ci.yml"><img src="https://github.com/fredrik-lindseth/hacs-effektvakt/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/fredrik-lindseth/hacs-effektvakt/actions/workflows/validate.yml"><img src="https://github.com/fredrik-lindseth/hacs-effektvakt/actions/workflows/validate.yml/badge.svg" alt="HACS Validation"></a>
  <a href="https://github.com/fredrik-lindseth/hacs-effektvakt/attestations"><img src="https://img.shields.io/badge/GitHub-attestations-2ea44f.svg" alt="Attestasjoner"></a>
  <a href="https://app.codecov.io/gh/fredrik-lindseth/hacs-effektvakt"><img src="https://codecov.io/gh/fredrik-lindseth/hacs-effektvakt/branch/main/graph/badge.svg" alt="Codecov"></a>
</p>
<!-- ha-marketplace:exclude-end -->

Effektvakt regner ut hvor høyt time-snittet ditt ender, og sier fra i tide hvis timen er på vei til å dytte deg opp i et dyrere kapasitetstrinn i nettleien. Integrasjon for Home Assistant, laget for norske strømkunder.

## Hva kan du spare?

Hos BKK gir ett lavere kapasitetstrinn fra 5–10 til 2–5 kW **165 kr mindre nettleie per måned**. To til fire slike måneder gir 330–660 kr/år; fem gir 825 kr. Elbil, bereder og oppvarming gir fleksibilitet til å flytte toppene.

Dette er betinget potensial. I et eksempelhus med 16 000 kWh/år tilsvarer 330–660 kr omtrent 2–4 % av samlet kraftkostnad og nettleie. Se [årsregnestykket og forutsetningene](docs/sparepotensial.md#hva-kan-det-bli-på-et-år).

## Et regneeksempel fra BKK

1 kW lavere topp-3-snitt ville gitt 330 kr mindre kapasitetsledd over desember 2025 og februar 2026; 600 W ville ikke vært nok. Varighet og gjenoppvarming avgjør om det er mulig. [Historiske tall og simulering](docs/sparepotensial.md).

<p align="center">
  <img src="docs/bilder/skive-gossen.png" alt="Effektvakt-kortet: en gjenskapt analog effektvakt med kW-skala, kapasitetstrinn med månedspris, og tre visere" width="420">
</p>

## Hvordan det virker

Sensorene viser projisert timegjennomsnitt, margin, risiko, topp-3-snitt og tilgjengelig kutt. Bruk varsler eller blueprints til å styre laster; lastvernet husker gjeninnkoblingsansvaret gjennom omstart.

Støtter kapasitetstariffer med tre høyeste timer fra ulike dager. Manglende eller gamle målinger gir ukjent råd. Automatisk spotprisplanlegging er ikke implementert. [Strømkalkulator](https://github.com/fredrik-lindseth/Stromkalkulator) beregner nettleie, avgifter og støtteordninger.

Oppsett, sensorer og kort støtter norsk og engelsk. Detaljveiledningene er norske.

## Installasjon

Krever Home Assistant 2025.1.0 eller nyere.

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

Registrer [laster](docs/laster.md) under Konfigurer og importer [blueprints](docs/blueprints.md) for varsling eller kutt. Velg tidsgrenser etter lasten; [profiler](docs/lastprofiler.md) anslår bidraget resten av timen.

## Kvalitet og utvikling

CI tester lovet minimum og aktuell Home Assistant-versjon, kontrollerer pakken med hacs/action og hassfest og krever 95 % samlet testdekning. [Codecov](https://app.codecov.io/gh/fredrik-lindseth/hacs-effektvakt) viser rapportene. Miljøer og kommandoer står i [utviklerguiden](docs/development.md).

## Dokumentasjon

| Dokument                                           | Innhold                            |
| -------------------------------------------------- | ---------------------------------- |
| [Sparepotensial](docs/sparepotensial.md) | Månedsmål og historisk simulering |
| [Vask og oppvask i lavpristiden](docs/scenario-nattvask.md) | Forbruk, tidspunkt og nettleie |
| [Norgespris eller spotpris](docs/scenario-norgespris.md) | Prisordninger og høyere Norgespris |
| [Lastprofiler](docs/lastprofiler.md) | Metode, lokal analyse og tolkning |
| [Målerapport](docs/research/lastprofil-rapport.md) | Kunstig eksempel og rapportmal |
| [docs/oppsett.md](docs/oppsett.md)                 | Konfigurasjonsflyten steg for steg |
| [docs/sensorer.md](docs/sensorer.md)               | Alle sensorer og attributter       |
| [docs/beregninger.md](docs/beregninger.md)         | Formler og beregningslogikk        |
| [docs/input-sensorer.md](docs/input-sensorer.md)   | Sensorkrav og kjente kilder        |
| [docs/laster.md](docs/laster.md)                   | Kuttbare laster og terskler        |
| [docs/blueprints.md](docs/blueprints.md)           | Import, input og eksempler         |
| [docs/dashboard-kort.md](docs/dashboard-kort.md)   | Lovelace-kortet                    |
| [docs/fysisk-panel.md](docs/fysisk-panel.md)       | ESP32-panel, skisse (ikke bygget)  |
| [docs/begrensninger.md](docs/begrensninger.md)     | Kjente begrensninger               |
| [docs/dso.md](docs/dso.md)                         | DSO-data og oppdatering            |
| [docs/development.md](docs/development.md)         | Utvikler-guide                     |
| [docs/handlinger.md](docs/handlinger.md)           | Handlinger for egne automasjoner   |
| [docs/feilsoking.md](docs/feilsoking.md)           | Ukjente råd og andre problemer     |
| [docs/fjerning.md](docs/fjerning.md)               | Fjerne Effektvakt trygt            |
| [docs/faq.md](docs/faq.md)                         | Ofte stilte spørsmål               |

## Lisens

MIT. Se [LICENSE](LICENSE).
