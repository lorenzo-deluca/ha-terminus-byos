"""The Terminus BYOS integration (based on trmnl_terminus by Tobias Grothmann, GPL-3.0)."""

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import slugify
import voluptuous as vol

from .api import TerminusError
from .const import DOMAIN
from .coordinator import TerminusConfigEntry, TerminusCoordinator

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.IMAGE,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.TIME,
    Platform.UPDATE,
]


CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SERVICE_SET_PLAYLIST = "set_playlist"
SET_PLAYLIST_SCHEMA = vol.Schema(
    {
        vol.Required("playlist"): cv.string,
        vol.Required("screens"): vol.All(cv.ensure_list, [cv.string]),
    }
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the integration's services."""

    async def set_playlist(call: ServiceCall) -> ServiceResponse:
        """Create or update a playlist so it shows exactly these screens, in order.

        Screens are matched by label or name (case-insensitive). The playlist is
        matched by label or name, and created when missing.
        """
        entries = hass.config_entries.async_loaded_entries(DOMAIN)
        if not entries:
            raise ServiceValidationError("Terminus is not configured")
        coordinator: TerminusCoordinator = entries[0].runtime_data
        client = coordinator.client
        try:
            screens = await client.async_get_screens()
            playlists = await client.async_get_playlists()
            by_key: dict[str, int] = {}
            for scr in screens:
                for key in (scr.label, scr.name):
                    if key:
                        by_key.setdefault(key.casefold(), scr.id)
            missing = [s for s in call.data["screens"] if s.casefold() not in by_key]
            if missing:
                raise ServiceValidationError(f"Unknown Terminus screens: {', '.join(missing)}")
            ids = [by_key[s.casefold()] for s in call.data["screens"]]
            wanted = call.data["playlist"]
            existing = next(
                (p for p in playlists if wanted.casefold() in {(p.label or "").casefold(), (p.name or "").casefold()}),
                None,
            )
            saved = await client.async_save_playlist(
                existing.id if existing else None,
                name=existing.name if existing and existing.name else slugify(wanted).replace("_", "-"),
                label=existing.label if existing and existing.label else wanted,
                screen_ids=ids,
            )
        except TerminusError as err:
            raise HomeAssistantError(f"Terminus: {err}") from err
        await coordinator.async_request_refresh()
        return {"id": saved.id, "label": saved.title, "created": existing is None, "screen_ids": ids}

    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_PLAYLIST,
        set_playlist,
        schema=SET_PLAYLIST_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: TerminusConfigEntry) -> bool:
    """Set up TRMNL Terminus from a config entry."""
    coordinator = TerminusCoordinator(hass, entry)

    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))

    return True


async def _async_options_updated(hass: HomeAssistant, entry: TerminusConfigEntry) -> None:
    """Apply new options (battery calibration, low battery threshold)."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: TerminusConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
