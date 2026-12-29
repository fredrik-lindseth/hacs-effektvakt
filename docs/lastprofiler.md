# Lastprofiler

En lastprofil anslår hvor lenge en last ellers ville stått på, og dermed hvor mye et kutt tar bort resten av timen. Den er valgfri. Anslaget bygger på siste uke eller tall du skriver inn, så vær og nye vaner kan gjøre det feil.

## Effekt, påandel og energi

En last på 2 000 W med 15 % arbeidssyklus bruker 300 W i gjennomsnitt, altså 0,3 kWh per time. Et kutt mens den varmer, tar likevel bort 2 kW.

## Profiler inne i Home Assistant

Velg **Av**, **Historikk (siste sju dager)** eller **Manuell** når du oppretter eller endrer en last under Konfigurer.

| Valg | Grunnlag |
| --- | --- |
| Historikk | Effektsensor i recorder; oppdateres ved oppstart og hver time. Egne kutt holdes utenfor læringen. |
| Manuell | Nominell W og arbeidssyklus; typisk påtid er valgfri. |

Feiler henting fra recorder, brukes siste profil i inntil 24 timer. Maks kuttvarighet begrenser bare anslaget, ikke selve kuttet, så skriv samme tid som i blueprinten. Resultatet står i [en egen sensor](sensorer.md#lastprofiler-og-estimert-kuttenergi) i kWh.

**Bruk lastprofiler i kuttvurderingen** er av som standard. Slår du den på, bruker kuttvurderingen anslaget for målte laster som er på. Laster uten profil regnes som på resten av timen. Manuelle profiler uten måling teller ikke, de er bare til planlegging. Profilene velger ikke hvilken last som kuttes.

## Kjør analysen selv

Du kan regne ut hvor mye og hvor lenge en last faktisk går, med et eget verktøy i repoet. [Bruksanvisningen](development.md#analysere-lastprofiler) står i utviklerguiden, og [målerapporten](research/lastprofil-rapport.md) er et eksempel på resultatet.

### Eksporter historikken fra Home Assistant

Verktøyet kan [hente historikken](development.md#hente-historikk) for deg. Filen viser når dere bruker strøm, så behold den lokalt.
