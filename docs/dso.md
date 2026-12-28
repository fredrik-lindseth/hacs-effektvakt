# Nettselskap og tariffgrunnlag

`custom_components/effektvakt/dso.py` genereres fra [fri-nettleie](https://github.com/kraftsystemet/fri-nettleie), lisensiert CC-BY-4.0. Ikke rediger den for hånd.

## Formatet

`KAPASITETSTRINN_PER_DSO` har stabile nøkler som ligger i brukernes oppsett. `scripts/dso_kilder.json` bestemmer nøkkel, navn, prisområde, kildefil og mva-sone. Kilden oppgir nedre kW-grense og kr/år uten mva; generatoren lager øvre kW-grense og kr/mnd med riktig mva. Ørene beholdes i tariffgrunnlaget. `terskel_inkludert` hentes også fra kilden: `True` betyr at et topp-3-snitt på nøyaktig en terskel koster trinnet over, `False` at trinnene er «til og med». Mangler feltet, regnes grensetreffet som trinnet over.

Commit og tariffdato er pinnet i `_meta`. `--check` sammenligner derfor mot samme kilde helt til pinnen oppdateres.

## Tariffer med senere startdato

Feltene på toppnivå er tariffen som gjelder på tariffdatoen. Har nettselskapet publisert en husholdningstariff som starter senere, skriver generatoren den i tillegg under `kommende_tariffer`, med `gyldig_fra`, egne trinn, egen `fastledd_metode` og egen `terskel_inkludert`. Nettselskap uten en slik tariff får ikke feltet, og raden er som før.

Effektvakt slår opp tabellen på nytt når den lokale datoen skifter, så den nye tariffen gjelder fra første beregning etter midnatt på `gyldig_fra`, i tidssonen Home Assistant er satt opp med (Europe/Oslo i Norge), uten omstart. Risiko, margin, kostnadssensoren og skiven bruker samme tabell. Neste års tariff kan dermed slippes i desember og slå inn av seg selv 1. januar.

Topp-3 og forrige måneds gulv er lagret i kW, ikke som trinnummer. Når grensene endres ved et månedsskifte, leses gulvet mot de nye grensene: lå forrige måned på 5,5 kW og de nye grensene er 3, 6 og 12 kW, forsvarer vakten 3 til 6 kW. Et valgt månedsmål må være en terskel i tabellen som gjelder. Finnes den ikke i den nye tariffen, får målet status `ugyldig`, vakten bruker standardmålet, og målet må velges på nytt.

Alle kommende tariffer for et nettselskap hentes fra kildefilen i `slug`. Samler eller deler fri-nettleie filene fra en dato, settes `kommende_slug` med ny `slug` og `gyldig_fra`. Da gjelder den gamle filen til datoen og den nye fra og med den, og nøkkelen er den samme. Slik bytter `area_nett_omrade1` til `area_nett_omrade3` fra hver sin fil til `area-alle.yml` 1. januar 2027. Mangler den nye filen en husholdningstariff på datoen, stopper generatoren.

Bytter en kommende tariff til en avregningsmetode Effektvakt ikke støtter, blir rådene ukjente fra den datoen, og loggen sier hvorfor. En tariff som utløper uten at en ny er publisert, gjelder videre til tabellen regenereres. Generatoren skriver en advarsel om hver av dem, også med `--check`. Advarselen feller ikke sjekken, men se etter en ny fil eller en manglende tariff i kilden før du slipper en versjon.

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

`trinn` er øvre kW-grense og kr/mnd slik husholdningen betaler det, altså med mva der kunden betaler mva. Øverste grense er `null`. Utelat `terskel_inkludert` når prislisten ikke sier hvor et snitt på nøyaktig grensen hører hjemme. Uten `fastledd_metode` regnes tariffen som topp-3; bruk `UKJENT` når metoden ikke er bekreftet. Prisene skal komme fra nettselskapets egen prisliste, aldri fra et anslag.

Tinfos publiserer ikke prisene selv. Der er kilden NVEs oversikt over tariffer nettselskapene har rapportert inn. Den oppgir kr/mnd både uten og med mva og har feil for andre nettselskap, så den brukes bare når prislisten mangler og tallene er kontrollert.

Når fri-nettleie får en tariff fra samme dato, bruker generatoren den og skriver en advarsel om at `manuell_tariff` kan fjernes. Er de to uenige om metode, grenser, grensetreff eller mer enn 50 øre på et trinn, stopper generatoren. Det gjør den også når fri-nettleie bare har en tariff med senere dato. Femti øre er rommet for at prislister ofte er rundet til hele kroner.

## Oppdatere satsene

1. Oppdater `_meta.commit`, `_meta.hentet` og `_meta.tariff_dato` i `scripts/dso_kilder.json`. Tariffdatoen kan stå: kommende tariffer kommer med uansett, og når datoen flyttes forbi en `gyldig_fra`, blir den tariffen toppnivået.
2. Regenerer og les diffen.
3. Kjør prosjektets sjekker før commit av begge filene.

```bash
python3 scripts/generer_dso_fra_fri_nettleie.py
just test
```

Bruk `--kilde <sti>` for en lokal utsjekk; ellers lastes kilden ned. Nye nettselskap legges i kildetabellen, uten å endre eksisterende nøkler. Flytter fri-nettleie et selskap til en annen fil, for eksempel etter en sammenslåing, beholdes nøkkelen og `slug` pekes på den nye filen, med begrunnelsen i `kilde_merknad`. Slik henter `norgesnett` fra `glitre.yml` etter at Norgesnett ble en del av Glitre Nett.

## Nettselskap som ikke følger NVE-modellen

69 av 71 selskaper bruker `TRE_DØGNMAX_MND`: snittet av tre høyeste timegjennomsnitt fra ulike dager. Følgende er sperret for operative råd:

| Nettselskap | Metode |
| --- | --- |
| `sor_aurdal_energi` | `MND_MAX`: høyeste enkelttime. |
| `tinfos` | `UKJENT`: tariffmetoden er ikke bekreftet. |

Metoder med amperegrenser eller uten kW-trinn tas ikke inn i tabellen.

## Egendefinert DSO

Velg **Egendefinert** og oppgi `[øvre kW-grense, kr/mnd]`-par, for eksempel `[[2, 155], [5, 250], [null, 415]]`. Metoden må være støttet topp-3; egne priser gir ikke støtte for en annen avregningsmetode. Et snitt på nøyaktig en grense regnes som trinnet over.

Øverste trinn må ha `null` som grense; ellers utløses repair. Trinnene kan foreløpig bare settes ved oppretting. Å slette og opprette på nytt mister tidligere dagsmaks i oppsettet.

## Hva CI sjekker

```bash
just dso-hent
just dso-sjekk _fri-nettleie
```

CI kontrollerer generert tabell mot pinnet kilde. Tester vokter stabile nøkler, stigende terskler, ikke-synkende priser og åpent topptrinn, for både gjeldende og kommende tabeller. To kommende tariffer med samme startdato, eller en kommende tariff uten kW-trinn, stopper generatoren. Se [utviklerguiden](development.md).

## Øvre kildegrense

Nettselskapets [privatprisliste](https://nettselskapet.as/strompris) avklarer ikke over 50–75 kW. Ved projisert topp-3 på eller over 75 kW blir risiko, kostnad og kuttråd ukjent. Det gjelder også prislisten for 2027. Etna har grense 25 kW for tariffene fram til 1. januar 2027; prislisten fra den datoen viser videre til trinn over 25 kW, og grensen er borte. Grensen står i `scripts/dso_kilder.json` som `kjent_fastledd_maks_kw`. Med `kjent_fastledd_maks_kw_til` gjelder den bare tariffer som starter før datoen. Egendefinerte tabeller har ingen kataloggrense.
