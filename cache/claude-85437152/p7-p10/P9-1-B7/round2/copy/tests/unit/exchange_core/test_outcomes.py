"""Outcome classes of a read call: research/binance.md 7.2, applied fail closed.

The oracle below is written out from the TABLE in binance.md 7.1 and 7.2 and shares no code or
constant with ``trader_domain.outcomes``, so a mistake in the module cannot hide in the test.
"""

from itertools import product

import pytest
from hypothesis import given
from hypothesis import strategies as st

from trader.adapters.base.transport import FaultPhase
from trader_domain.outcomes import (
    ClassifiedOutcome,
    ExchangeReadError,
    OutcomeClass,
    TransportPhase,
    classify_read_outcome,
)

# --- the documented table, typed out again -----------------------------------------------------

RETRYABLE = {-1008, -1001}
RATE_LIMITED = {-1003, -1015}
AUTH_OR_CLOCK = {-1002, -1021, -1022, -2014, -2015, -5028}
STATE_CONFLICT = {-2011, -2013, -4116, -4117, -4046, -4059, -5026, -5027, -5043}
INDETERMINATE = {-1006, -1007}
REJECTED = (
    set(range(-1130, -1099))  # -1100..-1130 request problems
    | {-2010, -2018, -2019, -2020, -2021, -2022}
    | set(range(-2028, -2023))  # -2024..-2028
    | (set(range(-4061, -4002)) - {-4046, -4059})  # -4003..-4061 minus the conflict codes
    | {-4118, -4120, -4164, -4400, -4401, -4105, -4106, -4107, -4189, -5021, -5022}
)


EXACT_CLASS: dict[int, OutcomeClass] = {
    **dict.fromkeys(RETRYABLE, OutcomeClass.RETRYABLE_FAILURE),
    **dict.fromkeys(RATE_LIMITED, OutcomeClass.RATE_LIMITED),
    **dict.fromkeys(AUTH_OR_CLOCK, OutcomeClass.AUTH_OR_CLOCK),
    **dict.fromkeys(STATE_CONFLICT, OutcomeClass.STATE_CONFLICT),
    **dict.fromkeys(INDETERMINATE, OutcomeClass.INDETERMINATE),
}


def oracle(status: int, code: int | None) -> OutcomeClass:
    """The class binance.md 7.2 gives to a response with an HTTP status and (maybe) a code."""
    result = OutcomeClass.INDETERMINATE  # everything the table does not name
    if status in {429, 418}:
        result = OutcomeClass.RATE_LIMITED
    elif code is None or code == 200:
        result = OutcomeClass.ACCEPTED if status == 200 else OutcomeClass.INDETERMINATE
    elif code in EXACT_CLASS:
        result = EXACT_CLASS[code]
    elif code in REJECTED and 400 <= status <= 499:
        result = OutcomeClass.REJECTED
    return result


def test_the_seven_classes_of_the_table_in_order() -> None:
    assert [member.value for member in OutcomeClass] == [
        "ACCEPTED",
        "REJECTED",
        "RETRYABLE_FAILURE",
        "RATE_LIMITED",
        "AUTH_OR_CLOCK",
        "STATE_CONFLICT",
        "INDETERMINATE",
        "NOT_SENT",
    ]


def test_the_documented_code_sets_do_not_overlap() -> None:
    groups = [RETRYABLE, RATE_LIMITED, AUTH_OR_CLOCK, STATE_CONFLICT, INDETERMINATE, REJECTED]
    for first, second in product(range(len(groups)), repeat=2):
        if first < second:
            assert groups[first].isdisjoint(groups[second])


@pytest.mark.parametrize("status", [200, 400, 401, 403, 404, 500, 502, 503, 504])
def test_every_code_from_minus_6000_to_600_matches_the_oracle_at_every_status(status: int) -> None:
    mismatches = [
        (code, classify_read_outcome(http_status=status, exchange_code=code).outcome_class)
        for code in range(-6000, 601)
        if classify_read_outcome(http_status=status, exchange_code=code).outcome_class
        is not oracle(status, code)
    ]
    assert mismatches == []


@pytest.mark.parametrize(
    ("codes", "expected", "statuses"),
    [
        (RETRYABLE, OutcomeClass.RETRYABLE_FAILURE, (400, 500, 503)),
        (RATE_LIMITED, OutcomeClass.RATE_LIMITED, (400, 503)),
        (AUTH_OR_CLOCK, OutcomeClass.AUTH_OR_CLOCK, (400, 401, 403)),
        (STATE_CONFLICT, OutcomeClass.STATE_CONFLICT, (400, 404)),
        (INDETERMINATE, OutcomeClass.INDETERMINATE, (400, 503)),
    ],
)
def test_a_listed_code_is_classed_by_the_code_whatever_the_http_status(
    codes: set[int], expected: OutcomeClass, statuses: tuple[int, ...]
) -> None:
    for code, status in product(sorted(codes), statuses):
        assert (
            classify_read_outcome(http_status=status, exchange_code=code).outcome_class is expected
        )


def test_a_conflict_code_inside_the_rejected_range_is_a_conflict() -> None:
    # -4046 and -4059 sit inside -4003..-4061 but the table lists them as STATE_CONFLICT.
    for code in (-4046, -4059):
        assert classify_read_outcome(http_status=400, exchange_code=code).outcome_class is (
            OutcomeClass.STATE_CONFLICT
        )
    assert classify_read_outcome(http_status=400, exchange_code=-4047).outcome_class is (
        OutcomeClass.REJECTED
    )


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        (-1100, OutcomeClass.REJECTED),
        (-1130, OutcomeClass.REJECTED),
        (-1099, OutcomeClass.INDETERMINATE),
        (-1131, OutcomeClass.INDETERMINATE),
        (-2024, OutcomeClass.REJECTED),
        (-2028, OutcomeClass.REJECTED),
        (-2023, OutcomeClass.INDETERMINATE),
        (-2029, OutcomeClass.INDETERMINATE),
        (-4003, OutcomeClass.REJECTED),
        (-4061, OutcomeClass.REJECTED),
        (-4002, OutcomeClass.INDETERMINATE),
        (-4062, OutcomeClass.INDETERMINATE),
        (-4107, OutcomeClass.REJECTED),
        (-4108, OutcomeClass.INDETERMINATE),
        (-5022, OutcomeClass.REJECTED),
        (-5023, OutcomeClass.INDETERMINATE),
        (-9999, OutcomeClass.INDETERMINATE),
        (7, OutcomeClass.INDETERMINATE),
        (0, OutcomeClass.INDETERMINATE),
    ],
)
def test_range_edges_of_the_rejected_families_at_http_400(
    code: int, expected: OutcomeClass
) -> None:
    assert classify_read_outcome(http_status=400, exchange_code=code).outcome_class is expected


def test_rejected_needs_an_http_4xx_otherwise_it_is_unknown() -> None:
    for status in (200, 301, 500, 503):
        outcome = classify_read_outcome(http_status=status, exchange_code=-1121)
        assert outcome.outcome_class is OutcomeClass.INDETERMINATE
        assert outcome.rule == "code:rejected_family_without_4xx"
    assert classify_read_outcome(http_status=499, exchange_code=-1121).outcome_class is (
        OutcomeClass.REJECTED
    )


# --- HTTP status without a code ---------------------------------------------------------------


def test_http_200_without_an_error_code_is_accepted() -> None:
    outcome = classify_read_outcome(http_status=200)
    assert outcome.outcome_class is OutcomeClass.ACCEPTED
    assert outcome.data_trustworthy
    assert classify_read_outcome(http_status=200, exchange_code=200).data_trustworthy


@pytest.mark.parametrize("status", [100, 101, 201, 202, 204, 301, 302, 304])
def test_any_other_success_or_redirect_status_is_unknown(status: int) -> None:
    assert classify_read_outcome(http_status=status).outcome_class is OutcomeClass.INDETERMINATE


@pytest.mark.parametrize("status", [429, 418])
def test_429_and_418_are_rate_limited_with_or_without_a_code(status: int) -> None:
    for code in (None, -1003, -1021, -9999, 200):
        assert classify_read_outcome(http_status=status, exchange_code=code).outcome_class is (
            OutcomeClass.RATE_LIMITED
        )


def test_only_418_means_stop_everything() -> None:
    assert classify_read_outcome(http_status=418).stop_all_requests
    assert not classify_read_outcome(http_status=429).stop_all_requests
    assert not classify_read_outcome(http_status=200).stop_all_requests


@pytest.mark.parametrize(
    "message",
    [
        "Service Unavailable.",
        "Service Unavailable",
        "service unavailable.",
        " Service Unavailable. ",
    ],
)
def test_503_service_unavailable_is_a_retryable_failure(message: str) -> None:
    outcome = classify_read_outcome(http_status=503, message=message)
    assert outcome.outcome_class is OutcomeClass.RETRYABLE_FAILURE


@pytest.mark.parametrize(
    "message",
    [
        "Unknown error, please check your request or try again later.",
        "unknown error",
        "",
        None,
        "Service Unavailable, try later",
        "Request occur unknown error.",
        "<html>503</html>",
    ],
)
def test_any_other_503_is_unknown_because_the_request_may_have_been_served(
    message: str | None,
) -> None:
    assert classify_read_outcome(http_status=503, message=message).outcome_class is (
        OutcomeClass.INDETERMINATE
    )


@pytest.mark.parametrize("status", [400, 401, 403, 404, 408, 500, 501, 502, 504, 599])
def test_an_unlisted_status_without_a_code_is_unknown(status: int) -> None:
    assert classify_read_outcome(http_status=status).outcome_class is OutcomeClass.INDETERMINATE


def test_the_message_is_read_only_for_a_503_and_is_never_kept() -> None:
    outcome = classify_read_outcome(http_status=200, message="Service Unavailable.")
    assert outcome.outcome_class is OutcomeClass.ACCEPTED
    for text in (outcome.rule, repr(outcome)):
        assert "Service Unavailable" not in text


# --- transport faults --------------------------------------------------------------------------


def test_a_fault_before_the_request_left_is_retryable_for_a_read() -> None:
    for phase in (TransportPhase.CONNECT, "CONNECT"):
        outcome = classify_read_outcome(fault_phase=phase)
        assert outcome.outcome_class is OutcomeClass.RETRYABLE_FAILURE
        assert outcome.rule == "transport:connect"
        assert outcome.read_retry_allowed


@pytest.mark.parametrize("phase", [TransportPhase.WRITE, TransportPhase.READ, "WRITE", "READ"])
def test_a_fault_after_the_write_began_is_unknown(phase: object) -> None:
    outcome = classify_read_outcome(fault_phase=phase)  # type: ignore[arg-type]
    assert outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert outcome.rule == "transport:after_write"


@pytest.mark.parametrize("phase", ["DNS", "connect", "", "SEND", 5, ["CONNECT"], object()])
def test_an_unknown_fault_phase_is_unknown(phase: object) -> None:
    outcome = classify_read_outcome(fault_phase=phase)  # type: ignore[arg-type]
    assert outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert outcome.rule == "transport:unknown_phase"


def test_a_fault_together_with_a_response_is_a_contradiction() -> None:
    for kwargs in (
        {"http_status": 200},
        {"exchange_code": -1021},
        {"http_status": 503, "exchange_code": -1008},
    ):
        outcome = classify_read_outcome(fault_phase=TransportPhase.CONNECT, **kwargs)  # type: ignore[arg-type]
        assert outcome.outcome_class is OutcomeClass.INDETERMINATE
        assert outcome.rule == "input:fault_with_response"


# --- malformed input ---------------------------------------------------------------------------


def test_no_input_at_all_is_unknown() -> None:
    outcome = classify_read_outcome()
    assert outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert outcome.rule == "input:no_status"
    assert classify_read_outcome(exchange_code=-1021).outcome_class is OutcomeClass.INDETERMINATE


@pytest.mark.parametrize("status", [True, False, "200", 200.0, 99, 600, 0, -1, 10**9])
def test_a_status_that_is_not_a_plain_http_status_is_unknown(status: object) -> None:
    outcome = classify_read_outcome(http_status=status)  # type: ignore[arg-type]
    assert outcome.outcome_class is OutcomeClass.INDETERMINATE


@pytest.mark.parametrize("code", [True, "-1021", -1021.0, [-1021]])
def test_a_code_that_is_not_a_plain_int_is_unknown(code: object) -> None:
    outcome = classify_read_outcome(http_status=400, exchange_code=code)  # type: ignore[arg-type]
    assert outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert outcome.rule == "input:malformed"


@pytest.mark.parametrize("message", [5, b"Service Unavailable.", ["x"]])
def test_a_message_that_is_not_text_is_unknown(message: object) -> None:
    outcome = classify_read_outcome(http_status=503, message=message)  # type: ignore[arg-type]
    assert outcome.outcome_class is OutcomeClass.INDETERMINATE


def test_a_success_code_on_a_non_200_status_is_a_contradiction() -> None:
    for status in (201, 400, 500, 503):
        outcome = classify_read_outcome(http_status=status, exchange_code=200)
        assert outcome.outcome_class is OutcomeClass.INDETERMINATE
        assert outcome.rule == "input:success_code_without_200"


def test_http_200_with_an_error_code_is_never_accepted() -> None:
    for code in (-1021, -1121, -2013, -9999, 1, 201):
        assert not classify_read_outcome(http_status=200, exchange_code=code).data_trustworthy


# --- derived properties ------------------------------------------------------------------------


def test_only_accepted_carries_trustworthy_data() -> None:
    for outcome_class in OutcomeClass:
        outcome = ClassifiedOutcome(outcome_class, "test")
        assert outcome.data_trustworthy is (outcome_class is OutcomeClass.ACCEPTED)


def test_clock_resync_is_required_only_for_a_timestamp_refusal() -> None:
    assert classify_read_outcome(http_status=400, exchange_code=-1021).clock_resync_required
    assert classify_read_outcome(http_status=400, exchange_code=-5028).clock_resync_required
    for code in (-1022, -2014, -2015, -1002):
        assert not classify_read_outcome(http_status=400, exchange_code=code).clock_resync_required


def test_when_a_read_may_be_repeated() -> None:
    allowed = {
        OutcomeClass.RETRYABLE_FAILURE,
        OutcomeClass.RATE_LIMITED,
        OutcomeClass.INDETERMINATE,
    }
    for outcome_class in OutcomeClass:
        outcome = ClassifiedOutcome(outcome_class, "test", http_status=429)
        assert outcome.read_retry_allowed is (outcome_class in allowed)
    banned = ClassifiedOutcome(OutcomeClass.RATE_LIMITED, "http:418", http_status=418)
    assert not banned.read_retry_allowed  # an IP ban stops everything (BX-RL-03)


def test_the_read_error_names_the_operation_and_class_and_keeps_no_body() -> None:
    outcome = classify_read_outcome(http_status=503, message="Unknown error, <secret body>")
    error = ExchangeReadError("positions", outcome)
    assert error.operation == "positions"
    assert error.outcome is outcome
    assert str(error) == "positions: INDETERMINATE (http:503_unknown_error)"
    assert "secret" not in str(error)


# --- fail-closed properties over arbitrary input ----------------------------------------------

any_status = st.one_of(
    st.none(), st.integers(min_value=-5, max_value=700), st.booleans(), st.text(max_size=5)
)
any_code = st.one_of(
    st.none(), st.integers(min_value=-6000, max_value=600), st.booleans(), st.text(max_size=5)
)
any_message = st.one_of(st.none(), st.text(max_size=40), st.integers())
any_phase = st.one_of(
    st.none(), st.sampled_from(["CONNECT", "WRITE", "READ"]), st.text(max_size=8), st.integers()
)


@given(status=any_status, code=any_code, message=any_message, phase=any_phase)
def test_nothing_makes_the_classifier_raise_and_accepted_needs_a_clean_200(
    status: object, code: object, message: object, phase: object
) -> None:
    outcome = classify_read_outcome(
        http_status=status,  # type: ignore[arg-type]
        exchange_code=code,  # type: ignore[arg-type]
        message=message,  # type: ignore[arg-type]
        fault_phase=phase,  # type: ignore[arg-type]
    )
    assert isinstance(outcome.outcome_class, OutcomeClass)
    if outcome.outcome_class is OutcomeClass.ACCEPTED:
        assert phase is None
        assert type(status) is int
        assert status == 200
        assert code is None or (type(code) is int and code == 200)
    if outcome.outcome_class is OutcomeClass.REJECTED:
        assert type(status) is int
        assert 400 <= status <= 499
        assert type(code) is int
        assert code in REJECTED


@given(
    status=st.integers(min_value=100, max_value=599),
    code=st.one_of(st.none(), st.integers(min_value=-6000, max_value=600)),
)
def test_the_classifier_agrees_with_the_oracle_on_well_formed_input(
    status: int, code: int | None
) -> None:
    got = classify_read_outcome(http_status=status, exchange_code=code).outcome_class
    if status == 503 and code is None:
        assert got is OutcomeClass.INDETERMINATE  # no message: unknown
    else:
        assert got is oracle(status, code)


def test_the_transport_seams_fault_phase_classifies_like_the_text() -> None:
    """AR-D-06: the seam's ``FaultPhase`` is a StrEnum with the same three values.

    ``FaultPhase`` is imported plainly at the top of the module: a broken import of the transport
    package must FAIL this file, never turn this test into a skip.
    """
    expected = {
        "CONNECT": OutcomeClass.RETRYABLE_FAILURE,
        "WRITE": OutcomeClass.INDETERMINATE,
        "READ": OutcomeClass.INDETERMINATE,
    }
    assert {member.value for member in FaultPhase} == set(expected)
    for member in FaultPhase:
        assert classify_read_outcome(fault_phase=member).outcome_class is expected[member.value]
