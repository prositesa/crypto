"""The outcome of a Bybit V5 read: the retCode table and the HTTP statuses, fail closed.

Owner document: the multi-venue plan of 2026-10-16 (.cache/mv-design/PLAN.md task MV7, the line
    "outcomes.py: the read retCode table (10002 time, 10006 rate, 10009/10024 region, 10016 server,
    and so on) mapped to the L0 OutcomeClass"; task MV11, whose FakeBybit rows name 10002, 10003,
    10004, 10005, 10006, 10009, 10010 and 33004; section 10 U-5: 10009 and 10024 are the codes of a
    region restriction); the Bybit V5 error page DOC https://bybit-exchange.github.io/docs/v5/error
    (no saved copy exists in .cache; the codes that only that page names are marked so in
    ``RET_CODES``); the L0 classes of ``trader_domain.outcomes`` (research/binance.md 7.2).
Filled in: multi-venue task MV7, READ SIDE ONLY.

The rules (LIVE 2026-10-15, .cache/mv-design/fixtures/bybit, unless marked):

* A Bybit answer carries its outcome in the body: ``retCode`` 0 is success, anything else an error
  ON HTTP 200 (LIVE: an unknown symbol and a bad category both answered HTTP 200 with retCode
  10001). Only retCode 0 on HTTP 200 is ``ACCEPTED``; a retCode the table does not name is
  ``INDETERMINATE`` (never a success, never a guess).
* HTTP 403 is the IP ban ("access too frequent", DOC v5/rate-limit): ``RATE_LIMITED`` with the rule
  ``http:403:venue_down``, and the read client stops every call for 600 s (``budget.py``). HTTP 429
  is ``RATE_LIMITED``. HTTP 5XX without a code is ``RETRYABLE_FAILURE``. Every other status without
  a code is ``INDETERMINATE``: LIVE an unknown path answered HTTP 404 with an EMPTY body.
* A transport fault is classified by the phase it reached (EX-41), as for every venue.
* The rule text names the kind of a code (``code:10024:region``), so that a person and a later
  task (the venue state of MV22: REGION for U-5) can tell a region refusal from a bad parameter
  without the venue's message, which is untrusted text and is never kept.
"""

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.outcomes import (
    HTTP_MAX_STATUS,
    HTTP_MIN_STATUS,
    HTTP_OK,
    HTTP_TOO_MANY_REQUESTS,
    ClassifiedOutcome,
    OutcomeClass,
    classify_read_outcome,
)

HTTP_STATUS_FIRST: Final = HTTP_MIN_STATUS
HTTP_STATUS_LAST: Final = HTTP_MAX_STATUS

RET_CODE_OK: Final = 0
"""Bybit V5: ``retCode`` 0 is success (LIVE on every captured answer)."""
HTTP_IP_BAN: Final = 403
"""DOC v5/rate-limit: "403, access too frequent": the IP is banned for at least 10 minutes."""
HTTP_UNAUTHORIZED: Final = 401
HTTP_SERVER_ERROR_FIRST: Final = 500
HTTP_SERVER_ERROR_LAST: Final = 599

RULE_OK: Final = "code:0"
RULE_IP_BAN: Final = "http:403:venue_down"
RULE_THROTTLED: Final = "http:429"
RULE_SERVER: Final = "http:5xx"
RULE_UNAUTHORIZED: Final = "http:401"
RULE_UNKNOWN_CODE: Final = "code:unknown"
RULE_NO_RET_CODE: Final = "body:no_ret_code"
RULE_STATUS_UNLISTED: Final = "http:unlisted"
RULE_SUCCESS_NOT_200: Final = "input:success_code_without_200"


class ErrorKind(StrEnum):
    """What a non-zero retCode says, in the words a person and the venue state need."""

    PARAMETER = "parameter"
    TIME = "time"
    KEY = "key"
    PERMISSION = "permission"
    RATE = "rate"
    REGION = "region"
    SERVER = "server"
    ROUTE = "route"


class CodeSource(StrEnum):
    """Where a row of ``RET_CODES`` comes from."""

    LIVE = "LIVE"
    """Answered by Bybit to a keyless request of LA-MV1 (2026-10-15)."""
    PLAN = "PLAN"
    """Named by the multi-venue plan (MV7 outcomes line, MV11 FakeBybit rows, U-5)."""
    DOC_UNSAVED = "DOC_UNSAVED"
    """Named only by DOC v5/error, of which no copy is saved; task MV11 cites it in its row."""


@dataclass(frozen=True, slots=True)
class CodeRow:
    """One retCode: its kind, its L0 class and where the row comes from."""

    kind: ErrorKind
    outcome_class: OutcomeClass
    source: CodeSource


RET_CODES: Final = MappingProxyType(
    {
        10000: CodeRow(ErrorKind.SERVER, OutcomeClass.RETRYABLE_FAILURE, CodeSource.DOC_UNSAVED),
        10001: CodeRow(ErrorKind.PARAMETER, OutcomeClass.REJECTED, CodeSource.LIVE),
        10002: CodeRow(ErrorKind.TIME, OutcomeClass.AUTH_OR_CLOCK, CodeSource.PLAN),
        10003: CodeRow(ErrorKind.KEY, OutcomeClass.AUTH_OR_CLOCK, CodeSource.PLAN),
        10004: CodeRow(ErrorKind.KEY, OutcomeClass.AUTH_OR_CLOCK, CodeSource.PLAN),
        10005: CodeRow(ErrorKind.PERMISSION, OutcomeClass.AUTH_OR_CLOCK, CodeSource.PLAN),
        10006: CodeRow(ErrorKind.RATE, OutcomeClass.RATE_LIMITED, CodeSource.PLAN),
        10009: CodeRow(ErrorKind.REGION, OutcomeClass.REJECTED, CodeSource.PLAN),
        10010: CodeRow(ErrorKind.KEY, OutcomeClass.AUTH_OR_CLOCK, CodeSource.PLAN),
        10016: CodeRow(ErrorKind.SERVER, OutcomeClass.RETRYABLE_FAILURE, CodeSource.PLAN),
        10017: CodeRow(ErrorKind.ROUTE, OutcomeClass.REJECTED, CodeSource.DOC_UNSAVED),
        10018: CodeRow(ErrorKind.RATE, OutcomeClass.RATE_LIMITED, CodeSource.DOC_UNSAVED),
        10024: CodeRow(ErrorKind.REGION, OutcomeClass.REJECTED, CodeSource.PLAN),
        10429: CodeRow(ErrorKind.RATE, OutcomeClass.RATE_LIMITED, CodeSource.DOC_UNSAVED),
        33004: CodeRow(ErrorKind.KEY, OutcomeClass.AUTH_OR_CLOCK, CodeSource.PLAN),
    }
)
"""The retCodes a read may meet. A code that is not here is INDETERMINATE.

10000 server timeout, 10001 parameter error (LIVE: "params error: symbol invalid", "Illegal
category"), 10002 time window, 10003 key invalid, 10004 sign error, 10005 permission denied, 10006
too many visits, 10009 and 10024 region (plan U-5: a restriction of the user's country; 10009 is
"IP has been banned" on DOC v5/error, kept as the plan reads it: the venue state, not a back-off,
settles it), 10010 unmatched IP, 10016 server error, 10017 route not found, 10018 IP rate limit,
10429 system frequency protection, 33004 key expired. Every class is conservative: a server code
may be asked again, a rate code holds the lanes, a key, time, region or parameter code is never
repeated as it is."""

REGION_CODES: Final = frozenset(
    code for code, row in RET_CODES.items() if row.kind is ErrorKind.REGION
)
"""The retCodes of a region restriction (plan U-5): 10009 and 10024."""


def code_row(ret_code: int) -> CodeRow | None:
    """The table row of ``ret_code``, or None when the table does not name it."""
    return RET_CODES.get(ret_code)


def _is_plain_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _code_outcome(http_status: int, ret_code: int) -> ClassifiedOutcome:
    if ret_code == RET_CODE_OK:
        if http_status != HTTP_OK:
            return ClassifiedOutcome(
                OutcomeClass.INDETERMINATE, RULE_SUCCESS_NOT_200, http_status, ret_code
            )
        return ClassifiedOutcome(OutcomeClass.ACCEPTED, RULE_OK, http_status, ret_code)
    row = RET_CODES.get(ret_code)
    if row is None:
        return ClassifiedOutcome(
            OutcomeClass.INDETERMINATE, RULE_UNKNOWN_CODE, http_status, ret_code
        )
    return ClassifiedOutcome(
        row.outcome_class, f"code:{ret_code}:{row.kind.value}", http_status, ret_code
    )


def _status_outcome(http_status: int) -> ClassifiedOutcome:
    if HTTP_SERVER_ERROR_FIRST <= http_status <= HTTP_SERVER_ERROR_LAST:
        return ClassifiedOutcome(OutcomeClass.RETRYABLE_FAILURE, RULE_SERVER, http_status)
    if http_status == HTTP_UNAUTHORIZED:
        return ClassifiedOutcome(OutcomeClass.AUTH_OR_CLOCK, RULE_UNAUTHORIZED, http_status)
    if http_status == HTTP_OK:
        return ClassifiedOutcome(OutcomeClass.INDETERMINATE, RULE_NO_RET_CODE, http_status)
    return ClassifiedOutcome(OutcomeClass.INDETERMINATE, RULE_STATUS_UNLISTED, http_status)


def classify_bybit_read(
    *,
    http_status: int | None = None,
    ret_code: int | None = None,
    fault_phase: str | None = None,
) -> ClassifiedOutcome:
    """Classify one Bybit read answer (see the module docstring). Anything unnamed is INDETERMINATE.

    Precedence: (1) a transport fault (no complete answer); (2) HTTP 403 (the IP ban) and HTTP 429,
    which the status alone decides; (3) the ``retCode`` of the body; (4) the HTTP status. Malformed
    input (a fault together with an answer, a bool or text where a number belongs, a status outside
    100 to 599, no input at all) is INDETERMINATE.
    """
    if fault_phase is not None:
        return classify_read_outcome(
            fault_phase=fault_phase, http_status=http_status, exchange_code=ret_code
        )
    status: object = http_status
    code: object = ret_code
    if (
        not isinstance(status, int)
        or not _is_plain_int(status)
        or (code is not None and not _is_plain_int(code))
        or not HTTP_STATUS_FIRST <= status <= HTTP_STATUS_LAST
    ):
        return classify_read_outcome(http_status=http_status, exchange_code=ret_code)
    if status == HTTP_IP_BAN:
        return ClassifiedOutcome(OutcomeClass.RATE_LIMITED, RULE_IP_BAN, status, ret_code)
    if status == HTTP_TOO_MANY_REQUESTS:
        return ClassifiedOutcome(OutcomeClass.RATE_LIMITED, RULE_THROTTLED, status, ret_code)
    if ret_code is not None:
        return _code_outcome(status, ret_code)
    return _status_outcome(status)


__all__ = [
    "HTTP_IP_BAN",
    "REGION_CODES",
    "RET_CODES",
    "RET_CODE_OK",
    "RULE_IP_BAN",
    "RULE_NO_RET_CODE",
    "RULE_OK",
    "RULE_THROTTLED",
    "RULE_UNKNOWN_CODE",
    "CodeRow",
    "CodeSource",
    "ErrorKind",
    "classify_bybit_read",
    "code_row",
]
