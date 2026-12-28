# Fjerne Effektvakt

Er en last kuttet når du fjerner Effektvakt, må den komme på igjen først. Lastvernet virker til Home Assistant stopper, også etter at oppsettet er slettet, men ikke etter en omstart uten integrasjonen. Følg derfor rekkefølgen:

1. Slå av automasjonene du har laget fra [blueprintene](blueprints.md). Da kommer det ingen nye kutt.
2. Vent til lastene er på igjen, senest ved neste hele time. Er en bryter eller termostat utilgjengelig, venter lastvernet til den svarer.
3. Slett oppsettet under **Settings → Devices & Services → Effektvakt**. Har du flere oppsett, slett alle.
4. Åpne Effektvakt i **Settings → Marketplace**, og velg **Uninstall** i menyen med tre prikker. Før Home Assistant 2026.11 fjerner du den i HACS. Er den installert manuelt, sletter du mappen `/config/custom_components/effektvakt`.
5. Start Home Assistant på nytt.

**Delete and uninstall** i Marketplace gjør steg 3 og 4 samlet. Bruk det først når lastene er på.

Har du alt startet på nytt mens en last var kuttet, må du slå den på selv. For en termostat setter du temperaturen tilbake.

## Rydd opp selv

- Slett automasjonene, og deretter blueprintene du har importert.
- Ta Effektvakt-kortet ut av dashbordene.
- Fjern linjen med `/effektvakt-static/effektvakt-card.js` hvis du har Lovelace-ressurser i `configuration.yaml`. Ellers forsvinner ressursen når det siste oppsettet slettes.

Dagsmaksene og meldingene i Reparasjoner slettes sammen med oppsettet, så et nytt oppsett starter uten dagsmaksene fra det gamle. Lastvernets egen fil i `/config/.storage` blir liggende, fordi den trengs hvis en last er kuttet. Den brukes ikke uten integrasjonen.
