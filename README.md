<p align="center">
  <img src="https://raw.githubusercontent.com/lorenzo-deluca/ha-terminus-byos/master/custom_components/terminus_byos/brand/icon.png" alt="Terminus BYOS" width="96">
</p>

<h1 align="center">Terminus BYOS for Home Assistant</h1>

<p align="center">
  Monitor and control <a href="https://usetrmnl.com">TRMNL</a> e-ink displays that run on your own
  <a href="https://github.com/usetrmnl/byos_hanami">Terminus</a> server, TRMNL's open-source "bring your own server".<br>
  Local polling, no add-on, no cloud.
</p>

<p align="center">
  <a href="https://github.com/lorenzo-deluca/ha-terminus-byos/releases"><img alt="Release" src="https://img.shields.io/github/v/release/lorenzo-deluca/ha-terminus-byos?sort=semver"></a>
  <a href="https://github.com/lorenzo-deluca/ha-terminus-byos/releases"><img alt="Downloads" src="https://img.shields.io/github/downloads/lorenzo-deluca/ha-terminus-byos/total"></a>
  <a href="https://hacs.xyz/docs/faq/custom_repositories"><img alt="HACS Custom" src="https://img.shields.io/badge/HACS-Custom-41BDF5.svg"></a>
  <img alt="Home Assistant 2026.10+" src="https://img.shields.io/badge/Home%20Assistant-2026.10%2B-18BCF2?logo=homeassistant&logoColor=white">
  <a href="https://github.com/lorenzo-deluca/ha-terminus-byos/actions/workflows/tests.yaml"><img alt="Tests" src="https://github.com/lorenzo-deluca/ha-terminus-byos/actions/workflows/tests.yaml/badge.svg"></a>
  <a href="https://github.com/lorenzo-deluca/ha-terminus-byos/actions/workflows/validate.yaml"><img alt="Validate" src="https://github.com/lorenzo-deluca/ha-terminus-byos/actions/workflows/validate.yaml/badge.svg"></a>
  <a href="LICENSE"><img alt="License: GPL-3.0" src="https://img.shields.io/github/license/lorenzo-deluca/ha-terminus-byos"></a>
  <a href="https://github.com/sponsors/lorenzo-deluca"><img alt="Sponsor" src="https://img.shields.io/static/v1?label=Sponsor&message=%E2%9D%A4&logo=GitHub&color=%23fe8e86"></a>
  <a href="https://www.buymeacoffee.com/lorenzodeluca"><img alt="Buy me a coffee" src="https://img.shields.io/badge/support-buymeacoffee-222222.svg"></a>
</p>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=lorenzo-deluca&repository=ha-terminus-byos&category=integration"><img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Open this repository in HACS"></a>
  <a href="https://my.home-assistant.io/redirect/config_flow_start/?domain=terminus_byos"><img src="https://my.home-assistant.io/badges/config_flow_start.svg" alt="Add the Terminus BYOS integration"></a>
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/lorenzo-deluca/ha-terminus-byos/master/docs/images/device-controls.png" alt="Device page: sensors, controls and activity" width="640">
</p>

> Not affiliated with TRMNL. TRMNL is a trademark of its owners.

## Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Setup](#setup)
- [Entities](#entities)
- [Battery](#battery)
- [Services](#services)
- [Blueprints](#blueprints)
- [Tips](#tips)
- [Contributing](#contributing)
- [Support](#support)

## Features

- **Battery**: percentage (from the device's fuel gauge, or estimated from voltage
  on TRMNL OG), "battery low" and "charging" sensors, and per-device calibration.
- **Connectivity**: last check-in, Wi-Fi signal, and an **Online** sensor that knows
  the sleep schedule, so a sleeping display is not reported offline.
- **Control**: refresh rate, playlist, sleep mode and its start and end times,
  firmware auto-update, and what the button on the back does.
- **Content**: the screen the device is showing (name and image preview), and
  services that pick the screen a playlist shows next, rewrite playlists, and
  create, update or delete screens.
- **Firmware**: an update entity that compares the device with the newest firmware
  Terminus holds.
- **Blueprints**: notifications, a refresh rate that follows presence, and a
  playlist that follows a condition.

| The screen on the display | Battery over a day |
|---|---|
| <img src="https://raw.githubusercontent.com/lorenzo-deluca/ha-terminus-byos/master/docs/images/screen-preview.png" alt="Preview of the screen the device is showing" width="420"> | <img src="https://raw.githubusercontent.com/lorenzo-deluca/ha-terminus-byos/master/docs/images/battery-history.png" alt="Battery sensor history" width="300"> |

## Requirements

- Home Assistant 2026.10 or newer (the integration icon needs a release that serves custom brand images).
- A Terminus server whose API accepts a login (`POST /login`) and has the endpoints
  `/api/devices`, `/api/playlists` and `/api/screens`.

## Installation

### HACS (recommended)

Click the button to open this repository in HACS on your Home Assistant:

[![Open this repository in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=lorenzo-deluca&repository=ha-terminus-byos&category=integration)

Then **Download**, and restart Home Assistant.

<details>
<summary>Without the button</summary>

1. Open HACS, then **⋮ → Custom repositories**.
2. Add `https://github.com/lorenzo-deluca/ha-terminus-byos` with type **Integration**.
3. Install **Terminus BYOS** and restart Home Assistant.

</details>

### Manual

Copy `custom_components/terminus_byos` into your `config/custom_components/` folder,
then restart Home Assistant.

## Setup

[![Add the Terminus BYOS integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=terminus_byos)

Or **Settings → Devices & services → Add integration → Terminus BYOS**, then enter:

| Field | Example |
|---|---|
| Server URL | `http://192.168.1.10:2300` |
| Email | the user you log in to Terminus with |
| Password | that user's password |

Each Terminus device becomes a Home Assistant device. If the server login changes,
Home Assistant asks you to re-authenticate. To change the address, use
**Reconfigure**.

<img src="https://raw.githubusercontent.com/lorenzo-deluca/ha-terminus-byos/master/docs/images/integration.png" alt="The integration page with one Terminus server and its device" width="640">

### Options

Open **Configure** on the integration:

| Option | Default | What it does |
|---|---|---|
| Voltage of a full battery | 4.20 V | The voltage the device reports at rest after a full charge. See [Battery](#battery). |
| Low battery threshold | 20 % | Below this level the **Battery low** sensor turns on. |

<img src="https://raw.githubusercontent.com/lorenzo-deluca/ha-terminus-byos/master/docs/images/options.png" alt="Options: voltage of a full battery and low battery threshold" width="360">

## Entities

One set per device. Entities marked *off* are disabled by default; enable them under
the device page.

| Entity | Type | Notes |
|---|---|---|
| Battery | sensor | %. Attributes: `voltage`, `source` (`device` or `voltage`), `full_voltage` |
| Battery low | binary sensor | Below the threshold and not on USB. Attribute: `threshold` |
| Charging | binary sensor | From the device, or inferred from the voltage on TRMNL OG (see below) |
| Online | binary sensor | Off after 3 missed refresh intervals (at least 15 min); sleep hours are not counted (in the Terminus server's time zone, as Terminus applies them). Attributes: `minutes_since_seen`, `offline_after_minutes` |
| Signal strength | sensor | dBm |
| Last seen | sensor | Time of the last check-in |
| Current screen | sensor | Attributes: `screen_id`, `screen_name`, `playlist`, `playlist_mode`, `playlist_screens` |
| Screen | image | Preview of the current screen |
| Refresh rate | number | Seconds between check-ins (60–86400) |
| Playlist | select | Playlist assigned to the device |
| Button action | select | What a short press of the button on the back does: next, previous, first or last screen, identify, screen wipe |
| Sleep mode | switch | Terminus sleep schedule |
| Sleep start time / Sleep end time | time | |
| Firmware auto update | switch | |
| Firmware | update | Read-only: shows installed and newest version |
| Firmware version | sensor | |
| Wi-Fi band, Wake reason, Wake duration | sensor | *off*, diagnostic |
| Touch bar | select | *off*. Tap or swipe, on devices with a touch bar |
| Display profile | select | *off*. Default, A or B: how the panel refreshes |
| Display compatibility | switch | *off*. Slower refreshes without flicker |
| Image timeout | number | *off*. Seconds the device waits for the image download |

Entities for settings your Terminus version does not report are not created.

A new setting reaches the device at its **next check-in**. Home Assistant cannot
wake a sleeping display.

<img src="https://raw.githubusercontent.com/lorenzo-deluca/ha-terminus-byos/master/docs/images/device-diagnostics.png" alt="Diagnostic entities: charging, firmware, last seen, signal, wake duration and reason, Wi-Fi band" width="320">

## Battery

TRMNL OG has no fuel gauge and sends only the cell voltage. Terminus shows a linear
estimate (3.0 V = 0 %, 4.2 V = 100 %). That estimate reads too high mid-range,
because the display shuts down around 3.3–3.4 V. This integration uses a LiPo
discharge curve instead (3.3 V = 0 %).

**Calibrate it once:**
1. Charge the device fully, for a few hours.
2. Unplug it and wait about an hour.
3. Read the `voltage` attribute of the Battery sensor.
4. Enter that value as **Voltage of a full battery** in the options.

Some units read well below 4.20 V when full (one TRMNL OG reads 4.07 V), and without
calibration they never show 100 %.

**Charging on TRMNL OG.** The device does not report USB power, so it is inferred from
the voltage:
- **On:** when the voltage jumps up between two check-ins (plugging in adds about 0.2 V).
- **Off:** when the voltage drops, or stops rising for an hour.

A full battery reads the same on USB as on its own, so a display left plugged in
after a full charge counts as on battery. That only means a slower refresh if you
use the adaptive refresh blueprint.

**Battery life** depends mostly on how often the device wakes. Each wake connects to
Wi-Fi and downloads an image, which takes 5–10 s. Changing pages every 2 minutes
drains the battery in one to three weeks, while a 15–60 minute refresh lasts months.

## Services

Screens and playlists are given by **label or name** as shown in Terminus
(case-insensitive), or by id. With more than one Terminus server configured, add
`config_entry_id` to say which one.

### `terminus_byos.set_playlist`

Creates a playlist, or replaces the screens of an existing one.

```yaml
action: terminus_byos.set_playlist
data:
  playlist: Weekdays
  screens: [Home, Agenda, Weather]
response_variable: result   # optional: {id, label, created, screen_ids}
```

To assign it to a device, select it on the **Playlist** entity.

Add `mode: manual` to make the playlist stay on one screen until you change it
(with `show_screen` or the button), or `mode: automatic` to move to the next
screen at every check-in.

### `terminus_byos.show_screen`

Makes a playlist jump to one of its screens. The device shows it at its next
check-in. A manual playlist then stays on it; an automatic one goes on from there.

```yaml
action: terminus_byos.show_screen
data:
  playlist: "{{ states('select.office_playlist') }}"
  screen: Weather
```

Every device on that playlist follows.

### `terminus_byos.create_screen`

Creates a screen from HTML `content` or an image `uri`. `playlist` adds it at
the end of a playlist.

```yaml
action: terminus_byos.create_screen
data:
  name: ha-dashboard
  label: Home Assistant
  content: "<main><h1>{{ states('sensor.outdoor_temperature') }} °C</h1></main>"
  playlist: Weekdays
```

- `model`: needed only when your devices are of different models.
- `dither: true`: for photos.
- `preprocessed: true`: the image is already sized and converted for the device.

### `terminus_byos.update_screen`

Replaces a screen's HTML `content` or image `uri`. Terminus renders the screen
again, so one of the two is required; `label`, `dither` and `preprocessed` can go
with it. Useful for the built-in **Sleep** screen, which Terminus creates once
and then reuses:

```yaml
action: terminus_byos.update_screen
data:
  screen: Sleep 1
  content: "<main style='background:#000;color:#fff'><h1>Good night</h1></main>"
```

### `terminus_byos.delete_screen`

Deletes a screen. Screens still in a playlist are refused, so remove them
from playlists first.

## Blueprints

| Blueprint | Import |
|---|---|
| Low battery notification | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Florenzo-deluca%2Fha-terminus-byos%2Fblob%2Fmaster%2Fblueprints%2Fautomation%2Fterminus_byos%2Flow_battery_notify.yaml) |
| Device offline notification | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Florenzo-deluca%2Fha-terminus-byos%2Fblob%2Fmaster%2Fblueprints%2Fautomation%2Fterminus_byos%2Foffline_notify.yaml) |
| Refresh rate by presence and power | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Florenzo-deluca%2Fha-terminus-byos%2Fblob%2Fmaster%2Fblueprints%2Fautomation%2Fterminus_byos%2Fadaptive_refresh.yaml) |
| Playlist by condition (e.g. workday) | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Florenzo-deluca%2Fha-terminus-byos%2Fblob%2Fmaster%2Fblueprints%2Fautomation%2Fterminus_byos%2Fplaylist_switch.yaml) |

**Refresh rate by presence and power** picks one rate, in this order:
1. Charging.
2. Someone in the room.
3. Someone at home.
4. Nobody at home.

The defaults are 2, 5, 15 and 60 minutes.

## Tips

- **Back button (TRMNL OG):** a short single click (under 1 s) wakes the device, and
  Terminus runs the device's **Command**, which by default moves to the next screen.
  You can change the command on the device page in Terminus.
  - Holding the button for 1–5 s runs the special function.
  - Holding it for 5–15 s opens the Wi-Fi portal.
  - Holding it for 15 s or more resets the device's credentials.
- **Debug logging:**
  ```yaml
  logger:
    logs:
      custom_components.terminus_byos: debug
  ```
- **Diagnostics** (device page → Download diagnostics) redact the credentials.

## Contributing

Issues and pull requests are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md).
Every change goes through a pull request with green checks (lint, tests,
hassfest, HACS).

## Support

If this integration is useful to you, you can support its development:

<a href="https://www.buymeacoffee.com/lorenzodeluca"><img src="https://www.buymeacoffee.com/assets/img/custom_images/yellow_img.png" alt="Buy Me A Coffee" width="150"></a>
or [sponsor me on GitHub](https://github.com/sponsors/lorenzo-deluca).

## Credits and license

Based on [homeassistant-terminus-battery](https://github.com/TobiasGrothmann/homeassistant-terminus-battery)
by Tobias Grothmann. Licensed under the [GNU GPL v3](LICENSE), like the original.
