"""P-file 1, OP-4: total write classification with independent success constraints.

No sender, journal or order adoption is simulated by this vocabulary property.
Cross-book identities and the remaining OMS properties have separate owners.
"""

from typing import cast

from hypothesis import given
from hypothesis import strategies as st

from trader_domain.contract_family import ContractVenue
from trader_domain.guard_wire import GateOutcome, GateOutcomeKind, SentAnswer
from trader_domain.outcomes import OutcomeClass, TransportPhase, classify_write_outcome

_MALFORMED = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(),
    st.text(max_size=80),
    st.lists(st.integers(), max_size=3),
)
_SEGMENTS = st.one_of(st.sampled_from(list(ContractVenue)), st.text(max_size=20), st.none())


@given(
    segment=_SEGMENTS,
    status=_MALFORMED,
    code=_MALFORMED,
    message=_MALFORMED,
    phase=st.one_of(st.none(), st.sampled_from(list(TransportPhase)), st.text(max_size=20)),
    refused=st.one_of(st.booleans(), st.integers(), st.text(max_size=10)),
)
def test_op4_raw_classifier_is_total_and_success_requires_clean_http_200(
    segment: object,
    status: object,
    code: object,
    message: object,
    phase: object,
    refused: object,
) -> None:
    result = classify_write_outcome(
        segment=cast("ContractVenue", segment),
        http_status=cast("int | None", status),
        exchange_code=cast("int | None", code),
        message=cast("str | None", message),
        fault_phase=cast("TransportPhase | str | None", phase),
        local_refused=cast("bool", refused),
    )
    assert isinstance(result.outcome_class, OutcomeClass)
    assert not result.read_retry_allowed
    if result.outcome_class is OutcomeClass.ACCEPTED:
        assert isinstance(segment, ContractVenue)
        assert segment in {ContractVenue.USD_M, ContractVenue.COIN_M}
        assert type(status) is int and status == 200
        assert code is None or (type(code) is int and code == 200)
        assert message is None or isinstance(message, str)
        assert phase is None
        assert refused is False
    if result.outcome_class is OutcomeClass.NOT_SENT:
        assert status is None and code is None and message is None
        assert (refused is True and phase is None) or (
            refused is False and isinstance(phase, str) and phase == "CONNECT"
        )


@given(status=_MALFORMED, body=st.text(max_size=300))
def test_op4_native_sent_body_never_turns_parse_uncertainty_into_success(
    status: object, body: str
) -> None:
    gate = GateOutcome(
        request_id="op4",
        outcome=GateOutcomeKind.SENT,
        sent=SentAnswer(status=cast("int", status), rate_headers={}, body=body, sign_ts=1),
        refusal=None,
        not_ready=None,
        fault_phase=None,
    )
    result = classify_write_outcome(segment=ContractVenue.USD_M, gate_outcome=gate)
    assert isinstance(result.outcome_class, OutcomeClass)
    assert result.outcome_class is not OutcomeClass.NOT_SENT
    if result.outcome_class is OutcomeClass.ACCEPTED:
        assert type(status) is int and status == 200
        assert result.exchange_code in {None, 200}
    assert not result.read_retry_allowed
