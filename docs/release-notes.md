# Release-noter

Release-noten vises når brukeren åpner oppdateringen i Home Assistant. Leseren har alt installert integrasjonen, så skriv hva som er nytt siden forrige versjon, og bare det brukeren må gjøre for å oppgradere. Oppsett og valgfrie blueprints står i README.

Skriv hele avsnitt og listepunkter på én linje, med vanlige ord og konkrete endringer. Lengden følger endringene. Første release beskriver hva brukeren får, men sjekk tidligere manifestversjoner i git før du kaller en release den første.

Kilden er den daterte versjonsseksjonen i `CHANGELOG.md`. Merk bare brukerrelevante punkter med `<!--kort-->`. Nødvendige handlinger står under `### Dette må du gjøre selv` og løftes først. Testtall, CI, refaktorering og datakildepinner hører hjemme i full CHANGELOG eller utviklerdokumentasjonen.

Commit-logg, SHA-er og byggedetaljer skal ikke i noten. Tagg, ZIP og attestasjon kontrolleres for seg, se [SECURITY.md](../SECURITY.md).

Før publisering:

```bash
just release-note 0.4.0
just release-plan
```

Les noten slik brukeren møter den. Hvert punkt skal si hva brukeren får, merker eller må gjøre. En kort overskrift gjør ikke et langt teknisk avsnitt kort.

Push til `main` kjører CI. Er testene, HA-versjonsmatrisen, dekning, kvalitet, HACS og hassfest grønne, **publiseres den daterte versjonen**. En versjon uten dato slippes ikke.

Etter publisering:

```bash
just release-verify v0.4.0
```
