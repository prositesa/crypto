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

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.canonical_json import CanonicalJsonError, loads_strict
from trader_domain.contract_family import ContractVenue
from trader_domain.guard_wire import (
    FaultPhase as GateFaultPhase,
)
from trader_domain.guard_wire import (
    GateOutcome,
    GateOutcomeKind,
    GateRefusal,
    GuardCode,
    NotReadyReason,
    RefusalKind,
    SentAnswer,
    kind_of,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.venues import require_binance_segment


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


# E1 / P5 5.6 and AMD5: writes do not use the read classifier. In particular a
# WRITE fault is unknown, and a locally refused request is provably NOT_SENT.
# P2's retained UM/CM error-code captures bind codes to a listing segment. A
# number with a different meaning on dapi must never inherit its fapi meaning.
WRITE_REJECTED_EXTRA: Final = MappingProxyType(
    {
        ContractVenue.USD_M: frozenset(
            {
                -4087,
                -4088,
                -4109,
                -4131,
                -4135,
                -4137,
                -4138,
                -4140,
                -4141,
                -4142,
                -4161,
                -4183,
                -4184,
                -4192,
                -4210,
                -4211,
                -4402,
                -4403,
                -5040,
                -5047,
                -2023,
                -5024,
                -5025,
            }
        ),
        ContractVenue.COIN_M: frozenset(
            {
                -4087,
                -4088,
                -4089,
                -4090,
                -4112,
                -4113,
                -4135,
                -4137,
                -4138,
                -4142,
                -4150,
                -4178,
                -4192,
                -4196,
                -4199,
                -2023,
            }
        ),
    }
)
WRITE_INDETERMINATE_EXTRA: Final = MappingProxyType(
    {
        ContractVenue.USD_M: frozenset({-1016, -5028}),
        ContractVenue.COIN_M: frozenset({-1016, -4188}),
    }
)
_COIN_REJECTED: Final = frozenset(
    {
        -4189,
        -4120,
        -4061,
        -4060,
        -4059,
        -4058,
        -4057,
        -4056,
        -4055,
        -4054,
        -4053,
        -4052,
        -4051,
        -4050,
        -4049,
        -4048,
        -4047,
        -4046,
        -4045,
        -4044,
        -4033,
        -4032,
        -4031,
        -4030,
        -4029,
        -4028,
        -4027,
        -4026,
        -4025,
        -4024,
        -4023,
        -4022,
        -4021,
        -4020,
        -4019,
        -4018,
        -4017,
        -4016,
        -4015,
        -4014,
        -4013,
        -4012,
        -4011,
        -4010,
        -4009,
        -4008,
        -4007,
        -4006,
        -4005,
        -4004,
        -4003,
        -2028,
        -2027,
        -2026,
        -2025,
        -2024,
        -2022,
        -2021,
        -2020,
        -2019,
        -2018,
        -2010,
        -1130,
        -1128,
        -1127,
        -1125,
        -1121,
        -1120,
        -1119,
        -1118,
        -1117,
        -1116,
        -1115,
        -1114,
        -1113,
        -1112,
        -1111,
        -1110,
        -1109,
        -1108,
        -1106,
        -1105,
        -1104,
        -1103,
        -1102,
        -1101,
        -1100,
    }
)
_WRITE_AUTH: Final = frozenset({-1002, -1021, -1022, -2014, -2015})
_WRITE_CLOCK: Final = MappingProxyType(
    {
        ContractVenue.USD_M: frozenset({-1021, -5028}),
        ContractVenue.COIN_M: frozenset({-1021, -4188}),
    }
)
_WRITE_CONFLICT: Final = MappingProxyType(
    {
        ContractVenue.USD_M: STATE_CONFLICT_CODES,
        ContractVenue.COIN_M: frozenset({-2011, -2013, -4046, -4059, -4197, -4198}),
    }
)
_WRITE_REJECTION_RULES: Final = MappingProxyType(
    {
        ContractVenue.USD_M: (
            (
                frozenset({-1111, -4003, -4004, -4005, -4014, -4023, -4131, -4164}),
                "write:rejected_filter",
            ),
            (frozenset({-2018, -2019}), "write:rejected_margin"),
            (frozenset({-2022, -4118}), "write:rejected_reduce_only"),
            (
                frozenset({-4105, -4106, -4107, -4400, -4401, -4140, -4141}),
                "write:symbol_restricted",
            ),
            (
                frozenset({-4087, -4088, -4109, -4189, -4192, -4402, -4403, -2023}),
                "write:account_restricted",
            ),
        ),
        ContractVenue.COIN_M: (
            (
                frozenset({-1111, -4003, -4004, -4005, -4014, -4023, -4113, -4178}),
                "write:rejected_filter",
            ),
            (frozenset({-2018, -2019}), "write:rejected_margin"),
            (frozenset({-2022, -4112}), "write:rejected_reduce_only"),
            (frozenset({-4089, -4090, -4189, -4192, -2023}), "write:account_restricted"),
        ),
    }
)
EXCH_CODE_BY_RULE: Final = MappingProxyType(
    {
        "write:rejected_filter": RiskCode.REJECTED_FILTER,
        "write:rejected_margin": RiskCode.REJECTED_MARGIN,
        "write:rejected_reduce_only": RiskCode.REJECTED_REDUCE_ONLY,
        "write:rejected_other": RiskCode.REJECTED_OTHER,
        "write:symbol_restricted": RiskCode.SYMBOL_RESTRICTED,
        "write:account_restricted": RiskCode.ACCOUNT_RESTRICTED,
        "write:retryable": RiskCode.RETRYABLE_FAILURE,
        "write:rate_limited": RiskCode.RATE_LIMITED,
        "write:auth_clock": RiskCode.AUTH_OR_CLOCK,
        "write:state_conflict": RiskCode.STATE_CONFLICT,
        "write:indeterminate": RiskCode.INDETERMINATE,
        "write:gate_refused": RiskCode.GATE_REFUSED,
    }
)
_ORDER_ACK_STATES: Final = frozenset(
    {
        "NEW",
        "PARTIALLY_FILLED",
        "FILLED",
        "CANCELED",
        "PENDING_CANCEL",
        "EXPIRED",
        "EXPIRED_IN_MATCH",
    }
)
_ALGO_ACK_STATES: Final = frozenset(
    {"NEW", "CANCELED", "TRIGGERING", "TRIGGERED", "FINISHED", "EXPIRED"}
)


@dataclass(frozen=True, slots=True)
class ClassifiedWriteOutcome(ClassifiedOutcome):
    """Write acknowledgement only: never a fill, a snapshot or permission to resend.

    ``exchange_code`` remains the native integer; ``reason_code`` is the fixed
    caller-facing catalogue reason. Guard kinds and retry advice retain their
    original typed wire meaning. The OMS owns all N2/N4 retry decisions.
    """

    segment: ContractVenue | None = field(default=None, kw_only=True)
    reason_code: RiskCode | None = field(default=None, kw_only=True)
    needs_clock_resync: bool = field(default=False, kw_only=True)
    guard_code: GuardCode | None = field(default=None, kw_only=True)
    refusal_kind: RefusalKind | None = field(default=None, kw_only=True)
    retry_after_ms: int | None = field(default=None, kw_only=True)
    not_ready: NotReadyReason | None = field(default=None, kw_only=True)

    @property
    def clock_resync_required(self) -> bool:
        """Only the timestamp codes documented for this listing segment."""
        return self.needs_clock_resync

    @property
    def read_retry_allowed(self) -> bool:
        """A write result never authorizes an automatic read-style retry."""
        return False


def _write_result(
    kind: OutcomeClass,
    rule: str,
    segment: ContractVenue | None,
    status: int | None = None,
    code: int | None = None,
) -> ClassifiedWriteOutcome:
    return ClassifiedWriteOutcome(
        kind,
        rule,
        status,
        code,
        segment=segment,
        reason_code=EXCH_CODE_BY_RULE.get(rule),
        needs_clock_resync=segment is not None and code in _WRITE_CLOCK.get(segment, frozenset()),
    )


def _validated_write_status(status: object) -> int | None:
    if _input_problem(status, None, None) is None and isinstance(status, int):
        return status
    return None


def _write_evidence_status(status: object, gate: object) -> int | None:
    raw = _validated_write_status(status)
    native = (
        _validated_write_status(gate.sent.status)
        if isinstance(gate, GateOutcome) and isinstance(gate.sent, SentAnswer)
        else None
    )
    if HTTP_TEAPOT_BAN in (raw, native):
        return HTTP_TEAPOT_BAN
    return raw if raw is not None else native


def _write_unknown(segment: ContractVenue | None, status: object = None) -> ClassifiedWriteOutcome:
    # A parse failure removes verdict certainty, never a validated HTTP ban.
    return _write_result(
        OutcomeClass.INDETERMINATE, "write:indeterminate", segment, _validated_write_status(status)
    )


def _write_rejection(segment: ContractVenue, code: int) -> str | None:
    require_binance_segment(segment)
    rejected = code in WRITE_REJECTED_EXTRA[segment]
    rejected = rejected or (
        _in_rejected_family(code) if segment is ContractVenue.USD_M else code in _COIN_REJECTED
    )
    if not rejected:
        return None
    for codes, rule in _WRITE_REJECTION_RULES[segment]:
        if code in codes:
            return rule
    return "write:rejected_other"


def _write_code(segment: ContractVenue, status: int, code: int) -> ClassifiedWriteOutcome:
    """P5 5.6: native code first; a definitive refusal additionally needs 4XX."""
    known = (
        (RETRYABLE_CODES, OutcomeClass.RETRYABLE_FAILURE, "write:retryable"),
        (RATE_LIMITED_CODES, OutcomeClass.RATE_LIMITED, "write:rate_limited"),
        (_WRITE_AUTH, OutcomeClass.AUTH_OR_CLOCK, "write:auth_clock"),
        (_WRITE_CONFLICT[segment], OutcomeClass.STATE_CONFLICT, "write:state_conflict"),
    )
    for codes, kind, rule in known:
        if code in codes:
            return _write_result(kind, rule, segment, status, code)
    if code in INDETERMINATE_CODES or code in WRITE_INDETERMINATE_EXTRA[segment]:
        return _write_result(
            OutcomeClass.INDETERMINATE, "write:indeterminate", segment, status, code
        )
    rejection_rule = _write_rejection(segment, code)
    if rejection_rule is not None and HTTP_CLIENT_ERROR_FIRST <= status <= HTTP_CLIENT_ERROR_LAST:
        return _write_result(OutcomeClass.REJECTED, rejection_rule, segment, status, code)
    return _write_result(OutcomeClass.INDETERMINATE, "write:indeterminate", segment, status, code)


def _write_response(
    segment: ContractVenue, status: int, code: int | None, message: str | None
) -> ClassifiedWriteOutcome:
    if code is not None and code != EXCHANGE_SUCCESS_CODE:
        return _write_code(segment, status, code)
    if status == HTTP_OK:
        return _write_result(OutcomeClass.ACCEPTED, "write:accepted", segment, status, code)
    if code is not None:
        return _write_result(
            OutcomeClass.INDETERMINATE, "write:indeterminate", segment, status, code
        )
    if status in {HTTP_TOO_MANY_REQUESTS, HTTP_TEAPOT_BAN}:
        return _write_result(OutcomeClass.RATE_LIMITED, "write:rate_limited", segment, status)
    text = (message or "").strip().rstrip(".").casefold()
    if status == HTTP_SERVICE_UNAVAILABLE and text == _SERVICE_UNAVAILABLE_TEXT:
        return _write_result(OutcomeClass.RETRYABLE_FAILURE, "write:retryable", segment, status)
    return _write_result(OutcomeClass.INDETERMINATE, "write:indeterminate", segment, status)


def _write_fault(segment: ContractVenue, phase: object) -> ClassifiedWriteOutcome:
    if isinstance(phase, str) and phase == TransportPhase.CONNECT:
        return _write_result(OutcomeClass.NOT_SENT, "write:connect", segment)
    return _write_unknown(segment)


def _gate_identity_valid(outcome: object, request_id: object) -> bool:
    return isinstance(outcome, GateOutcomeKind) and isinstance(request_id, str) and bool(request_id)


def _gate_shape_valid(gate: GateOutcome) -> bool:
    if not _gate_identity_valid(gate.outcome, gate.request_id):
        return False
    parts = (gate.sent, gate.refusal, gate.not_ready, gate.fault_phase)
    return sum(part is not None for part in parts) == 1


def _guard_identity_valid(code: object, kind: object) -> bool:
    return isinstance(code, GuardCode) and isinstance(kind, RefusalKind)


def _write_guard_refusal(segment: ContractVenue, refusal: object) -> ClassifiedWriteOutcome:
    if not isinstance(refusal, GateRefusal):
        return _write_unknown(segment)
    if not _guard_identity_valid(refusal.code, refusal.kind):
        return _write_unknown(segment)
    if refusal.kind is not kind_of(refusal.code):
        return _write_unknown(segment)
    delay = refusal.retry_after_ms
    if delay is not None and (
        not _is_plain_int(delay) or delay < 0 or refusal.kind is not RefusalKind.RACE
    ):
        return _write_unknown(segment)
    rule = "write:gate_refused" if refusal.kind is RefusalKind.CATEGORICAL else "write:gate_race"
    return replace(
        _write_result(OutcomeClass.NOT_SENT, rule, segment),
        guard_code=refusal.code,
        refusal_kind=refusal.kind,
        retry_after_ms=delay,
    )


def _ack_shape_valid(payload: dict[str, object]) -> bool:
    # WF-ORD-07 is UNVERIFIED: HTTP 200 REJECTED is never definitive no-fill.
    if "code" in payload and not _is_plain_int(payload["code"]):
        return False
    if "msg" in payload and not _is_text(payload["msg"]):
        return False
    ack_fields = ("status", "algoStatus", "success")
    if (
        "code" in payload
        and payload["code"] != EXCHANGE_SUCCESS_CODE
        and any(key in payload for key in ack_fields)
    ):
        return False
    states = (("status", _ORDER_ACK_STATES), ("algoStatus", _ALGO_ACK_STATES))
    for key, allowed in states:
        if key in payload and (not isinstance(payload[key], str) or payload[key] not in allowed):
            return False
    return "success" not in payload or payload["success"] is True


def _rate_headers_valid(headers: object) -> bool:
    return isinstance(headers, Mapping) and all(
        isinstance(key, str) and isinstance(value, str) for key, value in headers.items()
    )


def _sent_shape_valid(sent: SentAnswer) -> bool:
    if not _is_text(sent.body):
        return False
    if not _is_plain_int(sent.sign_ts) or sent.sign_ts < 0:
        return False
    return _rate_headers_valid(sent.rate_headers)


def _write_sent(segment: ContractVenue, sent: object) -> ClassifiedWriteOutcome:
    if not isinstance(sent, SentAnswer):
        return _write_unknown(segment)
    if not _sent_shape_valid(sent):
        return _write_unknown(segment, sent.status)
    try:
        payload = loads_strict(sent.body.encode("utf-8"))
    except (CanonicalJsonError, UnicodeEncodeError):
        if sent.status == HTTP_SERVICE_UNAVAILABLE:
            return _write_raw(segment, sent.status, None, sent.body)
        return _write_unknown(segment, sent.status)
    if not isinstance(payload, dict) or not _ack_shape_valid(payload):
        return _write_unknown(segment, sent.status)
    return _write_raw(segment, sent.status, payload.get("code"), payload.get("msg"))


def _write_gate(segment: ContractVenue, gate: object) -> ClassifiedWriteOutcome:
    if not isinstance(gate, GateOutcome) or not _gate_shape_valid(gate):
        return _write_unknown(segment, _write_evidence_status(None, gate))
    if gate.outcome is GateOutcomeKind.SENT and gate.sent is not None:
        return _write_sent(segment, gate.sent)
    if gate.outcome is GateOutcomeKind.REFUSED and gate.refusal is not None:
        return _write_guard_refusal(segment, gate.refusal)
    if gate.outcome is GateOutcomeKind.NOT_READY and isinstance(gate.not_ready, NotReadyReason):
        reason = (
            RiskCode.SAFEBOX_KEY_MISSING if gate.not_ready is NotReadyReason.KEY_MISSING else None
        )
        return replace(
            _write_result(OutcomeClass.NOT_SENT, "write:gate_not_ready", segment),
            not_ready=gate.not_ready,
            reason_code=reason,
        )
    if gate.outcome is GateOutcomeKind.FAULT and isinstance(gate.fault_phase, GateFaultPhase):
        return _write_fault(segment, gate.fault_phase)
    return _write_unknown(segment)


def _write_raw(
    segment: ContractVenue, status: object, code: object, message: object
) -> ClassifiedWriteOutcome:
    if _input_problem(status, code, message) is not None:
        return _write_unknown(segment, status)
    if segment not in WRITE_REJECTED_EXTRA or not isinstance(status, int):
        return _write_unknown(segment, status)
    # The whole-input check above excludes bools and wrong types. Keep those
    # checks local too so the narrowed values never cross an untyped boundary.
    if code is not None and (not isinstance(code, int) or isinstance(code, bool)):
        return _write_unknown(segment, status)
    if message is not None and not isinstance(message, str):
        return _write_unknown(segment, status)
    return _write_response(segment, status, code, message)


def _write_context_valid(segment: object, local_refused: object) -> bool:
    return isinstance(segment, ContractVenue) and isinstance(local_refused, bool)


def classify_write_outcome(
    *,
    segment: ContractVenue,
    http_status: int | None = None,
    exchange_code: int | None = None,
    message: str | None = None,
    fault_phase: TransportPhase | str | None = None,
    local_refused: bool = False,
    gate_outcome: GateOutcome | None = None,
) -> ClassifiedWriteOutcome:
    """Classify a write without sending, adopting state, or granting a retry.

    P5 5.6 / P2's segment-bound DOC rows / AMD5's typed gate table. Unknown,
    contradictory or malformed evidence stays INDETERMINATE. A negative code
    outranks HTTP rate status; a REJECTED code is definitive only on 4XX.
    Other venues need their native classifiers; Binance codes never spill over.
    The old read function, tables and clock/retry policy are unchanged.
    """
    status = _write_evidence_status(http_status, gate_outcome)
    if not _write_context_valid(segment, local_refused):
        return _write_unknown(None, status)
    raw_present = any(
        value is not None for value in (http_status, exchange_code, message, fault_phase)
    )
    if gate_outcome is not None:
        result = (
            _write_unknown(segment, status)
            if raw_present or local_refused
            else _write_gate(segment, gate_outcome)
        )
    elif local_refused:
        result = (
            _write_unknown(segment, status)
            if raw_present
            else _write_result(OutcomeClass.NOT_SENT, "write:local_refused", segment)
        )
    elif fault_phase is not None:
        result = (
            _write_unknown(segment, status)
            if any(value is not None for value in (http_status, exchange_code, message))
            else _write_fault(segment, fault_phase)
        )
    else:
        result = _write_raw(segment, http_status, exchange_code, message)
    return result
