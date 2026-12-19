"""Tests for the configurable polling interval.

The options flow itself is not covered here: config_flow.py imports
homeassistant.helpers.service_info.zeroconf, which the test environment's
Home Assistant does not ship, and the suite deliberately avoids standing up
a Home Assistant instance. What matters for existing installations is that
the coordinator reads the interval from the entry options and keeps the old
5-second default when nobody set one.
"""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from custom_components.vesta_local.const import (
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)
from custom_components.vesta_local.coordinator import VestaDataUpdateCoordinator


def interval_for(options: dict) -> float:
    """Build a coordinator with the given entry options, return its interval."""
    hass = MagicMock()
    client = MagicMock()
    client.host = "192.168.1.184"
    entry = MagicMock()
    entry.entry_id = "entry-id"
    entry.options = options
    coordinator = VestaDataUpdateCoordinator(hass, client, entry)
    return coordinator.update_interval.total_seconds()


def test_defaults_to_five_seconds_without_options() -> None:
    """Entries created before the option existed must not change behaviour."""
    assert interval_for({}) == DEFAULT_SCAN_INTERVAL


@pytest.mark.parametrize("seconds", [MIN_SCAN_INTERVAL, 3, 10, MAX_SCAN_INTERVAL])
def test_uses_the_configured_interval(seconds: int) -> None:
    """A stored interval wins over the default."""
    assert interval_for({CONF_SCAN_INTERVAL: seconds}) == seconds


def test_bounds_leave_room_for_the_requested_three_seconds() -> None:
    """Issue #13 asks for 2-3s polling; the bounds must allow it."""
    assert MIN_SCAN_INTERVAL <= 3 <= MAX_SCAN_INTERVAL
