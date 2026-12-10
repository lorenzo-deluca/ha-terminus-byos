"""Image entity showing the screen currently on the device (local addition)."""

from __future__ import annotations

from datetime import datetime
from typing import override

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import TerminusConfigEntry, TerminusCoordinator
from .entity import TerminusEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TerminusConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Terminus image entities."""
    coordinator = entry.runtime_data
    known: set[int] = set()

    def _listener() -> None:
        if new := set(coordinator.data.devices) - known:
            async_add_entities(TerminusScreenImage(hass, coordinator, d) for d in new)
            known.update(new)

    entry.async_on_unload(coordinator.async_add_listener(_listener))
    _listener()


class TerminusScreenImage(TerminusEntity, ImageEntity):
    """Image of the screen the device's playlist is currently on."""

    _attr_translation_key = "screen"

    def __init__(self, hass: HomeAssistant, coordinator: TerminusCoordinator, device_id: int) -> None:
        """Initialize the image entity."""
        TerminusEntity.__init__(self, coordinator, device_id)
        ImageEntity.__init__(self, hass)
        self._attr_unique_id = self._unique_id("screen")
        self._key: tuple[str | None, datetime | None] | None = None
        self._sync()

    def _sync(self) -> None:
        """Point the image at the current screen; bump the timestamp on change."""
        screen = self.coordinator.data.current_screen(self._device)
        url = self.coordinator.client.absolute_url(screen.uri) if screen and screen.uri else None
        key = (url, screen.updated_at if screen else None)
        if key != self._key:
            self._key = key
            self._attr_image_url = url
            self._cached_image = None
            self._attr_image_last_updated = (screen.updated_at if screen else None) or dt_util.utcnow()
            self._attr_content_type = (screen.mime_type if screen else None) or "image/png"

    @callback
    @override
    def _handle_coordinator_update(self) -> None:
        """Follow the playlist."""
        self._sync()
        super()._handle_coordinator_update()
