# Nettselskap og tariffgrunnlag

`custom_components/effektvakt/dso.py` genereres fra [fri-nettleie](https://github.com/kraftsystemet/fri-nettleie), lisensiert CC-BY-4.0. Ikke rediger den for hånd.

## Formatet

`DSO_LIST` har stabile nøkler som ligger i brukernes oppsett. `scripts/dso_kilder.json` bestemmer nøkkel, navn, prisområde, kildefil og mva-sone. Kilden oppgir nedre kW-grense og kr/år uten mva; generatoren lager øvre kW-grense og kr/mnd med riktig mva. Ørene beholdes i tariffgrunnlaget. `terskel_inkludert` hentes også fra kilden: `True` betyr at et topp-3-snitt på nøyaktig en terskel koster trinnet over, `False` at trinnene er «til og med». Mangler feltet, regnes grensetreffet som trinnet over.

Commit og tariffdato er pinnet i `_meta`. `--check` sammenligner derfor mot samme kilde helt til pinnen oppdateres.

## Tariffer med senere startdato

Feltene på toppnivå er tariffen som gjelder på tariffdatoen. Har nettselskapet publisert en husholdningstariff som starter senere, skriver generatoren den i tillegg under `kommende_tariffer`, med `gyldig_fra`, egne trinn, egen `fastledd_metode` og egen `terskel_inkludert`. Nettselskap uten en slik tariff får ikke feltet, og raden er som før.

Effektvakt slår opp tabellen på nytt når den lokale datoen skifter, så den nye tariffen gjelder fra første beregning etter midnatt på `gyldig_fra`, i tidssonen Home Assistant er satt opp med (Europe/Oslo i Norge), uten omstart. Risiko, margin, kostnadssensoren og skiven bruker samme tabell. Neste års tariff kan dermed slippes i desember og slå inn av seg selv 1. januar.

Topp-3 og forrige måneds gulv er lagret i kW, ikke som trinnummer. Når grensene endres ved et månedsskifte, leses gulvet mot de nye grensene: lå forrige måned på 5,5 kW og de nye grensene er 3, 6 og 12 kW, forsvarer vakten 3 til 6 kW. Et valgt månedsmål må være en terskel i tabellen som gjelder. Finnes den ikke i den nye tariffen, får målet status `ugyldig`, vakten bruker standardmålet, og målet må velges på nytt.

Bytter en kommende tariff til en avregningsmetode Effektvakt ikke støtter, blir rådene ukjente fra den datoen, og loggen sier hvorfor. En tariff som utløper uten at en ny er publisert, gjelder videre til tabellen regenereres.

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

Nettselskapets [privatprisliste](https://nettselskapet.as/strompris) avklarer ikke over 50–75 kW. Ved projisert topp-3 på eller over 75 kW blir risiko, kostnad og kuttråd ukjent. Etna har grense 25 kW. Egendefinerte tabeller har ingen kataloggrense.
