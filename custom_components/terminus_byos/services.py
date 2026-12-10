"""Services of the Terminus BYOS integration."""

from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.util import slugify
import voluptuous as vol

from .api import TerminusError, TerminusScreen
from .const import DOMAIN
from .coordinator import TerminusCoordinator

SERVICE_SET_PLAYLIST = "set_playlist"
SERVICE_UPDATE_SCREEN = "update_screen"
SERVICE_DELETE_SCREEN = "delete_screen"
SET_PLAYLIST_SCHEMA = vol.Schema(
    {
        vol.Required("playlist"): cv.string,
        vol.Required("screens"): vol.All(cv.ensure_list, [cv.string]),
    }
)


UPDATE_SCREEN_SCHEMA = vol.Schema(
    {
        vol.Required("screen"): cv.string,
        vol.Optional("content"): cv.string,
        vol.Optional("uri"): cv.string,
        vol.Optional("label"): cv.string,
    }
)
DELETE_SCREEN_SCHEMA = vol.Schema({vol.Required("screen"): cv.string})


def _coordinator(hass: HomeAssistant) -> TerminusCoordinator:
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if not entries:
        raise ServiceValidationError("Terminus is not configured")
    return entries[0].runtime_data


def _find_screen(screens: list[TerminusScreen], wanted: str) -> TerminusScreen:
    key = wanted.casefold()
    for scr in screens:
        if key in {(scr.label or "").casefold(), (scr.name or "").casefold(), str(scr.id)}:
            return scr
    raise ServiceValidationError(f"Unknown Terminus screen: {wanted}")


async def set_playlist(call: ServiceCall) -> ServiceResponse:
    """Create or update a playlist so it shows exactly these screens, in order.

    Screens are matched by label or name (case-insensitive). The playlist is
    matched by label or name, and created when missing.
    """
    coordinator = _coordinator(call.hass)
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


async def update_screen(call: ServiceCall) -> ServiceResponse:
    """Replace a screen's content (HTML) or image URL, or rename it."""
    fields = {k: call.data[k] for k in ("content", "uri", "label") if call.data.get(k)}
    if not fields:
        raise ServiceValidationError("Give content, uri or label")
    coordinator = _coordinator(call.hass)
    try:
        screen = _find_screen(await coordinator.client.async_get_screens(), call.data["screen"])
        saved = await coordinator.client.async_update_screen(screen.id, **fields)
    except TerminusError as err:
        raise HomeAssistantError(f"Terminus: {err}") from err
    await coordinator.async_request_refresh()
    return {"id": saved.id, "label": saved.title}


async def delete_screen(call: ServiceCall) -> ServiceResponse:
    """Delete a screen that no playlist uses."""
    coordinator = _coordinator(call.hass)
    client = coordinator.client
    try:
        screen = _find_screen(await client.async_get_screens(), call.data["screen"])
        used = [p.title for p in await client.async_get_playlists() if screen.id in p.items.values()]
        if used:
            raise ServiceValidationError(f"Screen {screen.title} is in playlist(s): {', '.join(used)}")
        await client.async_delete_screen(screen.id)
    except TerminusError as err:
        raise HomeAssistantError(f"Terminus: {err}") from err
    await coordinator.async_request_refresh()
    return {"id": screen.id, "label": screen.title}


def async_setup_services(hass: HomeAssistant) -> None:
    """Register set_playlist, update_screen and delete_screen."""
    for name, handler, schema in (
        (SERVICE_SET_PLAYLIST, set_playlist, SET_PLAYLIST_SCHEMA),
        (SERVICE_UPDATE_SCREEN, update_screen, UPDATE_SCREEN_SCHEMA),
        (SERVICE_DELETE_SCREEN, delete_screen, DELETE_SCREEN_SCHEMA),
    ):
        hass.services.async_register(DOMAIN, name, handler, schema=schema, supports_response=SupportsResponse.OPTIONAL)
