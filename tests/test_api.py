"""Tests for the Terminus API client."""

from __future__ import annotations

import asyncio

from aiohttp import ClientError
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker, AiohttpClientMockResponse

from custom_components.terminus_byos.api import (
    TerminusAuthenticationError,
    TerminusClient,
    TerminusConnectionError,
    TerminusDevice,
    TerminusError,
    TerminusPlaylist,
    normalize_url,
)

from .conftest import DEVICE_PAYLOAD, URL


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("terminus.local:2300", "http://terminus.local:2300"),
        (" https://t.example/path?x=1 ", "https://t.example"),
        ("http://192.168.1.2:2300/", "http://192.168.1.2:2300"),
    ],
)
def test_normalize_url(raw: str, expected: str) -> None:
    """URLs are reduced to scheme://host[:port]."""
    assert normalize_url(raw) == expected


@pytest.mark.parametrize("raw", ["ftp://x", "http://"])
def test_normalize_url_invalid(raw: str) -> None:
    """Unusable URLs raise ValueError."""
    with pytest.raises(ValueError):
        normalize_url(raw)


def test_playlist_parsing() -> None:
    """Playlist items map item id -> screen id; the current screen follows."""
    pl = TerminusPlaylist.from_dict(
        {
            "id": 5,
            "label": "Weekdays",
            "current_item_id": 2,
            "items": [{"id": 1, "screen_id": 10}, {"id": 2, "screen_id": "11"}, "junk"],
        }
    )
    assert pl.items == {1: 10, 2: 11}
    assert pl.current_screen_id == 11
    assert pl.title == "Weekdays"
    assert pl.mode is None


def test_playlist_items_follow_position() -> None:
    """Items come out in playlist order, whatever order Terminus lists them in."""
    pl = TerminusPlaylist.from_dict(
        {
            "id": 5,
            "mode": "manual",
            "items": [{"id": 2, "screen_id": 11, "position": 2}, {"id": 1, "screen_id": 10, "position": 1}],
        }
    )
    assert list(pl.items.values()) == [10, 11]
    assert pl.mode == "manual"


def test_device_settings_are_optional() -> None:
    """Settings an older Terminus does not report parse as None."""
    device = TerminusDevice.from_dict(DEVICE_PAYLOAD)
    assert (device.command, device.touch_bar, device.image_timeout) == ("screen_forward", "tap", 0)
    old = TerminusDevice.from_dict({"id": 1})
    assert (old.command, old.display_compatibility, old.image_timeout, old.panel_revision) == (None,) * 4


def _client(hass: HomeAssistant) -> TerminusClient:
    return TerminusClient(URL, "me@example.com", "secret", async_get_clientsession(hass))


async def test_login_and_get_devices(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Login stores the token and devices are parsed."""
    aioclient_mock.post(f"{URL}/login", json={"access_token": "abc"})
    aioclient_mock.get(f"{URL}/api/devices", json={"data": [DEVICE_PAYLOAD]})
    devices = await _client(hass).async_get_devices()
    assert devices[0].battery_voltage == 3.77
    assert aioclient_mock.mock_calls[-1][3]["Authorization"] == "Bearer abc"


async def test_bad_credentials(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """A refused login raises TerminusAuthenticationError."""
    aioclient_mock.post(f"{URL}/login", status=401)
    with pytest.raises(TerminusAuthenticationError):
        await _client(hass).async_login()


async def test_expired_token_relogin(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """An expired JWT (HTTP 400) triggers one fresh login."""
    client = _client(hass)
    aioclient_mock.post(f"{URL}/login", json={"access_token": "abc"})
    await client.async_login()
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/api/devices", status=400, text='{"error":"expired JWT access token"}')
    aioclient_mock.post(f"{URL}/login", json={"access_token": "def"})
    with pytest.raises(TerminusAuthenticationError):
        await client.async_get_devices()  # still rejected after the fresh login
    assert [c[1].path for c in aioclient_mock.mock_calls] == ["/api/devices", "/login", "/api/devices"]


async def test_redirect_counts_as_rejected_token(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Terminus redirects to its login page without a valid session."""
    aioclient_mock.post(f"{URL}/login", json={"access_token": "abc"})
    aioclient_mock.get(f"{URL}/api/devices", status=302)
    with pytest.raises(TerminusAuthenticationError):
        await _client(hass).async_get_devices()


async def test_http_error_and_bad_payload(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Server errors and unexpected bodies raise TerminusError."""
    aioclient_mock.post(f"{URL}/login", json={"access_token": "abc"})
    aioclient_mock.get(f"{URL}/api/devices", status=500, text="boom")
    aioclient_mock.get(f"{URL}/api/models", json={"unexpected": True})
    client = _client(hass)
    with pytest.raises(TerminusError, match="500"):
        await client.async_get_devices()
    with pytest.raises(TerminusError):
        await client.async_get_models()


async def test_connection_error(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Network failures raise TerminusConnectionError."""
    aioclient_mock.post(f"{URL}/login", exc=ClientError())
    with pytest.raises(TerminusConnectionError):
        await _client(hass).async_login()


async def test_timeout_error_says_what_timed_out(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """A timeout names the request and the limit instead of an empty message."""
    aioclient_mock.post(f"{URL}/login", exc=TimeoutError())
    with pytest.raises(TerminusConnectionError, match=r"did not answer POST /login within 15 seconds"):
        await _client(hass).async_login()


async def test_screen_write_waits_for_rendering(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """A screen update outlives the ordinary request timeout while Terminus renders it."""

    async def slow(method: str, url: str, data: object) -> AiohttpClientMockResponse:
        await asyncio.sleep(0.2)
        return AiohttpClientMockResponse(
            method, url, json={"data": {"id": 10, "label": "Sleep", "name": "sleep", "model_id": 1, "uri": "/s.png"}}
        )

    aioclient_mock.post(f"{URL}/login", json={"access_token": "abc"})
    aioclient_mock.patch(f"{URL}/api/screens/10", side_effect=slow)
    aioclient_mock.get(f"{URL}/api/screens", side_effect=slow)
    client = TerminusClient(URL, "me@example.com", "secret", async_get_clientsession(hass), request_timeout=0.05)
    assert (await client.async_update_screen(10, content="<p>x</p>")).id == 10
    with pytest.raises(TerminusConnectionError, match=r"within 0\.05 seconds"):
        await client.async_get_screens()


async def test_save_playlist(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Creating a playlist posts the screen ids; updating patches them."""
    aioclient_mock.post(f"{URL}/login", json={"access_token": "abc"})
    saved = {"data": {"id": 7, "label": "Weekend", "items": [{"id": 1, "screen_id": 12}]}}
    aioclient_mock.post(f"{URL}/api/playlists", json=saved)
    aioclient_mock.patch(f"{URL}/api/playlists/7", json=saved)
    client = _client(hass)
    created = await client.async_save_playlist(None, name="weekend", label="Weekend", screen_ids=[12])
    assert created.id == 7
    assert aioclient_mock.mock_calls[-1][2] == {
        "playlist": {"name": "weekend", "label": "Weekend", "items": [{"screen_id": "12"}]}
    }
    await client.async_save_playlist(7, name="weekend", label="Weekend", screen_ids=[12])
    assert aioclient_mock.mock_calls[-1][0] == "PATCH"
    # Without screen ids the items are left alone; other attributes pass through.
    await client.async_save_playlist(7, name="weekend", label="Weekend", mode="manual", current_item_id=1)
    assert aioclient_mock.mock_calls[-1][2] == {
        "playlist": {"name": "weekend", "label": "Weekend", "mode": "manual", "current_item_id": 1}
    }


def test_absolute_url(hass: HomeAssistant) -> None:
    """Relative screen URIs become absolute."""
    client = TerminusClient(URL, "u", "p", None)  # type: ignore[arg-type]
    assert client.absolute_url("/uploads/a.png") == f"{URL}/uploads/a.png"
    assert client.absolute_url("https://cdn/x.png") == "https://cdn/x.png"


async def test_update_and_delete_screen(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Screens are patched under a ``screen`` key and deleted by id."""
    aioclient_mock.post(f"{URL}/login", json={"access_token": "abc"})
    aioclient_mock.patch(
        f"{URL}/api/screens/10",
        json={"data": {"id": 10, "label": "Sleep", "name": "sleep", "model_id": 1, "uri": "/s.png"}},
    )
    aioclient_mock.delete(f"{URL}/api/screens/10", json={"data": {"id": 10}})
    client = _client(hass)
    screen = await client.async_update_screen(10, content="<p>x</p>")
    assert screen.id == 10
    assert aioclient_mock.mock_calls[-1][2] == {"screen": {"content": "<p>x</p>"}}
    await client.async_delete_screen(10)
    assert aioclient_mock.mock_calls[-1][0] == "DELETE"


async def test_create_screen(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """A screen is created by posting its fields under a ``screen`` key."""
    aioclient_mock.post(f"{URL}/login", json={"access_token": "abc"})
    aioclient_mock.post(
        f"{URL}/api/screens", json={"data": {"id": 13, "label": "Demo", "name": "demo", "uri": "/uploads/d.png"}}
    )
    screen = await _client(hass).async_create_screen(model_id=1, name="demo", label="Demo", content="<p>x</p>")
    assert screen.id == 13
    assert aioclient_mock.mock_calls[-1][2] == {
        "screen": {"model_id": 1, "name": "demo", "label": "Demo", "content": "<p>x</p>"}
    }
