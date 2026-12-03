"""Original entry terms DATA shared by the brain and existing PAPER owners.

The optional lifetime fields preserve historical construction. Absence is not
an executable horizon; native callers must bind the actual owner and records.
No clock, I/O, timer, publication or financial permission is created here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from trader_domain.brain_used_weights import UsedWeightsBundleV1
    from trader_domain.risk_intent import TradeIntent


@dataclass(frozen=True, slots=True, kw_only=True)
class CapturedEntryTerms:
    """Original raw durations and immutable execution bounds, without renewal."""

    decision_id: str
    entry_ttl_min: int
    valid_for_min: int
    max_hold_min: int
    entry_expires_utc_ns: int
    dispatch_deadline_mono_ns: int
    entry_expires_mono_ns: int | None = None
    boot_id: str | None = None
    time_namespace: str | None = None


@dataclass(frozen=True, slots=True)
class PreparedBrainEntry:
    """The SAME intent and captured terms retained through one original operation."""

    intent: TradeIntent
    deadline_ns: int
    entry_terms: CapturedEntryTerms
    used_weights: UsedWeightsBundleV1 | None = None
