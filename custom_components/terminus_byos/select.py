"""Select entities for the Terminus integration (local addition)."""

from __future__ import annotations

from typing import override

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .coordinator import TerminusConfigEntry, TerminusCoordinator
from .entity import TerminusEntity, exception_handler

PARALLEL_UPDATES = 1

# Device settings with a fixed list of values. The key is the field name in the Terminus API.
SETTING_DESCRIPTIONS: tuple[SelectEntityDescription, ...] = (
    SelectEntityDescription(
        key="command",
        translation_key="command",
        entity_category=EntityCategory.CONFIG,
        options=["identify", "screen_backward", "screen_first", "screen_forward", "screen_last", "screen_wipe"],
    ),
    SelectEntityDescription(
        key="touch_bar",
        translation_key="touch_bar",
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
        options=["tap", "swipe"],
    ),
    SelectEntityDescription(
        key="display_profile",
        translation_key="display_profile",
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
        options=["default", "a", "b"],
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TerminusConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Terminus select entities."""
    coordinator = entry.runtime_data
    known: set[int] = set()

    def _listener() -> None:
        if new := set(coordinator.data.devices) - known:
            async_add_entities(
                [
                    *(TerminusPlaylistSelect(coordinator, d) for d in new),
                    *(
                        TerminusSettingSelect(coordinator, d, description)
                        for d in new
                        for description in SETTING_DESCRIPTIONS
                        # Older Terminus versions do not report every setting.
                        if getattr(coordinator.data.devices[d], description.key) is not None
                    ),
                ]
            )
            known.update(new)

    entry.async_on_unload(coordinator.async_add_listener(_listener))
    _listener()


class TerminusPlaylistSelect(TerminusEntity, SelectEntity):
    """Playlist assigned to the device."""

    _attr_translation_key = "playlist"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: TerminusCoordinator, device_id: int) -> None:
        """Initialize the select entity."""
        super().__init__(coordinator, device_id)
        self._attr_unique_id = self._unique_id("playlist")

    def _titles(self) -> dict[str, int]:
        """Playlist title -> id (ids appended when two titles collide)."""
        titles: dict[str, int] = {}
        for playlist in sorted(self.coordinator.data.playlists.values(), key=lambda p: p.id):
            title = playlist.title
            if title in titles:
                title = f"{title} ({playlist.id})"
            titles[title] = playlist.id
        return titles

    @property
    @override
    def options(self) -> list[str]:
        """Return the playlists known to Terminus."""
        return list(self._titles())

    @property
    @override
    def current_option(self) -> str | None:
        """Return the playlist currently assigned."""
        for title, playlist_id in self._titles().items():
            if playlist_id == self._device.playlist_id:
                return title
        return None

    @exception_handler
    @override
    async def async_select_option(self, option: str) -> None:
        """Assign another playlist to the device."""
        if (playlist_id := self._titles().get(option)) is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_playlist",
                translation_placeholders={"playlist": option},
            )
        await self.coordinator.client.async_update_device(self._device_id, playlist_id=playlist_id)
        await self.coordinator.async_request_refresh()


class TerminusSettingSelect(TerminusEntity, SelectEntity):
    """A device setting with a fixed list of values (button command, touch bar, display profile)."""

    def __init__(self, coordinator: TerminusCoordinator, device_id: int, description: SelectEntityDescription) -> None:
        """Initialize the select entity."""
        super().__init__(coordinator, device_id)
        self.entity_description = description
        self._attr_unique_id = self._unique_id(description.key)

    @property
    @override
    def current_option(self) -> str | None:
        """Return the value Terminus holds."""
        return getattr(self._device, self.entity_description.key)

    @exception_handler
    @override
    async def async_select_option(self, option: str) -> None:
        """Change the setting (applied at the device's next check-in)."""
        await self.coordinator.client.async_update_device(self._device_id, **{self.entity_description.key: option})
        await self.coordinator.async_request_refresh()
