"""Rate-limit counters read from response headers (research/binance.md BX-RL-02).

"Every response carries ``X-MBX-USED-WEIGHT-(n)(letter)``; order responses carry
``X-MBX-ORDER-COUNT-(n)(letter)`` (10S and 1M seen); rejected orders may lack it."
The interval letters are S, M, H and D. This module only extracts the numbers; deciding what they
mean (the lanes and fractions of ``RateGovernor``, EXECUTION.md section 12) is not its job.

Endpoint caveat, BX-RL-02: ``GET /fapi/v1/ticker/bookTicker`` returns an inaccurate
``X-MBX-USED-WEIGHT-1M``. The caller ignores the weight reading of that endpoint; this module has
no endpoint knowledge.

A header that matches the name pattern but whose value is not a plain non-negative integer is NOT
dropped silently: its name is listed in ``malformed`` so the governor can treat the reading as
unknown (fail closed).
"""

import re
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from trader.adapters.base.transport.model import HttpResponse

_PATTERN: Final = re.compile(
    r"^x-mbx-(?P<kind>used-weight|order-count)-(?P<number>[0-9]+)(?P<unit>[smhd])$", re.IGNORECASE
)
_UNIT_SECONDS: Final = MappingProxyType({"S": 1, "M": 60, "H": 3_600, "D": 86_400})
_INTEGER: Final = re.compile(r"^[0-9]{1,15}$")
_KIND_BY_NAME: Final = MappingProxyType(
    {"used-weight": "USED_WEIGHT", "order-count": "ORDER_COUNT"}
)


class RateLimitKind(StrEnum):
    """Which counter a header carries."""

    USED_WEIGHT = "USED_WEIGHT"
    ORDER_COUNT = "ORDER_COUNT"


class RateLimitReading(BaseModel):
    """One counter: ``value`` used in the window of ``interval_number`` ``interval_unit``."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    kind: RateLimitKind
    interval_number: int = Field(gt=0)
    interval_unit: str
    window_s: int = Field(gt=0)
    value: int = Field(ge=0)


class RateLimitHeaders(BaseModel):
    """Every counter of one response, in header order, and the names of unreadable ones."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    readings: tuple[RateLimitReading, ...]
    malformed: tuple[str, ...]

    def value(self, kind: RateLimitKind, window_s: int) -> int | None:
        """The counter of ``kind`` for a window of ``window_s`` seconds, or None if absent."""
        for reading in self.readings:
            if reading.kind is kind and reading.window_s == window_s:
                return reading.value
        return None


def extract_rate_limit_headers(response: HttpResponse) -> RateLimitHeaders:
    """Read the ``X-MBX-USED-WEIGHT-*`` and ``X-MBX-ORDER-COUNT-*`` headers of ``response``."""
    readings: list[RateLimitReading] = []
    malformed: list[str] = []
    for name, raw in response.headers:
        match = _PATTERN.match(name)
        if match is None:
            continue
        unit = match["unit"].upper()
        number = int(match["number"])
        value = raw.strip()
        if number == 0 or not _INTEGER.fullmatch(value):
            malformed.append(name)
            continue
        readings.append(
            RateLimitReading(
                kind=RateLimitKind(_KIND_BY_NAME[match["kind"].lower()]),
                interval_number=number,
                interval_unit=unit,
                window_s=number * _UNIT_SECONDS[unit],
                value=int(value),
            )
        )
    return RateLimitHeaders(readings=tuple(readings), malformed=tuple(malformed))
