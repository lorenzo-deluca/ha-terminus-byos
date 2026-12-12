"""Tests for battery, power and connectivity helpers."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from homeassistant.util import dt as dt_util
import pytest

from custom_components.terminus_byos.util import (
    PowerDetector,
    SleepRate,
    awake_gap,
    battery_percent,
    is_connected,
    offline_after,
    percent_from_voltage,
)

from .conftest import make_device


@pytest.mark.parametrize(
    ("voltage", "expected"),
    [(None, None), (4.25, 100), (4.20, 100), (3.80, 50), (3.775, 45), (3.30, 0), (3.0, 0)],
)
def test_percent_from_voltage(voltage: float | None, expected: int | None) -> None:
    """The LiPo curve maps voltages and clamps at both ends."""
    assert percent_from_voltage(voltage) == expected


def test_full_voltage_calibration() -> None:
    """A device whose full cell reads 4.07 V shows 100 % at 4.07 V."""
    assert percent_from_voltage(4.07, full_voltage=4.07) == 100
    assert percent_from_voltage(4.07) < 100
    assert percent_from_voltage(3.77, full_voltage=4.07) > percent_from_voltage(3.77)


def test_battery_percent_prefers_device_gauge() -> None:
    """A fuel gauge reading (TRMNL X) wins over the voltage estimate."""
    assert battery_percent(make_device(battery_charge=73.4)) == 73
    assert battery_percent(make_device(battery_charge=0.0, battery_voltage=3.80)) == 50


def _feed(detector: PowerDetector, volts: list[float], step: int = 5) -> str:
    start = datetime(2026, 12, 10, 8, 0, tzinfo=dt_util.UTC)
    return "".join("U" if detector.update(start + timedelta(minutes=i * step), v) else "b" for i, v in enumerate(volts))


def test_power_detector_battery_noise() -> None:
    """Small ups and downs on battery never count as USB."""
    assert set(_feed(PowerDetector(), [3.77, 3.76, 3.77, 3.76] * 6)) == {"b"}


def test_power_detector_plug_charge_and_full() -> None:
    """A jump means plugged in; a flat voltage (full) falls back to battery."""
    charging = [3.77, 3.77, 3.98] + [round(3.98 + 0.004 * i, 3) for i in range(1, 20)]
    assert _feed(PowerDetector(), charging) == "bb" + "U" * 20
    flat = PowerDetector(powered=True)
    assert _feed(flat, [4.07, 4.08] * 9)[-1] == "b"


def test_power_detector_unplug_drop() -> None:
    """A drop between two check-ins means unplugged."""
    assert _feed(PowerDetector(), [3.77, 3.98, 3.99, 4.00, 3.85]) == "bUUUb"


def test_power_detector_ignores_repeated_checkin() -> None:
    """The same check-in polled twice is processed once."""
    det = PowerDetector()
    when = datetime(2026, 12, 10, 8, 0, tzinfo=dt_util.UTC)
    det.update(when, 3.77)
    assert det.update(when, 4.20) is False
    assert det.last == (when, 3.77)


def test_awake_gap_excludes_sleep() -> None:
    """Hours inside the sleep window do not count as missed check-ins."""
    tz = ZoneInfo("Europe/Rome")
    dt_util.set_default_time_zone(tz)
    seen = datetime(2026, 12, 9, 19, 55, tzinfo=tz)
    device = make_device(synced_at=seen.isoformat(), refresh_rate=900)
    morning = datetime(2026, 12, 10, 7, 40, tzinfo=tz)
    assert awake_gap(device, morning) == timedelta(minutes=15)
    assert is_connected(device, morning) is True
    assert is_connected(device, datetime(2026, 12, 10, 9, 0, tzinfo=tz)) is False


def test_awake_gap_without_sleep() -> None:
    """Without a schedule the gap is wall-clock time."""
    seen = dt_util.utcnow() - timedelta(minutes=50)
    device = make_device(synced_at=seen.isoformat(), sleep_start_at=None, sleep_stop_at=None)
    assert awake_gap(device) >= timedelta(minutes=50)
    assert is_connected(device) is False
    assert awake_gap(make_device(synced_at=None)) is None


def test_sleep_enabled() -> None:
    """Sleep is on only with both times set."""
    assert make_device().sleep_enabled
    assert not make_device(sleep_stop_at=None).sleep_enabled
    assert make_device().sleep_start_at == time(20, 0)


def test_sleep_window_follows_the_server_time_zone() -> None:
    """Terminus applies the sleep times in its own zone, not in Home Assistant's."""
    dt_util.set_default_time_zone(ZoneInfo("Europe/Rome"))
    # A Terminus running in UTC: the device sleeps 20:00-07:30 UTC.
    device = make_device(synced_at="2026-12-09T19:55:00+00:00", refresh_rate=900)
    morning = datetime(2026, 12, 10, 7, 40, tzinfo=dt_util.UTC)
    assert awake_gap(device, morning) == timedelta(minutes=15)
    assert is_connected(device, morning) is True


def test_offline_after_uses_the_rate_the_device_sleeps_with() -> None:
    """A rate lowered while the device sleeps does not make it look offline."""
    seen = dt_util.utcnow() - timedelta(minutes=50)
    device = make_device(synced_at=seen.isoformat(), refresh_rate=900, sleep_start_at=None, sleep_stop_at=None)
    assert offline_after(device) == timedelta(minutes=45)
    assert is_connected(device) is False
    assert offline_after(device, 3600) == timedelta(hours=3)
    assert is_connected(device, sleep_rate=3600) is True


def test_sleep_rate_follows_check_ins() -> None:
    """The rate changes only when the device checks in, and the longer one wins."""
    first = "2026-12-11T10:40:00+00:00"
    second = "2026-12-11T11:40:00+00:00"
    tracker = SleepRate()
    assert tracker.update(make_device(synced_at=first, refresh_rate=None)) is None
    assert tracker.update(make_device(synced_at=first, refresh_rate=3600)) == 3600
    # Lowered while asleep: the device still sleeps the hour it was given.
    assert tracker.update(make_device(synced_at=first, refresh_rate=900)) == 3600
    assert tracker.update(make_device(synced_at=first, refresh_rate=None)) == 3600
    # Checked in after the change: it now sleeps 15 minutes.
    assert tracker.update(make_device(synced_at=second, refresh_rate=900)) == 900
    # Lowered between a check-in and the next poll: which one it got is unknown.
    third = "2026-12-11T11:55:00+00:00"
    tracker.update(make_device(synced_at=second, refresh_rate=1800))
    assert tracker.update(make_device(synced_at=third, refresh_rate=300)) == 1800
