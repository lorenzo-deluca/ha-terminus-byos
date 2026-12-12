"""Derived values for Terminus devices (local additions to the fork)."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from itertools import pairwise

from homeassistant.util import dt as dt_util

from .api import TerminusDevice
from .const import (
    DEFAULT_FULL_VOLTAGE,
    MIN_OFFLINE_AFTER,
    OFFLINE_INTERVALS,
    USB_DECLINE_V,
    USB_DROP_V,
    USB_JUMP_V,
    USB_ONLY_V,
    USB_STALL_V,
    USB_WINDOW,
    VOLTAGE_CURVE,
)


def percent_from_voltage(voltage: float | None, full_voltage: float = DEFAULT_FULL_VOLTAGE) -> int | None:
    """Estimate the charge of a single LiPo cell from its voltage."""
    if not voltage:
        return None
    # Scale the reading so that the device's own "full" maps to the curve's top.
    voltage *= VOLTAGE_CURVE[0][0] / full_voltage
    if voltage >= VOLTAGE_CURVE[0][0]:
        return 100
    for (v_hi, p_hi), (v_lo, p_lo) in pairwise(VOLTAGE_CURVE):
        if voltage >= v_lo:
            return round(p_lo + (p_hi - p_lo) * (voltage - v_lo) / (v_hi - v_lo))
    return 0


def battery_percent(device: TerminusDevice, full_voltage: float = DEFAULT_FULL_VOLTAGE) -> int | None:
    """Return the device's own charge reading, or an estimate from voltage.

    TRMNL X reports a gauge reading; TRMNL OG does not and Terminus stores 0.0,
    so the voltage curve is used instead.
    """
    if device.battery_charge:
        return round(device.battery_charge)
    return percent_from_voltage(device.battery_voltage, full_voltage)


def battery_source(device: TerminusDevice) -> str | None:
    """Tell whether battery_percent() came from the device or from voltage."""
    if device.battery_charge:
        return "device"
    if device.battery_voltage:
        return "voltage"
    return None


def offline_after(device: TerminusDevice, sleep_rate: int | None = None) -> timedelta:
    """Awake time without check-ins after which the device counts as offline.

    sleep_rate is the refresh rate the device went to sleep with (see
    SleepRate); without it the device's current rate is used.
    """
    rate = sleep_rate or device.refresh_rate or 900
    return max(timedelta(seconds=rate * OFFLINE_INTERVALS), MIN_OFFLINE_AFTER)


def _sleep_overlap(start: datetime, end: datetime, sleep_from: time, sleep_to: time) -> timedelta:
    """Total time inside the daily sleep window between start and end (in their time zone)."""
    total = timedelta()
    tz = start.tzinfo
    day = start.date() - timedelta(days=1)
    # Bounded loop: at most ~40 days are inspected.
    for _ in range(40):
        if day > end.date():
            break
        win_start = datetime.combine(day, sleep_from, tz)
        win_end = datetime.combine(day, sleep_to, tz)
        if win_end <= win_start:
            win_end += timedelta(days=1)
        lo, hi = max(start, win_start), min(end, win_end)
        if hi > lo:
            total += hi - lo
        day += timedelta(days=1)
    return total


def awake_gap(device: TerminusDevice, now: datetime | None = None) -> timedelta | None:
    """Time since the last check-in, not counting the sleep schedule."""
    if device.synced_at is None:
        return None
    # Terminus applies the sleep times in its own time zone, which is the offset it
    # puts on its timestamps. That is not always Home Assistant's (a container in UTC).
    synced = device.synced_at if device.synced_at.tzinfo else dt_util.as_local(device.synced_at)
    now = (now or dt_util.utcnow()).astimezone(synced.tzinfo)
    gap = now - synced
    if gap <= timedelta() or not device.sleep_enabled:
        return max(gap, timedelta())
    assert device.sleep_start_at is not None and device.sleep_stop_at is not None
    return gap - _sleep_overlap(synced, now, device.sleep_start_at, device.sleep_stop_at)


def is_connected(device: TerminusDevice, now: datetime | None = None, sleep_rate: int | None = None) -> bool | None:
    """True while the device keeps checking in as its refresh rate expects."""
    gap = awake_gap(device, now)
    if gap is None:
        return None
    return gap <= offline_after(device, sleep_rate)


class SleepRate:
    """Refresh rate the device went to sleep with at its last check-in.

    Terminus hands the device its refresh rate only when it checks in, so a
    rate changed in between applies from the next check-in on. Judging the
    gap by a new, shorter rate would call a sleeping device offline.
    """

    def __init__(self) -> None:
        """Start with nothing seen."""
        self.rate: int | None = None
        self._synced_at: datetime | None = None
        self._seen: int | None = None

    def update(self, device: TerminusDevice) -> int | None:
        """Feed one poll of the device; return the rate it is sleeping with."""
        rate = device.refresh_rate
        if rate is None:
            return self.rate
        if self.rate is None:
            # First poll (or after a restart): the current rate is the best guess.
            self.rate = rate
        elif device.synced_at != self._synced_at:
            # A check-in since the last poll: the device got either the rate seen
            # then or the one seen now. The longer one never raises a false alarm.
            self.rate = max(rate, self._seen or rate)
        self._synced_at = device.synced_at
        self._seen = rate
        return self.rate


class PowerDetector:
    """Infer USB power from the voltage the device sends at each check-in.

    TRMNL OG sends only the cell voltage. Plugging in lifts it at once
    (about +0.2 V), unplugging drops it, and a charging cell keeps rising until
    it is full. Once full, USB and battery read the same, so a flat voltage
    counts as battery. Errors are biased towards
    "on battery", which only costs a slower refresh.
    """

    def __init__(self, powered: bool | None = None) -> None:
        """Start from a restored state, if any."""
        self.powered = powered
        self._readings: list[tuple[datetime, float]] = []

    def seed(self, when: datetime, voltage: float) -> None:
        """Restore the last reading seen before a restart."""
        if not self._readings:
            self._readings.append((when, voltage))

    @property
    def last(self) -> tuple[datetime, float] | None:
        """The latest reading, if any."""
        return self._readings[-1] if self._readings else None

    def update(self, when: datetime | None, voltage: float | None) -> bool | None:
        """Feed one check-in; repeated readings of the same check-in are ignored."""
        if when is None or not voltage:
            return self.powered
        if self._readings and self._readings[-1][0] >= when:
            return self.powered
        prev = self._readings[-1][1] if self._readings else None
        self._readings.append((when, voltage))
        self._readings = [r for r in self._readings if when - r[0] <= USB_WINDOW * 2]

        if voltage >= USB_ONLY_V:
            self.powered = True
        elif prev is not None and voltage - prev >= USB_JUMP_V:
            self.powered = True
        elif prev is not None and prev - voltage >= USB_DROP_V:
            self.powered = False
        elif self.powered:
            old = [v for t, v in self._readings if when - t >= USB_WINDOW]
            if old:
                past = old[-1]
                # A full cell reads the same on USB and on battery, so "powered"
                # lasts only while the voltage keeps rising (i.e. while charging).
                if voltage - past < USB_STALL_V or past - voltage >= USB_DECLINE_V:
                    self.powered = False
        elif self.powered is None:
            self.powered = False
        return self.powered
