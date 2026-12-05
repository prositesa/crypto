"""Closed outage bounds and same-boot clock-jump refusals."""

import pytest

from trader.sys.power.outage import OUTAGE_PRECISION_NS, ClockJumpError, outage_bounds
from trader_domain.clock import NS_PER_S
from trader_domain.health_wire import CoreHealth


def _alive() -> CoreHealth:
    return CoreHealth(
        ts_utc_ns=100 * NS_PER_S,
        ts_mono_ns=40 * NS_PER_S,
        service_state="RUNNING",
        store_state="PASS",
        vault_state="PASS",
        preflight_state="UNVERIFIED",
        non_flat=None,
        last_protect_verified_ns=None,
    )


def test_outage_bounds_are_closed_utc_milliseconds_with_explicit_precision() -> None:
    assert outage_bounds(_alive(), 130 * NS_PER_S, 70 * NS_PER_S, same_boot=True) == (
        100_000,
        130_000,
    )


def test_host_reboot_does_not_compare_monotonic_epochs() -> None:
    assert outage_bounds(_alive(), 140 * NS_PER_S, 2 * NS_PER_S, same_boot=False) == (
        100_000,
        140_000,
    )


def test_backward_utc_and_monotonic_clocks_are_refused() -> None:
    with pytest.raises(ClockJumpError, match="UTC clock moved backwards"):
        outage_bounds(_alive(), 99 * NS_PER_S, 70 * NS_PER_S, same_boot=True)
    with pytest.raises(ClockJumpError, match="monotonic clock moved backwards"):
        outage_bounds(_alive(), 130 * NS_PER_S, 39 * NS_PER_S, same_boot=True)


def test_same_boot_clock_disagreement_beyond_precision_is_refused() -> None:
    with pytest.raises(ClockJumpError, match="disagree beyond precision"):
        outage_bounds(
            _alive(),
            130 * NS_PER_S,
            70 * NS_PER_S + OUTAGE_PRECISION_NS + 1,
            same_boot=True,
        )


def test_empty_window_and_invalid_clock_evidence_are_refused() -> None:
    with pytest.raises(ValueError, match="elapsed UTC"):
        outage_bounds(_alive(), 100 * NS_PER_S, 70 * NS_PER_S, same_boot=True)
    with pytest.raises(ValueError, match="at least one millisecond"):
        outage_bounds(_alive(), 100 * NS_PER_S + 1, 40 * NS_PER_S + 1, same_boot=True)
    with pytest.raises(TypeError, match="CoreHealth"):
        outage_bounds(None, 130 * NS_PER_S, 70 * NS_PER_S, same_boot=True)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="explicit native bool"):
        outage_bounds(_alive(), 130 * NS_PER_S, 70 * NS_PER_S, same_boot=1)  # type: ignore[arg-type]
