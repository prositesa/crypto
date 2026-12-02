"""Pure timing eligibility for an original owned ordinary call.

Callers retain physical journal/hash/scope and current-domain authority. This
kernel grants none of them. Its ordinary origin comes from the documented
mono-before-UTC observation port (_OwnedExchangeTime.observe); subtracting the
original host-axis deadline is conservative, never a simultaneous-read claim.
No clock is read, window created, timestamp rewritten or timer renewed here.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Literal

from trader_domain.brain_ids import MAX_INT64
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from trader_domain.brain_invocation import OriginalCallWindowV1
    from trader_domain.brain_records import ExchangeTimingV1, OriginalDeadlineV1

type CallTimingReason = Literal[
    "SOURCE_UNAVAILABLE",
    "OFFSET_UNAVAILABLE",
    "ORIGINAL_AXIS_UNAVAILABLE",
    "ORIGINAL_WINDOW_UNAVAILABLE",
    "SOURCE_CHANGED",
    "MONOTONIC_ORDER_UNAVAILABLE",
    "ORIGINAL_DEADLINE_ELAPSED",
    "ORIGINAL_CALL_WINDOW_ELAPSED",
]


class CallTimingState(StrEnum):
    IN_WINDOW = "IN_WINDOW"
    UNKNOWN = "UNKNOWN"
    LATE = "LATE"


@dataclass(frozen=True, slots=True)
class CallTiming:
    """A timing classification, not physical binding or a native call permit."""

    state: CallTimingState
    reason: CallTimingReason | None
    deadline_mono_ns: int | None


def _unavailable(point: ExchangeTimingV1) -> CallTimingReason | None:
    observation = point.observation
    if observation is None:
        return "SOURCE_UNAVAILABLE"
    estimate = observation.estimate.to_estimate()
    if (
        point.exchange_ms is None
        or not estimate.usable_for_signing
        or estimate.offset_ns is None
        or observation.selected_sample is None
    ):
        return "OFFSET_UNAVAILABLE"
    return None


def assess_owned_call_timing(  # noqa: PLR0911 -- Each closed timing absence retains its actual classification.
    original: OriginalDeadlineV1,
    point: ExchangeTimingV1,
    *,
    after: ExchangeTimingV1 | None = None,
    original_window: OriginalCallWindowV1 | None = None,
) -> CallTiming:
    """Compare actual owned points with the immutable original monotonic cap.

    New usable clock samples are allowed. Current corrected exchange labels are
    retained DATA, not another expiry axis. ``after`` is the captured dispatch
    for a receipt; its availability/order is required too. An optional existing
    window further limits the current point. The caller must already bind its
    scope/boot/namespace; this helper neither infers nor manufactures that proof.
    """
    reason = _unavailable(original.origin)
    origin = original.origin.observation
    if reason is not None or origin is None:
        return CallTiming(CallTimingState.UNKNOWN, reason or "SOURCE_UNAVAILABLE", None)
    offset = origin.estimate.offset_ns
    if offset is None or (
        original.deadline_utc_ns + offset != original.deadline_exch_ms * NS_PER_MS
    ):
        return CallTiming(CallTimingState.UNKNOWN, "ORIGINAL_AXIS_UNAVAILABLE", None)
    duration = original.deadline_utc_ns - origin.host_utc_ns
    end_mono = origin.monotonic_ns + duration
    if duration <= 0 or not origin.monotonic_ns < end_mono <= MAX_INT64:
        return CallTiming(CallTimingState.UNKNOWN, "ORIGINAL_WINDOW_UNAVAILABLE", None)
    previous_mono = origin.monotonic_ns
    for captured in (point,) if after is None else (after, point):
        reason = _unavailable(captured)
        observed = captured.observation
        if reason is not None or observed is None:
            return CallTiming(CallTimingState.UNKNOWN, reason or "SOURCE_UNAVAILABLE", end_mono)
        if observed.source is not origin.source:
            return CallTiming(CallTimingState.UNKNOWN, "SOURCE_CHANGED", end_mono)
        if observed.monotonic_ns < previous_mono:
            return CallTiming(CallTimingState.UNKNOWN, "MONOTONIC_ORDER_UNAVAILABLE", end_mono)
        if observed.monotonic_ns > end_mono:
            return CallTiming(CallTimingState.LATE, "ORIGINAL_DEADLINE_ELAPSED", end_mono)
        previous_mono = observed.monotonic_ns
    if original_window is not None:
        if previous_mono < original_window.issued_mono_ns:
            return CallTiming(CallTimingState.UNKNOWN, "MONOTONIC_ORDER_UNAVAILABLE", end_mono)
        if previous_mono >= original_window.expires_mono_ns:
            return CallTiming(CallTimingState.LATE, "ORIGINAL_CALL_WINDOW_ELAPSED", end_mono)
    return CallTiming(CallTimingState.IN_WINDOW, None, end_mono)
