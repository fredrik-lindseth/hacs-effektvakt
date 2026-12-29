# Sikkerhet og verifisering

## Kort fortalt

- Effektvakt kan slå brytere av og på og endre temperaturen på termostater. Det skjer bare når en automasjon, et skript eller en bruker ber om det.
- Integrasjonen bruker ikke nettet og installerer ingen Python-pakker.
- Home Assistant har ingen sandkasse. Alle egendefinerte integrasjoner får full tilgang, så du må stole på den som har laget dem.
- Du kan [sjekke koden](#sjekk-selv) og [kontrollere ZIP-filen](#verifiser-en-utgivelse) selv.
- Har du funnet en sårbarhet, [meld den privat](https://github.com/fredrik-lindseth/hacs-effektvakt/security/advisories/new).

## Hva du stoler på når du installerer

Home Assistant-prosjektet [tester eller støtter ikke](https://www.home-assistant.io/integrations/marketplace/) det som ligger i Marketplace. Du må stole på vedlikeholderen, som er én person, og på GitHub-kontoen bak repoet. Attestasjonen viser hvilken commit ZIP-filen er bygget fra, ikke at koden er trygg. Commits på `main` etter `9ab9d49` (6. desember 2026) er signert, eldre er usignert.

### Enhetene Effektvakt kan styre

All styring går gjennom handlingen `effektvakt.styr_last`, som blueprintene bruker.

- Den godtar alle brytere (`switch`) og termostater (`climate`), ikke bare lastene i oppsettet. Velg ikke noe som må stå på, som fryser, medisinsk utstyr eller alarm.
- Den kutter bare brytere som står på, og termostater som står høyere enn kuttemperaturen. Kuttemperaturen kan ikke settes under 5 °C.
- Lasten kobles inn igjen ved neste hele time eller etter lengste kuttid, det som kommer først, også om beregningene stopper eller oppsettet slettes. Unntaket er at en enhet som aldri svarer, [kan holde igjen de andre](docs/begrensninger.md#en-enhet-som-aldri-svarer-kan-holde-igjen-de-andre).
- Stopper Home Assistant under et kutt, står lasten av til Home Assistant er oppe igjen. Kommer den ikke opp, eller er Effektvakt [fjernet](docs/fjerning.md) før omstarten, må du slå på lasten selv.
- Hovedbryteren stopper bare nye kutt, og bare fra automasjoner der den er valgt.
- Brukere uten rett til å styre enheten i Home Assistant blir avvist. Automasjoner som starter av seg selv, har ingen bruker og blir ikke sjekket.

Effektvakt erstatter ikke sikringer eller andre elektriske vern.

### Data

Effektvakt leser sensorene du velger, og siste ukes historikk for laster med automatisk profil. Målinger og aktive kutt lagres i Home Assistant. Kortet laster ingenting fra andre nettsteder og styrer ingen enheter. Alle innloggede brukere kan hente skiven, som viser nettselskap og kapasitetstrinn. Diagnostikkfilen inneholder forbrukstall og nettselskap, så les den før du deler den.

### Sjekk selv

Beskrivelsen over gjelder fra v0.5.0. Klon repoet og velg versjonen du vil se på.

```bash
git clone https://github.com/fredrik-lindseth/hacs-effektvakt.git
cd hacs-effektvakt
git checkout v0.5.0
```

Disse søkene skal ikke gi treff. De ser etter nettverk og eksterne programmer, kjøring av tekst som kode, og nettverkskall, tjenestekall eller rå HTML i kortet.

```bash
grep -rnwE "aiohttp|requests|httpx|urllib|urllib3|socket|subprocess|async_get_clientsession" --include="*.py" custom_components/effektvakt
grep -rnwE "eval|exec|__import__|import_module|async_fire|states\.async_set" --include="*.py" custom_components/effektvakt
grep -nE "fetch\(|XMLHttpRequest|WebSocket|sendBeacon|callService|callApi|innerHTML|eval\(" custom_components/effektvakt/www/effektvakt-card.js
```

Det første søket under skal gi ett treff, det eneste stedet Effektvakt kaller en tjeneste. Det andre viser listen over tillatte kall.

```bash
grep -rn "async_call(" --include="*.py" custom_components/effektvakt
grep -A 2 "^TILLATTE_KALL" custom_components/effektvakt/lastvern.py
```

I [`manifest.json`](custom_components/effektvakt/manifest.json) skal `requirements` være tom. Søk finner ikke kode som er skjult med vilje, så se også hva som er endret mellom to utgivelser.

```bash
git diff v0.4.0 v0.5.0 -- custom_components/effektvakt
```

## Verifiser en utgivelse

Last ned `effektvakt.zip` fra [utgivelsen på GitHub](https://github.com/fredrik-lindseth/hacs-effektvakt/releases/latest). Det er denne filen Marketplace installerer, eller HACS før Home Assistant 2026.11. Kontroller [byggattestasjonen](https://docs.github.com/en/actions/security-for-github-actions/using-artifact-attestations/using-artifact-attestations-to-establish-provenance-for-builds) med GitHub CLI, og se etter `Verification succeeded!`.

```bash
gh attestation verify effektvakt.zip --repo fredrik-lindseth/hacs-effektvakt
```

Kommandoen krever at du er logget inn på GitHub. Ligger `effektvakt.zip.intoto.jsonl` ved utgivelsen, kan du laste den ned også og kontrollere uten innlogging. Filen er den samme attestasjonen.

```bash
gh attestation verify effektvakt.zip --bundle effektvakt.zip.intoto.jsonl --repo fredrik-lindseth/hacs-effektvakt
```

Fra klonen kan du bygge ZIP-filen på nytt. Bruk taggen du lastet ned, og oppgi stien til den nedlastede filen. De to summene skal være like. Mangler `shasum` på Linux, bruk `sha256sum`.

```bash
python3 scripts/release_publish.py build --sha v0.5.0 --output /tmp/effektvakt.zip
shasum -a 256 ~/Downloads/effektvakt.zip /tmp/effektvakt.zip
```

`just release-verify v0.5.0` kontrollerer tagg, ZIP-fil og attestasjon samlet. Den krever [just](https://github.com/casey/just) og GitHub CLI. Se også [releaseflyten](docs/release-notes.md).

Den samlede kontrollen feiler for v0.4.0. Historikken i repoet ble skrevet om etter den utgivelsen, så attestasjonen viser til en commit taggen ikke lenger peker på. ZIP-filen er lik et nytt bygg fra dagens tagg.

Nye utgivelser etter v0.4.0 [låses av GitHub](https://docs.github.com/en/code-security/supply-chain-security/understanding-your-software-supply-chain/immutable-releases) når de publiseres. Da kan verken taggen eller ZIP-filen byttes ut, men tittel og notater kan fortsatt endres. En låst utgivelse er merket «Immutable» under tittelen på utgivelsessiden. v0.4.0 er ikke låst.

## Rapportere sikkerhetsproblemer

Feil råd, manglende sensorer og laster som kuttes for ofte eller sent, er vanlige feil. Meld dem som en [sak på GitHub](https://github.com/fredrik-lindseth/hacs-effektvakt/issues).

En sårbarhet er noe som gir andre tilgang de ikke skal ha. Det kan være at noen kan styre en enhet de ellers ikke har lov til å styre, at Effektvakt kaller noe annet enn det som står her, at diagnostikken røper navn eller entitets-ID-er, eller at en utgivelse inneholder noe som ikke finnes i repoet. Meld den [privat på GitHub](https://github.com/fredrik-lindseth/hacs-effektvakt/security/advisories/new), ikke i en offentlig sak.
