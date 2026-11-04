"""DOC OKX trading V5 refusals and duplicate-algo uncertainty; no live venue call.

https://www.okx.com/docs-v5/en/ error tables and Transaction Timeouts, 2026-11-04.
"""

import json

import pytest

from trader.adapters.base.gate_face import Latch, LatchKind
from trader.adapters.okx.outcomes import classify_okx_write, okx_write_latch
from trader_domain.contract_family import ContractVenue
from trader_domain.outcomes import OutcomeClass
from trader_domain.venue_write_binding import WriteOperation


def refusal(code: int, *, item: bool) -> str:
    if item:
        return json.dumps({"code": "1", "msg": "DATA", "data": [{"sCode": str(code)}]})
    return json.dumps({"code": str(code), "msg": "untrusted message DATA"})


@pytest.mark.parametrize("code", [50036, 50037, 51112, 51134])
@pytest.mark.parametrize("item", [False, True])
@pytest.mark.parametrize("operation", [WriteOperation.ORDER_NEW, WriteOperation.ALGO_NEW])
def test_documented_expired_requests_and_close_constraints_are_definite_refusals(
    code: int, item: bool, operation: WriteOperation
) -> None:
    result = classify_okx_write(operation, 200, refusal(code, item=item))
    assert result.outcome_class is OutcomeClass.REJECTED
    assert result.rule == "write:rejected_other"
    assert result.exchange_code == code
    assert result.segment is ContractVenue.OKX_SWAP
    assert not result.data_trustworthy
    assert not result.clock_resync_required
    assert not result.read_retry_allowed
    assert okx_write_latch(result) is None
    assert "untrusted message DATA" not in repr(result)


@pytest.mark.parametrize("item", [False, True])
def test_missing_function_permission_halts_instead_of_polling_or_resending(item: bool) -> None:
    result = classify_okx_write(WriteOperation.ORDER_NEW, 200, refusal(50120, item=item))
    assert result.outcome_class is OutcomeClass.AUTH_OR_CLOCK
    assert result.rule == "write:auth_clock"
    assert result.exchange_code == 50120
    assert okx_write_latch(result) == Latch(LatchKind.HALT, None)
    assert not result.clock_resync_required
    assert not result.read_retry_allowed


@pytest.mark.parametrize("item", [False, True])
def test_duplicate_algo_identifier_requires_reconciliation_and_never_certain_nonexecution(
    item: bool,
) -> None:
    result = classify_okx_write(WriteOperation.ALGO_NEW, 200, refusal(51065, item=item))
    assert result.outcome_class is OutcomeClass.STATE_CONFLICT
    assert result.rule == "write:state_conflict"
    assert result.exchange_code == 51065
    assert not result.data_trustworthy
    assert not result.read_retry_allowed
    assert okx_write_latch(result) is None


@pytest.mark.parametrize("code", [50120, 50036, 51065])
@pytest.mark.parametrize(
    ("status", "kind"),
    [
        (429, OutcomeClass.RATE_LIMITED),
        (500, OutcomeClass.INDETERMINATE),
        (503, OutcomeClass.INDETERMINATE),
    ],
)
def test_new_codes_never_upgrade_server_or_rate_answers(
    code: int, status: int, kind: OutcomeClass
) -> None:
    result = classify_okx_write(WriteOperation.ALGO_NEW, status, refusal(code, item=False))
    assert result.outcome_class is kind
    assert not result.data_trustworthy
    assert not result.read_retry_allowed
    assert okx_write_latch(result) is None


@pytest.mark.parametrize(
    "body",
    [
        '{"code":"0","data":[{"sCode":"51065"}]}',
        '{"code":"1","data":[{"sCode":"50037"},{"sCode":"0"}]}',
        '{"code":"1","data":[{"sCode":"50120"},{}]}',
        '{"code":50120}',
        '{"code":"50120","code":"0"}',
        '{"code":"59999"}',
        '{"code":"1","data":[{"sCode":51065}]}',
    ],
)
def test_malformed_mixed_success_and_unknown_answers_never_become_certain(body: str) -> None:
    result = classify_okx_write(WriteOperation.ALGO_NEW, 200, body)
    assert result.outcome_class is OutcomeClass.INDETERMINATE
    assert not result.read_retry_allowed
    assert okx_write_latch(result) is None
