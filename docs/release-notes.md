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

`main` tar ikke imot direkte push, heller ikke fra eieren. Commit på en gren, push grenen, åpne en PR mot `main` og vent til `Releaseport` er grønn. Grenen må være oppdatert mot `main`. Godkjenning kreves ikke.

**Mergen slipper den daterte versjonen.** Den starter `release.yml`, som kjører CI på nytt for mergecommiten og publiserer når testene, HA-versjonsmatrisen, dekning, kvalitet, HACS og hassfest er grønne. En versjon uten dato slippes ikke.

- Bruk merge eller squash. GitHub signerer ikke commitene når du velger rebase, og da stemmer ikke [SECURITY.md](../SECURITY.md) lenger.
- Ikke skriv `[skip ci]`. I siste commit på grenen gjør det at `Releaseport` aldri kjører, så PR-en blir stående til du pusher en ny commit. I mergecommiten gjør det at `release.yml` ikke starter.

ZIP-en og attestasjonen som `effektvakt.zip.intoto.jsonl` lastes opp til et utkast og leses tilbake før utgivelsen publiseres. En låst utgivelse kan ikke få filer i ettertid.

Etter publisering:

```bash
just release-verify v0.4.0
```
