"""The outcome of a Bybit V5 read: the retCode table and the HTTP statuses, fail closed.

Owner document: the multi-venue plan of 2026-10-16 (.cache/mv-design/PLAN.md task MV7, the line
    "outcomes.py: the read retCode table (10002 time, 10006 rate, 10009/10024 region, 10016 server,
    and so on) mapped to the L0 OutcomeClass"; task MV11, whose FakeBybit rows name 10002, 10003,
    10004, 10005, 10006, 10009, 10010 and 33004; section 10 U-5: 10009 and 10024 are the codes of a
    region restriction); the Bybit V5 error page DOC https://bybit-exchange.github.io/docs/v5/error
    (no saved copy exists in .cache; the codes that only that page names are marked so in
    ``RET_CODES``); the L0 classes of ``trader_domain.outcomes`` (research/binance.md 7.2).
Filled in: multi-venue task MV7 (the read side); task MV17 appended the write classes
    (``classify_bybit_write``, the plan's DOC docs/v5/error table) and the write latch.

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

from trader.adapters.base.gate_face import Latch, LatchKind, unknown_write, write_result
from trader.adapters.bybit.budget import IP_BAN_S
from trader_domain.canonical_json import CanonicalJsonError, loads_strict
from trader_domain.contract_family import ContractVenue
from trader_domain.outcomes import (
    HTTP_MAX_STATUS,
    HTTP_MIN_STATUS,
    HTTP_OK,
    HTTP_TOO_MANY_REQUESTS,
    ClassifiedOutcome,
    ClassifiedWriteOutcome,
    OutcomeClass,
    classify_read_outcome,
)
from trader_domain.venue_write_binding import WriteOperation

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


# --- MV17: the write outcome classes (DOC docs/v5/error; the plan's table) ----------------------

WRITE_REJECTED_CODES: Final = frozenset(
    {10001, 10002, 10006, 10018, 110003, 110004, 110007, 110012, 110017, 110094}
    | {110009, 110092, 110093}
)
"""Rejected: nothing executed; resend only after fixing (10002: re-sync the clock first).

110009 ("The number of stop orders exceeds the maximum allowable limit"), 110092 ("expect Rising,
but trigger_price <= current") and 110093 ("expect Falling, but trigger_price >= current") are
definite refusals of a conditional order (DOC docs/v5/error, UTA codes), added beside the plan's
table after the MV16 FakeBybit work found them INDETERMINATE: a protective stop on the wrong side
of the price is REJECTED at once instead of queried by id."""
WRITE_HALT_CODES: Final = frozenset(
    {10003, 10004, 10005, 10007, 10009, 10010, 10024, 10027, 10028, 33004}
)
"""Alarm and HALT: the key, its permissions, the IP binding or the region refuse every write."""
WRITE_CONFLICT_CODES: Final = frozenset({110001, 110008, 110010, 110072})
"""State conflict: the order is not where we think it is; query it by orderLinkId."""
WRITE_INDETERMINATE_CODES: Final = frozenset({10000, 10016, 110079})
"""Indeterminate (with HTTP 5XX and timeouts): the write may have executed."""
WRITE_NOOP_CODES: Final = frozenset({110025, 110026, 110043})
"""No-op success of a SETTING (110043: the leverage is already the requested one)."""
WRITE_CLOCK_CODES: Final = frozenset({10002})
_SETTING_OPERATIONS: Final = frozenset({WriteOperation.LEVERAGE, WriteOperation.MARGIN_TYPE})
_SEGMENT: Final = ContractVenue.BYBIT_LINEAR


def _ret_code(body: str) -> int | None:
    try:
        payload = loads_strict(body.encode("utf-8"))
    except (CanonicalJsonError, UnicodeEncodeError):
        return None
    if not isinstance(payload, dict):
        return None
    code = payload.get("retCode")
    message = payload.get("retMsg")
    if not _is_plain_int(code) or (message is not None and not isinstance(message, str)):
        return None
    return code if isinstance(code, int) else None


def _write_code(operation: WriteOperation, status: int, code: int) -> ClassifiedWriteOutcome:
    if code == RET_CODE_OK:
        # ASYNC_ACCEPT: retCode 0 is ACCEPTED_PENDING until the stream or a query confirms; it is
        # never a fill (MV-M45): the face carries no snapshot.
        return write_result(OutcomeClass.ACCEPTED, "write:accepted", _SEGMENT, status, code)
    if code in WRITE_NOOP_CODES and operation in _SETTING_OPERATIONS:
        return write_result(OutcomeClass.ACCEPTED, "write:noop", _SEGMENT, status, code)
    if code in WRITE_REJECTED_CODES:
        return write_result(
            OutcomeClass.REJECTED,
            "write:rejected_other",
            _SEGMENT,
            status,
            code,
            clock_resync=code in WRITE_CLOCK_CODES,
        )
    if code in WRITE_HALT_CODES:
        return write_result(OutcomeClass.AUTH_OR_CLOCK, "write:auth_clock", _SEGMENT, status, code)
    if code in WRITE_CONFLICT_CODES:
        return write_result(
            OutcomeClass.STATE_CONFLICT, "write:state_conflict", _SEGMENT, status, code
        )
    return write_result(OutcomeClass.INDETERMINATE, "write:indeterminate", _SEGMENT, status, code)


def classify_bybit_write(
    operation: WriteOperation, http_status: int, body: str
) -> ClassifiedWriteOutcome:
    """Classify one SENT Bybit write answer (the MV17 table); anything unnamed is INDETERMINATE.

    HTTP 403 (the IP ban) and 429 are RATE_LIMITED whatever the body says (the face stops writes on
    a 403, M17-3); HTTP 5XX is INDETERMINATE (the write may have executed); a retCode decides only
    on HTTP 200, and retCode 0 on any other status is INDETERMINATE.
    """
    if not _is_plain_int(http_status) or not HTTP_STATUS_FIRST <= http_status <= HTTP_STATUS_LAST:
        return unknown_write(_SEGMENT)
    if http_status in {HTTP_IP_BAN, HTTP_TOO_MANY_REQUESTS}:
        return write_result(
            OutcomeClass.RATE_LIMITED, "write:rate_limited", _SEGMENT, http_status, None
        )
    if HTTP_SERVER_ERROR_FIRST <= http_status <= HTTP_SERVER_ERROR_LAST:
        return unknown_write(_SEGMENT, http_status)
    code = _ret_code(body)
    if code is None or http_status != HTTP_OK:
        return unknown_write(_SEGMENT, http_status)
    return _write_code(operation, http_status, code)


def bybit_write_latch(outcome: ClassifiedWriteOutcome) -> Latch | None:
    """A 403 stops every write for the ban (600 s, M17-3); a HALT code stops them until HUMAN."""
    if outcome.http_status == HTTP_IP_BAN:
        return Latch(LatchKind.BAN, IP_BAN_S)
    if outcome.exchange_code in WRITE_HALT_CODES:
        return Latch(LatchKind.HALT, None)
    return None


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
    "WRITE_CONFLICT_CODES",
    "WRITE_HALT_CODES",
    "WRITE_INDETERMINATE_CODES",
    "WRITE_NOOP_CODES",
    "WRITE_REJECTED_CODES",
    "CodeRow",
    "CodeSource",
    "ErrorKind",
    "bybit_write_latch",
    "classify_bybit_read",
    "classify_bybit_write",
    "code_row",
]
