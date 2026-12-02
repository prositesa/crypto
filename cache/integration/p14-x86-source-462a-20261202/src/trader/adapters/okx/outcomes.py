"""OKX public read outcomes (MV8): unknown is never success.

DOC saved err-selected.txt and V5 error table: 50011 rate, 50004 timeout,
50013 busy, 50026 system, 50102 clock, 51000 parameter, 51001 instrument.
No credential is loaded; auth-shaped responses are refusal evidence only.
Task MV18 appended the write classes (``classify_okx_write``) and the write latch.
"""

import re
from types import MappingProxyType
from typing import Final

from trader.adapters.base.gate_face import Latch, LatchKind, unknown_write, write_result
from trader_domain.canonical_json import CanonicalJsonError, loads_strict
from trader_domain.contract_family import ContractVenue
from trader_domain.outcomes import (
    ClassifiedOutcome,
    ClassifiedWriteOutcome,
    OutcomeClass,
    classify_read_outcome,
)
from trader_domain.venue_write_binding import WriteOperation

HTTP_OK: Final = 200
HTTP_STATUS_FIRST: Final = 100
HTTP_THROTTLED: Final = 429
HTTP_SERVER_FIRST: Final = 500
HTTP_SERVER_LAST: Final = 599
RATE_CODE: Final = 50011
READ_CODES: Final = MappingProxyType(
    {
        50000: OutcomeClass.REJECTED,
        50001: OutcomeClass.RETRYABLE_FAILURE,
        50004: OutcomeClass.RETRYABLE_FAILURE,
        RATE_CODE: OutcomeClass.RATE_LIMITED,
        50013: OutcomeClass.RETRYABLE_FAILURE,
        50026: OutcomeClass.RETRYABLE_FAILURE,
        50102: OutcomeClass.AUTH_OR_CLOCK,
        51000: OutcomeClass.REJECTED,
        51001: OutcomeClass.REJECTED,
    }
)


# --- MV18: the write outcome classes (DOC L54081-56500; the plan's table) ----------------------

WRITE_INDETERMINATE_CODES: Final = frozenset({50001, 50004, 50013, 50026, 51054, 51149})
"""Indeterminate (with every unknown code, HTTP 5XX and timeouts): the write may have executed."""
WRITE_CONFLICT_CODES: Final = frozenset({51016, 50071, 51400, 51503, 51603} | {51065})
"""State conflict (51016: the clOrdId already exists; 51065, DOC L54533: the algoClOrdId already
exists, its algo twin): query the order by its id."""
WRITE_REJECTED_CODES: Final = frozenset(
    {51000, 51001, 51006, 51008, 51004, 51020, 51121, 51169, 51170, 51205, 51206, 51022}
    | {54031, 54094, 51155, 59113}
    | set(range(51101, 51108))
    | {50036, 50037, 51112, 51134}
)
"""Rejected: nothing executed; resend only after fixing (51008 and 51004 with every sub-message).

Added beside the plan's table after the MV16 FakeOKX work found them INDETERMINATE, each a definite
refusal in the DOC error table: 50036 (L54173, the expTime is earlier than the system time), 50037
(L54175, "Order expired"), 51112 (L54631, the close size exceeds the available size) and 51134
(L54669, closing failed, turn off Reduce-only)."""
WRITE_HALT_CODES: Final = frozenset(
    {50102, 50110, 50105, 50100, 50119, 51024}
    | set(range(50111, 50115))
    | {50027, 50028, 50029}
    | {50120}
)
"""Auth or clock, and HALT: the key, the passphrase, the IP binding, the account or the clock.

50120 (DOC L54283, "This API key doesn't have permission to use this function") is added beside
the plan's table: a key that lost its trade permission stops every later write (MV16 finding)."""
WRITE_RATE_CODES: Final = frozenset({RATE_CODE, 50061})
WRITE_CLOCK_CODES: Final = frozenset({50102})
_SUCCESS: Final = 0
_ITEM_FAILED: Final = frozenset({1, 2})
"""Top-level code 1 (the operation failed) or 2 (a batch partly failed): the item sCode decides."""
_CODE_TEXT: Final = re.compile(r"[0-9]{1,6}")
_HTTP_CLIENT_FIRST: Final = 400
_HTTP_CLIENT_LAST: Final = 499
_SEGMENT: Final = ContractVenue.OKX_SWAP


def _code(value: object) -> int | None:
    if type(value) is str and _CODE_TEXT.fullmatch(value) is not None:
        return int(value)
    return None


def _answer_code(body: str) -> tuple[int, tuple[int | None, ...] | None] | None:
    """(top code, the item sCodes or None when the items carry none), or None when malformed.

    OKX sends some error answers without ``data`` (``{"code":"50113","msg":"Invalid Sign"}``;
    LIVE fixture error_books_unknown_instid.json): a failed top code then decides alone. A
    success always needs its ``data`` list.
    """
    try:
        payload = loads_strict(body.encode("utf-8"))
    except (CanonicalJsonError, UnicodeEncodeError):
        return None
    if not isinstance(payload, dict) or (top := _code(payload.get("code"))) is None:
        return None
    if top != _SUCCESS and "data" not in payload:
        return top, None
    data = payload.get("data")
    if not isinstance(data, list) or any(not isinstance(i, dict) for i in data):
        return None
    with_codes = [item for item in data if "sCode" in item]
    if with_codes and len(with_codes) != len(data):
        return None
    return top, tuple(_code(item.get("sCode")) for item in data) if with_codes else None


def _by_code(status: int, code: int) -> ClassifiedWriteOutcome:
    if code in WRITE_RATE_CODES:
        return write_result(OutcomeClass.RATE_LIMITED, "write:rate_limited", _SEGMENT, status, code)
    if code in WRITE_HALT_CODES:
        return write_result(
            OutcomeClass.AUTH_OR_CLOCK,
            "write:auth_clock",
            _SEGMENT,
            status,
            code,
            clock_resync=code in WRITE_CLOCK_CODES,
        )
    if code in WRITE_CONFLICT_CODES:
        return write_result(
            OutcomeClass.STATE_CONFLICT, "write:state_conflict", _SEGMENT, status, code
        )
    if code in WRITE_REJECTED_CODES:
        return write_result(OutcomeClass.REJECTED, "write:rejected_other", _SEGMENT, status, code)
    return write_result(OutcomeClass.INDETERMINATE, "write:indeterminate", _SEGMENT, status, code)


def classify_okx_write(  # noqa: PLR0911 - one return per row of the MV18 decision order
    operation: WriteOperation, http_status: int, body: str
) -> ClassifiedWriteOutcome:
    """Classify one SENT OKX write answer (the MV18 table, per-item sCode for orders).

    HTTP 429 is RATE_LIMITED and 5XX INDETERMINATE; ACCEPTED needs HTTP 200, top code 0 and
    exactly one item with sCode 0 for an order or algo write (DOC: place, cancel, order-algo and
    cancel-algos answer per item) or, for set-leverage, items without sCode; a top code 1 or 2 is
    decided by the one item's sCode; any other code decides alone, with or without ``data``, on
    HTTP 200 or 4XX; everything unnamed is INDETERMINATE.
    """
    if type(http_status) is not int or not HTTP_STATUS_FIRST <= http_status <= HTTP_SERVER_LAST:
        return unknown_write(_SEGMENT)
    if http_status == HTTP_THROTTLED:
        return write_result(
            OutcomeClass.RATE_LIMITED, "write:rate_limited", _SEGMENT, http_status, None
        )
    answer = _answer_code(body) if type(body) is str else None
    client = _HTTP_CLIENT_FIRST <= http_status <= _HTTP_CLIENT_LAST
    if answer is None or not (http_status == HTTP_OK or client):
        return unknown_write(_SEGMENT, http_status)
    top, items = answer
    if top == _SUCCESS:
        if http_status != HTTP_OK:
            return unknown_write(_SEGMENT, http_status)
        per_item = operation is not WriteOperation.LEVERAGE
        if items == (_SUCCESS,) or (items is None and not per_item):
            return write_result(OutcomeClass.ACCEPTED, "write:accepted", _SEGMENT, http_status, 0)
        return unknown_write(_SEGMENT, http_status)
    if top in _ITEM_FAILED:
        if items is None or len(items) != 1 or items[0] is None or items[0] == _SUCCESS:
            return unknown_write(_SEGMENT, http_status)
        return _by_code(http_status, items[0])
    return _by_code(http_status, top)


def okx_write_latch(outcome: ClassifiedWriteOutcome) -> Latch | None:
    """An auth or clock HALT code stops every later write until a new composition (MV18)."""
    if outcome.exchange_code in WRITE_HALT_CODES:
        return Latch(LatchKind.HALT, None)
    return None


def classify_okx_read(
    *, http_status: int | None = None, code: int | None = None, fault_phase: str | None = None
) -> ClassifiedOutcome:
    """Status throttles first, then known codes; malformed combinations stay indeterminate."""
    if fault_phase is not None:
        return classify_read_outcome(
            http_status=http_status, exchange_code=code, fault_phase=fault_phase
        )
    if (
        type(http_status) is not int
        or not HTTP_STATUS_FIRST <= http_status <= HTTP_SERVER_LAST
        or (code is not None and type(code) is not int)
    ):
        return ClassifiedOutcome(OutcomeClass.INDETERMINATE, "input:invalid")
    if http_status == HTTP_THROTTLED:
        return ClassifiedOutcome(OutcomeClass.RATE_LIMITED, "http:429", http_status, code)
    if HTTP_SERVER_FIRST <= http_status <= HTTP_SERVER_LAST:
        return ClassifiedOutcome(OutcomeClass.RETRYABLE_FAILURE, "http:5xx", http_status, code)
    if code == 0 and http_status == HTTP_OK:
        return ClassifiedOutcome(OutcomeClass.ACCEPTED, "code:0", http_status, code)
    outcome = READ_CODES.get(code) if code is not None else None
    return ClassifiedOutcome(
        outcome or OutcomeClass.INDETERMINATE,
        f"code:{code}" if outcome else "answer:unknown",
        http_status,
        code,
    )
