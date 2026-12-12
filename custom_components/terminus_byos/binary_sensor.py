"""Binary sensors for the TRMNL Terminus integration."""

from __future__ import annotations

from typing import Any, override

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util

from .coordinator import TerminusConfigEntry, TerminusCoordinator
from .entity import TerminusEntity
from .util import PowerDetector, awake_gap, battery_percent, is_connected, offline_after

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TerminusConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Terminus binary sensors based on a config entry."""
    coordinator = entry.runtime_data

    known_device_ids: set[int] = set()

    def _async_entity_listener() -> None:
        new_ids = set(coordinator.data.devices) - known_device_ids
        if new_ids:
            async_add_entities(
                entity
                for device_id in new_ids
                for entity in (
                    TerminusChargingSensor(coordinator, device_id),
                    TerminusBatteryLowSensor(coordinator, device_id),
                    TerminusConnectivitySensor(coordinator, device_id),
                )
            )
            known_device_ids.update(new_ids)

    entry.async_on_unload(coordinator.async_add_listener(_async_entity_listener))
    _async_entity_listener()


class TerminusChargingSensor(TerminusEntity, BinarySensorEntity, RestoreEntity):
    """On while the device runs from USB.

    Uses the device's own flag when it sends one, else PowerDetector.
    """

    _attr_device_class = BinarySensorDeviceClass.BATTERY_CHARGING
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: TerminusCoordinator, device_id: int) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator, device_id)
        self._attr_unique_id = self._unique_id("charging")
        self._detector = PowerDetector()

    @override
    async def async_added_to_hass(self) -> None:
        """Restore the last inferred state and seed the detector."""
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) is not None and last.state in ("on", "off"):
            self._detector.powered = last.state == "on"
            when = dt_util.parse_datetime(str(last.attributes.get("reading_at", "")))
            volts = last.attributes.get("reading_voltage")
            if when is not None and isinstance(volts, (int, float)):
                self._detector.seed(when, float(volts))
        self._feed()

    def _feed(self) -> None:
        device = self._device
        self._detector.update(device.synced_at, device.battery_voltage)

    @callback
    @override
    def _handle_coordinator_update(self) -> None:
        if self._device_id in self.coordinator.data.devices:
            self._feed()
        super()._handle_coordinator_update()

    @property
    @override
    def is_on(self) -> bool | None:
        """Return True when on USB power."""
        if self._device.charging:
            return True
        return self._detector.powered

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        """Tell where the state comes from."""
        attrs: dict[str, Any] = {"source": "device" if self._device.charging else "voltage"}
        if (last := self._detector.last) is not None:
            attrs["reading_at"] = last[0].isoformat()
            attrs["reading_voltage"] = last[1]
        return attrs


class TerminusBatteryLowSensor(TerminusEntity, BinarySensorEntity):
    """On when the battery is below the configured threshold and not on USB."""

    _attr_device_class = BinarySensorDeviceClass.BATTERY
    _attr_translation_key = "battery_low"

    def __init__(self, coordinator: TerminusCoordinator, device_id: int) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator, device_id)
        self._attr_unique_id = self._unique_id("battery_low")

    @property
    @override
    def is_on(self) -> bool | None:
        """Return True when the battery is low."""
        data = self.coordinator.data
        percent = battery_percent(self._device, data.full_voltage)
        if percent is None:
            return None
        return percent < data.low_battery and not self._device.charging

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose the threshold."""
        return {"threshold": self.coordinator.data.low_battery}


class TerminusConnectivitySensor(TerminusEntity, BinarySensorEntity):
    """On while the device checks in as expected (sleep hours excluded)."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_translation_key = "online"

    def __init__(self, coordinator: TerminusCoordinator, device_id: int) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator, device_id)
        self._attr_unique_id = self._unique_id("online")

    @property
    @override
    def is_on(self) -> bool | None:
        """Return True when the device is checking in."""
        return is_connected(self._device, sleep_rate=self._sleep_rate)

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose the gap and the threshold in minutes."""
        gap = awake_gap(self._device)
        return {
            "minutes_since_seen": None if gap is None else int(gap.total_seconds() // 60),
            "offline_after_minutes": int(offline_after(self._device, self._sleep_rate).total_seconds() // 60),
        }

    @property
    def _sleep_rate(self) -> int | None:
        """Refresh rate the device went to sleep with at its last check-in."""
        return self.coordinator.data.sleep_rates.get(self._device_id)
