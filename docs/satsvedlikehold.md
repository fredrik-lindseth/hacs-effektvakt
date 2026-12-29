# Vedlikeholde satsene

`custom_components/effektvakt/dso.py` er generert fra [fri-nettleie](https://github.com/kraftsystemet/fri-nettleie) og skal ikke redigeres for hånd. Det brukeren trenger å vite, står i [Nettselskap og tariffer](dso.md).

## Oppdatere satsene

1. Oppdater `_meta.commit`, `_meta.hentet` og `_meta.tariff_dato` i `scripts/dso_kilder.json`. Tariffdatoen kan stå, for kommende tariffer kommer med uansett.
2. Regenerer og les diffen.
3. Kjør prosjektets sjekker før commit av begge filene.

```bash
python3 scripts/generer_dso_fra_fri_nettleie.py
just test
```

`--kilde <sti>` bruker en lokal utsjekk i stedet for å laste ned. Nye nettselskap legges i kildetabellen. Flytter fri-nettleie et selskap til en annen fil, beholdes nøkkelen, `slug` pekes på den nye filen, og grunnen skrives i `kilde_merknad`. Slik henter `norgesnett` fra `glitre.yml` etter at Norgesnett ble en del av Glitre Nett.

## Formatet

`scripts/dso_kilder.json` bestemmer nøkkel, navn, prisområde, kildefil og mva-sone. Nøklene i `KAPASITETSTRINN_PER_DSO` ligger i brukernes oppsett og må aldri endres. Kilden oppgir nedre kW-grense og kr/år uten mva; generatoren regner om til øvre kW-grense og kr/mnd med riktig mva, uten å runde bort ørene.

`terskel_inkludert` er `True` når et topp-3-snitt på nøyaktig en terskel koster trinnet over, og `False` når trinnene er «til og med». Mangler feltet, regnes det som `True`.

Commit og tariffdato er pinnet i `_meta`, så `--check` sammenligner mot samme kilde til pinnen oppdateres.

## Kommende tariffer

Feltene på toppnivå er tariffen som gjelder på tariffdatoen. Har nettselskapet publisert en husholdningstariff som starter senere, legges den under `kommende_tariffer` med `gyldig_fra`, egne trinn, `fastledd_metode` og `terskel_inkludert`.

Samler eller deler fri-nettleie filene fra en dato, settes `kommende_slug` med ny `slug` og `gyldig_fra`. Slik bytter `area_nett_omrade1` til `area_nett_omrade3` til `area-alle.yml` 1. januar 2027. Mangler den nye filen en husholdningstariff på datoen, stopper generatoren.

Har den nye tariffen en metode Effektvakt ikke støtter, blir rådene ukjente fra datoen, og loggen sier hvorfor. En tariff som utløper uten at det finnes en ny, gjelder videre til tabellen regenereres. Generatoren advarer om det, også med `--check`, men feiler ikke. Se etter en ny fil eller tariff i kilden før du slipper en versjon.

### Tariff som mangler i fri-nettleie

Har nettselskapet publisert en tariff som fri-nettleie ikke har ennå, føres den i `manuell_tariff` på nettselskapet i `scripts/dso_kilder.json`:

```json
"manuell_tariff": {
  "gyldig_fra": "2027-01-01",
  "kilde": "https://nettselskapet.example/prisliste",
  "kontrollert": "2026-12-29",
  "terskel_inkludert": true,
  "trinn": [[2, 335], [5, 510], [null, 765]]
}
```

`trinn` er øvre kW-grense og kr/mnd slik husholdningen betaler det, altså med mva der kunden betaler mva. Øverste grense er `null`. Utelat `terskel_inkludert` når prislisten ikke sier hvor et snitt på nøyaktig grensen hører hjemme. Uten `fastledd_metode` regnes tariffen som topp-3; bruk `UKJENT` når metoden ikke er bekreftet.

Prisene skal komme fra nettselskapets egen prisliste, aldri fra et anslag. Tinfos publiserer ikke prisene selv, så der er kilden NVEs oversikt over innrapporterte tariffer.[^nve] Den har feil for andre nettselskap, så den brukes bare når prislisten mangler og tallene er kontrollert.

Når fri-nettleie får en tariff fra samme dato, brukes den, og generatoren sier at `manuell_tariff` kan fjernes. Generatoren stopper hvis de to er uenige om metode, grenser, grensetreff eller mer enn 50 øre på et trinn, eller hvis fri-nettleie bare har en tariff med senere dato. Femti øre er rom for at prislister ofte er rundet til hele kroner.

## Øvre grense i kilden

Prislister som ikke sier hva høyt forbruk koster, får `kjent_fastledd_maks_kw` i `scripts/dso_kilder.json`. Med `kjent_fastledd_maks_kw_til` gjelder grensen bare tariffer som starter før datoen.[^etna]

## Hva CI sjekker

```bash
just dso-hent
just dso-sjekk _fri-nettleie
```

CI kontrollerer tabellen mot den pinnede kilden. Testene krever stabile nøkler, stigende terskler, priser som ikke synker, og et åpent topptrinn, også for kommende tariffer.

[^nve]: [Tinfos i NVEs oversikt](https://nettleietariffer.dataplattform.nve.no/v1/NettleiePerOmradePrTimeHusholdningFritidEffekttariffer?ValgtDato=2027-01-01&Tariffgruppe=Husholdning&FylkeNr=40&OrganisasjonsNr=916763476), kontrollert 29. desember 2026. Den oppgir kr/mnd både uten mva (`fastleddEks`) og med (`fastleddInk`).

[^etna]: Etna Nett er eksempelet. Prislisten fra 1. januar 2027 viser videre til trinnene over 25 kW, så grensen på 25 kW gjelder bare tariffene før det.
