"""Closed outage bounds from an existing heartbeat and explicit current clocks."""

from typing import Final

from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.health_wire import CoreHealth

OUTAGE_PRECISION_S: Final = 10
OUTAGE_PRECISION_NS: Final = OUTAGE_PRECISION_S * NS_PER_S


class ClockJumpError(ValueError):
    """Clock evidence cannot produce an honest outage window."""


def _timestamp(value: object, name: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{name} must be a non-negative native integer")
    return value


def outage_bounds(
    alive: CoreHealth,
    now_utc_ns: int,
    now_mono_ns: int,
    *,
    same_boot: bool,
) -> tuple[int, int]:
    """Return UTC millisecond bounds [alive.ts, now], with checked same-boot clock evidence."""
    if type(alive) is not CoreHealth:
        raise TypeError("alive must be a native CoreHealth record")
    utc = _timestamp(now_utc_ns, "now_utc_ns")
    mono = _timestamp(now_mono_ns, "now_mono_ns")
    if type(same_boot) is not bool:
        raise TypeError("same_boot must be explicit native bool evidence")
    if utc < alive.ts_utc_ns:
        raise ClockJumpError("UTC clock moved backwards after the heartbeat")
    if utc == alive.ts_utc_ns:
        raise ValueError("an outage window requires elapsed UTC time")
    if same_boot:
        if mono < alive.ts_mono_ns:
            raise ClockJumpError("monotonic clock moved backwards within one boot")
        utc_elapsed = utc - alive.ts_utc_ns
        mono_elapsed = mono - alive.ts_mono_ns
        if abs(utc_elapsed - mono_elapsed) > OUTAGE_PRECISION_NS:
            raise ClockJumpError("UTC and monotonic elapsed times disagree beyond precision")
    start_ms, end_ms = alive.ts_utc_ns // NS_PER_MS, utc // NS_PER_MS
    if end_ms <= start_ms:
        raise ValueError("an outage window requires at least one millisecond")
    return start_ms, end_ms
