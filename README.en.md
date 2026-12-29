# Effektvakt

[Norsk](README.md) · English

<!-- ha-marketplace:exclude-start -->
<p align="center">
  <a href="https://www.home-assistant.io/integrations/marketplace/"><img src="https://img.shields.io/badge/Marketplace-Add_from_link-41BDF5.svg" alt="Marketplace: Add from link"></a>
  <a href="https://github.com/fredrik-lindseth/hacs-effektvakt/releases/latest"><img src="https://img.shields.io/github/v/release/fredrik-lindseth/hacs-effektvakt" alt="Release"></a>
  <a href="https://github.com/fredrik-lindseth/hacs-effektvakt/actions/workflows/ci.yml"><img src="https://github.com/fredrik-lindseth/hacs-effektvakt/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/fredrik-lindseth/hacs-effektvakt/actions/workflows/validate.yml"><img src="https://github.com/fredrik-lindseth/hacs-effektvakt/actions/workflows/validate.yml/badge.svg" alt="HACS Validation"></a>
  <a href="https://github.com/fredrik-lindseth/hacs-effektvakt/attestations"><img src="https://img.shields.io/badge/GitHub-attestations-2ea44f.svg" alt="Attestations"></a>
  <a href="https://app.codecov.io/gh/fredrik-lindseth/hacs-effektvakt"><img src="https://codecov.io/gh/fredrik-lindseth/hacs-effektvakt/branch/main/graph/badge.svg" alt="Codecov"></a>
</p>
<!-- ha-marketplace:exclude-end -->

Effektvakt projects your average consumption for the current hour and warns when it could push you into a more expensive grid capacity tier. It is a Home Assistant integration for electricity customers in Norway.

## What could you save?

At BKK, moving from the 5–10 kW tier to 2–5 kW saves **NOK 165 per month**. Two to four such months mean NOK 330–660/year; five mean NOK 825. EV charging, water heating and space heating can provide flexibility to shift peaks.

This is conditional potential. For an example home using 16,000 kWh/year, NOK 330–660 represents about 2–4% of combined electricity and grid costs. See the [annual calculation and assumptions](docs/sparepotensial.md#hva-kan-det-bli-på-et-år).

## A savings example from BKK

A 1 kW lower top-three average would have reduced capacity charges by NOK 330 across December 2025 and February 2026; 600 W would not have been enough. Duration and reheating determine feasibility. [Historical figures and simulation](docs/sparepotensial.md).

<p align="center">
  <img src="docs/bilder/skive-gossen.png" alt="Effektvakt dashboard card: an analogue demand monitor with a kW scale, monthly capacity prices and three indicators" width="420">
</p>

## How it works

Sensors show the projected hourly average, margin, risk, monthly top-three average and available reductions. Use notifications or blueprints to control loads; the load guard retains responsibility for restoration across restarts.

Supports tariffs using the three highest hourly averages from different days. Missing or stale readings give unknown advice. Automatic spot-price scheduling is not implemented. [Strømkalkulator](https://github.com/fredrik-lindseth/Stromkalkulator) calculates grid charges, taxes and support schemes.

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

The code has the same access as Home Assistant itself. [Security](SECURITY.md) (in Norwegian) explains what you trust when you install it, which devices Effektvakt can control, and how to check for yourself.

To remove it again, follow the order in [Removing Effektvakt](docs/fjerning.md).

## Dashboard and load control

Add `custom:effektvakt-card` to your dashboard. [Card setup and indicators](docs/dashboard-kort.md).

<p align="center">
  <img src="docs/bilder/dashboard.png" alt="Dashboard with the demand dial, remaining-hour cards and weekly chart" width="900">
</p>

Register [loads](docs/laster.md) under Configure and import [blueprints](docs/blueprints.md) for notifications or reductions. Choose time limits to suit each load; [profiles](docs/lastprofiler.md) estimate the remaining-hour contribution.

## Quality and development

CI tests the promised minimum and current Home Assistant versions, checks the package with hacs/action and hassfest, and requires 95% combined test coverage. [Codecov](https://app.codecov.io/gh/fredrik-lindseth/hacs-effektvakt) publishes the reports. See the [development guide](docs/development.md) for environments and commands.

## Documentation

| Document | Contents |
| --- | --- |
| [Savings potential](docs/sparepotensial.md) | Monthly target and historical simulation |
| [Laundry during cheaper grid periods](docs/scenario-nattvask.md) | Consumption, timing and grid charges |
| [Norgespris or spot prices](docs/scenario-norgespris.md) | Price schemes and a higher Norgespris |
| [Load profiles](docs/lastprofiler.md) | Method, local analysis and interpretation |
| [Measurement report](docs/research/lastprofil-rapport.md) | Synthetic example and reporting guide |
| [Setup](docs/oppsett.md) | Configuration step by step |
| [Sensors](docs/sensorer.md) | Sensors and attributes |
| [Calculations](docs/beregninger.md) | Formulas and calculation logic |
| [Input sensors](docs/input-sensorer.md) | Sensor requirements and known sources |
| [Loads](docs/laster.md) | Controllable loads and thresholds |
| [Blueprints](docs/blueprints.md) | Import, inputs and examples |
| [Dashboard card](docs/dashboard-kort.md) | Lovelace card |
| [Physical panel](docs/fysisk-panel.md) | ESP32 panel concept, not built |
| [Limitations](docs/begrensninger.md) | Known limitations |
| [DSO data](docs/dso.md) | Tariff data and updates |
| [Development](docs/development.md) | Developer guide |
| [Actions](docs/handlinger.md) | Actions for your own automations |
| [Troubleshooting](docs/feilsoking.md) | Unknown advice and other problems |
| [Removal](docs/fjerning.md) | Removing Effektvakt safely |
| [FAQ](docs/faq.md) | Frequently asked questions |

## License

MIT. See [LICENSE](LICENSE).
