# Effektvakt

Norsk · [English](README.en.md)

<!-- ha-marketplace:exclude-start -->
<p align="center">
  <a href="https://www.home-assistant.io/integrations/marketplace/"><img src="https://img.shields.io/badge/Marketplace-Add_from_link-41BDF5.svg" alt="Marketplace: Add from link"></a>
  <a href="https://github.com/fredrik-lindseth/hacs-effektvakt/releases/latest"><img src="https://img.shields.io/github/v/release/fredrik-lindseth/hacs-effektvakt" alt="Release"></a>
  <a href="https://github.com/fredrik-lindseth/hacs-effektvakt/actions/workflows/ci.yml"><img src="https://github.com/fredrik-lindseth/hacs-effektvakt/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/fredrik-lindseth/hacs-effektvakt/actions/workflows/validate.yml"><img src="https://github.com/fredrik-lindseth/hacs-effektvakt/actions/workflows/validate.yml/badge.svg" alt="HACS Validation"></a>
  <a href="https://app.codecov.io/gh/fredrik-lindseth/hacs-effektvakt"><img src="https://codecov.io/gh/fredrik-lindseth/hacs-effektvakt/branch/main/graph/badge.svg" alt="Codecov"></a>
</p>
<!-- ha-marketplace:exclude-end -->

Effektvakt regner ut hvor høyt time-snittet ditt ender, og sier fra i tide hvis timen er på vei til å dytte deg opp i et dyrere kapasitetstrinn i nettleien. Integrasjon for Home Assistant, laget for norske strømkunder.

## Hva kan du spare?

Hos BKK gir ett lavere kapasitetstrinn, fra 5–10 til 2–5 kW, **165 kr mindre nettleie per måned** med 2026-prisene. To til fire slike måneder gir 330–660 kr/år, omtrent 2–4 % av samlet kraftkostnad og nettleie i et eksempelhus med 16 000 kWh/år. Fem måneder gir 825 kr.

Du sparer bare når snittet faktisk havner i et lavere trinn. I et regneeksempel fra BKK ville 1 kW lavere topp-3-snitt gitt 330 kr mindre over desember 2025 og februar 2026, mens 600 W ikke ville vært nok. Elbil, bereder og oppvarming er laster det går an å flytte på. [Regnestykket og forutsetningene](docs/sparepotensial.md).

<p align="center">
  <img src="docs/bilder/skive-gossen.png" alt="Effektvakt-kortet: en gjenskapt analog effektvakt med kW-skala, kapasitetstrinn med månedspris, og tre visere" width="420">
</p>

## Hvordan det virker

Sensorene viser projisert timegjennomsnitt, margin, risiko, topp-3-snitt og tilgjengelig kutt. Du kan nøye deg med varsler, eller la blueprints kutte laster for deg. Lastvernet kobler dem inn igjen, også etter en omstart.

Effektvakt støtter kapasitetstariffer som bruker de tre høyeste timene fra ulike dager. Mangler målingene eller er de for gamle, blir rådene ukjente. Integrasjonen planlegger ikke etter spotpris, og [Strømkalkulator](https://github.com/fredrik-lindseth/Stromkalkulator) beregner nettleie, avgifter og støtteordninger.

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

Skal du ta den bort igjen, står rekkefølgen i [Fjerne Effektvakt](docs/fjerning.md).

## Dashbord og laststyring

Legg `custom:effektvakt-card` til i dashbordet. [Kortoppsett og visere](docs/dashboard-kort.md).

<p align="center">
  <img src="docs/bilder/dashboard.png" alt="Dashbord med effektskive, kort for resten av timen og ukesgraf" width="900">
</p>

Registrer [laster](docs/laster.md) under Konfigurer, og importer [blueprints](docs/blueprints.md) for varsling eller kutt.

**Ikke la Effektvakt kutte noe som må stå på, som fryser, medisinsk utstyr eller alarm.** Stopper Home Assistant under et kutt, står lasten av til Home Assistant er oppe igjen.

## Dokumentasjon

| Dokument | Innhold |
| --- | --- |
| [Oppsett](docs/oppsett.md) | Konfigurasjonen steg for steg |
| [Input-sensorer](docs/input-sensorer.md) | Sensorkrav og solceller |
| [Laster](docs/laster.md) | Kuttbare laster og terskler |
| [Blueprints](docs/blueprints.md) | Import, input og eksempler |
| [Dashbordkort](docs/dashboard-kort.md) | Lovelace-kortet |
| [Sensorer](docs/sensorer.md) | Alle sensorer og attributter |
| [Handlinger](docs/handlinger.md) | Handlinger for egne automasjoner |
| [Lastprofiler](docs/lastprofiler.md) | Anslag for hva et kutt gir |
| [Sparepotensial](docs/sparepotensial.md) | Månedsmål, årsregnestykke og simulering |
| [Vask og oppvask i lavpristiden](docs/scenario-nattvask.md) | Hva tidsflytting sparer |
| [Norgespris eller spotpris](docs/scenario-norgespris.md) | Prisordninger og høyere Norgespris |
| [Ofte stilte spørsmål](docs/faq.md) | Bereder, elbil og solceller |
| [Feilsøking](docs/feilsoking.md) | Ukjente råd og andre problemer |
| [Begrensninger](docs/begrensninger.md) | Kjente begrensninger |
| [Fjerne Effektvakt](docs/fjerning.md) | Rekkefølgen når du fjerner den |

For utviklere og spesielt interesserte: [utviklerguide](docs/development.md) med tester og CI, [formler](docs/beregninger.md), [tariffdata](docs/dso.md), [skisse til fysisk panel](docs/fysisk-panel.md) og [eksempel på målerapport](docs/research/lastprofil-rapport.md).

## Lisens

MIT. Se [LICENSE](LICENSE).
