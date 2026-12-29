# Bidra

## Priser og nettselskap

Prisene hentes fra [fri-nettleie](https://github.com/kraftsystemet/fri-nettleie). Er en pris feil eller mangler nettselskapet ditt, [meld fra der](https://github.com/kraftsystemet/fri-nettleie/issues) med lenke til prislisten. Så lenge kan du bruke [Egendefinert](dso.md#egendefinert-dso).

Er prisen riktig i fri-nettleie, men feil i Effektvakt, [meld fra her](https://github.com/fredrik-lindseth/hacs-effektvakt/issues).

## Feil

[Meld feilen](https://github.com/fredrik-lindseth/hacs-effektvakt/issues) og legg ved [diagnostikkfilen](feilsoking.md#last-ned-diagnostikk). Sårbarheter meldes slik det står i [SECURITY.md](../SECURITY.md).

## Kode

[Utviklerguiden](development.md) forklarer hvordan koden er delt opp. Kjør `just test` før du sender en PR, og se [Testing](testing.md) for hva endringen din ellers trenger. Kode, kommentarer og docs er på norsk.

Effektvakt sier fra om og styrer laster mot kapasitetstrinnet. Nettleie, strømstøtte og Norgespris hører til [Strømkalkulator](https://github.com/fredrik-lindseth/Stromkalkulator), og valg av billigste tidspunkt hører til egne automasjoner.
