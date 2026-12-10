"""Tests for setup, entities and the set_playlist service."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr, entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.terminus_byos.api import TerminusAuthenticationError, TerminusPlaylist
from custom_components.terminus_byos.const import CONF_FULL_VOLTAGE, DOMAIN

from .conftest import SCREENS, make_device, save_playlist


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
    refresh_rate = hass.states.get("number.office_refresh_rate")
    assert (refresh_rate.state, refresh_rate.attributes["min"], refresh_rate.attributes["max"]) == ("900", 60, 86400)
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
    assert "me@example.com" not in text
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
    await hass.services.async_call(
        DOMAIN,
        "update_screen",
        {"screen": "home", "uri": "http://x/a.jpg", "label": "Photo", "dither": True},
        blocking=True,
    )
    client.async_update_screen.assert_awaited_with(10, uri="http://x/a.jpg", mode="dither", label="Photo")
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "update_screen", {"screen": "12"}, blocking=True)
    # Terminus renders on every write and rejects a label without content.
    with pytest.raises(ServiceValidationError, match="content or uri"):
        await hass.services.async_call(DOMAIN, "update_screen", {"screen": "home", "label": "x"}, blocking=True)
    with pytest.raises(ServiceValidationError, match="Unknown Terminus screen"):
        await hass.services.async_call(DOMAIN, "update_screen", {"screen": "nope", "content": "x"}, blocking=True)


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


async def test_device_settings(hass: HomeAssistant, client: MagicMock, config_entry: MockConfigEntry) -> None:
    """Settings Terminus reports become entities that patch the device field of the same name."""
    await _setup(hass, config_entry)
    command = hass.states.get("select.office_button_action")
    assert command.state == "screen_forward"
    assert "screen_wipe" in command.attributes["options"]
    await hass.services.async_call(
        "select", "select_option", {"entity_id": "select.office_button_action", "option": "identify"}, blocking=True
    )
    client.async_update_device.assert_awaited_with(1, command="identify")
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": "switch.office_firmware_auto_update"}, blocking=True
    )
    client.async_update_device.assert_awaited_with(1, firmware_update=True)
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": "switch.office_firmware_auto_update"}, blocking=True
    )
    client.async_update_device.assert_awaited_with(1, firmware_update=False)
    # Rarely needed settings exist but start disabled.
    registry = er.async_get(hass)
    for entity_id in (
        "select.office_touch_bar",
        "select.office_display_profile",
        "switch.office_display_compatibility",
        "number.office_image_timeout",
    ):
        assert registry.async_get(entity_id).disabled_by is not None
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, f"{config_entry.entry_id}_1"), config_entry.entry_id
    )
    assert device.hw_version == "abcdef12"


async def test_older_terminus_without_settings(
    hass: HomeAssistant, client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """A server that does not report a setting gets no entity for it."""
    client.async_get_devices.return_value = [make_device(command=None, image_timeout=None)]
    await _setup(hass, config_entry)
    assert hass.states.get("select.office_button_action") is None
    assert er.async_get(hass).async_get("number.office_image_timeout") is None
    assert hass.states.get("number.office_refresh_rate").state == "900"


async def test_devices_follow_terminus(hass: HomeAssistant, client: MagicMock, config_entry: MockConfigEntry) -> None:
    """A firmware update reaches the device registry; a device deleted in Terminus is removed."""
    await _setup(hass, config_entry)
    registry = dr.async_get(hass)
    identifier = (DOMAIN, f"{config_entry.entry_id}_1")
    assert registry.async_get_device_by_identifier(identifier, config_entry.entry_id).sw_version == "1.8.20"
    client.async_get_devices.return_value = [make_device(firmware_version="1.9.0")]
    await config_entry.runtime_data.async_refresh()
    assert registry.async_get_device_by_identifier(identifier, config_entry.entry_id).sw_version == "1.9.0"
    client.async_get_devices.return_value = []
    await config_entry.runtime_data.async_refresh()
    assert registry.async_get_device_by_identifier(identifier, config_entry.entry_id) is None


async def test_set_playlist_mode_and_current_screen(
    hass: HomeAssistant, client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Rewriting a playlist passes the mode and keeps it on the screen it was showing."""
    await _setup(hass, config_entry)
    await hass.services.async_call(
        DOMAIN, "set_playlist", {"playlist": "Weekdays", "screens": ["Agenda", "Home"], "mode": "manual"}, blocking=True
    )
    first, second = client.async_save_playlist.await_args_list[-2:]
    assert first.kwargs == {"name": "weekdays", "label": "Weekdays", "screen_ids": [11, 10], "mode": "manual"}
    # "Home" (screen 10) was current; it is now the second item (ids 100, 101).
    assert second.args == (5,) and second.kwargs["current_item_id"] == 101


@pytest.mark.parametrize(("mode", "item"), [("manual", 101), ("automatic", 100), (None, 100)])
async def test_show_screen_service(
    hass: HomeAssistant, client: MagicMock, config_entry: MockConfigEntry, mode: str | None, item: int
) -> None:
    """A manual playlist is put on the screen; an automatic one on the item before it."""
    client.async_get_playlists.return_value = [
        TerminusPlaylist(
            id=5, name="weekdays", label="Weekdays", current_item_id=100, items={100: 10, 101: 11}, mode=mode
        )
    ]
    await _setup(hass, config_entry)
    res = await hass.services.async_call(
        DOMAIN, "show_screen", {"playlist": "weekdays", "screen": "Agenda"}, blocking=True, return_response=True
    )
    client.async_save_playlist.assert_awaited_with(5, name="weekdays", label="Weekdays", current_item_id=item)
    assert res == {"id": 5, "label": "Weekdays", "screen_id": 11}
    with pytest.raises(ServiceValidationError, match="in playlist Weekdays"):
        await hass.services.async_call(DOMAIN, "show_screen", {"playlist": "5", "screen": "Weather"}, blocking=True)


async def test_show_first_screen_of_automatic_playlist(
    hass: HomeAssistant, client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """The item before the first one is the last one."""
    client.async_save_playlist.side_effect = save_playlist
    client.async_get_playlists.return_value = [
        TerminusPlaylist(id=5, name="w", label="W", current_item_id=101, items={100: 10, 101: 11}, mode="automatic")
    ]
    await _setup(hass, config_entry)
    await hass.services.async_call(DOMAIN, "show_screen", {"playlist": "W", "screen": "Home"}, blocking=True)
    assert client.async_save_playlist.await_args.kwargs["current_item_id"] == 101


async def test_create_screen_service(hass: HomeAssistant, client: MagicMock, config_entry: MockConfigEntry) -> None:
    """The model defaults to the devices' model; a playlist is given by label."""
    client.async_create_screen = AsyncMock(return_value=SCREENS[0])
    await _setup(hass, config_entry)
    res = await hass.services.async_call(
        DOMAIN,
        "create_screen",
        {"name": "ha-dashboard", "content": "<p>hi</p>", "playlist": "Weekend"},
        blocking=True,
        return_response=True,
    )
    client.async_create_screen.assert_awaited_once_with(
        model_id=1, name="ha-dashboard", label="ha-dashboard", content="<p>hi</p>", playlist_id=6
    )
    assert res == {"id": 10, "label": "Home"}
    await hass.services.async_call(
        DOMAIN,
        "create_screen",
        {"name": "photo", "label": "Photo", "uri": "http://x/a.png", "preprocessed": True, "model": "og_png"},
        blocking=True,
    )
    client.async_create_screen.assert_awaited_with(
        model_id=1, name="photo", label="Photo", uri="http://x/a.png", preprocessed=True
    )
    with pytest.raises(ServiceValidationError, match="content or uri"):
        await hass.services.async_call(DOMAIN, "create_screen", {"name": "empty"}, blocking=True)
    with pytest.raises(ServiceValidationError, match="Unknown Terminus model"):
        await hass.services.async_call(
            DOMAIN, "create_screen", {"name": "x", "content": "x", "model": "nope"}, blocking=True
        )


async def test_create_screen_needs_model_with_mixed_devices(
    hass: HomeAssistant, client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """With devices of different models the model must be given."""
    client.async_get_devices.return_value = [make_device(), make_device(id=2, label="Hall", model_id=2)]
    await _setup(hass, config_entry)
    with pytest.raises(ServiceValidationError, match="Give model"):
        await hass.services.async_call(DOMAIN, "create_screen", {"name": "x", "content": "x"}, blocking=True)


async def test_services_with_two_servers(hass: HomeAssistant, client: MagicMock, config_entry: MockConfigEntry) -> None:
    """With several servers a service call must say which one it is for."""
    await _setup(hass, config_entry)
    other = MockConfigEntry(domain=DOMAIN, data={"url": "http://t:2", "username": "u", "password": "p"}, unique_id="t2")
    await _setup(hass, other)
    call = {"playlist": "Weekdays", "screen": "Agenda"}
    with pytest.raises(ServiceValidationError, match="config_entry_id"):
        await hass.services.async_call(DOMAIN, "show_screen", call, blocking=True)
    await hass.services.async_call(DOMAIN, "show_screen", {**call, "config_entry_id": other.entry_id}, blocking=True)
    with pytest.raises(ServiceValidationError, match="No Terminus server"):
        await hass.services.async_call(DOMAIN, "show_screen", {**call, "config_entry_id": "nope"}, blocking=True)
