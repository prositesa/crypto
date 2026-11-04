"""DOC Bybit V5 error refusals; no venue request or retry authority.

https://bybit-exchange.github.io/docs/v5/error, checked 2026-11-04.
"""

import json

import pytest

from trader.adapters.bybit.outcomes import bybit_write_latch, classify_bybit_write
from trader_domain.contract_family import ContractVenue
from trader_domain.outcomes import OutcomeClass
from trader_domain.venue_write_binding import WriteOperation


@pytest.mark.parametrize("code", [110009, 110092, 110093])
@pytest.mark.parametrize("operation", [WriteOperation.ORDER_NEW, WriteOperation.ORDER_AMEND])
def test_documented_stop_count_and_wrong_trigger_side_are_definite_refusals(
    code: int, operation: WriteOperation
) -> None:
    body = json.dumps({"retCode": code, "retMsg": "untrusted message DATA"})
    result = classify_bybit_write(operation, 200, body)
    assert result.outcome_class is OutcomeClass.REJECTED
    assert result.rule == "write:rejected_other"
    assert result.exchange_code == code
    assert result.segment is ContractVenue.BYBIT_LINEAR
    assert not result.data_trustworthy
    assert not result.clock_resync_required
    assert not result.read_retry_allowed
    assert bybit_write_latch(result) is None
    assert "untrusted message DATA" not in repr(result)


@pytest.mark.parametrize("code", [110009, 110092, 110093])
@pytest.mark.parametrize(
    ("status", "kind"),
    [
        (403, OutcomeClass.RATE_LIMITED),
        (429, OutcomeClass.RATE_LIMITED),
        (400, OutcomeClass.INDETERMINATE),
        (500, OutcomeClass.INDETERMINATE),
        (503, OutcomeClass.INDETERMINATE),
    ],
)
def test_new_ret_codes_never_override_original_http_uncertainty_or_ban(
    code: int, status: int, kind: OutcomeClass
) -> None:
    result = classify_bybit_write(WriteOperation.ORDER_NEW, status, json.dumps({"retCode": code}))
    assert result.outcome_class is kind
    assert not result.data_trustworthy
    assert not result.read_retry_allowed


@pytest.mark.parametrize(
    ("body", "kind"),
    [
        ('{"retCode":"110092"}', OutcomeClass.INDETERMINATE),
        ('{"retCode":true}', OutcomeClass.INDETERMINATE),
        ('{"retCode":110092,"retCode":0}', OutcomeClass.INDETERMINATE),
        ('{"retCode":119999}', OutcomeClass.INDETERMINATE),
        ('{"retCode":110072}', OutcomeClass.STATE_CONFLICT),
    ],
)
def test_malformed_unknown_and_duplicate_identifier_answers_keep_query_uncertainty(
    body: str, kind: OutcomeClass
) -> None:
    result = classify_bybit_write(WriteOperation.ORDER_NEW, 200, body)
    assert result.outcome_class is kind
    assert not result.read_retry_allowed
    assert bybit_write_latch(result) is None
