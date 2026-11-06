"""DATA classifier consumer: no place response may become a fill/price snapshot."""

from dataclasses import replace

import pytest

from trader.adapters.binance.parse_trade import classify_gate_reply
from trader_domain.contract_family import ContractVenue
from trader_domain.guard_wire import (
    GateOutcome,
    GateOutcomeKind,
    GateRefusal,
    GuardCode,
    RefusalKind,
    SentAnswer,
)
from trader_domain.outcomes import OutcomeClass


def refusal() -> GateOutcome:
    return GateOutcome(
        request_id="SYNTHETIC_E8",
        outcome=GateOutcomeKind.REFUSED,
        sent=None,
        refusal=GateRefusal(
            code=GuardCode.ALLOWLIST, kind=RefusalKind.CATEGORICAL, retry_after_ms=None
        ),
        not_ready=None,
        fault_phase=None,
    )


def test_native_gate_refusal_uses_existing_classifier() -> None:
    result = classify_gate_reply(ContractVenue.USD_M, refusal(), request_id="SYNTHETIC_E8")
    assert result.outcome_class is OutcomeClass.NOT_SENT
    assert result.rule == "write:gate_refused"


@pytest.mark.parametrize("value", [None, {}, object.__new__(GateOutcome)])
def test_malformed_producer_never_manufactures_an_outcome(value: object) -> None:
    assert (
        classify_gate_reply(ContractVenue.USD_M, value, request_id="SYNTHETIC_E8").outcome_class
        is OutcomeClass.INDETERMINATE
    )


def test_mismatched_request_id_stays_unknown_not_a_remote_refusal() -> None:
    result = classify_gate_reply(ContractVenue.USD_M, refusal(), request_id="FOREIGN")
    assert result.outcome_class is OutcomeClass.INDETERMINATE


def test_place_average_and_executed_quantity_are_not_a_fill_snapshot() -> None:
    # Synthetic wire DATA only; not a real SENT receipt or authentication proof.
    sent = SentAnswer(
        status=200,
        rate_headers={},
        body='{"orderId":123,"status":"NEW","avgPrice":"999999","executedQty":"10"}',
        sign_ts=1,
    )
    data = replace(refusal(), outcome=GateOutcomeKind.SENT, refusal=None, sent=sent)
    result = classify_gate_reply(ContractVenue.USD_M, data, request_id="SYNTHETIC_E8")
    assert result.outcome_class is OutcomeClass.ACCEPTED
    assert not hasattr(result, "average_price")
    assert not hasattr(result, "executed_quantity")
    assert not hasattr(result, "snapshot")


def sent_reply(status: int, headers: dict[str, str], body: str = '{"code":-1003}') -> GateOutcome:
    sent = SentAnswer(status=status, rate_headers=headers, body=body, sign_ts=1)
    return replace(refusal(), outcome=GateOutcomeKind.SENT, refusal=None, sent=sent)


@pytest.mark.parametrize("status", [418, 429])
def test_gate_returned_retry_after_reaches_the_classified_wait(status: int) -> None:
    reply = sent_reply(status, {"Retry-After": "37", "x-mbx-used-weight-1m": "2400"})
    result = classify_gate_reply(ContractVenue.USD_M, reply, request_id="SYNTHETIC_E8")
    assert result.http_status == status
    assert result.retry_after_s == 37


@pytest.mark.parametrize(
    ("status", "headers"),
    [
        (429, {}),
        (429, {"retry-after": "soon"}),
        (429, {"retry-after": "1" * 10}),
        (200, {"retry-after": "37"}),
        (400, {"retry-after": "37"}),
    ],
)
def test_wait_is_never_guessed_or_taken_from_other_answers(
    status: int, headers: dict[str, str]
) -> None:
    reply = sent_reply(status, headers)
    result = classify_gate_reply(ContractVenue.USD_M, reply, request_id="SYNTHETIC_E8")
    assert result.retry_after_s is None
