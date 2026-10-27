"""E1 P5 5.6/AMD5: independent DOC rows and conservative write evidence.

UM rows: retained src-um-error-code.md; CM rows: src-cm-error-code.md in
.cache/p5-design/binance-orders. P2 tables/README corrections 357-367 bind
the same integer to its native listing segment. The oracle is literal here,
never built from the producer's rejection or clock tables.
"""

from dataclasses import FrozenInstanceError, replace
from typing import NoReturn, cast

import pytest

from trader_domain import outcomes
from trader_domain.contract_family import ContractVenue
from trader_domain.guard_wire import (
    FaultPhase,
    GateOutcome,
    GateOutcomeKind,
    GateRefusal,
    GuardCode,
    NotReadyReason,
    RefusalKind,
    SentAnswer,
)
from trader_domain.outcomes import (
    EXCH_CODE_BY_RULE,
    WRITE_INDETERMINATE_EXTRA,
    WRITE_REJECTED_EXTRA,
    OutcomeClass,
    TransportPhase,
    classify_read_outcome,
    classify_write_outcome,
)
from trader_domain.risk_codes import RiskCode

UM = ContractVenue.USD_M
CM = ContractVenue.COIN_M

# P5 5.6 plus segment-specific DOC equivalents; each row is a separate oracle.
REJECTIONS = (
    (UM, (-1111, -4003, -4004, -4005, -4014, -4023, -4131, -4164), RiskCode.REJECTED_FILTER),
    (UM, (-2018, -2019), RiskCode.REJECTED_MARGIN),
    (UM, (-2022, -4118), RiskCode.REJECTED_REDUCE_ONLY),
    (UM, (-4105, -4106, -4107, -4400, -4401, -4140, -4141), RiskCode.SYMBOL_RESTRICTED),
    (UM, (-4087, -4088, -4109, -4189, -4192, -4402, -4403, -2023), RiskCode.ACCOUNT_RESTRICTED),
    (
        UM,
        (
            -2010,
            -2020,
            -2021,
            -4120,
            -4135,
            -4137,
            -4138,
            -4142,
            -4161,
            -4183,
            -4184,
            -4210,
            -4211,
            -5021,
            -5022,
            -5024,
            -5025,
            -5040,
            -5047,
        ),
        RiskCode.REJECTED_OTHER,
    ),
    (CM, (-1111, -4003, -4004, -4005, -4014, -4023, -4113, -4178), RiskCode.REJECTED_FILTER),
    (CM, (-2018, -2019), RiskCode.REJECTED_MARGIN),
    (CM, (-2022, -4112), RiskCode.REJECTED_REDUCE_ONLY),
    (CM, (-4089, -4090, -4189, -4192, -2023), RiskCode.ACCOUNT_RESTRICTED),
    (
        CM,
        (-4087, -4088, -4150, -4196, -4199, -4135, -4137, -4138, -4142, -4120),
        RiskCode.REJECTED_OTHER,
    ),
)
REJECTION_CASES = tuple(
    (segment, code, reason) for segment, codes, reason in REJECTIONS for code in codes
)


def _sent(status: int, body: str) -> GateOutcome:
    return GateOutcome(
        request_id="wr_1",
        outcome=GateOutcomeKind.SENT,
        sent=SentAnswer(status=status, rate_headers={}, body=body, sign_ts=1000),
        refusal=None,
        not_ready=None,
        fault_phase=None,
    )


def _refused(code: GuardCode, kind: RefusalKind, delay: int | None = None) -> GateOutcome:
    return GateOutcome(
        request_id="wr_1",
        outcome=GateOutcomeKind.REFUSED,
        sent=None,
        refusal=GateRefusal(code=code, kind=kind, retry_after_ms=delay),
        not_ready=None,
        fault_phase=None,
    )


@pytest.mark.parametrize(("segment", "code", "reason"), REJECTION_CASES)
def test_doc_rejection_rows_need_a_definitive_4xx(
    segment: ContractVenue,
    code: int,
    reason: RiskCode,
) -> None:
    result = classify_write_outcome(segment=segment, http_status=400, exchange_code=code)
    assert result.outcome_class is OutcomeClass.REJECTED
    assert result.reason_code is reason
    assert result.exchange_code == code
    assert result.segment is segment
    for status in (200, 500, 503):
        unknown = classify_write_outcome(segment=segment, http_status=status, exchange_code=code)
        assert unknown.outcome_class is OutcomeClass.INDETERMINATE
        assert unknown.reason_code is RiskCode.INDETERMINATE


@pytest.mark.parametrize("segment", [UM, CM])
@pytest.mark.parametrize(
    ("codes", "expected", "reason"),
    [
        ((-1001, -1008), OutcomeClass.RETRYABLE_FAILURE, RiskCode.RETRYABLE_FAILURE),
        ((-1003, -1015), OutcomeClass.RATE_LIMITED, RiskCode.RATE_LIMITED),
        ((-1002, -1021, -1022, -2014, -2015), OutcomeClass.AUTH_OR_CLOCK, RiskCode.AUTH_OR_CLOCK),
        ((-1006, -1007, -1016), OutcomeClass.INDETERMINATE, RiskCode.INDETERMINATE),
        ((-2011, -2013, -4046, -4059), OutcomeClass.STATE_CONFLICT, RiskCode.STATE_CONFLICT),
    ],
)
def test_code_precedes_http_including_rate_status(
    segment: ContractVenue,
    codes: tuple[int, ...],
    expected: OutcomeClass,
    reason: RiskCode,
) -> None:
    for code in codes:
        for status in (200, 400, 418, 429, 503):
            result = classify_write_outcome(segment=segment, http_status=status, exchange_code=code)
            assert result.outcome_class is expected
            assert result.reason_code is reason
            assert result.stop_all_requests is (status == 418)
            assert not result.read_retry_allowed


@pytest.mark.parametrize(
    ("segment", "codes"),
    [(UM, (-4116, -4117, -5026, -5027, -5043)), (CM, (-4197, -4198))],
)
def test_native_modify_conflicts_stay_unknown_to_the_oms(
    segment: ContractVenue,
    codes: tuple[int, ...],
) -> None:
    for code in codes:
        result = classify_write_outcome(segment=segment, http_status=400, exchange_code=code)
        assert result.outcome_class is OutcomeClass.STATE_CONFLICT
        assert result.reason_code is RiskCode.STATE_CONFLICT
        assert not result.data_trustworthy


@pytest.mark.parametrize(
    ("segment", "code", "clock"),
    [
        (UM, -1021, True),
        (CM, -1021, True),
        (UM, -5028, True),
        (CM, -4188, True),
        (UM, -4188, False),
        (CM, -5028, False),
        (UM, -1022, False),
        (CM, -2015, False),
    ],
)
def test_native_clock_codes_never_broadcast_between_segments(
    segment: ContractVenue,
    code: int,
    clock: bool,
) -> None:
    result = classify_write_outcome(segment=segment, http_status=400, exchange_code=code)
    assert result.clock_resync_required is clock
    if code in {-4188, -5028}:
        assert result.outcome_class is OutcomeClass.INDETERMINATE
    # Old read semantics intentionally remain unchanged, including -5028.
    old = classify_read_outcome(http_status=400, exchange_code=code)
    assert old.clock_resync_required is (code in {-1021, -5028})


@pytest.mark.parametrize(
    ("segment", "codes"),
    [
        (UM, (-4089, -4090, -4112, -4113, -4150, -4178, -4196, -4197, -4198, -4199)),
        (
            CM,
            (
                -4105,
                -4116,
                -4117,
                -4118,
                -4131,
                -4140,
                -4141,
                -4161,
                -4164,
                -4210,
                -4211,
                -4400,
                -4401,
                -4402,
                -4403,
                -5024,
                -5025,
                -5026,
                -5027,
                -5043,
            ),
        ),
    ],
)
def test_foreign_doc_numbers_do_not_inherit_a_known_write_meaning(
    segment: ContractVenue,
    codes: tuple[int, ...],
) -> None:
    for code in codes:
        result = classify_write_outcome(segment=segment, http_status=400, exchange_code=code)
        assert result.outcome_class is OutcomeClass.INDETERMINATE


@pytest.mark.parametrize(
    ("status", "message", "expected"),
    [
        (200, None, OutcomeClass.ACCEPTED),
        (418, None, OutcomeClass.RATE_LIMITED),
        (429, None, OutcomeClass.RATE_LIMITED),
        (503, "Service Unavailable.", OutcomeClass.RETRYABLE_FAILURE),
        (503, "Unknown error, execution status unknown.", OutcomeClass.INDETERMINATE),
        (503, "anything else", OutcomeClass.INDETERMINATE),
        (408, None, OutcomeClass.INDETERMINATE),
        (500, None, OutcomeClass.INDETERMINATE),
        (204, None, OutcomeClass.INDETERMINATE),
    ],
)
def test_http_only_doc_rows(status: int, message: str | None, expected: OutcomeClass) -> None:
    result = classify_write_outcome(segment=UM, http_status=status, message=message)
    assert result.outcome_class is expected
    assert result.data_trustworthy is (expected is OutcomeClass.ACCEPTED)
    assert not result.read_retry_allowed


@pytest.mark.parametrize("phase", list(TransportPhase))
def test_transport_fault_is_not_a_read_retry(phase: TransportPhase) -> None:
    result = classify_write_outcome(segment=UM, fault_phase=phase)
    assert result.outcome_class is (
        OutcomeClass.NOT_SENT if phase is TransportPhase.CONNECT else OutcomeClass.INDETERMINATE
    )
    assert not result.read_retry_allowed
    if phase is TransportPhase.CONNECT:
        assert (
            classify_read_outcome(fault_phase=phase).outcome_class is OutcomeClass.RETRYABLE_FAILURE
        )


def test_guard_categorical_and_race_preserve_typed_provenance() -> None:
    categorical = classify_write_outcome(
        segment=UM,
        gate_outcome=_refused(GuardCode.RISK_PER_TRADE, RefusalKind.CATEGORICAL),
    )
    assert categorical.outcome_class is OutcomeClass.NOT_SENT
    assert categorical.reason_code is RiskCode.GATE_REFUSED
    assert categorical.guard_code is GuardCode.RISK_PER_TRADE
    assert categorical.refusal_kind is RefusalKind.CATEGORICAL
    assert categorical.retry_after_ms is None
    race = classify_write_outcome(
        segment=CM,
        gate_outcome=_refused(GuardCode.RATE, RefusalKind.RACE, 25),
    )
    assert race.outcome_class is OutcomeClass.NOT_SENT
    assert race.guard_code is GuardCode.RATE
    assert race.refusal_kind is RefusalKind.RACE
    assert race.retry_after_ms == 25
    assert race.reason_code is None
    assert not race.read_retry_allowed


@pytest.mark.parametrize("reason", list(NotReadyReason))
def test_guard_not_ready_is_zero_sent_without_a_fabricated_clock_probe(
    reason: NotReadyReason,
) -> None:
    gate = GateOutcome(
        request_id="wr_1",
        outcome=GateOutcomeKind.NOT_READY,
        sent=None,
        refusal=None,
        not_ready=reason,
        fault_phase=None,
    )
    result = classify_write_outcome(segment=UM, gate_outcome=gate)
    assert result.outcome_class is OutcomeClass.NOT_SENT
    assert result.not_ready is reason
    assert result.reason_code is (
        RiskCode.SAFEBOX_KEY_MISSING if reason is NotReadyReason.KEY_MISSING else None
    )
    assert not result.clock_resync_required


@pytest.mark.parametrize("phase", list(FaultPhase))
def test_native_guard_fault_uses_the_same_send_boundary(phase: FaultPhase) -> None:
    gate = GateOutcome(
        request_id="wr_1",
        outcome=GateOutcomeKind.FAULT,
        sent=None,
        refusal=None,
        not_ready=None,
        fault_phase=phase,
    )
    result = classify_write_outcome(segment=UM, gate_outcome=gate)
    assert result.outcome_class is (
        OutcomeClass.NOT_SENT if phase is FaultPhase.CONNECT else OutcomeClass.INDETERMINATE
    )


@pytest.mark.parametrize(
    "body",
    [
        "not JSON",
        '{"code":200,"code":-2010}',
        '{"price":NaN}',
        '{"price":0.1}',
        "[]",
        "null",
        '{"code":true}',
        '{"code":null}',
        '{"code":"-2010"}',
        '{"msg":{}}',
        '{"msg":null}',
        '{"status":"REJECTED"}',
        '{"algoStatus":"REJECTED"}',
        '{"status":"FUTURE"}',
        '{"status":{}}',
        '{"success":false}',
        '{"success":0}',
        '{"success":1}',
        '{"success":null}',
        '{"success":"false"}',
        '{"success":[]}',
    ],
)
def test_native_sent_unparsed_or_unverified_status_never_grants_success(body: str) -> None:
    result = classify_write_outcome(segment=UM, gate_outcome=_sent(200, body))
    assert result.outcome_class is OutcomeClass.INDETERMINATE
    assert not result.data_trustworthy


@pytest.mark.parametrize(
    "body", ["{}", '{"code":200,"msg":"success"}', '{"status":"NEW"}', '{"algoStatus":"TRIGGERED"}']
)
def test_native_sent_success_is_only_acknowledgement(body: str) -> None:
    result = classify_write_outcome(segment=UM, gate_outcome=_sent(200, body))
    assert result.outcome_class is OutcomeClass.ACCEPTED
    assert result.http_status == 200
    assert not result.read_retry_allowed
    assert not hasattr(result, "fill")
    assert not hasattr(result, "snapshot")


def test_native_sent_code_and_503_text_keep_documented_precedence() -> None:
    rejected = classify_write_outcome(
        segment=CM, gate_outcome=_sent(400, '{"code":-4087,"msg":"arbitrary"}')
    )
    assert rejected.reason_code is RiskCode.REJECTED_OTHER
    retry = classify_write_outcome(segment=UM, gate_outcome=_sent(503, "Service Unavailable."))
    assert retry.outcome_class is OutcomeClass.RETRYABLE_FAILURE
    unknown = classify_write_outcome(
        segment=UM, gate_outcome=_sent(503, '{"code":-999999,"msg":"Service Unavailable."}')
    )
    assert unknown.outcome_class is OutcomeClass.INDETERMINATE


def test_explicit_native_success_true_is_a_valid_acknowledgement() -> None:
    result = classify_write_outcome(segment=UM, gate_outcome=_sent(200, '{"success":true}'))
    assert result.outcome_class is OutcomeClass.ACCEPTED
    assert result.http_status == 200
    assert not result.read_retry_allowed


@pytest.mark.parametrize("ack", ['"status":"FILLED"', '"algoStatus":"TRIGGERED"', '"success":true'])
def test_an_error_code_with_ack_fields_is_not_a_definitive_no_order(ack: str) -> None:
    body = '{"code":-2019,' + ack + "}"
    result = classify_write_outcome(segment=UM, gate_outcome=_sent(400, body))
    assert result.outcome_class is OutcomeClass.INDETERMINATE
    assert result.reason_code is RiskCode.INDETERMINATE
    assert not result.data_trustworthy


@pytest.mark.parametrize(
    "body",
    [
        "not JSON",
        '{"code":true}',
        '{"msg":null}',
        '{"status":"REJECTED"}',
        '{"algoStatus":"REJECTED"}',
        '{"success":0}',
    ],
)
def test_native_418_keeps_the_ban_when_its_body_is_uncertain(body: str) -> None:
    result = classify_write_outcome(segment=UM, gate_outcome=_sent(418, body))
    assert result.outcome_class is OutcomeClass.INDETERMINATE
    assert result.http_status == 418
    assert result.stop_all_requests
    assert not result.data_trustworthy
    assert not result.read_retry_allowed
    assert body not in repr(result)


@pytest.mark.parametrize(
    ("code", "message"),
    [(True, None), ("bad", None), (None, []), (None, 0)],
)
def test_raw_418_keeps_the_ban_with_malformed_code_or_message(
    code: object, message: object
) -> None:
    result = classify_write_outcome(
        segment=UM,
        http_status=418,
        exchange_code=cast("int | None", code),
        message=cast("str | None", message),
    )
    assert result.outcome_class is OutcomeClass.INDETERMINATE
    assert result.http_status == 418
    assert result.stop_all_requests


def test_418_is_preserved_without_trusting_contradictory_evidence() -> None:
    results = [
        classify_write_outcome(segment=UM, http_status=418, local_refused=True),
        classify_write_outcome(segment=UM, http_status=418, fault_phase=TransportPhase.CONNECT),
        classify_write_outcome(
            segment=UM, gate_outcome=_sent(418, "{}"), fault_phase=TransportPhase.CONNECT
        ),
        classify_write_outcome(segment=UM, gate_outcome=_sent(418, "{}"), http_status=200),
    ]
    for result in results:
        assert result.outcome_class is OutcomeClass.INDETERMINATE
        assert result.http_status == 418
        assert result.stop_all_requests


@pytest.mark.parametrize("status", [True, "418", [418], 999])
def test_a_malformed_status_is_not_promoted_to_a_ban(status: object) -> None:
    result = classify_write_outcome(segment=UM, gate_outcome=_sent(cast("int", status), "not JSON"))
    assert result.outcome_class is OutcomeClass.INDETERMINATE
    assert result.http_status is None
    assert not result.stop_all_requests


def test_local_refusal_and_contradictory_evidence() -> None:
    assert (
        classify_write_outcome(segment=UM, local_refused=True).outcome_class
        is OutcomeClass.NOT_SENT
    )
    for gate in (_sent(200, "{}"), _refused(GuardCode.RATE, RefusalKind.RACE)):
        assert (
            classify_write_outcome(segment=UM, gate_outcome=gate, http_status=200).outcome_class
            is OutcomeClass.INDETERMINATE
        )
        assert (
            classify_write_outcome(segment=UM, gate_outcome=gate, local_refused=True).outcome_class
            is OutcomeClass.INDETERMINATE
        )
    assert (
        classify_write_outcome(segment=UM, local_refused=True, message="unexpected").outcome_class
        is OutcomeClass.INDETERMINATE
    )
    assert (
        classify_write_outcome(
            segment=UM, fault_phase=TransportPhase.CONNECT, message="unexpected"
        ).outcome_class
        is OutcomeClass.INDETERMINATE
    )


def test_forged_wire_parts_and_advice_fail_closed() -> None:
    valid = _refused(GuardCode.RATE, RefusalKind.RACE)
    assert valid.refusal is not None
    for delay in (-1, True, "25"):
        bad = replace(valid, refusal=replace(valid.refusal, retry_after_ms=cast("int", delay)))
        assert (
            classify_write_outcome(segment=UM, gate_outcome=bad).outcome_class
            is OutcomeClass.INDETERMINATE
        )
    forged = _sent(200, "{}")
    object.__setattr__(forged, "outcome", GateOutcomeKind.REFUSED)
    assert (
        classify_write_outcome(segment=UM, gate_outcome=forged).outcome_class
        is OutcomeClass.INDETERMINATE
    )
    assert (
        classify_write_outcome(segment=UM, gate_outcome=cast("GateOutcome", object())).outcome_class
        is OutcomeClass.INDETERMINATE
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("status", True),
        ("body", None),
        ("rate_headers", {"x": 1}),
        ("rate_headers", None),
        ("sign_ts", True),
        ("sign_ts", -1),
    ],
)
def test_native_sent_fields_are_revalidated_at_the_classifier_boundary(
    field: str, value: object
) -> None:
    gate = _sent(200, "{}")
    assert gate.sent is not None
    object.__setattr__(gate.sent, field, value)
    assert (
        classify_write_outcome(segment=UM, gate_outcome=gate).outcome_class
        is OutcomeClass.INDETERMINATE
    )


@pytest.mark.parametrize(
    "segment", [ContractVenue.BYBIT_LINEAR, ContractVenue.OKX_SWAP, ContractVenue.KRAKEN_PF]
)
def test_binance_response_rows_do_not_classify_other_venues(segment: ContractVenue) -> None:
    for code in (None, -1001, -2019):
        assert (
            classify_write_outcome(
                segment=segment, http_status=200, exchange_code=code
            ).outcome_class
            is OutcomeClass.INDETERMINATE
        )
    assert (
        classify_write_outcome(segment=segment, local_refused=True).outcome_class
        is OutcomeClass.NOT_SENT
    )


def test_write_mapping_is_immutable_and_never_calls_read_classifier(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden(**_kwargs: object) -> NoReturn:
        raise AssertionError("writes must not use the read classifier")

    monkeypatch.setattr(outcomes, "classify_read_outcome", forbidden)
    result = classify_write_outcome(segment=UM, exchange_code=-5028, http_status=400)
    assert result.outcome_class is OutcomeClass.INDETERMINATE
    with pytest.raises(TypeError):
        EXCH_CODE_BY_RULE["write:accepted"] = RiskCode.REJECTED_OTHER  # type: ignore[index]
    assert WRITE_INDETERMINATE_EXTRA[UM] == {-1016, -5028}
    assert WRITE_INDETERMINATE_EXTRA[CM] == {-1016, -4188}
    assert -4089 not in WRITE_REJECTED_EXTRA[UM]
    assert -4089 in WRITE_REJECTED_EXTRA[CM]
    assert tuple(OutcomeClass)[-1] is OutcomeClass.NOT_SENT
    with pytest.raises(FrozenInstanceError):
        result.rule = "forged"  # type: ignore[misc]


def test_untrusted_text_and_native_codes_never_reach_fixed_messages() -> None:
    secret = "untrusted arbitrary response text"
    result = classify_write_outcome(
        segment=UM, http_status=400, exchange_code=-2019, message=secret
    )
    assert result.reason_code is RiskCode.REJECTED_MARGIN
    assert result.reason_code.message == "The exchange refused the available margin."
    assert secret not in repr(result)
    assert "-2019" not in result.reason_code.message
