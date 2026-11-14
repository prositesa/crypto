"""The documented shared USD-M fundingRate/fundingInfo request quota.

This is extra admission alongside the original global weight/ban/throttle path.
One actual shared native budget and Clock share one bounded rolling window,
even across market-client instances. Rejected or cancelled attempts are never
refunded here, so this counter can only be conservative. No waiting or retry.
"""

import threading
import weakref
from collections import deque
from dataclasses import dataclass, field
from typing import Final

from trader.adapters.binance.budget import BudgetRefusal, RefusalReason, WeightBudget
from trader_domain.clock import NS_PER_S, Clock

FUNDING_REQUESTS_PER_WINDOW: Final = 500
FUNDING_REQUEST_WINDOW_NS: Final = 300 * NS_PER_S


@dataclass(slots=True)
class _Window:
    clock: Clock
    last_ns: int
    attempts: deque[int] = field(default_factory=deque)


_LOCK = threading.Lock()
_WINDOWS: weakref.WeakKeyDictionary[WeightBudget, _Window] = weakref.WeakKeyDictionary()


def reserve_funding_request(budget: object, clock: Clock) -> None:
    """Reserve one attempt before I/O, or refuse with its exact window relief.

    Both USD-M funding endpoints must use this SAME original budget identity.
    Samples are monotonic bookkeeping only; no financial clock is issued.
    """
    if type(budget) is not WeightBudget or budget._clock is not clock:  # noqa: SLF001 -- Exact original native budget coordinate, never a supplied counter DTO.
        raise ValueError("USD-M funding requires the original shared budget and Clock")
    with _LOCK:
        # Sample in admission order: two actual callers must not manufacture a
        # backwards chronology merely by reaching the lock in another order.
        now = clock.monotonic_ns()
        if type(now) is not int or now < 0:
            raise ValueError("USD-M funding admission needs a native nonnegative monotonic sample")
        window = _WINDOWS.get(budget)
        if window is None:
            window = _Window(clock, now)
            _WINDOWS[budget] = window
        if window.clock is not clock or now < window.last_ns:
            raise ValueError("USD-M funding admission coordinate changed")
        window.last_ns = now
        while window.attempts and now - window.attempts[0] >= FUNDING_REQUEST_WINDOW_NS:
            window.attempts.popleft()
        if len(window.attempts) >= FUNDING_REQUESTS_PER_WINDOW:
            raise BudgetRefusal(
                RefusalReason.WEIGHT_CAP,
                window.attempts[0] + FUNDING_REQUEST_WINDOW_NS - now,
            )
        window.attempts.append(now)
