"""OKX public read outcomes (MV8): unknown is never success.

DOC saved err-selected.txt and V5 error table: 50011 rate, 50004 timeout,
50013 busy, 50026 system, 50102 clock, 51000 parameter, 51001 instrument.
No credential is loaded; auth-shaped responses are refusal evidence only.
"""

from types import MappingProxyType
from typing import Final

from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass, classify_read_outcome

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
