"""Constants for the Terminus BYOS integration.

Based on TobiasGrothmann/homeassistant-terminus-battery (GPL-3.0), extended with
battery percentage from voltage, USB power detection, low battery and
connectivity binary sensors, refresh rate, playlist, current screen, screen
preview and firmware update entities, and a service to manage playlists.
"""

from datetime import time, timedelta
import logging

DOMAIN = "terminus_byos"

LOGGER = logging.getLogger(__package__)

MANUFACTURER = "TRMNL"

# Devices check in every `refresh_rate` seconds, so a short poll keeps the
# battery reading and the current screen up to date.
DEFAULT_SCAN_INTERVAL = timedelta(minutes=2)

# Firmware list and screen catalogue change rarely: refresh them hourly (and
# immediately when a playlist points at a screen we do not know yet).
SLOW_REFRESH = timedelta(hours=1)

# Terminus requires both sleep times to be set together. When sleep mode is
# switched on for a device that never had a schedule, these are used.
DEFAULT_SLEEP_START = time(hour=22, minute=0)
DEFAULT_SLEEP_STOP = time(hour=6, minute=0)

# Options (Settings → Devices & services → Terminus → Configure).
CONF_FULL_VOLTAGE = "full_voltage"
CONF_LOW_BATTERY = "low_battery"
# Voltage a full cell reads at rest. The curve below assumes 4.20 V; devices whose
# ADC reads low (one TRMNL OG reads 4.07 V when full) set their own value.
DEFAULT_FULL_VOLTAGE = 4.20
# Battery percentage below which the "battery low" binary sensor turns on.
DEFAULT_LOW_BATTERY = 20

# A device is considered offline when it has not checked in for this many
# refresh intervals (sleep hours excluded), and never before MIN_OFFLINE_AFTER.
OFFLINE_INTERVALS = 3
MIN_OFFLINE_AFTER = timedelta(minutes=15)

# Refresh rate limits for the number entity (seconds).
REFRESH_RATE_MIN = 60
REFRESH_RATE_MAX = 86400

# LiPo open-circuit voltage -> percent. Used when the device reports no
# charge of its own (TRMNL OG has no fuel gauge; Terminus stores 0.0).
VOLTAGE_CURVE: tuple[tuple[float, int], ...] = (
    (4.20, 100),
    (4.10, 90),
    (4.00, 80),
    (3.95, 72),
    (3.90, 65),
    (3.85, 57),
    (3.80, 50),
    (3.75, 40),
    (3.70, 30),
    (3.65, 20),
    (3.60, 12),
    (3.50, 5),
    (3.30, 0),
)

# TRMNL OG does not report charging, so USB power is inferred from voltage.
USB_JUMP_V = 0.04  # rise between two check-ins that means "plugged in"
USB_DROP_V = 0.02  # fall between two check-ins that means "unplugged"
USB_ONLY_V = 4.25  # above this the cell cannot be resting on its own
USB_WINDOW = timedelta(minutes=60)  # trend window for the stall/decline checks
USB_STALL_V = 0.01  # a charging cell rises at least this much per window; flat = assume battery
USB_DECLINE_V = 0.03  # a full cell on USB does not lose this much in the window
