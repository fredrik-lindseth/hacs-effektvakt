# Kuttbare laster

Registrer laster under **Konfigurer → Legg til en kuttbar last**. Selve kuttet krever i tillegg en automasjon fra en [blueprint](blueprints.md).

**Velg bare forbruk som tåler å stå av en stund.** Fryser, medisinsk utstyr og alarm skal ikke kuttes. Stopper Home Assistant under et kutt, står lasten av til Home Assistant er oppe igjen. Er Effektvakt [fjernet](fjerning.md) før omstarten, må du slå på lasten selv.

| Felt | Bruk |
| --- | --- |
| Effektsensor | Målt effekt for bare denne lasten; kan utelates ved manuell profil. |
| Styringsenhet | Valgfri switch eller climate; velg den samme entiteten som blueprinten styrer. |
| Terskel for «på» (W) | Lasten teller når målt effekt er strengt over terskelen. Standard 100 W. |
| Navn | Valgfritt; ellers brukes sensorens navn. |

## Terskelen

Velg en terskel over standby og under aktiv effekt. En bereder på 2 000 W kan ha 1 000 W, varmekabler på 550 W kan ha 100 W. Gå ut fra det du måler, ikke typeskiltet.

## Bryteren

Med styringsenheten ser Effektvakt når den selv har kuttet lasten. `kuttet` gjelder bare slike kutt, ikke en bryter du har slått av for hånd. At en termostat står i `heat`, betyr ikke at den varmer akkurat nå.

## Hva sensoren viser

`sensor.effektvakt_tilgjengelig_kutt` er summen av målte laster over terskelen, i kW, og finnes bare når minst én last har effektsensor. `kutt_kilder` viser alle lastene, også de som ikke teller nå. Se [feltene](sensorer.md#kutt_kilder).

## Et eksempel

En aktiv bereder på 2 000 W og aktive varmekabler på 550 W gir 2,55 kW tilgjengelig kutt. Hvor mye timen faktisk går ned, avhenger av hvor lenge de ellers ville stått på. Det er dette [lastprofilene](lastprofiler.md) anslår.

## Sammenhengen med blueprintene

Enkel lastkutt og climate-blueprinten følger kuttanbefalingen, mens prioritert lastkutt følger risikoen. Varsel-blueprinten foreslår den største målte lasten som teller nå. I egne automasjoner kan du også kreve at det finnes noe å kutte, her mer enn 0,5 kW:

```yaml
condition:
  - condition: state
    entity_id: binary_sensor.effektvakt_kutt_ned_anbefalt
    state: "on"
  - condition: numeric_state
    entity_id: sensor.effektvakt_tilgjengelig_kutt
    above: 0.5
```

## Fra strategier til laster

Oppsett fra før entry-versjon 2 flyttes over automatisk: beredersensoren får terskel 1 000 W og ekstra sensorer 100 W. Styringsenheten må du velge selv under Konfigurer.
