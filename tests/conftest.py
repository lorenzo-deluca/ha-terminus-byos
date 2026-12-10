"""Shared fixtures for the Terminus BYOS tests."""

from __future__ import annotations

from collections.abc import Generator
from datetime import time
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.terminus_byos.api import (
    TerminusDevice,
    TerminusFirmware,
    TerminusModel,
    TerminusPlaylist,
    TerminusScreen,
)
from custom_components.terminus_byos.const import DOMAIN

URL = "http://terminus.test:2300"
LOGIN = {"url": URL, "username": "me@example.com", "password": "secret"}

DEVICE_PAYLOAD: dict[str, Any] = {
    "id": 1,
    "label": "Office",
    "mac_address": "AA:BB:CC:DD:EE:FF",
    "model_id": 1,
    "playlist_id": 5,
    "firmware_version": "1.8.20",
    "firmware_update": False,
    "battery_charge": 0.0,
    "battery_voltage": 3.77,
    "charging": False,
    "wifi_signal": -47,
    "wifi_band": 2.4,
    "refresh_rate": 900,
    "wake_reason": "timer",
    "wake_duration": 8100,
    "width": 800,
    "height": 480,
    "command": "screen_forward",
    "touch_bar": "tap",
    "display_profile": "default",
    "display_compatibility": False,
    "image_timeout": 0,
    "panel_revision": "abcdef12",
    "sleep_start_at": "20:00:00",
    "sleep_stop_at": "07:30:00",
    "synced_at": None,
}


def make_device(**overrides: Any) -> TerminusDevice:
    """A device built from the API payload, with overrides."""
    return TerminusDevice.from_dict({**DEVICE_PAYLOAD, **overrides})


MODEL = TerminusModel(id=1, name="og_png", label="TRMNL OG (2-bit)", kind="trmnl", width=800, height=480)
SCREENS = [
    TerminusScreen(id=10, name="home", label="Home", uri="/uploads/home.png", mime_type="image/png", updated_at=None),
    TerminusScreen(
        id=11, name="agenda", label="Agenda", uri="/uploads/agenda.png", mime_type="image/png", updated_at=None
    ),
    TerminusScreen(
        id=12, name="weather", label="Weather", uri="/uploads/weather.png", mime_type="image/png", updated_at=None
    ),
]
PLAYLISTS = [
    TerminusPlaylist(id=5, name="weekdays", label="Weekdays", current_item_id=100, items={100: 10, 101: 11}),
    TerminusPlaylist(id=6, name="weekend", label="Weekend", current_item_id=200, items={200: 12}),
]
FIRMWARE = [TerminusFirmware(id=1, version="1.8.20", model_ids=(1,))]


def save_playlist(pid: int | None, *, name: str, label: str, screen_ids: list[int] | None = None, **fields: Any):
    """Answer like Terminus: a new playlist starts on its first item, replaced items lose the current one."""
    items = {100 + i: sid for i, sid in enumerate(screen_ids or [])}
    current = fields.get("current_item_id") or (next(iter(items), None) if pid is None else None)
    return TerminusPlaylist(
        id=pid or 7, name=name, label=label, current_item_id=current, items=items, mode=fields.get("mode")
    )


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load custom_components/ in every test."""


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """A Terminus config entry."""
    return MockConfigEntry(domain=DOMAIN, title="Terminus (terminus.test)", data=LOGIN, unique_id=URL)


@pytest.fixture
def client() -> Generator[MagicMock]:
    """Patch TerminusClient everywhere with a mock returning fixed data."""
    mock = MagicMock()
    mock.url = URL
    mock.async_login = AsyncMock()
    mock.async_get_devices = AsyncMock(return_value=[make_device()])
    mock.async_get_models = AsyncMock(return_value=[MODEL])
    mock.async_get_playlists = AsyncMock(return_value=list(PLAYLISTS))
    mock.async_get_screens = AsyncMock(return_value=list(SCREENS))
    mock.async_get_firmware = AsyncMock(return_value=list(FIRMWARE))
    mock.async_update_device = AsyncMock(side_effect=lambda device_id, **f: make_device(**f))
    mock.async_set_sleep = AsyncMock(return_value=make_device())
    mock.async_save_playlist = AsyncMock(side_effect=save_playlist)
    mock.absolute_url = lambda uri: f"{URL}/{uri.lstrip('/')}"
    with (
        patch("custom_components.terminus_byos.coordinator.TerminusClient", return_value=mock),
        patch("custom_components.terminus_byos.config_flow.TerminusClient", return_value=mock),
    ):
        yield mock


SLEEP = (time(20, 0), time(7, 30))
