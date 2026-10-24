"""Outcome classes of an exchange call and the fail-closed mapping from a response to a class.

Owner document: research/binance.md 7.1 and 7.2 (BX-ERR-01 to 08; the class table), GLOSSARY.md
2.12 (``outcome_class``), EXECUTION.md 6 (EX-41 to EX-43, the timeout rule).
Filled in: Phase 2 (AR-P-02).

binance.md 7.2 defines seven classes for STATE-CHANGING calls. Phase 2 has no such call, so this
module applies the same table to READ calls. For a read the question is not "does an order exist"
but "is the data in this answer trustworthy, and may I ask again": only ``ACCEPTED`` carries
trustworthy data; every other class means the caller has no new facts, and ``INDETERMINATE`` is
the answer to everything the table does not name (fail closed, never "probably fine").

The eighth class of GLOSSARY 2.12, ``NOT_SENT``, belongs to writes and is added by the phase that
owns them (the set is append-only). A read that fails before any request byte left is classed
``RETRYABLE_FAILURE`` here: nothing reached the exchange and a read has no effect to undo.

Nothing in this module stores or echoes a response body or an exchange message: they are untrusted
text (GL D-29) and may contain anything. ``rule`` is a short code naming the table row that matched.
"""

from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.canonical_json import CanonicalJsonError, loads_strict
from trader_domain.contract_family import ContractVenue
from trader_domain.guard_wire import (
    FaultPhase as GateFaultPhase,
    GateOutcome,
    GateOutcomeKind,
    GuardCode,
    NotReadyReason,
    RefusalKind,
    kind_of,
)
from trader_domain.risk_codes import RiskCode


class OutcomeClass(StrEnum):
    """binance.md 7.2, in the order of the table."""

    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    RETRYABLE_FAILURE = "RETRYABLE_FAILURE"
    RATE_LIMITED = "RATE_LIMITED"
    AUTH_OR_CLOCK = "AUTH_OR_CLOCK"
    STATE_CONFLICT = "STATE_CONFLICT"
    INDETERMINATE = "INDETERMINATE"
    NOT_SENT = "NOT_SENT"


class TransportPhase(StrEnum):
    """How far a request got before a transport fault (AR-D-06; EX-41)."""

    CONNECT = "CONNECT"  # DNS, TCP or TLS before any request byte left
    WRITE = "WRITE"  # some request bytes may have left
    READ = "READ"  # request fully written, no complete response


HTTP_OK: Final = 200
HTTP_REQUEST_TIMEOUT: Final = 408
HTTP_TEAPOT_BAN: Final = 418
HTTP_TOO_MANY_REQUESTS: Final = 429
HTTP_SERVICE_UNAVAILABLE: Final = 503
HTTP_MIN_STATUS: Final = 100
HTTP_MAX_STATUS: Final = 599
HTTP_CLIENT_ERROR_FIRST: Final = 400
HTTP_CLIENT_ERROR_LAST: Final = 499
EXCHANGE_SUCCESS_CODE: Final = 200
"""Binance bodies such as ``{"code": 200, "msg": "success"}`` mean success (BX-CXL-02)."""

# Codes of binance.md 7.2. Exact members first; ranges are (first, last) inclusive.
RETRYABLE_CODES: Final = frozenset({-1001, -1008})
RATE_LIMITED_CODES: Final = frozenset({-1003, -1015})
AUTH_OR_CLOCK_CODES: Final = frozenset({-1002, -1021, -1022, -2014, -2015, -5028})
CLOCK_RESYNC_CODES: Final = frozenset({-1021, -5028})
"""BX-TIME-02 and EX-43: the timestamp was refused; resync the clock, never loop."""
STATE_CONFLICT_CODES: Final = frozenset(
    {-2011, -2013, -4116, -4117, -4046, -4059, -5026, -5027, -5043}
)
INDETERMINATE_CODES: Final = frozenset({-1006, -1007})
REJECTED_CODES: Final = frozenset(
    {-2010, -2018, -2019, -2020, -2021, -2022, -4118, -4120, -4164, -4400, -4401}
    | {-4105, -4106, -4107, -4189, -5021, -5022}
)
REJECTED_RANGES: Final = ((-1130, -1100), (-2028, -2024), (-4061, -4003))

_CLASS_BY_CODE: Final = MappingProxyType(
    {
        **dict.fromkeys(RETRYABLE_CODES, OutcomeClass.RETRYABLE_FAILURE),
        **dict.fromkeys(RATE_LIMITED_CODES, OutcomeClass.RATE_LIMITED),
        **dict.fromkeys(AUTH_OR_CLOCK_CODES, OutcomeClass.AUTH_OR_CLOCK),
        **dict.fromkeys(STATE_CONFLICT_CODES, OutcomeClass.STATE_CONFLICT),
        **dict.fromkeys(INDETERMINATE_CODES, OutcomeClass.INDETERMINATE),
    }
)
"""Exact codes of the table. Looked up before the REJECTED ranges: ``-4046`` and ``-4059`` sit
inside ``-4061..-4003`` but are STATE_CONFLICT."""

_SERVICE_UNAVAILABLE_TEXT: Final = "service unavailable"
_UNKNOWN_ERROR_PREFIX: Final = "unknown error"


@dataclass(frozen=True, slots=True)
class ClassifiedOutcome:
    """The class of one exchange response and the table row that decided it.

    ``retry_after_s`` is the wait, in seconds, that a 418, 429 or 403 answer asked for (its
    ``Retry-After`` header, read as plain seconds and bounded by the caller); None when the answer
    carried none. The classifier never sets it: the layer that read the headers does, so that the
    wait reaches the person who has to hold off (BX-RL-03).
    """

    outcome_class: OutcomeClass
    rule: str
    http_status: int | None = None
    exchange_code: int | None = None
    retry_after_s: int | None = None

    @property
    def data_trustworthy(self) -> bool:
        """True only for ACCEPTED: any other class carries no data to act on."""
        return self.outcome_class is OutcomeClass.ACCEPTED

    @property
    def stop_all_requests(self) -> bool:
        """HTTP 418 is an IP ban: stop everything (BX-RL-03, EX-43)."""
        return self.http_status == HTTP_TEAPOT_BAN

    @property
    def clock_resync_required(self) -> bool:
        """``-1021`` or ``-5028``: resync the clock before asking again (EX-43)."""
        return self.exchange_code in CLOCK_RESYNC_CODES

    @property
    def read_retry_allowed(self) -> bool:
        """May the same READ be repeated (after the back-off the class implies)?

        A read changes nothing, so repeating it is safe whenever the failure may be passing:
        RETRYABLE_FAILURE, RATE_LIMITED (not under a ban) and INDETERMINATE. Not for REJECTED (the
        request is wrong), STATE_CONFLICT (read the state another way) or AUTH_OR_CLOCK (resync the
        clock or fix the key first; the caller decides, so this says no).
        """
        if self.stop_all_requests:
            return False
        return self.outcome_class in {
            OutcomeClass.RETRYABLE_FAILURE,
            OutcomeClass.RATE_LIMITED,
            OutcomeClass.INDETERMINATE,
        }


class ExchangeReadError(Exception):
    """A read did not return trustworthy data. Carries the class, never a response body."""

    def __init__(self, operation: str, outcome: ClassifiedOutcome) -> None:
        """Create the error for ``operation`` (a short name such as ``"positions"``)."""
        super().__init__(f"{operation}: {outcome.outcome_class.value} ({outcome.rule})")
        self.operation = operation
        self.outcome = outcome


def _is_plain_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_text(value: object) -> bool:
    return isinstance(value, str)


def _indeterminate(rule: str, http_status: int | None, code: int | None) -> ClassifiedOutcome:
    return ClassifiedOutcome(OutcomeClass.INDETERMINATE, rule, http_status, code)


def _in_rejected_family(code: int) -> bool:
    return code in REJECTED_CODES or any(low <= code <= high for low, high in REJECTED_RANGES)


def _fault_outcome(phase: object) -> ClassifiedOutcome:
    """A transport fault: the response never arrived (EX-41)."""
    if _is_text(phase):
        if phase == TransportPhase.CONNECT:
            return ClassifiedOutcome(OutcomeClass.RETRYABLE_FAILURE, "transport:connect")
        if phase in {TransportPhase.WRITE.value, TransportPhase.READ.value}:
            return ClassifiedOutcome(OutcomeClass.INDETERMINATE, "transport:after_write")
    return ClassifiedOutcome(OutcomeClass.INDETERMINATE, "transport:unknown_phase")


def _code_outcome(http_status: int, code: int) -> ClassifiedOutcome:
    """Classify by the Binance error code (binance.md 7.2); a code outranks the HTTP status."""
    known = _CLASS_BY_CODE.get(code)
    if known is not None:
        return ClassifiedOutcome(known, f"code:{code}", http_status, code)
    if _in_rejected_family(code):
        if HTTP_CLIENT_ERROR_FIRST <= http_status <= HTTP_CLIENT_ERROR_LAST:
            return ClassifiedOutcome(OutcomeClass.REJECTED, f"code:{code}", http_status, code)
        return _indeterminate("code:rejected_family_without_4xx", http_status, code)
    return _indeterminate("code:unknown", http_status, code)


def _status_outcome(http_status: int, message: str | None) -> ClassifiedOutcome:
    """Classify a response without an error code by its HTTP status (binance.md 7.1)."""
    if http_status == HTTP_OK:
        return ClassifiedOutcome(OutcomeClass.ACCEPTED, "http:200", http_status)
    if http_status == HTTP_SERVICE_UNAVAILABLE:
        text = (message or "").strip().rstrip(".").casefold()
        if text == _SERVICE_UNAVAILABLE_TEXT:
            return ClassifiedOutcome(
                OutcomeClass.RETRYABLE_FAILURE, "http:503_unavailable", http_status
            )
        if text.startswith(_UNKNOWN_ERROR_PREFIX):
            return _indeterminate("http:503_unknown_error", http_status, None)
        return _indeterminate("http:503_unrecognised", http_status, None)
    if http_status == HTTP_REQUEST_TIMEOUT:
        return _indeterminate("http:408", http_status, None)
    return _indeterminate("http:unlisted", http_status, None)


def _input_problem(http_status: object, exchange_code: object, message: object) -> str | None:
    """Name what is wrong with the input as a whole, or None if it can be classified."""
    if http_status is not None and not _is_plain_int(http_status):
        return "input:malformed"
    if exchange_code is not None and not _is_plain_int(exchange_code):
        return "input:malformed"
    if message is not None and not _is_text(message):
        return "input:malformed"
    if http_status is None:
        return "input:no_status"
    if not isinstance(http_status, int) or not HTTP_MIN_STATUS <= http_status <= HTTP_MAX_STATUS:
        return "input:status_out_of_range"
    return None


def _response_outcome(
    http_status: int, exchange_code: int | None, message: str | None
) -> ClassifiedOutcome:
    """Classify a well-formed response (precedence in ``classify_read_outcome``)."""
    if http_status in {HTTP_TOO_MANY_REQUESTS, HTTP_TEAPOT_BAN}:
        return ClassifiedOutcome(
            OutcomeClass.RATE_LIMITED, f"http:{http_status}", http_status, exchange_code
        )
    if exchange_code is None:
        return _status_outcome(http_status, message)
    if exchange_code == EXCHANGE_SUCCESS_CODE:
        if http_status != HTTP_OK:
            return _indeterminate("input:success_code_without_200", http_status, exchange_code)
        return ClassifiedOutcome(OutcomeClass.ACCEPTED, "http:200", http_status, exchange_code)
    return _code_outcome(http_status, exchange_code)


def classify_read_outcome(
    *,
    http_status: int | None = None,
    exchange_code: int | None = None,
    message: str | None = None,
    fault_phase: TransportPhase | str | None = None,
) -> ClassifiedOutcome:
    """Classify one exchange response by binance.md 7.2. Anything it does not name is INDETERMINATE.

    Precedence: (1) a transport fault (no complete response); (2) HTTP 429 or 418; (3) a Binance
    error code, which outranks the HTTP status because the table lists codes (``-1001`` on a 5XX is
    still retryable, ``-1006`` on a 503 is still unknown); (4) the HTTP status and, for 503, the
    message (``"Service Unavailable."`` versus ``"Unknown error ..."``, BX-ERR-02 and 03).
    ACCEPTED needs HTTP 200 and no error code (a body ``code`` of 200 is success). REJECTED needs a
    listed code AND an HTTP 4XX. The message is read only for 503 and is never kept.

    Contradictory or malformed input (a fault together with a status, a bool or a string where a
    number belongs, a status outside 100 to 599, a success code on a non-200 status, no input at
    all) is INDETERMINATE.
    """
    if fault_phase is not None:
        if http_status is not None or exchange_code is not None:
            return _indeterminate("input:fault_with_response", None, None)
        return _fault_outcome(fault_phase)
    problem = _input_problem(http_status, exchange_code, message)
    if problem is not None or http_status is None:
        return _indeterminate(problem or "input:no_status", None, None)
    return _response_outcome(http_status, exchange_code, message)
