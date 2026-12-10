"""Firmware update entity for the Terminus integration (local addition).

Read-only: it tells whether Terminus holds a newer firmware for the device
model. Installation stays with Terminus and the device (OTA on its own
schedule, or USB flashing).
"""

from __future__ import annotations

from typing import override

from homeassistant.components.update import UpdateDeviceClass, UpdateEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import TerminusConfigEntry, TerminusCoordinator
from .entity import TerminusEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TerminusConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Terminus update entities."""
    coordinator = entry.runtime_data
    known: set[int] = set()

    def _listener() -> None:
        if new := set(coordinator.data.devices) - known:
            async_add_entities(TerminusFirmwareUpdate(coordinator, d) for d in new)
            known.update(new)

    entry.async_on_unload(coordinator.async_add_listener(_listener))
    _listener()


class TerminusFirmwareUpdate(TerminusEntity, UpdateEntity):
    """Installed vs newest firmware known to Terminus."""

    _attr_device_class = UpdateDeviceClass.FIRMWARE
    _attr_translation_key = "firmware"
    _attr_release_url = "https://github.com/usetrmnl/trmnl-firmware/releases"

    def __init__(self, coordinator: TerminusCoordinator, device_id: int) -> None:
        """Initialize the update entity."""
        super().__init__(coordinator, device_id)
        self._attr_unique_id = self._unique_id("firmware")

    @property
    @override
    def installed_version(self) -> str | None:
        """Firmware the device reported at its last check-in."""
        return self._device.firmware_version

    @property
    @override
    def latest_version(self) -> str | None:
        """Newest firmware Terminus holds for this model."""
        latest = self.coordinator.data.latest_firmware(self._device)
        return latest or self._device.firmware_version
