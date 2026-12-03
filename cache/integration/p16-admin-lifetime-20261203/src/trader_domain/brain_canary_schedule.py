"""Pure source identities and bounded delays for Core's original canary owner.

These are scheduling DATA. A source hash, due time or scope never permits a call.
Every new step still needs original native admission and its own counted debit.
"""

import re
from enum import StrEnum

from trader_domain.brain_ids import MAX_INT64
from trader_domain.canonical_json import content_id
from trader_domain.clock import NS_PER_S

_SOURCE = re.compile(r"[0-9a-f]{64}")
_MINUTES = (15, 30, 60, 120, 240, 360)
IDLE_NS = 24 * 3600 * NS_PER_S


class CanaryTrigger(StrEnum):
    BACKOFF = "BACKOFF"
    QUOTA_RESET = "QUOTA_RESET"
    IDLE24H = "IDLE24H"


def scheduled_canary_scope_id_of(trigger: CanaryTrigger, source_hash: str) -> str:
    """One durable source/step, independent of time, echo, account or model changes."""
    if type(trigger) is not CanaryTrigger:
        raise TypeError("NATIVE_CANARY_TRIGGER_REQUIRED")
    if type(source_hash) is not str or _SOURCE.fullmatch(source_hash) is None:
        raise ValueError("CANARY_SOURCE_HASH_REQUIRED")
    return content_id(
        "cyc_",
        {"v": 1, "purpose": "PROBE", "trigger": trigger.value, "source_hash": source_hash},
    )


def backoff_ns(failures: int) -> int:
    if type(failures) is not int or failures < 1:
        raise ValueError("CANARY_FAILURE_COUNT_REQUIRED")
    return _MINUTES[min(failures, len(_MINUTES)) - 1] * 60 * NS_PER_S


def due_after(at_utc_ns: int, duration_ns: int) -> int:
    """Reject overflow instead of inventing an unreachable/past timer."""
    if (
        type(at_utc_ns) is not int
        or type(duration_ns) is not int
        or duration_ns < 0
        or not 0 <= at_utc_ns <= MAX_INT64 - duration_ns
    ):
        raise ValueError("CANARY_TIME_REFUSED")
    return at_utc_ns + duration_ns
