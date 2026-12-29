# Effektvakt

[Norsk](README.md) · English

<!-- ha-marketplace:exclude-start -->
<p align="center">
  <a href="https://www.home-assistant.io/integrations/marketplace/"><img src="https://img.shields.io/badge/Marketplace-Add_from_link-41BDF5.svg" alt="Marketplace: Add from link"></a>
  <a href="https://github.com/fredrik-lindseth/hacs-effektvakt/releases/latest"><img src="https://img.shields.io/github/v/release/fredrik-lindseth/hacs-effektvakt" alt="Release"></a>
  <a href="https://github.com/fredrik-lindseth/hacs-effektvakt/actions/workflows/ci.yml"><img src="https://github.com/fredrik-lindseth/hacs-effektvakt/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/fredrik-lindseth/hacs-effektvakt/actions/workflows/validate.yml"><img src="https://github.com/fredrik-lindseth/hacs-effektvakt/actions/workflows/validate.yml/badge.svg" alt="HACS Validation"></a>
  <a href="https://app.codecov.io/gh/fredrik-lindseth/hacs-effektvakt"><img src="https://codecov.io/gh/fredrik-lindseth/hacs-effektvakt/branch/main/graph/badge.svg" alt="Codecov"></a>
</p>
<!-- ha-marketplace:exclude-end -->

Effektvakt projects your average consumption for the current hour and warns when it could push you into a more expensive grid capacity tier. It is a Home Assistant integration for electricity customers in Norway.

## What could you save?

At BKK, moving down one tier from 5–10 to 2–5 kW saves **NOK 165 per month** at 2026 prices. Two to four such months mean NOK 330–660/year, about 2–4% of combined electricity and grid costs for an example home using 16,000 kWh/year. Five months mean NOK 825.

You only save when the average actually lands in a lower tier. In an example from BKK, a 1 kW lower top-three average would have saved NOK 330 across December 2025 and February 2026, while 600 W would not have been enough. EV charging, water heating and space heating are loads you may be able to shift. [Calculation and assumptions](docs/sparepotensial.md).

<p align="center">
  <img src="docs/bilder/skive-gossen.png" alt="Effektvakt dashboard card: an analogue demand monitor with a kW scale, monthly capacity prices and three indicators" width="420">
</p>

## How it works

Sensors show the projected hourly average, margin, risk, monthly top-three average and available reductions. You can settle for notifications, or let blueprints switch loads off for you. The load guard switches them back on, also after a restart.

Effektvakt supports tariffs that use the three highest hours from different days. If readings are missing or too old, the advice becomes unknown. The integration does not schedule by spot price, and [Strømkalkulator](https://github.com/fredrik-lindseth/Stromkalkulator) calculates grid charges, taxes and support schemes.

Setup, sensors and the card support Norwegian and English. Detailed guides are in Norwegian.

## Installation

Requires Home Assistant 2025.1.0 or newer.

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

To remove it again, follow the order in [Removing Effektvakt](docs/fjerning.md).

## Dashboard and load control

Add `custom:effektvakt-card` to your dashboard. [Card setup and indicators](docs/dashboard-kort.md).

<p align="center">
  <img src="docs/bilder/dashboard.png" alt="Dashboard with the demand dial, remaining-hour cards and weekly chart" width="900">
</p>

Register [loads](docs/laster.md) under Configure, and import [blueprints](docs/blueprints.md) for notifications or reductions.

**Do not let Effektvakt switch off anything that must stay on, such as a freezer, medical equipment or an alarm.** If Home Assistant stops while a load is off, the load stays off until Home Assistant is running again.

## Documentation

| Document | Contents |
| --- | --- |
| [Setup](docs/oppsett.md) | Configuration step by step |
| [Input sensors](docs/input-sensorer.md) | Sensor requirements and solar panels |
| [Loads](docs/laster.md) | Controllable loads and thresholds |
| [Blueprints](docs/blueprints.md) | Import, inputs and examples |
| [Dashboard card](docs/dashboard-kort.md) | Lovelace card |
| [Sensors](docs/sensorer.md) | All sensors and attributes |
| [Actions](docs/handlinger.md) | Actions for your own automations |
| [Load profiles](docs/lastprofiler.md) | Estimates of what a reduction gives |
| [Savings potential](docs/sparepotensial.md) | Monthly target, annual calculation and simulation |
| [Laundry during cheaper grid periods](docs/scenario-nattvask.md) | What shifting saves |
| [Norgespris or spot prices](docs/scenario-norgespris.md) | Price schemes and a higher Norgespris |
| [FAQ](docs/faq.md) | Water heater, EV and solar panels |
| [Troubleshooting](docs/feilsoking.md) | Unknown advice and other problems |
| [Limitations](docs/begrensninger.md) | Known limitations |
| [Removal](docs/fjerning.md) | The order to follow when removing it |

For developers and the curious: [development guide](docs/development.md) with tests and CI, [formulas](docs/beregninger.md), [tariff data](docs/dso.md), [physical panel concept](docs/fysisk-panel.md) and [example measurement report](docs/research/lastprofil-rapport.md).

## License

MIT. See [LICENSE](LICENSE).
