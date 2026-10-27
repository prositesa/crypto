"""SI3 own clock seam: the SafeBox imports no Core or L0 clock module.

Only this native implementation reads host time. Transaction consumers receive
Clock and apply their existing monotonic deadline and UTC validation.
"""

import time
from typing import Protocol


class Clock(Protocol):
    def now_utc_ns(self) -> int:
        """Return native UTC nanoseconds since the Unix epoch."""
        ...

    def monotonic_ns(self) -> int:
        """Return native monotonic nanoseconds for one clock instance."""
        ...


class SystemClock:
    """Native SafeBox clock; SI3 explicitly owns its independent clock seam."""

    def now_utc_ns(self) -> int:
        return time.time_ns()  # noqa: TID251 -- SI3 owns this SafeBox-native clock.

    def monotonic_ns(self) -> int:
        return time.monotonic_ns()  # noqa: TID251 -- SI3 owns this SafeBox-native clock.
