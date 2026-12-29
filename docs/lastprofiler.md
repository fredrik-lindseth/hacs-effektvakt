# Lastprofiler

En lastprofil anslår hvor lenge en last ellers ville stått på, og dermed hvor mye et kutt tar bort resten av timen. Den er valgfri. Anslaget bygger på siste uke eller tall du skriver inn, så vær og nye vaner kan gjøre det feil.

## Effekt, påandel og energi

En last på 2 000 W med 15 % arbeidssyklus bruker 300 W i gjennomsnitt, altså 0,3 kWh per time. Mens den varmer, kan du kutte 2 kW, men hvor mange kWh det blir, avhenger av hvor lenge den ellers ville stått på.

## Profiler inne i Home Assistant

Velg **Av**, **Historikk (siste sju dager)** eller **Manuell** når du oppretter eller endrer en last under Konfigurer.

| Valg | Grunnlag |
| --- | --- |
| Historikk | Effektsensor i recorder; oppdateres ved oppstart og hver time. Egne kutt holdes utenfor læringen. |
| Manuell | Nominell W og arbeidssyklus; typisk påtid er valgfri. |

Feiler henting fra recorder, brukes siste profil i inntil 24 timer. Maks kuttvarighet begrenser bare anslaget, ikke selve kuttet, så skriv samme tid som i blueprinten. Resultatet står i [en egen sensor](sensorer.md#lastprofiler-og-estimert-kuttenergi) i kWh.

**Bruk lastprofiler i kuttvurderingen** er av som standard. Slår du den på, bruker kuttvurderingen anslaget for målte laster som er på. Laster uten profil regnes som på resten av timen, og manuelle profiler uten måling teller ikke, de er bare til planlegging. Profilene velger ikke hvilken last som kuttes, og de planlegger ikke gjenoppvarmingen.

## Kjør analysen selv

Verktøyet trenger Python 3.11 eller nyere, men ikke Home Assistant. Dette er en kunstig `profil.json` med én hel påperiode på tjue minutter:

```json
{
  "punkter": [
    {"tid": "2026-01-01T00:00:00+01:00", "watt": 0},
    {"tid": "2026-01-01T00:10:00+01:00", "watt": 300},
    {"tid": "2026-01-01T00:30:00+01:00", "watt": 0},
    {"tid": "2026-01-01T01:00:00+01:00", "watt": null}
  ],
  "vinduer": [["2026-01-01T00:00:00+01:00", "2026-01-01T01:00:00+01:00"]]
}
```

```bash
uv run --group unit python scripts/analyser_lastprofil.py profil.json --start 2026-01-01T00:00:00+01:00 --slutt 2026-01-01T01:00:00+01:00 --terskel-w 100 --allerede-paa-minutter 10 --minst-videre-minutter 5 > rapport.json
```

Resultatet er 100 Wh, 33,3 % påandel, 300 W når lasten er på, og én hel syklus. Den støtter også anslaget for restvarighet etter ti minutter. I `vinduer` kan du legge inn husets faktiske topptimer.

## Eksporter historikken fra Home Assistant

Lag et langvarig tilgangstoken i HA-profilen din, og bytt ut adresse, sensor og tidsrom. Verktøyet spør etter tokenet uten å vise det eller lagre det i shell-historikken.

```bash
uv run --group unit python scripts/hent_lastprofil.py --url https://ha.example --sensor sensor.example_power --start 2026-01-01T00:00:00+01:00 --slutt 2026-01-08T00:00:00+01:00 --utfil profil.json
uv run --group unit python scripts/analyser_lastprofil.py profil.json --start 2026-01-01T00:00:00+01:00 --slutt 2026-01-08T00:00:00+01:00 --terskel-w 100 > rapport.json
```

Bare `tid` og `watt` lagres, uten token, navn eller entitets-ID, og W/kW regnes om til W. Behold filen lokalt, for den viser når dere bruker strøm.

`HA_URL` og `HA_TOKEN` kan også settes i miljøet, men tokenet godtas ikke som kommandolinjeargument. Tidsavbruddet er 60 sekunder som standard, og omdirigering avvises. Er historikken tom, kan sensoren være utelatt fra recorder, dataene være slettet eller tilgangen mangle.

## Slik regner verktøyet

En måling gjelder fram til den neste, og lasten er aktiv når effekten er strengt over terskelen. Dekningen er andelen av målevinduet med kjent effekt. Den sier ikke om målingene er ferske, men med `--maks-hold-sekunder 600` blir en verdi ukjent etter ti minutter uten rapport.

Restvarigheten bygger bare på hele påperioder som er minst like lange som tiden lasten alt har stått på. Perioder med ukjent effekt eller over kanten av vinduet er ikke med, og det kan gi overvekt av korte sykluser. Tidspunktene må ha tidssone.

Et eksempel på ferdig analyse står i [målerapporten](research/lastprofil-rapport.md). Hva som skjer når utsatt energi må inn igjen, står i [simuleringen](sparepotensial.md#regneeksempel-og-simulert-styring).
