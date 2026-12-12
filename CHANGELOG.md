# Changelog

## 0.5.1

### Fixed
- The Online sensor no longer reports a sleeping device as offline after its refresh rate is lowered. Terminus hands the new rate to the device only at its next check-in, so the device keeps sleeping with the old one until then; the offline threshold now follows the rate the device went to sleep with.

## 0.5.0

### Added
- **Button action** select: what the button on the back of the device does.
- Touch bar and display profile selects, display compatibility switch and image timeout number (disabled by default).
- Service `terminus_byos.show_screen`: make a playlist jump to one of its screens.
- Service `terminus_byos.create_screen`: create a screen from HTML or an image URL, optionally in a playlist.
- `set_playlist` takes `mode` (`automatic` or `manual`); `update_screen` takes `dither` and `preprocessed`.
- All services take `config_entry_id`, for setups with more than one Terminus server.
- The panel revision is shown as the device's hardware version; `playlist_mode` is an attribute of the current screen.

### Fixed
- `update_screen` with only a `label` reached Terminus and failed there: Terminus renders on every screen write, so `content` or `uri` is now required.
- `set_playlist` left an existing playlist without a current screen, which makes a manual playlist show an error. It now stays on the screen it was showing, or starts from the first.
- The **Online** sensor counted the sleep hours in Home Assistant's time zone. Terminus applies them in its own (often UTC in a container), so a sleeping display could be reported offline.
- Playlist screens are listed in playlist order.
- The firmware version on the device page follows firmware updates without a restart.
- Diagnostics redact the login email.
- Blueprint import links pointed at a branch that does not exist.

## 0.4.1

### Fixed
- `update_screen` no longer fails after 15 seconds while Terminus renders the new HTML: screen writes wait up to 120 seconds.
- A timeout now says which request timed out and after how long, instead of an empty "Error communicating with Terminus" message.

## 0.4.0

### Added
- Services `terminus_byos.update_screen` (new HTML, image URL or label; Terminus renders it again) and `terminus_byos.delete_screen` (refuses screens still in a playlist).

### Changed
- Services live in `services.py`.

## 0.3.0 — first public release

Based on [homeassistant-terminus-battery](https://github.com/TobiasGrothmann/homeassistant-terminus-battery) 0.1.2.

### Added
- Battery percentage from a LiPo curve (TRMNL OG), with per-entry calibration of the full-charge voltage.
- Options: full-charge voltage, low battery threshold.
- Binary sensors: battery low, charging (USB inferred from voltage on TRMNL OG), online (sleep-aware).
- Entities: refresh rate (number), playlist (select), current screen (sensor), screen preview (image), firmware (update), firmware auto update (switch).
- Service `terminus_byos.set_playlist` to create or rewrite playlists by screen label or name.
- Blueprints: low battery and offline notifications, refresh rate by presence and power, playlist by condition.
- Brand icon, English and Italian translations, unit tests and CI (ruff, pytest, hassfest, HACS).
