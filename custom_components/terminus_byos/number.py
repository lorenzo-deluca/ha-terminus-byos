"""Number entities for the Terminus integration (local addition)."""

from __future__ import annotations

from typing import override

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import REFRESH_RATE_MAX, REFRESH_RATE_MIN
from .coordinator import TerminusConfigEntry, TerminusCoordinator
from .entity import TerminusEntity, exception_handler

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TerminusConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Terminus number entities."""
    coordinator = entry.runtime_data
    known: set[int] = set()

    def _listener() -> None:
        if new := set(coordinator.data.devices) - known:
            async_add_entities(TerminusRefreshRate(coordinator, d) for d in new)
            known.update(new)

    entry.async_on_unload(coordinator.async_add_listener(_listener))
    _listener()


class TerminusRefreshRate(TerminusEntity, NumberEntity):
    """How often the device wakes up to fetch the next screen."""

    _attr_translation_key = "refresh_rate"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_device_class = NumberDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_native_min_value = REFRESH_RATE_MIN
    _attr_native_max_value = REFRESH_RATE_MAX
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: TerminusCoordinator, device_id: int) -> None:
        """Initialize the number entity."""
        super().__init__(coordinator, device_id)
        self._attr_unique_id = self._unique_id("refresh_rate")

    @property
    @override
    def native_value(self) -> int | None:
        """Return the refresh rate in seconds."""
        return self._device.refresh_rate

    @exception_handler
    @override
    async def async_set_native_value(self, value: float) -> None:
        """Change the refresh rate (applied at the device's next check-in)."""
        await self.coordinator.client.async_update_device(self._device_id, refresh_rate=int(value))
        await self.coordinator.async_request_refresh()
