"""Rate-limit counters read from response headers (research/binance.md BX-RL-02).

"Every response carries ``X-MBX-USED-WEIGHT-(n)(letter)``; order responses carry
``X-MBX-ORDER-COUNT-(n)(letter)`` (10S and 1M seen); rejected orders may lack it."
The interval letters are S, M, H and D. This module only extracts the numbers; deciding what they
mean (the lanes and fractions of ``RateGovernor``, EXECUTION.md section 12) is not its job.

Endpoint caveat, BX-RL-02: ``GET /fapi/v1/ticker/bookTicker`` returns an inaccurate
``X-MBX-USED-WEIGHT-1M``. The caller ignores the weight reading of that endpoint; this module has
no endpoint knowledge.

A header that matches the name pattern but whose value is not a plain non-negative integer, whose
interval number is zero or has more than ``INTERVAL_NUMBER_MAX_DIGITS`` digits, is NOT dropped
silently: its name is listed in ``malformed`` so the governor can treat the reading as unknown
(fail closed). The extractor never raises, whatever the headers hold (SAFE-02: ``int()`` of a
digits-only name segment of 5000 digits raised ``ValueError``, an escape from the read path). A
listed name is cut to ``MALFORMED_NAME_MAX_CHARS``: a response head may carry a very long one.
"""

import re
from collections.abc import Iterable
from types import MappingProxyType
from typing import Final

from trader.adapters.base.transport.constants import MAX_HEADER_NAME_CHARS
from trader.adapters.base.transport.model import HttpResponse
from trader_domain.rate_budget import RateLimitHeaders as RateLimitHeaders  # noqa: PLC0414
from trader_domain.rate_budget import RateLimitKind as RateLimitKind  # noqa: PLC0414
from trader_domain.rate_budget import RateLimitReading as RateLimitReading  # noqa: PLC0414

INTERVAL_NUMBER_MAX_DIGITS: Final = 6
"""The ``(n)`` of ``X-MBX-USED-WEIGHT-(n)(letter)`` has at most this many digits (engineering bound;
the documented values are 1 and 10, BX-RL-02). A longer number is malformed, never converted."""
MALFORMED_NAME_MAX_CHARS: Final = MAX_HEADER_NAME_CHARS
"""A header name kept in ``malformed`` is cut to this length (engineering bound)."""

_PATTERN: Final = re.compile(
    r"^x-mbx-(?P<kind>used-weight|order-count)-(?P<number>[0-9]+)(?P<unit>[smhd])$", re.IGNORECASE
)
_UNIT_SECONDS: Final = MappingProxyType({"S": 1, "M": 60, "H": 3_600, "D": 86_400})
_INTEGER: Final = re.compile(r"^[0-9]{1,15}$")
_KIND_BY_NAME: Final = MappingProxyType(
    {"used-weight": "USED_WEIGHT", "order-count": "ORDER_COUNT"}
)


RETRY_AFTER_MAX_DIGITS: Final = 9
"""``Retry-After`` is read only as plain seconds of at most this many digits."""


def extract_rate_limit_headers(response: HttpResponse) -> RateLimitHeaders:
    """Read the ``X-MBX-USED-WEIGHT-*`` and ``X-MBX-ORDER-COUNT-*`` headers of ``response``."""
    return rate_limit_headers_from_pairs(response.headers)


def retry_after_from_pairs(pairs: Iterable[tuple[str, str]]) -> int | None:
    """The ``Retry-After`` seconds of a header list (the gate's SENT rate headers), or None.

    Only plain ASCII digits are read; anything else is None, never a guessed wait.
    """
    for name, raw in pairs:
        if type(name) is not str or type(raw) is not str or name.lower() != "retry-after":
            continue
        text = raw.strip()
        if text.isascii() and text.isdigit() and len(text) <= RETRY_AFTER_MAX_DIGITS:
            return int(text)
        return None
    return None


def rate_limit_headers_from_pairs(pairs: Iterable[tuple[str, str]]) -> RateLimitHeaders:
    """The same reading over plain (name, value) pairs, e.g. a gate SENT answer's headers."""
    readings: list[RateLimitReading] = []
    malformed: list[str] = []
    for name, raw in pairs:
        match = _PATTERN.match(name)
        if match is None:
            continue
        unit = match["unit"].upper()
        number_text = match["number"]
        value = raw.strip()
        # The digits are bounded BEFORE int(): CPython refuses to convert thousands of digits.
        if (
            len(number_text) > INTERVAL_NUMBER_MAX_DIGITS
            or int(number_text) == 0
            or not _INTEGER.fullmatch(value)
        ):
            malformed.append(name[:MALFORMED_NAME_MAX_CHARS])
            continue
        number = int(number_text)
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
