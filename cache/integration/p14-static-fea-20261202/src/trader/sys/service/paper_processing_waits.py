"""Measured PAPER processing budgets, separate from report and journal contracts.

Registry defaults and persisted rows receive the measured purpose floor; their
raw values remain unchanged metadata. Larger configured waits stay larger.
Callers retain their original absolute deadline captures and inherited parent,
order, stage and loan clamps. Neither helper reads a clock or renews a lease.

The local floor covers completed native local execution/start, settings, submit
and Source work. The distinct public-startup floor also covers the complete
service birth and warm restart; only the outer PAPER bootstrap uses that floor.
"""

from typing import Final

PAPER_LOCAL_PROCESSING_WAIT_MS: Final[int] = 70_000
PAPER_PUBLIC_STARTUP_WAIT_MS: Final[int] = 110_000


def paper_processing_wait_ms(configured_ms: int) -> int:
    """Apply the measured local floor to an already validated configured wait."""
    return max(configured_ms, PAPER_LOCAL_PROCESSING_WAIT_MS)


def paper_startup_wait_ms(configured_ms: int) -> int:
    """Apply the complete public PAPER startup floor at its original birth only."""
    return max(configured_ms, PAPER_PUBLIC_STARTUP_WAIT_MS)
