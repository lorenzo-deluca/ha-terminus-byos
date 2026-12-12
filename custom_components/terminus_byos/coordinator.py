"""Data update coordinator for the TRMNL Terminus integration."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time
from typing import override

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_URL, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    TerminusAuthenticationError,
    TerminusClient,
    TerminusDevice,
    TerminusError,
    TerminusFirmware,
    TerminusModel,
    TerminusPlaylist,
    TerminusScreen,
)
from .const import (
    CONF_FULL_VOLTAGE,
    CONF_LOW_BATTERY,
    DEFAULT_FULL_VOLTAGE,
    DEFAULT_LOW_BATTERY,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SLEEP_START,
    DEFAULT_SLEEP_STOP,
    DOMAIN,
    LOGGER,
    SLOW_REFRESH,
)
from .util import SleepRate

type TerminusConfigEntry = ConfigEntry[TerminusCoordinator]


@dataclass
class TerminusData:
    """Coordinator data."""

    devices: dict[int, TerminusDevice]
    models: dict[int, TerminusModel]
    playlists: dict[int, TerminusPlaylist] = field(default_factory=dict)
    screens: dict[int, TerminusScreen] = field(default_factory=dict)
    firmware: list[TerminusFirmware] = field(default_factory=list)
    # Refresh rate each device went to sleep with at its last check-in.
    sleep_rates: dict[int, int] = field(default_factory=dict)
    full_voltage: float = DEFAULT_FULL_VOLTAGE
    low_battery: int = DEFAULT_LOW_BATTERY

    def current_screen(self, device: TerminusDevice) -> TerminusScreen | None:
        """Screen the device's playlist is currently on, when known."""
        if device.playlist_id is None:
            return None
        playlist = self.playlists.get(device.playlist_id)
        if playlist is None or (screen_id := playlist.current_screen_id) is None:
            return None
        return self.screens.get(screen_id)

    def latest_firmware(self, device: TerminusDevice) -> str | None:
        """Newest firmware version Terminus holds for the device's model."""
        from awesomeversion import AwesomeVersion

        versions = [
            fw.version for fw in self.firmware if fw.version and (not fw.model_ids or device.model_id in fw.model_ids)
        ]
        if not versions:
            return None
        return str(max(versions, key=AwesomeVersion))


class TerminusCoordinator(DataUpdateCoordinator[TerminusData]):
    """Fetch devices (and, when needed, models) from Terminus."""

    config_entry: TerminusConfigEntry

    def __init__(self, hass: HomeAssistant, config_entry: TerminusConfigEntry) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            logger=LOGGER,
            config_entry=config_entry,
            name=DOMAIN,
            update_interval=DEFAULT_SCAN_INTERVAL,
        )
        self.client = TerminusClient(
            url=config_entry.data[CONF_URL],
            username=config_entry.data[CONF_USERNAME],
            password=config_entry.data[CONF_PASSWORD],
            session=async_get_clientsession(hass),
        )
        self._models: dict[int, TerminusModel] = {}
        self._playlists: dict[int, TerminusPlaylist] = {}
        self._screens: dict[int, TerminusScreen] = {}
        self._firmware: list[TerminusFirmware] = []
        self._slow_fetched_at: datetime | None = None
        # Last schedule seen per device, restored when sleep mode is re-enabled.
        self.last_sleep_times: dict[int, tuple[time, time]] = {}
        self._sleep_rates: dict[int, SleepRate] = {}

    def device_identifier(self, device_id: int) -> str:
        """Return the device registry identifier for a Terminus device."""
        return f"{self.config_entry.entry_id}_{device_id}"

    def sleep_times_for(self, device_id: int) -> tuple[time, time]:
        """Return the schedule to apply when enabling sleep for a device."""
        return self.last_sleep_times.get(device_id, (DEFAULT_SLEEP_START, DEFAULT_SLEEP_STOP))

    @override
    async def _async_update_data(self) -> TerminusData:
        """Fetch data from Terminus."""
        try:
            devices = await self.client.async_get_devices()
            unknown_models = {
                device.model_id
                for device in devices
                if device.model_id is not None and device.model_id not in self._models
            }
            if unknown_models or not self._models:
                models = await self.client.async_get_models()
                self._models = {model.id: model for model in models}
            await self._async_update_extras()
        except TerminusAuthenticationError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN,
                translation_key="authentication_error",
            ) from err
        except TerminusError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_error",
                translation_placeholders={"error": str(err)},
            ) from err

        new_data = {device.id: device for device in devices}
        self._sleep_rates = {device_id: self._sleep_rates.get(device_id, SleepRate()) for device_id in new_data}
        sleep_rates = {
            device.id: rate for device in devices if (rate := self._sleep_rates[device.id].update(device)) is not None
        }
        for device in devices:
            if device.sleep_start_at is not None and device.sleep_stop_at is not None:
                self.last_sleep_times[device.id] = (
                    device.sleep_start_at,
                    device.sleep_stop_at,
                )

        device_registry = dr.async_get(self.hass)
        entry_id = self.config_entry.entry_id
        for device_id in set(self.data.devices if self.data else ()) - set(new_data):
            if entry := device_registry.async_get_device_by_identifier(
                (DOMAIN, self.device_identifier(device_id)), entry_id
            ):
                device_registry.async_remove_device(entry.id)
        # Entities set the firmware version once; follow OTA updates.
        for device in devices:
            entry = device_registry.async_get_device_by_identifier(
                (DOMAIN, self.device_identifier(device.id)), entry_id
            )
            if entry and device.firmware_version and entry.sw_version != device.firmware_version:
                device_registry.async_update_device(entry.id, sw_version=device.firmware_version)

        return TerminusData(
            devices=new_data,
            models=dict(self._models),
            playlists=dict(self._playlists),
            screens=dict(self._screens),
            firmware=list(self._firmware),
            sleep_rates=sleep_rates,
            full_voltage=float(self.config_entry.options.get(CONF_FULL_VOLTAGE, DEFAULT_FULL_VOLTAGE)),
            low_battery=int(self.config_entry.options.get(CONF_LOW_BATTERY, DEFAULT_LOW_BATTERY)),
        )

    async def _async_update_extras(self) -> None:
        """Refresh playlists and screens every poll (current screen and preview
        follow the playlist) and the firmware list hourly.

        Failures here keep the previous values instead of failing the update:
        battery and connectivity must not go unavailable because of them.
        """
        try:
            self._playlists = {p.id: p for p in await self.client.async_get_playlists()}
            self._screens = {s.id: s for s in await self.client.async_get_screens()}
            now = dt_util.utcnow()
            if self._slow_fetched_at is None or now - self._slow_fetched_at >= SLOW_REFRESH:
                self._firmware = await self.client.async_get_firmware()
                self._slow_fetched_at = now
        except TerminusAuthenticationError:
            raise
        except TerminusError as err:
            LOGGER.warning("Could not refresh Terminus playlists/screens/firmware: %s", err)
