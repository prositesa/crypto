"""Creation-time deadline arithmetic over one supplied owned observation.

No clock is read and no deadline is renewed. Consumers retain these originals;
historical records without them remain unknown.
"""

from trader_domain.brain_records import ExchangeTimingV1, OriginalDeadlineV1
from trader_domain.clock import NS_PER_MS


def deadline_at_exchange(observed: ExchangeTimingV1, deadline_exch_ms: int) -> OriginalDeadlineV1:
    point = observed.observation
    if point is None or observed.exchange_ms is None or point.estimate.offset_ns is None:
        raise ValueError("ORIGINAL_EXCHANGE_TIMING_REQUIRED")
    return OriginalDeadlineV1(
        deadline_utc_ns=deadline_exch_ms * NS_PER_MS - point.estimate.offset_ns,
        deadline_exch_ms=deadline_exch_ms,
        origin=observed,
    )


def deadline_within(original: OriginalDeadlineV1, deadline_exch_ms: int) -> OriginalDeadlineV1:
    """Select an earlier policy bound using the original pair, never a later point."""
    if deadline_exch_ms > original.deadline_exch_ms:
        raise ValueError("ORIGINAL_DEADLINE_EXTENSION_REFUSED")
    return OriginalDeadlineV1(
        deadline_utc_ns=(
            original.deadline_utc_ns - (original.deadline_exch_ms - deadline_exch_ms) * NS_PER_MS
        ),
        deadline_exch_ms=deadline_exch_ms,
        origin=original.origin,
    )
