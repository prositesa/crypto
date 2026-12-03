"""The Bybit read outcome (task MV7 ``outcomes.py``): the retCode table and the statuses.

The retCode 10001 answers are CAPTURED (``data``); the other codes are the plan's rows (MV7, MV11,
U-5) and the codes of DOC v5/error that no capture shows, built here as integers.
"""

from typing import Any

import pytest

from tests.unit.adapters.bybit.support import capture
from trader.adapters.bybit.outcomes import (
    REGION_CODES,
    RET_CODES,
    RULE_IP_BAN,
    RULE_NO_RET_CODE,
    RULE_OK,
    RULE_THROTTLED,
    RULE_UNKNOWN_CODE,
    CodeSource,
    ErrorKind,
    classify_bybit_read,
    code_row,
)
from trader_domain.outcomes import OutcomeClass

PLAN_ROWS = {
    10002: (ErrorKind.TIME, OutcomeClass.AUTH_OR_CLOCK),
    10003: (ErrorKind.KEY, OutcomeClass.AUTH_OR_CLOCK),
    10004: (ErrorKind.KEY, OutcomeClass.AUTH_OR_CLOCK),
    10005: (ErrorKind.PERMISSION, OutcomeClass.AUTH_OR_CLOCK),
    10006: (ErrorKind.RATE, OutcomeClass.RATE_LIMITED),
    10009: (ErrorKind.REGION, OutcomeClass.REJECTED),
    10010: (ErrorKind.KEY, OutcomeClass.AUTH_OR_CLOCK),
    10016: (ErrorKind.SERVER, OutcomeClass.RETRYABLE_FAILURE),
    10024: (ErrorKind.REGION, OutcomeClass.REJECTED),
    33004: (ErrorKind.KEY, OutcomeClass.AUTH_OR_CLOCK),
}
"""The codes the multi-venue plan names (MV7 outcomes line, MV11 FakeBybit rows, U-5)."""


def test_success_is_ret_code_zero_on_http_200_only() -> None:
    accepted = classify_bybit_read(http_status=200, ret_code=0)
    assert (accepted.outcome_class, accepted.rule) == (OutcomeClass.ACCEPTED, RULE_OK)
    assert accepted.data_trustworthy
    assert not classify_bybit_read(http_status=202, ret_code=0).data_trustworthy


@pytest.mark.parametrize(
    "name", ["error_tickers_unknown_symbol.json", "error_instruments_bad_category.json"]
)
def test_the_captured_parameter_errors_come_on_http_200_and_are_rejected(name: str) -> None:
    document = capture(name)
    outcome = classify_bybit_read(
        http_status=document["header"]["http_status"], ret_code=document["body"]["retCode"]
    )
    assert (outcome.outcome_class, outcome.rule, outcome.exchange_code) == (
        OutcomeClass.REJECTED,
        "code:10001:parameter",
        10001,
    )
    row = code_row(10001)
    assert row is not None
    assert row.source is CodeSource.LIVE


@pytest.mark.parametrize(("code", "row"), sorted(PLAN_ROWS.items()))
def test_every_code_the_plan_names_has_its_class_and_kind(
    code: int, row: tuple[ErrorKind, OutcomeClass]
) -> None:
    kind, outcome_class = row
    outcome = classify_bybit_read(http_status=200, ret_code=code)
    assert outcome.outcome_class is outcome_class
    assert outcome.rule == f"code:{code}:{kind.value}"
    assert RET_CODES[code].source is CodeSource.PLAN


def test_the_region_codes_are_the_two_of_u5() -> None:
    assert {10009, 10024} == REGION_CODES


def test_the_codes_only_the_unsaved_document_names_are_marked_so() -> None:
    unsaved = {code for code, row in RET_CODES.items() if row.source is CodeSource.DOC_UNSAVED}
    assert unsaved == {10000, 10017, 10018, 10429}
    assert {RET_CODES[code].kind for code in (10018, 10429)} == {ErrorKind.RATE}


@pytest.mark.parametrize("code", [1, 10007, 110001, 170130, -1, 99999])
def test_a_code_the_table_does_not_name_is_indeterminate(code: int) -> None:
    outcome = classify_bybit_read(http_status=200, ret_code=code)
    assert (outcome.outcome_class, outcome.rule) == (OutcomeClass.INDETERMINATE, RULE_UNKNOWN_CODE)
    assert not outcome.data_trustworthy


def test_a_403_is_the_ip_ban_whatever_the_body_says() -> None:
    for code in (None, 0, 10001):
        outcome = classify_bybit_read(http_status=403, ret_code=code)
        assert (outcome.outcome_class, outcome.rule) == (OutcomeClass.RATE_LIMITED, RULE_IP_BAN)


def test_a_429_is_rate_limited() -> None:
    outcome = classify_bybit_read(http_status=429)
    assert (outcome.outcome_class, outcome.rule) == (OutcomeClass.RATE_LIMITED, RULE_THROTTLED)


@pytest.mark.parametrize(
    ("status", "outcome_class", "rule"),
    [
        (500, OutcomeClass.RETRYABLE_FAILURE, "http:5xx"),
        (503, OutcomeClass.RETRYABLE_FAILURE, "http:5xx"),
        (401, OutcomeClass.AUTH_OR_CLOCK, "http:401"),
        (404, OutcomeClass.INDETERMINATE, "http:unlisted"),
        (200, OutcomeClass.INDETERMINATE, RULE_NO_RET_CODE),
    ],
)
def test_a_status_without_a_code(status: int, outcome_class: OutcomeClass, rule: str) -> None:
    outcome = classify_bybit_read(http_status=status)
    assert (outcome.outcome_class, outcome.rule, outcome.http_status) == (
        outcome_class,
        rule,
        status,
    )


def test_the_captured_unknown_path_answer_is_not_data() -> None:
    header = capture("error_unknown_path_404.json")["header"]
    outcome = classify_bybit_read(http_status=header["http_status"])
    assert outcome.outcome_class is OutcomeClass.INDETERMINATE


@pytest.mark.parametrize(
    "arguments",
    [
        {},
        {"http_status": True},
        {"http_status": "200"},
        {"http_status": 200, "ret_code": False},
        {"http_status": 700},
        {"http_status": 200, "fault_phase": "READ"},
    ],
)
def test_malformed_input_is_indeterminate(arguments: dict[str, Any]) -> None:
    outcome = classify_bybit_read(**arguments)
    assert outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert outcome.rule.startswith("input:")


def test_a_transport_fault_is_classified_by_its_phase() -> None:
    assert classify_bybit_read(fault_phase="CONNECT").outcome_class is (
        OutcomeClass.RETRYABLE_FAILURE
    )
    assert classify_bybit_read(fault_phase="READ").outcome_class is OutcomeClass.INDETERMINATE
