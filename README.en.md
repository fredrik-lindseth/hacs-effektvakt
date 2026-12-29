# Effektvakt

[Norsk](README.md) · English

<!-- ha-marketplace:exclude-start -->
<p align="center">
  <a href="https://www.home-assistant.io/integrations/marketplace/"><img src="https://img.shields.io/badge/Marketplace-Add_from_link-41BDF5.svg" alt="Marketplace: Add from link"></a>
  <a href="https://github.com/fredrik-lindseth/hacs-effektvakt/releases/latest"><img src="https://img.shields.io/github/v/release/fredrik-lindseth/hacs-effektvakt" alt="Release"></a>
  <a href="https://github.com/fredrik-lindseth/hacs-effektvakt/actions/workflows/ci.yml"><img src="https://github.com/fredrik-lindseth/hacs-effektvakt/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/fredrik-lindseth/hacs-effektvakt/actions/workflows/codeql.yml"><img src="https://github.com/fredrik-lindseth/hacs-effektvakt/actions/workflows/codeql.yml/badge.svg" alt="CodeQL"></a>
  <a href="https://scorecard.dev/viewer/?uri=github.com/fredrik-lindseth/hacs-effektvakt"><img src="https://api.scorecard.dev/projects/github.com/fredrik-lindseth/hacs-effektvakt/badge" alt="OpenSSF Scorecard"></a>
  <a href="https://app.codecov.io/gh/fredrik-lindseth/hacs-effektvakt"><img src="https://codecov.io/gh/fredrik-lindseth/hacs-effektvakt/branch/main/graph/badge.svg" alt="Codecov"></a>
</p>
<!-- ha-marketplace:exclude-end -->

Effektvakt projects your average consumption for the current hour and warns when it could push you into a more expensive grid capacity tier. It is a Home Assistant integration for electricity customers in Norway.

## What could you save?

At BKK, moving down one capacity tier from 5–10 to 2–5 kW is worth **NOK 225 per month** from 1 January 2027. Two to four such months mean NOK 450–900/year, about 2–4% of electricity and grid costs for an example home using 16,000 kWh/year. You only save when the average actually lands in a lower tier. [Calculation](docs/sparepotensial.md).

<p align="center">
  <img src="docs/bilder/skive-gossen.png" alt="Effektvakt dashboard card: an analogue demand monitor with a kW scale, monthly capacity prices and three indicators" width="420">
</p>

## How it works

Grid companies base the capacity charge on the month's three highest hours from different days. Effektvakt shows where the current hour is heading and how much it can take. Use notifications only, or let a blueprint switch loads off. The load guard switches them back on, also after a restart.

Effektvakt does not schedule by spot price. [Strømkalkulator](https://github.com/fredrik-lindseth/Stromkalkulator) calculates grid charges, taxes and support.

## What you need

- Home Assistant 2025.1.0 or newer.
- A sensor for the power your home draws from the grid right now, for example from the AMS/HAN meter.
- A grid company that uses the average of the three highest hours. 69 of the 71 in the list do.

An energy meter improves the advice. [Sensor requirements](docs/input-sensorer.md).

## Installation

<!-- ha-marketplace:exclude-start -->
### From the Marketplace

Effektvakt is not in the Marketplace catalog, so you add it with a link. This requires the Marketplace to be connected to your GitHub account. Without that connection, you do not get updates either.

[![Open Effektvakt in the Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=fredrik-lindseth&repository=hacs-effektvakt&category=integration)

1. Use the button, or go to **Settings → Marketplace**, select **Add from link** and paste `https://github.com/fredrik-lindseth/hacs-effektvakt`.
2. Connect GitHub if the Marketplace asks for it.
3. Select **Install** on the Effektvakt page and restart Home Assistant.

If your Home Assistant is older than 2026.11, use [HACS](https://www.hacs.xyz/). The same button works there, or you can add the address under **Custom repositories** with type **Integration**.

### Manual installation

Download `effektvakt.zip` from the [latest release](https://github.com/fredrik-lindseth/hacs-effektvakt/releases/latest) and extract it into `/config/custom_components/effektvakt`. Restart Home Assistant.

### Add the integration
<!-- ha-marketplace:exclude-end -->

Once Effektvakt is installed and Home Assistant has restarted, add it under **Settings → Devices & Services → Add Integration → Effektvakt**. Choose your grid company and power sensor. [Setup](docs/oppsett.md).

[![Add Effektvakt](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=effektvakt)

The code has the same access as Home Assistant itself. [Security](SECURITY.md) (in Norwegian) explains what you trust when you install it, which devices Effektvakt can control, and how to check for yourself.

To remove it again, follow the order in [Removing Effektvakt](docs/fjerning.md).

## Dashboard and load control

Add `custom:effektvakt-card` to your dashboard. [Card setup and indicators](docs/dashboard-kort.md).

<p align="center">
  <img src="docs/bilder/dashboard.png" alt="Dashboard with the demand dial, remaining-hour cards and weekly chart" width="900">
</p>

Register [loads](docs/laster.md) under Configure, and import [blueprints](docs/blueprints.md) for notifications or reductions.

**Do not let Effektvakt switch off anything that must stay on, such as a freezer, medical equipment or an alarm.** If Home Assistant stops while a load is off, the load stays off until Home Assistant is running again.

## Documentation

- Usage: [sensors](docs/sensorer.md), [load profiles](docs/lastprofiler.md), [actions](docs/handlinger.md) and [grid companies](docs/dso.md)
- Savings: [laundry in cheaper periods](docs/scenario-nattvask.md) and [Norgespris or spot prices](docs/scenario-norgespris.md)
- Help: [FAQ](docs/faq.md), [troubleshooting](docs/feilsoking.md) and [limitations](docs/begrensninger.md)
- Development: [contributing](docs/contributing.md), [development guide](docs/development.md), [testing](docs/testing.md), [formulas](docs/beregninger.md) and [physical panel concept](docs/fysisk-panel.md)

Setup, sensors and the card support Norwegian and English. The guides are in Norwegian.

## License

MIT. See [LICENSE](LICENSE).
