"""Switch entities for the TRMNL Terminus integration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, override

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import TerminusConfigEntry, TerminusCoordinator
from .entity import TerminusEntity, exception_handler

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class TerminusSwitchEntityDescription(SwitchEntityDescription):
    """A boolean device setting; ``field`` is its name in the Terminus API."""

    field: str


FLAG_DESCRIPTIONS: tuple[TerminusSwitchEntityDescription, ...] = (
    # Allow OTA firmware updates at the next check-in.
    TerminusSwitchEntityDescription(
        key="firmware_auto_update",
        translation_key="firmware_auto_update",
        entity_category=EntityCategory.CONFIG,
        field="firmware_update",
    ),
    # Slower refreshes without flicker, for panels that need them.
    TerminusSwitchEntityDescription(
        key="display_compatibility",
        translation_key="display_compatibility",
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
        field="display_compatibility",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TerminusConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Terminus switches based on a config entry."""
    coordinator = entry.runtime_data

    known_device_ids: set[int] = set()

    def _async_entity_listener() -> None:
        new_ids = set(coordinator.data.devices) - known_device_ids
        if new_ids:
            async_add_entities(
                entity
                for device_id in new_ids
                for entity in (
                    TerminusSleepModeSwitch(coordinator, device_id),
                    *(
                        TerminusFlagSwitch(coordinator, device_id, description)
                        for description in FLAG_DESCRIPTIONS
                        # Older Terminus versions do not report every setting.
                        if getattr(coordinator.data.devices[device_id], description.field) is not None
                    ),
                )
            )
            known_device_ids.update(new_ids)

    entry.async_on_unload(coordinator.async_add_listener(_async_entity_listener))
    _async_entity_listener()


class TerminusSleepModeSwitch(TerminusEntity, SwitchEntity):
    """Enable or disable the device's sleep schedule.

    Terminus has no explicit flag: sleep is on when both times are set.
    Turning on restores the last known schedule (or a default one); turning
    off clears both times.
    """

    _attr_translation_key = "sleep_mode"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: TerminusCoordinator, device_id: int) -> None:
        """Initialize the switch."""
        super().__init__(coordinator, device_id)
        self._attr_unique_id = self._unique_id("sleep_mode")

    @property
    @override
    def is_on(self) -> bool:
        """Return True when a sleep schedule is configured."""
        return self._device.sleep_enabled

    @exception_handler
    @override
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable sleep mode."""
        start, stop = self.coordinator.sleep_times_for(self._device_id)
        await self.coordinator.client.async_set_sleep(self._device_id, start, stop)
        await self.coordinator.async_request_refresh()

    @exception_handler
    @override
    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable sleep mode."""
        await self.coordinator.client.async_set_sleep(self._device_id, None, None)
        await self.coordinator.async_request_refresh()


class TerminusFlagSwitch(TerminusEntity, SwitchEntity):
    """A boolean device setting (firmware auto update, display compatibility)."""

    entity_description: TerminusSwitchEntityDescription

    def __init__(
        self,
        coordinator: TerminusCoordinator,
        device_id: int,
        description: TerminusSwitchEntityDescription,
    ) -> None:
        """Initialize the switch."""
        super().__init__(coordinator, device_id)
        self.entity_description = description
        self._attr_unique_id = self._unique_id(description.key)

    @property
    @override
    def is_on(self) -> bool | None:
        """Return the flag."""
        return getattr(self._device, self.entity_description.field)

    async def _async_set(self, value: bool) -> None:
        await self.coordinator.client.async_update_device(self._device_id, **{self.entity_description.field: value})
        await self.coordinator.async_request_refresh()

    @exception_handler
    @override
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Set the flag."""
        await self._async_set(True)

    @exception_handler
    @override
    async def async_turn_off(self, **kwargs: Any) -> None:
        """Clear the flag."""
        await self._async_set(False)
