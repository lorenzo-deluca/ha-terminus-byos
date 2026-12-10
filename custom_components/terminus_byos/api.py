"""Minimal asynchronous client for the Terminus (TRMNL BYOS) server API.

Terminus authenticates server-side API calls with a JWT obtained from
``POST /login`` (email + password). Access tokens expire (30 minutes by
default), so the client logs in lazily and transparently re-logs in once
when the token is rejected (401, or 400 with an "expired JWT" body).

Only the endpoints this integration needs are implemented:

* ``GET  /api/devices``, ``PATCH /api/devices/:id``
* ``GET  /api/models``
* ``GET  /api/playlists``, ``POST /api/playlists``, ``PATCH /api/playlists/:id``
* ``GET  /api/screens``, ``POST /api/screens``, ``PATCH``/``DELETE /api/screens/:id``
* ``GET  /api/firmware``
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, time
import socket
from typing import Any, Self

from aiohttp import ClientError, ClientResponse, ClientSession
from aiohttp.hdrs import METH_DELETE, METH_GET, METH_PATCH, METH_POST
from yarl import URL

from .const import LOGGER

USER_AGENT = "HomeAssistant-terminus_byos"


class TerminusError(Exception):
    """Generic Terminus error."""


class TerminusConnectionError(TerminusError):
    """Terminus could not be reached."""


class TerminusAuthenticationError(TerminusError):
    """Login credentials or access token were rejected."""


def _as_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except TypeError, ValueError:
        return None


def _as_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except TypeError, ValueError:
        return None


def _as_bool(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


def _as_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _parse_time(value: Any) -> time | None:
    """Parse Terminus ``HH:MM:SS`` strings."""
    if not value:
        return None
    try:
        return time.fromisoformat(str(value))
    except ValueError:
        return None


def _parse_datetime(value: Any) -> datetime | None:
    """Parse Terminus ISO 8601 timestamps."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return None


def format_time(value: time | None) -> str | None:
    """Serialize a time for the Terminus API."""
    return value.strftime("%H:%M:%S") if value is not None else None


@dataclass(frozen=True, kw_only=True)
class TerminusDevice:
    """A device as reported by ``GET /api/devices``.

    Values are passed through as Terminus reports them. Nothing is derived
    or estimated here. ``battery_charge`` is the percentage the device
    itself reports (TRMNL X gas gauge); devices that do not report it leave
    it at Terminus's default of ``0.0``.
    """

    id: int
    label: str | None
    mac_address: str | None
    model_id: int | None
    playlist_id: int | None
    firmware_version: str | None
    firmware_update: bool | None
    battery_charge: float | None
    battery_voltage: float | None
    charging: bool | None
    wifi_signal: int | None
    wifi_band: float | None
    refresh_rate: int | None
    wake_reason: str | None
    wake_duration: int | None
    width: int | None
    height: int | None
    # Settings newer Terminus versions report; None on servers that do not.
    command: str | None
    touch_bar: str | None
    display_profile: str | None
    display_compatibility: bool | None
    image_timeout: int | None
    panel_revision: str | None
    sleep_start_at: time | None
    sleep_stop_at: time | None
    synced_at: datetime | None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        """Build a device from an API payload."""
        return cls(
            id=int(data["id"]),
            label=_as_str(data.get("label")),
            mac_address=_as_str(data.get("mac_address")),
            model_id=_as_int(data.get("model_id")),
            playlist_id=_as_int(data.get("playlist_id")),
            firmware_version=_as_str(data.get("firmware_version")),
            firmware_update=_as_bool(data.get("firmware_update")),
            battery_charge=_as_float(data.get("battery_charge")),
            battery_voltage=_as_float(data.get("battery_voltage")),
            charging=_as_bool(data.get("charging")),
            wifi_signal=_as_int(data.get("wifi_signal")),
            wifi_band=_as_float(data.get("wifi_band")),
            refresh_rate=_as_int(data.get("refresh_rate")),
            wake_reason=_as_str(data.get("wake_reason")),
            wake_duration=_as_int(data.get("wake_duration")),
            width=_as_int(data.get("width")),
            height=_as_int(data.get("height")),
            command=_as_str(data.get("command")),
            touch_bar=_as_str(data.get("touch_bar")),
            display_profile=_as_str(data.get("display_profile")),
            display_compatibility=_as_bool(data.get("display_compatibility")),
            image_timeout=_as_int(data.get("image_timeout")),
            panel_revision=_as_str(data.get("panel_revision")),
            sleep_start_at=_parse_time(data.get("sleep_start_at")),
            sleep_stop_at=_parse_time(data.get("sleep_stop_at")),
            synced_at=_parse_datetime(data.get("synced_at")),
        )

    @property
    def sleep_enabled(self) -> bool:
        """Return True when a sleep schedule is configured.

        Terminus has no separate flag; sleep is active when both times exist.
        """
        return self.sleep_start_at is not None and self.sleep_stop_at is not None


@dataclass(frozen=True, kw_only=True)
class TerminusModel:
    """A device model as reported by ``GET /api/models``."""

    id: int
    name: str | None
    label: str | None
    kind: str | None
    width: int | None
    height: int | None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        """Build a model from an API payload."""
        return cls(
            id=int(data["id"]),
            name=_as_str(data.get("name")),
            label=_as_str(data.get("label")),
            kind=_as_str(data.get("kind")),
            width=_as_int(data.get("width")),
            height=_as_int(data.get("height")),
        )


@dataclass(frozen=True, kw_only=True)
class TerminusPlaylist:
    """A playlist as reported by ``GET /api/playlists``."""

    id: int
    name: str | None
    label: str | None
    current_item_id: int | None
    # playlist item id -> screen id, in playlist order
    items: dict[int, int]
    # "automatic" (every check-in moves to the next screen) or "manual" (stays put)
    mode: str | None = None

    @property
    def title(self) -> str:
        """Human readable name."""
        return self.label or self.name or f"Playlist {self.id}"

    @property
    def current_screen_id(self) -> int | None:
        """Screen id of the item the playlist is currently showing."""
        if self.current_item_id is None:
            return None
        return self.items.get(self.current_item_id)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        """Build a playlist from an API payload."""
        items: dict[int, int] = {}
        raw = [item for item in data.get("items") or [] if isinstance(item, dict)]
        # Terminus does not promise an order; `position` does.
        for item in sorted(raw, key=lambda item: _as_int(item.get("position")) or 0):
            item_id = _as_int(item.get("id"))
            screen_id = _as_int(item.get("screen_id"))
            if item_id is not None and screen_id is not None:
                items[item_id] = screen_id
        return cls(
            id=int(data["id"]),
            name=_as_str(data.get("name")),
            label=_as_str(data.get("label")),
            current_item_id=_as_int(data.get("current_item_id")),
            items=items,
            mode=_as_str(data.get("mode")),
        )


@dataclass(frozen=True, kw_only=True)
class TerminusScreen:
    """A screen as reported by ``GET /api/screens``."""

    id: int
    name: str | None
    label: str | None
    uri: str | None
    mime_type: str | None
    updated_at: datetime | None

    @property
    def title(self) -> str:
        """Human readable name."""
        return self.label or self.name or f"Screen {self.id}"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        """Build a screen from an API payload."""
        return cls(
            id=int(data["id"]),
            name=_as_str(data.get("name")),
            label=_as_str(data.get("label")),
            uri=_as_str(data.get("uri")),
            mime_type=_as_str(data.get("mime_type")),
            updated_at=_parse_datetime(data.get("updated_at")),
        )


@dataclass(frozen=True, kw_only=True)
class TerminusFirmware:
    """A firmware record as reported by ``GET /api/firmware``."""

    id: int
    version: str | None
    model_ids: tuple[int, ...]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        """Build a firmware record from an API payload."""
        return cls(
            id=int(data["id"]),
            version=_as_str(data.get("version")),
            model_ids=tuple(m for m in (_as_int(x) for x in data.get("model_ids") or []) if m is not None),
        )


def normalize_url(url: str) -> str:
    """Normalize a user supplied server URL to ``scheme://host[:port]``.

    Raises ValueError when the URL is unusable.
    """
    url = url.strip()
    if "://" not in url:
        url = f"http://{url}"
    parsed = URL(url)
    if parsed.scheme not in ("http", "https") or not parsed.host:
        raise ValueError(f"Invalid Terminus URL: {url}")
    return str(parsed.with_path("").with_query(None).with_fragment(None)).rstrip("/")


# Seconds to wait for a screen write: Terminus renders the HTML before it replies.
SCREEN_WRITE_TIMEOUT = 120


class TerminusClient:
    """Client for the Terminus server API."""

    def __init__(
        self,
        url: str,
        username: str,
        password: str,
        session: ClientSession,
        *,
        request_timeout: float = 15,
    ) -> None:
        """Initialize the client. ``url`` must already be normalized."""
        self.url = url
        self._username = username
        self._password = password
        self._session = session
        self._request_timeout = request_timeout
        self._token: str | None = None
        self._login_lock = asyncio.Lock()

    async def async_login(self) -> None:
        """Obtain an access token. No-op when a token is already held."""
        async with self._login_lock:
            if self._token is not None:
                return
            response = await self._raw_request(
                METH_POST,
                "/login",
                json={"login": self._username, "password": self._password},
                authenticated=False,
            )
            if response.status in (400, 401, 403):
                raise TerminusAuthenticationError("Terminus rejected the login credentials")
            if response.status >= 400:
                raise TerminusError(f"Login failed with HTTP status {response.status}")
            data = await self._read_json(response)
            token = data.get("access_token") if isinstance(data, dict) else None
            if not token:
                token = _token_from_header(response)
            if not token:
                raise TerminusError("Login response did not contain an access token")
            self._token = token

    async def async_get_devices(self) -> list[TerminusDevice]:
        """Return all devices."""
        data = await self._request(METH_GET, "/api/devices")
        return [TerminusDevice.from_dict(item) for item in _data_list(data)]

    async def async_get_models(self) -> list[TerminusModel]:
        """Return all device models."""
        data = await self._request(METH_GET, "/api/models")
        return [TerminusModel.from_dict(item) for item in _data_list(data)]

    async def async_get_playlists(self) -> list[TerminusPlaylist]:
        """Return all playlists (with their items)."""
        data = await self._request(METH_GET, "/api/playlists")
        return [TerminusPlaylist.from_dict(item) for item in _data_list(data)]

    async def async_get_screens(self) -> list[TerminusScreen]:
        """Return all screens."""
        data = await self._request(METH_GET, "/api/screens")
        return [TerminusScreen.from_dict(item) for item in _data_list(data)]

    async def async_get_firmware(self) -> list[TerminusFirmware]:
        """Return all firmware records known to Terminus."""
        data = await self._request(METH_GET, "/api/firmware")
        return [TerminusFirmware.from_dict(item) for item in _data_list(data)]

    async def async_save_playlist(
        self,
        playlist_id: int | None,
        *,
        name: str,
        label: str,
        screen_ids: list[int] | None = None,
        **fields: Any,
    ) -> TerminusPlaylist:
        """Create a playlist (playlist_id None) or patch an existing one.

        ``screen_ids`` replaces the items; left out, the items stay. ``fields`` are other
        playlist attributes (``mode``, ``current_item_id``). Terminus wants name and label
        on every write.
        """
        playlist: dict[str, Any] = {"name": name, "label": label, **fields}
        if screen_ids is not None:
            playlist["items"] = [{"screen_id": str(sid)} for sid in screen_ids]
        body = {"playlist": playlist}
        if playlist_id is None:
            data = await self._request(METH_POST, "/api/playlists", json=body)
        else:
            data = await self._request(METH_PATCH, f"/api/playlists/{playlist_id}", json=body)
        if not isinstance(data, dict) or not isinstance(data.get("data"), dict):
            raise TerminusError("Unexpected response from Terminus playlist save")
        return TerminusPlaylist.from_dict(data["data"])

    async def async_create_screen(self, **fields: Any) -> TerminusScreen:
        """Create a screen from HTML ``content`` or an image ``uri``.

        Needs ``model_id``, ``name`` and ``label``; ``playlist_id`` appends it to a playlist.
        """
        return await self._async_write_screen(METH_POST, "/api/screens", fields)

    async def async_update_screen(self, screen_id: int, **fields: Any) -> TerminusScreen:
        """Patch a screen with new HTML ``content`` or image ``uri``; Terminus re-renders it."""
        return await self._async_write_screen(METH_PATCH, f"/api/screens/{screen_id}", fields)

    async def _async_write_screen(self, method: str, path: str, fields: dict[str, Any]) -> TerminusScreen:
        """Send a screen write.

        Terminus renders the new content before it answers, which on a small server takes
        longer than an ordinary request, so this call waits up to ``SCREEN_WRITE_TIMEOUT``.
        """
        data = await self._request(
            method,
            path,
            json={"screen": fields},
            time_limit=max(self._request_timeout, SCREEN_WRITE_TIMEOUT),
        )
        if not isinstance(data, dict) or not isinstance(data.get("data"), dict):
            raise TerminusError("Unexpected response from Terminus screen write")
        return TerminusScreen.from_dict(data["data"])

    async def async_delete_screen(self, screen_id: int) -> None:
        """Delete a screen."""
        await self._request(METH_DELETE, f"/api/screens/{screen_id}")

    def absolute_url(self, uri: str) -> str:
        """Return an absolute URL for a Terminus relative URI."""
        if uri.startswith(("http://", "https://")):
            return uri
        return f"{self.url}/{uri.lstrip('/')}"

    async def async_update_device(self, device_id: int, **fields: Any) -> TerminusDevice:
        """Patch device attributes and return the updated device."""
        data = await self._request(METH_PATCH, f"/api/devices/{device_id}", json={"device": fields})
        if not isinstance(data, dict) or not isinstance(data.get("data"), dict):
            raise TerminusError("Unexpected response from Terminus device update")
        return TerminusDevice.from_dict(data["data"])

    async def async_set_sleep(self, device_id: int, start: time | None, stop: time | None) -> TerminusDevice:
        """Set or clear the sleep schedule. Terminus needs both or neither."""
        return await self.async_update_device(
            device_id,
            sleep_start_at=format_time(start),
            sleep_stop_at=format_time(stop),
        )

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        time_limit: float | None = None,
    ) -> Any:
        """Perform an authenticated request, re-logging in once on a bad token."""
        if self._token is None:
            await self.async_login()
        response = await self._raw_request(method, path, json=json, time_limit=time_limit)
        if await _token_rejected(response):
            LOGGER.debug("Terminus rejected the access token, logging in again")
            self._token = None
            await self.async_login()
            response = await self._raw_request(method, path, json=json, time_limit=time_limit)
            if await _token_rejected(response):
                raise TerminusAuthenticationError("Terminus rejected the access token after a fresh login")
        if response.status >= 400:
            body = (await response.text())[:300]
            raise TerminusError(f"{method} {path} failed with HTTP status {response.status}: {body}")
        if (token := _token_from_header(response)) is not None:
            self._token = token
        return await self._read_json(response)

    async def _raw_request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        authenticated: bool = True,
        time_limit: float | None = None,
    ) -> ClientResponse:
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        }
        if authenticated:
            headers["Authorization"] = f"Bearer {self._token}"
        seconds = self._request_timeout if time_limit is None else time_limit
        try:
            async with asyncio.timeout(seconds):
                response = await self._session.request(
                    method,
                    f"{self.url}{path}",
                    headers=headers,
                    json=json,
                    allow_redirects=False,
                )
                # Read the body inside the timeout so callers never block on it.
                await response.read()
                return response
        except TimeoutError as err:
            # TimeoutError has no message of its own: say what timed out.
            raise TerminusConnectionError(
                f"Terminus at {self.url} did not answer {method} {path} within {seconds:g} seconds"
            ) from err
        except (ClientError, socket.gaierror) as err:
            raise TerminusConnectionError(f"Error communicating with Terminus at {self.url}: {err}") from err

    async def _read_json(self, response: ClientResponse) -> Any:
        try:
            return await response.json(content_type=None)
        except (ValueError, ClientError) as err:
            raise TerminusError("Terminus returned a response that is not JSON") from err


async def _token_rejected(response: ClientResponse) -> bool:
    """Return True when Terminus rejected the access token.

    Terminus answers a missing or invalid token with 401, but an expired one
    with 400 and ``{"error":"expired JWT access token"}``.
    """
    if response.status == 401:
        return True
    if 300 <= response.status < 400:
        # Without a valid session Terminus redirects to its login page.
        return True
    if response.status == 400:
        return "jwt" in (await response.text()).lower()
    return False


def _token_from_header(response: ClientResponse) -> str | None:
    """Return a token echoed in the Authorization response header, if any."""
    header = response.headers.get("Authorization")
    if not header:
        return None
    return header.removeprefix("Bearer").strip() or None


def _data_list(data: Any) -> list[dict[str, Any]]:
    if not isinstance(data, dict) or not isinstance(data.get("data"), list):
        raise TerminusError("Unexpected response from Terminus")
    return [item for item in data["data"] if isinstance(item, dict)]
