"""Closed outage bounds from an existing heartbeat and explicit current clocks."""

from typing import Final

from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.health_wire import CoreHealth

OUTAGE_PRECISION_S: Final = 10
OUTAGE_PRECISION_NS: Final = OUTAGE_PRECISION_S * NS_PER_S


class ClockJumpError(ValueError):
    """Clock evidence cannot produce an honest outage window."""


def valid_stamp(value: object, name: str) -> int:
    """Return a nanosecond clock stamp: a non-negative native integer, never a bool or a float.

    The one stamp rule of the power package; ``restart.py`` validates its stamps here too.
    """
    if type(value) is not int or value < 0:
        raise ValueError(f"{name} must be a non-negative native integer")
    return value


def checked_bounds(
    alive_ts_utc_ns: int,
    alive_ts_mono_ns: int,
    now_utc_ns: int,
    now_mono_ns: int,
    *,
    same_boot: bool,
    precision_ns: int,
) -> tuple[int, int]:
    """Return UTC millisecond bounds [alive.ts, now] from primitive stamps and explicit precision.

    The monotonic stamps are compared only within one boot: a new boot restarts that clock.
    Across boots (``same_boot`` False) only a backwards UTC is refused: a forward UTC step, or a
    backwards one smaller than the outage, cannot be detected and changes the bounds.
    """
    utc = valid_stamp(now_utc_ns, "now_utc_ns")
    mono = valid_stamp(now_mono_ns, "now_mono_ns")
    if type(same_boot) is not bool:
        raise TypeError("same_boot must be explicit native bool evidence")
    alive_utc = valid_stamp(alive_ts_utc_ns, "alive_ts_utc_ns")
    alive_mono = valid_stamp(alive_ts_mono_ns, "alive_ts_mono_ns")
    if type(precision_ns) is not int or precision_ns <= 0:
        raise ValueError("precision_ns must be a positive native integer")
    if utc < alive_utc:
        raise ClockJumpError("UTC clock moved backwards after the heartbeat")
    if utc == alive_utc:
        raise ValueError("an outage window requires elapsed UTC time")
    if same_boot:
        if mono < alive_mono:
            raise ClockJumpError("monotonic clock moved backwards within one boot")
        utc_elapsed = utc - alive_utc
        mono_elapsed = mono - alive_mono
        if abs(utc_elapsed - mono_elapsed) > precision_ns:
            raise ClockJumpError("UTC and monotonic elapsed times disagree beyond precision")
    start_ms, end_ms = alive_utc // NS_PER_MS, utc // NS_PER_MS
    if end_ms <= start_ms:
        raise ValueError("an outage window requires at least one millisecond")
    return start_ms, end_ms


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
    return checked_bounds(
        alive.ts_utc_ns,
        alive.ts_mono_ns,
        now_utc_ns,
        now_mono_ns,
        same_boot=same_boot,
        precision_ns=OUTAGE_PRECISION_NS,
    )
