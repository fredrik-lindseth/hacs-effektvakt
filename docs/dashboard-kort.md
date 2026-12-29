# Effektvakt-kortet

## Legg det inn

Kortet følger med integrasjonen. Velg Effektvakt i kortvelgeren, eller bruk YAML:

```yaml
type: custom:effektvakt-card
entity: sensor.effektvakt_projisert_time_snitt
tittel: Effektvakt
```

Vil du ha hele dashbordet fra README, limer du [dashboard-eksempel.yaml](dashboard-eksempel.yaml) inn i et nytt dashbord via «Rediger i YAML». Bytt `BYTT_MEG` til din kumulative energisensor. Har du døpt om Effektvakt-entitetene, må ID-ene også rettes.

## Hva viser kortet?

| Merke | Betydning |
| --- | --- |
| Tykk rød viser | Projisert timegjennomsnitt hvis forbruket fortsetter som nå. |
| Tynn svart viser | Effekten akkurat nå. |
| Trekant utenfor buen | Høyeste topp-3-snitt kortet har sett denne måneden. |
| Ytre bånd | Kapasitetstrinn og månedspris. Forventet trinn er tykt, neste trinn rødt. |
| `---` | Ingen gyldig måling. Viserne parkeres på null; meldingen under forklarer hvorfor. |

Trekanten nullstilles ved månedsskiftet og huskes per entitet og nettleser.[^trekant] De andre merkene på skiven er dekor fra originalinstrumentene og sier ingenting om nøyaktigheten til Effektvakt.

## Kortvalg

| Nøkkel | Betydning |
| --- | --- |
| `entity` | Påkrevd: sensoren for projisert timegjennomsnitt. |
| `kostnad_entity` | Valgfri kostnadssensor; finnes automatisk på samme enhet. |
| `maks_kw` | Skalatopp, standard 15 kW. Rundes opp til nærmeste lesbare verdi. |
| `stil` | `geha` (lineær, standard) eller `gossen` (komprimert mot toppen). |
| `tittel` | Valgfri overskrift. |

## Ressurser i YAML-modus

Kortressursen registreres automatisk. Unntaket er når du bruker Lovelace-ressurser i `configuration.yaml`. Da legger du den inn selv:

```yaml
lovelace:
  resources:
    - url: /effektvakt-static/effektvakt-card.js?v=0.5.0
      type: module
```

Sett `v` til installert versjon fra `manifest.json`, og oppdater ved oppgradering.

## Feilsøking

| Problem | Sjekk |
| --- | --- |
| Kortet mangler eller viser «Konfigurasjonsfeil» | Se Innstillinger → Dashbord → Ressurser og YAML-oppsettet over. Last siden på nytt uten cache. |
| «Fikk ikke hentet skiven» | Kontroller `entity` og integrasjonens oppstartslogg. Kortet prøver igjen automatisk. |
| Ingen trinn er merket | Kontroller kostnadssensoren, eller sett `kostnad_entity` eksplisitt. |
| Trekanten står for høyt | Den husker det høyeste snittet til månedsskiftet. Vil du nullstille den før, slett den fra nettleserens `localStorage`. |

Utvikling og prøvebenk står i [utviklerguiden](development.md#prøve-lovelace-kortet).

[^trekant]: I en ny nettleser starter den på verdien fra sensoren.
