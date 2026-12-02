"""Shared PAPER evidence statuses and exchange-clock units.

The approved Phase 13 simplification removes the standalone readiness evaluator and its
GO LIVE preconditions. Measured progress belongs to paper.report; calibration criteria
belong to BT19. These definitions remain shared by PaperGate and PAPER evidence.
"""

from enum import StrEnum
from typing import Final

EXCHANGE_DAY_MS: Final = 86_400_000
MAX_EXCHANGE_MS: Final = 10**14
"""Exchange milliseconds only; reject microsecond or nanosecond values at input boundaries."""


class ReadinessStatus(StrEnum):
    """A measured evidence or acceptance result; UNKNOWN never counts as PASS."""

    PASS = "PASS"  # noqa: S105 - a verdict name, not a credential
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"
