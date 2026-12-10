"""Tests for the config and options flows."""

from __future__ import annotations

from unittest.mock import MagicMock

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.terminus_byos.api import TerminusAuthenticationError, TerminusConnectionError
from custom_components.terminus_byos.const import CONF_FULL_VOLTAGE, CONF_LOW_BATTERY, DOMAIN

from .conftest import LOGIN, URL


async def test_user_flow(hass: HomeAssistant, client: MagicMock) -> None:
    """A valid login creates the entry with a normalized URL."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {**LOGIN, "url": "terminus.test:2300/"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["url"] == URL
    assert result["result"].unique_id == URL


@pytest.mark.parametrize(
    ("error", "key"),
    [
        (TerminusAuthenticationError("no"), "invalid_auth"),
        (TerminusConnectionError("down"), "cannot_connect"),
        (RuntimeError, "unknown"),
    ],
)
async def test_user_flow_errors(hass: HomeAssistant, client: MagicMock, error: Exception, key: str) -> None:
    """Login problems are shown on the form, then the user can retry."""
    client.async_login.side_effect = error
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], LOGIN)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": key}
    client.async_login.side_effect = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], LOGIN)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_invalid_url(hass: HomeAssistant, client: MagicMock) -> None:
    """An unusable URL is rejected before contacting the server."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {**LOGIN, "url": "ftp://x"})
    assert result["errors"] == {"url": "invalid_url"}


async def test_already_configured(hass: HomeAssistant, client: MagicMock, config_entry: MockConfigEntry) -> None:
    """The same server cannot be added twice."""
    config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], LOGIN)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_options_flow(hass: HomeAssistant, client: MagicMock, config_entry: MockConfigEntry) -> None:
    """Options store the calibration and reload the entry."""
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_FULL_VOLTAGE: 4.071, CONF_LOW_BATTERY: 15}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert config_entry.options == {CONF_FULL_VOLTAGE: 4.07, CONF_LOW_BATTERY: 15}
    assert hass.states.get("binary_sensor.office_battery_low").attributes["threshold"] == 15
