# Handlinger

Effektvakt har tre handlinger du kan bruke i automasjoner, scripts og under **Utviklerverktøy → Handlinger**. `set_safety_buffer` og `reset_topp_3` gjelder alle Effektvakt-oppsett som er lastet. Er ingen lastet, stopper de med en feilmelding. Brukere som bare har lesetilgang i Home Assistant, blir avvist.

## Sett sikkerhetsmargin

`effektvakt.set_safety_buffer` endrer hvor stor margin i kW risikonivåene regner med.

| Felt | Krav | Verdi |
| --- | --- | --- |
| `kw` | Påkrevd | Tall fra 0,1 til 5 |

```yaml
action: effektvakt.set_safety_buffer
data:
  kw: 1.5
```

Verdien gjelder til integrasjonen lastes på nytt, for eksempel når Home Assistant starter eller du endrer innstillingene. Da gjelder marginen fra oppsettet igjen. En varig endring gjør du under **Configure** på integrasjonen.

## Nullstill topp-3

`effektvakt.reset_topp_3` sletter dagsmaksene Effektvakt har registrert denne måneden. Bruk den hvis en feil i måleren har gitt en topp som ikke fantes. Slettingen kan ikke angres, timene hentes ikke tilbake fra statistikken, og nettselskapets fakturagrunnlag endres ikke.

```yaml
action: effektvakt.reset_topp_3
```

## Styr last med gjeninnkoblingsvern

`effektvakt.styr_last` brukes av [lastkutt-blueprintene](blueprints.md#gjeninnkoblingsvern). Den kutter en last og kobler den inn igjen ved neste hele time eller når lengste kuttid er nådd, også etter omstart.

| Felt | Krav | Verdi |
| --- | --- | --- |
| `entity_id` | Påkrevd | `switch` eller `climate` som skal styres. En last som alt er av, overtas ikke. |
| `eier` | Påkrevd | Automasjonen som ber om kuttet. To automasjoner kan ikke eie samme kutt. |
| `kutt` | Påkrevd | `true` ber om kutt, `false` kobler inn igjen en last automasjonen eier. |
| `automatikk_switch` | Valgfri | Hovedbryter. Alt annet enn `on` hindrer nye kutt og ber om gjeninnkobling. |
| `max_off_minutes` | Valgfri | Lengste kutt, 1 til 240 minutter. Standard er 60. |
| `min_on_minutes` | Valgfri | Minste tid lasten står på før et nytt kutt, 1 til 30 minutter. Standard er 5. |
| `min_temp` | Valgfri | Setpunkt for `climate` under kuttet, 5 til 30 °C. Standard er 10. |

```yaml
action: effektvakt.styr_last
data:
  entity_id: switch.varmtvannsbereder
  eier: automation.kutt_bereder
  kutt: true
  max_off_minutes: 45
```
