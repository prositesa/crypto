"""Private operational duration prerequisite for the original vault flock budget.

Original Linuxdesign section6 requires five seconds of acquisition contention.
This cache proposal requires an explicit narrow CLK implementation-policy change.
It is not UTC, guard/signing/time-provenance authority or a transaction deadline.
No owner/cadence, lock, I/O, retry, service timer or public Clock is implemented.
Native Event timeout requests may return late; the future owner must recheck its
one original deadline after every return. No physical response bound is claimed.
"""

import threading
import time

VAULT_LOCK_WAIT_NS = 5_000_000_000
_NS_PER_SECOND = 1_000_000_000


def _monotonic_ns() -> int:
    return time.monotonic_ns()


def _wait_ns(duration_ns: int) -> None:
    if type(duration_ns) is not int or not 0 <= duration_ns <= VAULT_LOCK_WAIT_NS:
        raise ValueError("vault duration must be native nanoseconds within five seconds")
    if duration_ns == 0:
        return
    waiter = threading.Event()
    waiter.wait(duration_ns / _NS_PER_SECOND)
