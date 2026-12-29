# Sikkerhet og verifisering

## Hva du stoler på når du installerer

Home Assistant kjører egendefinerte integrasjoner uten sandkasse. Koden her har samme tilgang som Home Assistant selv, både til hjemmet ditt og til dataene dine. [Dokumentasjonen for Marketplace](https://www.home-assistant.io/integrations/marketplace/) sier at Home Assistant-prosjektet ikke tester, reviderer eller støtter det som ligger der, og at du installerer på egen risiko.

Du må stole på vedlikeholderen og GitHub-kontoen bak repoet. Det er én vedlikeholder, og en push til `main` blir en utgivelse når versjonen har fått dato i endringsloggen og de automatiske testene er grønne. Attestasjonen viser hvilken commit ZIP-filen er bygget fra, ikke at innholdet i commiten er trygt. Commits på `main` etter `9ab9d49` (6. desember 2026) er signert. Eldre commits er usignert.

### Enhetene Effektvakt kan styre

Effektvakt kan slå brytere (`switch`) av og på og endre temperaturen på termostater (`climate`). Integrasjonen kaller ingen andre tjenester. Det skjer bare gjennom handlingen `effektvakt.styr_last`, som blueprintene bruker. Uten en automasjon, et script eller en bruker som ber om kutt, styrer Effektvakt ingenting.

- Handlingen godtar alle brytere og termostater i Home Assistant, ikke bare lastene i oppsettet. Velg derfor ikke en bryter som må stå på, for eksempel til fryser, medisinsk utstyr eller alarm.
- Bare brytere som står på, og termostater som står høyere enn temperaturen under kuttet, blir kuttet. Den temperaturen kan ikke settes under 5 °C.
- Lasten kobles inn igjen ved neste hele time eller etter lengste kuttid, det som kommer først. Det virker også om beregningene stopper eller oppsettet slettes.
- Stopper Home Assistant under et kutt, forblir lasten av til Home Assistant er oppe igjen. Kommer den ikke opp, eller er Effektvakt fjernet før omstarten, må du slå på lasten selv. Se [Fjerne Effektvakt](docs/fjerning.md).
- Hovedbryteren stopper bare automasjoner der den er valgt. Den hindrer nye kutt, ikke gjeninnkobling.
- Brukere med bare lesetilgang blir avvist. Andre brukere og automasjoner kan be om kutt av laster de ellers har lov til å styre.

Effektvakt erstatter ikke sikringer, termostater eller andre elektriske vern.

### Data og nettverk

Effektvakt gjør ingen nettverkskall og installerer ingen Python-pakker. Integrasjonen leser sensorene du velger, og siste ukes historikk for laster med automatisk profil. Målinger og aktive kutt lagres i Home Assistants egen lagringsmappe.

Kortet laster ingenting fra andre nettsteder og styrer ingen enheter. Det henter skiven med én lesende kommando, som alle innloggede brukere kan bruke og som viser nettselskap og kapasitetstrinn. Månedens høyeste verdi huskes i nettleseren. Effektvakt legger kortet til i dashbordressursene og fjerner det når det siste oppsettet slettes. Selve kortfilen kan hentes uten innlogging, men inneholder ingen data fra hjemmet ditt.

Diagnostikkfilen bygges fra en liste over tillatte felt, uten navn og entitets-ID-er. Den inneholder forbrukstall og nettselskap, så les den før du deler den.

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

Fra klonen kan du bygge ZIP-filen på nytt. Bruk taggen du lastet ned, og oppgi stien til den nedlastede filen. De to summene skal være like. Mangler `shasum` på Linux, bruk `sha256sum`.

```bash
python3 scripts/release_publish.py build --sha v0.5.0 --output /tmp/effektvakt.zip
shasum -a 256 ~/Downloads/effektvakt.zip /tmp/effektvakt.zip
```

`just release-verify v0.5.0` kontrollerer tagg, ZIP-fil og attestasjon samlet. Den krever [just](https://github.com/casey/just) og GitHub CLI. Se også [releaseflyten](docs/release-notes.md).

Den samlede kontrollen feiler for v0.4.0. Historikken i repoet ble skrevet om etter den utgivelsen, så attestasjonen viser til en commit taggen ikke lenger peker på. ZIP-filen er lik et nytt bygg fra dagens tagg.

## Rapportere sikkerhetsproblemer

Feil råd, manglende sensorer og laster som kuttes for ofte eller sent, er vanlige feil. Meld dem som en [sak på GitHub](https://github.com/fredrik-lindseth/hacs-effektvakt/issues).

En sårbarhet er noe som gir andre tilgang de ikke skal ha. Det kan være at noen kan styre en enhet de ellers ikke har lov til å styre, at Effektvakt kaller noe annet enn det som står her, at diagnostikken røper navn eller entitets-ID-er, eller at en utgivelse inneholder noe som ikke finnes i repoet. Meld den [privat på GitHub](https://github.com/fredrik-lindseth/hacs-effektvakt/security/advisories/new), ikke i en offentlig sak.
