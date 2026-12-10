"""Tests for setup, entities and the set_playlist service."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.terminus_byos.api import TerminusAuthenticationError, TerminusPlaylist
from custom_components.terminus_byos.const import CONF_FULL_VOLTAGE, DOMAIN

from .conftest import SCREENS, make_device


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_setup_and_entities(hass: HomeAssistant, client: MagicMock, config_entry: MockConfigEntry) -> None:
    """Setting up creates the device's main entities with Terminus data."""
    await _setup(hass, config_entry)
    assert config_entry.state is ConfigEntryState.LOADED
    battery = hass.states.get("sensor.office_battery")
    assert battery.state == "44"
    assert battery.attributes["voltage"] == 3.77
    assert hass.states.get("binary_sensor.office_battery_low").state == "off"
    assert hass.states.get("number.office_refresh_rate").state == "900"
    playlist = hass.states.get("select.office_playlist")
    assert playlist.state == "Weekdays"
    assert playlist.attributes["options"] == ["Weekdays", "Weekend"]
    screen = hass.states.get("sensor.office_current_screen")
    assert screen.state == "Home"
    assert screen.attributes["playlist_screens"] == ["Home", "Agenda"]
    assert hass.states.get("switch.office_sleep_mode").state == "on"
    assert hass.states.get("update.office_firmware").state == "off"


async def test_calibration_option(hass: HomeAssistant, client: MagicMock) -> None:
    """With full_voltage set, the device's own full reading is 100 %."""
    client.async_get_devices.return_value = [make_device(battery_voltage=4.07)]
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"url": "http://t:1", "username": "u", "password": "p"},
        options={CONF_FULL_VOLTAGE: 4.07},
        unique_id="http://t:1",
    )
    await _setup(hass, entry)
    assert hass.states.get("sensor.office_battery").state == "100"


async def test_low_battery(hass: HomeAssistant, client: MagicMock, config_entry: MockConfigEntry) -> None:
    """Below the threshold the low battery sensor turns on."""
    client.async_get_devices.return_value = [make_device(battery_voltage=3.60)]
    await _setup(hass, config_entry)
    assert hass.states.get("binary_sensor.office_battery_low").state == "on"


async def test_set_refresh_rate_and_playlist(
    hass: HomeAssistant, client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Number and select entities patch the device."""
    await _setup(hass, config_entry)
    await hass.services.async_call(
        "number", "set_value", {"entity_id": "number.office_refresh_rate", "value": 300}, blocking=True
    )
    client.async_update_device.assert_awaited_with(1, refresh_rate=300)
    await hass.services.async_call(
        "select", "select_option", {"entity_id": "select.office_playlist", "option": "Weekend"}, blocking=True
    )
    client.async_update_device.assert_awaited_with(1, playlist_id=6)


async def test_set_playlist_service(hass: HomeAssistant, client: MagicMock, config_entry: MockConfigEntry) -> None:
    """The service matches screens by label or name and creates or updates."""
    await _setup(hass, config_entry)
    res = await hass.services.async_call(
        DOMAIN,
        "set_playlist",
        {"playlist": "Holidays", "screens": ["home", "WEATHER"]},
        blocking=True,
        return_response=True,
    )
    assert res == {"id": 7, "label": "Holidays", "created": True, "screen_ids": [10, 12]}
    res = await hass.services.async_call(
        DOMAIN, "set_playlist", {"playlist": "weekdays", "screens": ["Agenda"]}, blocking=True, return_response=True
    )
    assert res["created"] is False and res["id"] == 5
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "set_playlist", {"playlist": "x", "screens": ["nope"]}, blocking=True)


async def test_auth_failure_starts_reauth(
    hass: HomeAssistant, client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Rejected credentials put the entry in reauth instead of failing silently."""
    client.async_get_devices.side_effect = TerminusAuthenticationError("no")
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    assert any(f["context"]["source"] == "reauth" for f in hass.config_entries.flow.async_progress())


async def test_unload(hass: HomeAssistant, client: MagicMock, config_entry: MockConfigEntry) -> None:
    """The entry unloads cleanly."""
    await _setup(hass, config_entry)
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.NOT_LOADED


async def test_diagnostics_redact_secrets(
    hass: HomeAssistant, client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Diagnostics never contain the password or the MAC address."""
    from custom_components.terminus_byos.diagnostics import async_get_config_entry_diagnostics

    await _setup(hass, config_entry)
    diag = await async_get_config_entry_diagnostics(hass, config_entry)
    text = str(diag)
    assert "secret" not in text
    assert "AA:BB:CC:DD:EE:FF" not in text


async def test_update_screen_service(hass: HomeAssistant, client: MagicMock, config_entry: MockConfigEntry) -> None:
    """The service finds the screen by label, name or id and sends only given fields."""
    client.async_update_screen = AsyncMock(return_value=SCREENS[0])
    await _setup(hass, config_entry)
    res = await hass.services.async_call(
        DOMAIN, "update_screen", {"screen": "home", "content": "<p>hi</p>"}, blocking=True, return_response=True
    )
    client.async_update_screen.assert_awaited_once_with(10, content="<p>hi</p>")
    assert res == {"id": 10, "label": SCREENS[0].title}
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "update_screen", {"screen": "12"}, blocking=True)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "update_screen", {"screen": "nope", "label": "x"}, blocking=True)


async def test_delete_screen_service(hass: HomeAssistant, client: MagicMock, config_entry: MockConfigEntry) -> None:
    """A screen in a playlist is refused; an unused one is deleted."""
    client.async_delete_screen = AsyncMock()
    client.async_get_playlists.return_value = [
        TerminusPlaylist(id=5, name="weekdays", label="Weekdays", current_item_id=None, items={1: 10})
    ]
    await _setup(hass, config_entry)
    with pytest.raises(ServiceValidationError, match="Weekdays"):
        await hass.services.async_call(DOMAIN, "delete_screen", {"screen": "Home"}, blocking=True)
    res = await hass.services.async_call(
        DOMAIN, "delete_screen", {"screen": "Weather"}, blocking=True, return_response=True
    )
    client.async_delete_screen.assert_awaited_once_with(12)
    assert res["id"] == 12
