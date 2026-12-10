"""Number entities for the Terminus integration (local addition)."""

from __future__ import annotations

from typing import override

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberEntityDescription, NumberMode
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import REFRESH_RATE_MAX, REFRESH_RATE_MIN
from .coordinator import TerminusConfigEntry, TerminusCoordinator
from .entity import TerminusEntity, exception_handler

PARALLEL_UPDATES = 1

# Device settings in seconds. The key is the field name in the Terminus API.
NUMBER_DESCRIPTIONS: tuple[NumberEntityDescription, ...] = (
    # How often the device wakes up to fetch the next screen.
    NumberEntityDescription(
        key="refresh_rate",
        translation_key="refresh_rate",
        native_min_value=REFRESH_RATE_MIN,
        native_max_value=REFRESH_RATE_MAX,
    ),
    # How long the device waits for the image download (0 = firmware default).
    NumberEntityDescription(
        key="image_timeout",
        translation_key="image_timeout",
        entity_registry_enabled_default=False,
        native_min_value=0,
        native_max_value=300,
    ),
)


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
            async_add_entities(
                TerminusNumber(coordinator, d, description)
                for d in new
                for description in NUMBER_DESCRIPTIONS
                # Older Terminus versions do not report every setting.
                if getattr(coordinator.data.devices[d], description.key) is not None
            )
            known.update(new)

    entry.async_on_unload(coordinator.async_add_listener(_listener))
    _listener()


class TerminusNumber(TerminusEntity, NumberEntity):
    """A device setting in seconds (refresh rate, image timeout)."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_device_class = NumberDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: TerminusCoordinator, device_id: int, description: NumberEntityDescription) -> None:
        """Initialize the number entity."""
        super().__init__(coordinator, device_id)
        self.entity_description = description
        self._attr_unique_id = self._unique_id(description.key)

    @property
    @override
    def native_value(self) -> int | None:
        """Return the value Terminus holds."""
        return getattr(self._device, self.entity_description.key)

    @exception_handler
    @override
    async def async_set_native_value(self, value: float) -> None:
        """Change the setting (applied at the device's next check-in)."""
        await self.coordinator.client.async_update_device(self._device_id, **{self.entity_description.key: int(value)})
        await self.coordinator.async_request_refresh()
