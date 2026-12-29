# Fysisk panel

**Dette er en skisse. Panelet er ikke bygget eller prøvd.** Det skal vise projisert timegjennomsnitt fra Home Assistant over wifi på et analogt DC-instrument.[^original] [ESPHome-oppsettet](../esphome/effektvakt-panel.yaml) er validert med ESPHome 2026.5.1, men motstandsverdiene må kontrolleres mot instrumentet ditt.

Alt er lavspenning. **Panelet skal aldri kobles til strømnettet eller en strømtransformator.**

## Deleliste

| Del | Krav |
| --- | --- |
| Panelmeter | Dreispoleverk for DC, fullutslag høyst 1 mA. |
| ESP32 | Klassisk WROOM/WROVER eller S2 med DAC; ikke C3/C6/S3. |
| Seriemotstand og trim | For 1 mA-eksemplet: 2,2 kΩ fast, 1/4 W, og flerdreid 2 kΩ trimpot. |
| Strømforsyning | USB 5 V, 1 A. |
| Montering | Koblingsbrett, kabinett, stiv skiveplate og veggfeste. |
| Valgfri pekepinn | 0,3–0,5 mm svart styren/messing, M2-skrue og nylonskive. |

### Krav til instrumentet

Sjekk fullutslagsstrøm, spolemotstand, størrelse, akselplassering og utslagsvinkel før du bygger. Skiven er 100 × 100 mm, med navet 50 mm fra venstre og 90 mm fra toppen. Standard sveip er 100°; har instrumentet et annet, endrer du `VINKEL_SVEIP` i `faceplate.py`.

## Kobling

```text
GPIO25 ──[ 2,2 kΩ ]──[ trim 2 kΩ ]──(+) instrument (−)── GND
```

**Koble aldri instrumentet direkte til pinnen.** Ved 3,3 V og 1 mA trengs omtrent 3,3 kΩ totalt, inkludert spolen. Med en annen fullutslagsstrøm må verdiene regnes på nytt. ESP32-S2 bruker GPIO17/GPIO18; endre `dac_pin` tilsvarende.

### Oppløsning og oppdatering

DAC har 256 trinn, omtrent 59 W per trinn på 15 kW-skala. HA oppdaterer hvert 15.–60. sekund.

## Programvare

```bash
cp esphome/secrets.example.yaml esphome/secrets.yaml
$EDITOR esphome/secrets.yaml
esphome config esphome/effektvakt-panel.yaml
esphome run esphome/effektvakt-panel.yaml
```

Legg den til som ESPHome-enhet i HA, og sett `maks_kw` lik trykt skalatopp. Mister panelet forbindelsen med HA, eller er sensoren utilgjengelig, går viseren til null innen 30 sekunder.

## Kalibrering

1. Sett trimpotten til maksimal motstand før første oppstart.
2. Slå på kalibreringsmodus, velg 0 % og still mekanisk nullpunkt.
3. Velg 100 % og trim til siste skalamerke.
4. Kontroller 0 % igjen og deretter 50 % midt på skalaen.
5. Slå av kalibreringsmodus og sammenlign med HA-sensoren.

### Kryss mot en kjent verdi

Likt avvik overalt tyder på nullpunktet, avvik som vokser med utslaget på fullskala. Er bare midten feil, sjekk skiveplassering og aksel. Kommer viseren ikke til fullt utslag, kontroller seriemotstanden. Går den for langt etter trimming, reduser `dac_maks`.

## Skiven

```bash
python3 scripts/export_faceplate.py --liste
python3 scripts/export_faceplate.py --dso bkk --out geha-bkk.svg
python3 scripts/export_faceplate.py --dso bkk --png
```

`--maks-kw` rundes opp til en lesbar skalatopp. Bruk den avrundede verdien også i ESPHome.

### Fra SVG til plate

Skiven skal være 100 × 100 mm ved utskrift, tilsvarende viewBox `0 0 1000 1000`. Gjør tekst om til baner før trykk eller gravering, og bruk en stiv plate med matt overflate. [Eksportdetaljer](development.md#eksportere-geha-meter-skiven).

## Den svarte viseren

På panelet er den svarte viseren en grensemarkør du stiller for hånd. Fest pekepinnen med friksjon over akselen og sett den på trinngrensen du vil holde. På dashbordkortet viser den svarte viseren derimot effekten akkurat nå.

## Valgfri variant med to instrumenter

Et ekstra instrument kan vise effekten akkurat nå via GPIO26 (GPIO18 på S2), med egen motstand og trim. Aktiver de kommenterte blokkene under `output:` og `sensor:` i ESPHome-filen, og velg effektsensoren din. Viser den allerede kW, fjerner du divisjonen på 1 000. Begge instrumentene bruker samme `maks_kw`.

## Montering

Kontroller wifi-dekning, plass til USB-kabel og at viseren går fritt. Hold strømforsyningen utenfor kassen.

[^original]: Det gamle instrumentet målte selv strømmen i én fase. Dette panelet måler ingenting og viser bare tallet fra sensoren.
