# Nettselskap og tariffer

Prisene i Effektvakt kommer fra [fri-nettleie](https://github.com/kraftsystemet/fri-nettleie) (CC-BY-4.0). For noen få nettselskap er de hentet fra selskapets egen prisliste eller NVEs tariffoversikt. Mangler nettselskapet ditt, eller har fritidsboligen en annen tariff, bruk [Egendefinert](#egendefinert-dso).

## Egendefinert DSO

Velg **Egendefinert** når du setter opp Effektvakt, og skriv inn `[øvre kW-grense, kr/mnd]` for hvert trinn, for eksempel `[[2, 155], [5, 250], [null, 415]]`. Øverste trinn må ha `null` som grense, ellers får du en melding i Reparasjoner.

Nettselskapet må bruke snittet av de tre høyeste dagene. Et snitt på nøyaktig en grense regnes som trinnet over. Trinnene kan ikke endres etterpå. Da må oppsettet slettes og legges inn på nytt, og månedens dagsmaks går tapt.

## Tariffer med senere startdato

Er neste tariff alt med i din versjon, bytter Effektvakt ved midnatt den dagen den gjelder fra, uten omstart. Dagsmaksene og forrige måneds topp-3 følger med, og leses mot de nye grensene.

Finnes ikke månedsmålet ditt i den nye tariffen, får det status `ugyldig`, og du må velge et nytt. Imens brukes standardmålet. Har den nye tariffen en metode Effektvakt ikke støtter, blir rådene ukjente fra datoen. Begge deler gir en melding i Reparasjoner. En tariff uten etterfølger gjelder til du får en ny versjon.

## Nettselskap som ikke følger NVE-modellen

69 av 71 nettselskap bruker `TRE_DØGNMAX_MND`, snittet av de tre høyeste timene fra ulike dager. To er sperret:

| Nettselskap | Metode |
| --- | --- |
| `sor_aurdal_energi` | `MND_MAX`: månedens høyeste enkelttime. |
| `tinfos` | `UKJENT`: tariffmetoden er ikke bekreftet. |

Nettselskap med amperegrenser eller uten kW-trinn er ikke med i listen.

## Øvre kildegrense

Noen prislister sier ikke hva forbruk over et visst nivå koster. Kommer projisert topp-3 dit, blir risiko, kostnad og kuttråd ukjente.

- [Nettselskapet AS](https://nettselskapet.as/strompris): fra og med 75 kW, også i prislisten for 2027.
- Etna Nett: over 25 kW, fram til 1. januar 2027. Prislisten fra den datoen har trinn helt opp.

Egendefinerte trinn har ingen slik grense.

## Oppdatere satsene

For den som vedlikeholder prisene: [Vedlikeholde satsene](satsvedlikehold.md).
