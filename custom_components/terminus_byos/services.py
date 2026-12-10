"""Services of the Terminus BYOS integration."""

from collections.abc import Iterable, Mapping
from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.util import slugify
import voluptuous as vol

from .api import TerminusError, TerminusModel, TerminusPlaylist, TerminusScreen
from .const import DOMAIN
from .coordinator import TerminusCoordinator

SERVICE_SET_PLAYLIST = "set_playlist"
SERVICE_SHOW_SCREEN = "show_screen"
SERVICE_CREATE_SCREEN = "create_screen"
SERVICE_UPDATE_SCREEN = "update_screen"
SERVICE_DELETE_SCREEN = "delete_screen"

# Which Terminus server, when several are configured.
ENTRY = {vol.Optional("config_entry_id"): cv.string}
SCREEN_SOURCE = {
    vol.Optional("content"): cv.string,
    vol.Optional("uri"): cv.string,
    vol.Optional("dither"): cv.boolean,
    vol.Optional("preprocessed"): cv.boolean,
}
SET_PLAYLIST_SCHEMA = vol.Schema(
    {
        **ENTRY,
        vol.Required("playlist"): cv.string,
        vol.Required("screens"): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional("mode"): vol.In(["automatic", "manual"]),
    }
)
SHOW_SCREEN_SCHEMA = vol.Schema({**ENTRY, vol.Required("playlist"): cv.string, vol.Required("screen"): cv.string})
CREATE_SCREEN_SCHEMA = vol.Schema(
    {
        **ENTRY,
        vol.Required("name"): cv.string,
        vol.Optional("label"): cv.string,
        vol.Optional("model"): cv.string,
        vol.Optional("playlist"): cv.string,
        **SCREEN_SOURCE,
    }
)
UPDATE_SCREEN_SCHEMA = vol.Schema(
    {**ENTRY, vol.Required("screen"): cv.string, vol.Optional("label"): cv.string, **SCREEN_SOURCE}
)
DELETE_SCREEN_SCHEMA = vol.Schema({**ENTRY, vol.Required("screen"): cv.string})


def _coordinator(call: ServiceCall) -> TerminusCoordinator:
    """The server to act on: the only one configured, or the one config_entry_id names."""
    entries = call.hass.config_entries.async_loaded_entries(DOMAIN)
    if (wanted := call.data.get("config_entry_id")) is not None:
        entries = [entry for entry in entries if entry.entry_id == wanted]
    if not entries:
        raise ServiceValidationError("No Terminus server found")
    if len(entries) > 1:
        raise ServiceValidationError("Several Terminus servers are configured: give config_entry_id")
    return entries[0].runtime_data


def _find[T: (TerminusScreen, TerminusPlaylist, TerminusModel)](items: Iterable[T], wanted: str, kind: str) -> T:
    """Match by label or name (case-insensitive), or by id."""
    key = wanted.casefold()
    for item in items:
        if key in {(item.label or "").casefold(), (item.name or "").casefold(), str(item.id)}:
            return item
    raise ServiceValidationError(f"Unknown Terminus {kind}: {wanted}")


def _screen_source(data: Mapping[str, Any]) -> dict[str, Any]:
    """What Terminus renders a screen from: HTML content or an image URL.

    Terminus renders on every screen write, so one of the two is always needed.
    """
    fields: dict[str, Any] = {k: data[k] for k in ("content", "uri") if data.get(k)}
    if not fields:
        raise ServiceValidationError("Give content or uri")
    if data.get("dither"):
        fields["mode"] = "dither"
    if data.get("preprocessed"):
        fields["preprocessed"] = True
    return fields


async def set_playlist(call: ServiceCall) -> ServiceResponse:
    """Create or update a playlist so it shows exactly these screens, in order.

    Screens are matched by label or name (case-insensitive). The playlist is
    matched by label or name, and created when missing.
    """
    coordinator = _coordinator(call)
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
        names = {
            "name": existing.name if existing and existing.name else slugify(wanted).replace("_", "-"),
            "label": existing.label if existing and existing.label else wanted,
        }
        mode = {"mode": call.data["mode"]} if "mode" in call.data else {}
        saved = await client.async_save_playlist(existing.id if existing else None, **names, screen_ids=ids, **mode)
        if saved.current_item_id is None and saved.items:
            # Terminus forgets the current screen when the items are replaced, and a manual
            # playlist without one shows an error. Stay on the same screen, else start over.
            keep = existing.current_screen_id if existing else None
            item_id = next((i for i, sid in saved.items.items() if sid == keep), next(iter(saved.items)))
            saved = await client.async_save_playlist(saved.id, **names, current_item_id=item_id)
    except TerminusError as err:
        raise HomeAssistantError(f"Terminus: {err}") from err
    await coordinator.async_request_refresh()
    return {"id": saved.id, "label": saved.title, "created": existing is None, "screen_ids": ids}


async def show_screen(call: ServiceCall) -> ServiceResponse:
    """Make a playlist jump to one of its screens, shown at the device's next check-in."""
    coordinator = _coordinator(call)
    client = coordinator.client
    try:
        playlist = _find(await client.async_get_playlists(), call.data["playlist"], "playlist")
        in_playlist = [s for s in await client.async_get_screens() if s.id in playlist.items.values()]
        screen = _find(in_playlist, call.data["screen"], f"screen in playlist {playlist.title}")
        item_ids = list(playlist.items)
        index = list(playlist.items.values()).index(screen.id)
        if playlist.mode != "manual":
            # An automatic playlist moves on before it serves a screen: park it one item
            # earlier (index -1 wraps to the last item).
            index -= 1
        await client.async_save_playlist(
            playlist.id,
            name=playlist.name or playlist.title,
            label=playlist.title,
            current_item_id=item_ids[index],
        )
    except TerminusError as err:
        raise HomeAssistantError(f"Terminus: {err}") from err
    await coordinator.async_request_refresh()
    return {"id": playlist.id, "label": playlist.title, "screen_id": screen.id}


async def create_screen(call: ServiceCall) -> ServiceResponse:
    """Create a screen from HTML or an image URL, optionally at the end of a playlist."""
    fields = _screen_source(call.data)
    coordinator = _coordinator(call)
    client = coordinator.client
    data = coordinator.data
    if (wanted := call.data.get("model")) is not None:
        model_id = _find(data.models.values(), wanted, "model").id
    else:
        # A screen is rendered for one model: default to the devices' model when they agree.
        model_ids = {device.model_id for device in data.devices.values() if device.model_id is not None}
        if len(model_ids) != 1:
            raise ServiceValidationError("Give model: it cannot be taken from the devices")
        model_id = model_ids.pop()
    try:
        if (playlist := call.data.get("playlist")) is not None:
            fields["playlist_id"] = _find(await client.async_get_playlists(), playlist, "playlist").id
        saved = await client.async_create_screen(
            model_id=model_id, name=call.data["name"], label=call.data.get("label") or call.data["name"], **fields
        )
    except TerminusError as err:
        raise HomeAssistantError(f"Terminus: {err}") from err
    await coordinator.async_request_refresh()
    return {"id": saved.id, "label": saved.title}


async def update_screen(call: ServiceCall) -> ServiceResponse:
    """Replace a screen's content (HTML) or image URL; a new label can go with it."""
    fields = _screen_source(call.data)
    if call.data.get("label"):
        fields["label"] = call.data["label"]
    coordinator = _coordinator(call)
    try:
        screen = _find(await coordinator.client.async_get_screens(), call.data["screen"], "screen")
        saved = await coordinator.client.async_update_screen(screen.id, **fields)
    except TerminusError as err:
        raise HomeAssistantError(f"Terminus: {err}") from err
    await coordinator.async_request_refresh()
    return {"id": saved.id, "label": saved.title}


async def delete_screen(call: ServiceCall) -> ServiceResponse:
    """Delete a screen that no playlist uses."""
    coordinator = _coordinator(call)
    client = coordinator.client
    try:
        screen = _find(await client.async_get_screens(), call.data["screen"], "screen")
        used = [p.title for p in await client.async_get_playlists() if screen.id in p.items.values()]
        if used:
            raise ServiceValidationError(f"Screen {screen.title} is in playlist(s): {', '.join(used)}")
        await client.async_delete_screen(screen.id)
    except TerminusError as err:
        raise HomeAssistantError(f"Terminus: {err}") from err
    await coordinator.async_request_refresh()
    return {"id": screen.id, "label": screen.title}


def async_setup_services(hass: HomeAssistant) -> None:
    """Register the playlist and screen services."""
    for name, handler, schema in (
        (SERVICE_SET_PLAYLIST, set_playlist, SET_PLAYLIST_SCHEMA),
        (SERVICE_SHOW_SCREEN, show_screen, SHOW_SCREEN_SCHEMA),
        (SERVICE_CREATE_SCREEN, create_screen, CREATE_SCREEN_SCHEMA),
        (SERVICE_UPDATE_SCREEN, update_screen, UPDATE_SCREEN_SCHEMA),
        (SERVICE_DELETE_SCREEN, delete_screen, DELETE_SCREEN_SCHEMA),
    ):
        hass.services.async_register(DOMAIN, name, handler, schema=schema, supports_response=SupportsResponse.OPTIONAL)
