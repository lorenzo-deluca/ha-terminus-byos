# Changelog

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
