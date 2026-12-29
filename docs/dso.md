# Nettselskap og tariffgrunnlag

Prisene i Effektvakt kommer fra [fri-nettleie](https://github.com/kraftsystemet/fri-nettleie) (CC-BY-4.0). For noen få nettselskap er de hentet fra selskapets egen prisliste eller NVEs tariffoversikt. Mangler nettselskapet ditt, eller har fritidsboligen en annen tariff, bruk [Egendefinert](#egendefinert-dso). Resten av siden er for den som vedlikeholder satsene.

`custom_components/effektvakt/dso.py` er generert og skal ikke redigeres for hånd.

## Formatet

`scripts/dso_kilder.json` bestemmer nøkkel, navn, prisområde, kildefil og mva-sone. Nøklene i `KAPASITETSTRINN_PER_DSO` ligger i brukernes oppsett og må aldri endres. Kilden oppgir nedre kW-grense og kr/år uten mva; generatoren regner om til øvre kW-grense og kr/mnd med riktig mva, uten å runde bort ørene.

`terskel_inkludert` er `True` når et topp-3-snitt på nøyaktig en terskel koster trinnet over, og `False` når trinnene er «til og med». Mangler feltet, regnes det som `True`.

Commit og tariffdato er pinnet i `_meta`, så `--check` sammenligner mot samme kilde til pinnen oppdateres.

## Tariffer med senere startdato

Feltene på toppnivå er tariffen som gjelder på tariffdatoen. Har nettselskapet publisert en husholdningstariff som starter senere, legges den under `kommende_tariffer` med `gyldig_fra`, egne trinn, `fastledd_metode` og `terskel_inkludert`.

Effektvakt bytter til den nye tariffen ved midnatt på `gyldig_fra`, i tidssonen Home Assistant er satt opp med, uten omstart. Neste års tariff kan derfor slippes i desember og slå inn 1. januar.

Forrige måneds gulv er lagret i kW og leses mot de nye grensene: lå måneden på 5,5 kW og de nye grensene er 3, 6 og 12 kW, forsvarer vakten 3 til 6 kW. Finnes ikke et valgt månedsmål i den nye tariffen, får det status `ugyldig` og må velges på nytt. Vakten bruker standardmålet imens.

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

Prisene skal komme fra nettselskapets egen prisliste, aldri fra et anslag. Tinfos publiserer ikke prisene selv, så der er kilden NVEs oversikt over innrapporterte tariffer. Den har feil for andre nettselskap, så den brukes bare når prislisten mangler og tallene er kontrollert.

Når fri-nettleie får en tariff fra samme dato, brukes den, og generatoren sier at `manuell_tariff` kan fjernes. Generatoren stopper hvis de to er uenige om metode, grenser, grensetreff eller mer enn 50 øre på et trinn, eller hvis fri-nettleie bare har en tariff med senere dato. Femti øre er rom for at prislister ofte er rundet til hele kroner.

## Oppdatere satsene

1. Oppdater `_meta.commit`, `_meta.hentet` og `_meta.tariff_dato` i `scripts/dso_kilder.json`. Tariffdatoen kan stå, for kommende tariffer kommer med uansett.
2. Regenerer og les diffen.
3. Kjør prosjektets sjekker før commit av begge filene.

```bash
python3 scripts/generer_dso_fra_fri_nettleie.py
just test
```

`--kilde <sti>` bruker en lokal utsjekk i stedet for å laste ned. Nye nettselskap legges i kildetabellen. Flytter fri-nettleie et selskap til en annen fil, beholdes nøkkelen, `slug` pekes på den nye filen, og grunnen skrives i `kilde_merknad`. Slik henter `norgesnett` fra `glitre.yml` etter at Norgesnett ble en del av Glitre Nett.

## Nettselskap som ikke følger NVE-modellen

69 av 71 nettselskap bruker `TRE_DØGNMAX_MND`, snittet av de tre høyeste timene fra ulike dager. To er sperret:

| Nettselskap | Metode |
| --- | --- |
| `sor_aurdal_energi` | `MND_MAX`: månedens høyeste enkelttime. |
| `tinfos` | `UKJENT`: tariffmetoden er ikke bekreftet. |

Metoder med amperegrenser eller uten kW-trinn tas ikke inn i tabellen.

## Egendefinert DSO

Velg **Egendefinert** når du setter opp Effektvakt, og skriv inn `[øvre kW-grense, kr/mnd]` for hvert trinn, for eksempel `[[2, 155], [5, 250], [null, 415]]`. Øverste trinn må ha `null` som grense, ellers får du en melding i Reparasjoner.

Nettselskapet må bruke snittet av de tre høyeste dagene. Et snitt på nøyaktig en grense regnes som trinnet over. Trinnene kan ikke endres etterpå. Da må oppsettet slettes og legges inn på nytt, og månedens dagsmaks går tapt.

## Hva CI sjekker

```bash
just dso-hent
just dso-sjekk _fri-nettleie
```

CI kontrollerer tabellen mot den pinnede kilden. Testene krever stabile nøkler, stigende terskler, priser som ikke synker, og et åpent topptrinn, også for kommende tariffer.

## Øvre kildegrense

Noen prislister sier ikke hva forbruk over et visst nivå koster. Kommer projisert topp-3 dit, blir risiko, kostnad og kuttråd ukjente.

- [Nettselskapet AS](https://nettselskapet.as/strompris): fra og med 75 kW, også i prislisten for 2027.
- Etna Nett: over 25 kW, fram til 1. januar 2027. Prislisten fra den datoen har trinn helt opp.

Grensene står i `scripts/dso_kilder.json` som `kjent_fastledd_maks_kw`. Med `kjent_fastledd_maks_kw_til` gjelder de bare tariffer som starter før datoen. Egendefinerte trinn har ingen slik grense.
