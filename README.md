# Terminus BYOS for Home Assistant

[![Release](https://img.shields.io/github/v/release/lorenzo-deluca/ha-terminus-byos)](https://github.com/lorenzo-deluca/ha-terminus-byos/releases)
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories)
[![Tests](https://github.com/lorenzo-deluca/ha-terminus-byos/actions/workflows/tests.yaml/badge.svg)](https://github.com/lorenzo-deluca/ha-terminus-byos/actions/workflows/tests.yaml)
[![Validate](https://github.com/lorenzo-deluca/ha-terminus-byos/actions/workflows/validate.yaml/badge.svg)](https://github.com/lorenzo-deluca/ha-terminus-byos/actions/workflows/validate.yaml)

Monitor and control [TRMNL](https://usetrmnl.com) e-ink displays that run on your own
[Terminus](https://github.com/usetrmnl/byos_hanami) server (TRMNL's open-source
"bring your own server").

The integration logs in to Terminus with your web login and polls its API every
2 minutes. It needs no add-on and no cloud.

> Not affiliated with TRMNL. TRMNL is a trademark of its owners.

## Features

- **Battery**: percentage (from the device's fuel gauge, or estimated from voltage
  on TRMNL OG), "battery low" and "charging" sensors, and per-device calibration.
- **Connectivity**: last check-in, Wi-Fi signal, and an **Online** sensor that knows
  the sleep schedule, so a sleeping display is not reported offline.
- **Control**: refresh rate, playlist, sleep mode and its start and end times,
  firmware auto-update.
- **Content**: the screen the device is showing (name and image preview), and
  services that rewrite playlists and update or delete screens.
- **Firmware**: an update entity that compares the device with the newest firmware
  Terminus holds.
- **Blueprints**: notifications, a refresh rate that follows presence, and a
  playlist that follows a condition.

## Requirements

- Home Assistant 2026.10 or newer (the integration icon needs a release that serves custom brand images).
- A Terminus server whose API accepts a login (`POST /login`) and has the endpoints
  `/api/devices`, `/api/playlists` and `/api/screens`.

## Installation

### HACS

1. Open HACS, then **⋮ → Custom repositories**.
2. Add `https://github.com/lorenzo-deluca/ha-terminus-byos` with type **Integration**.
3. Install **Terminus BYOS** and restart Home Assistant.

### Manual

Copy `custom_components/terminus_byos` into your `config/custom_components/` folder,
then restart Home Assistant.

## Setup

**Settings → Devices & services → Add integration → Terminus BYOS**, then enter:

| Field | Example |
|---|---|
| Server URL | `http://192.168.1.10:2300` |
| Email | the user you log in to Terminus with |
| Password | that user's password |

Each Terminus device becomes a Home Assistant device. If the server login changes,
Home Assistant asks you to re-authenticate. To change the address, use
**Reconfigure**.

### Options

Open **Configure** on the integration:

| Option | Default | What it does |
|---|---|---|
| Voltage of a full battery | 4.20 V | The voltage the device reports at rest after a full charge. See [Battery](#battery). |
| Low battery threshold | 20 % | Below this level the **Battery low** sensor turns on. |

## Entities

One set per device. Entities marked *off* are disabled by default; enable them under
the device page.

| Entity | Type | Notes |
|---|---|---|
| Battery | sensor | %. Attributes: `voltage`, `source` (`device` or `voltage`), `full_voltage` |
| Battery low | binary sensor | Below the threshold and not on USB. Attribute: `threshold` |
| Charging | binary sensor | From the device, or inferred from the voltage on TRMNL OG (see below) |
| Online | binary sensor | Off after 3 missed refresh intervals (at least 15 min); sleep hours are not counted. Attributes: `minutes_since_seen`, `offline_after_minutes` |
| Signal strength | sensor | dBm |
| Last seen | sensor | Time of the last check-in |
| Current screen | sensor | Attributes: `screen_id`, `screen_name`, `playlist`, `playlist_screens` |
| Screen | image | Preview of the current screen |
| Refresh rate | number | Seconds between check-ins (60–86400) |
| Playlist | select | Playlist assigned to the device |
| Sleep mode | switch | Terminus sleep schedule |
| Sleep start time / Sleep end time | time | |
| Firmware auto update | switch | |
| Firmware | update | Read-only: shows installed and newest version |
| Firmware version | sensor | |
| Wi-Fi band, Wake reason, Wake duration | sensor | *off*, diagnostic |

A new refresh rate, playlist or sleep setting reaches the device at its **next
check-in**. Home Assistant cannot wake a sleeping display.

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
(case-insensitive); a screen can also be given by id.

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

### `terminus_byos.update_screen`

Replaces a screen's HTML `content` or image `uri`, or renames it (`label`).
Terminus renders the screen again. Useful for the built-in **Sleep** screen,
which Terminus creates once and then reuses:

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
| Low battery notification | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Florenzo-deluca%2Fha-terminus-byos%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fterminus_byos%2Flow_battery_notify.yaml) |
| Device offline notification | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Florenzo-deluca%2Fha-terminus-byos%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fterminus_byos%2Foffline_notify.yaml) |
| Refresh rate by presence and power | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Florenzo-deluca%2Fha-terminus-byos%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fterminus_byos%2Fadaptive_refresh.yaml) |
| Playlist by condition (e.g. workday) | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Florenzo-deluca%2Fha-terminus-byos%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fterminus_byos%2Fplaylist_switch.yaml) |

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

## Development

```bash
pip install -r requirements_test.txt pytest-cov ruff
pytest --cov=custom_components.terminus_byos
ruff check . && ruff format --check .
```

Releases: publish a GitHub release tagged `vX.Y.Z`. The workflow writes the
version into `manifest.json` and attaches `terminus_byos.zip`, which HACS installs.

## Credits and license

Based on [homeassistant-terminus-battery](https://github.com/TobiasGrothmann/homeassistant-terminus-battery)
by Tobias Grothmann. Licensed under the [GNU GPL v3](LICENSE), like the original.
