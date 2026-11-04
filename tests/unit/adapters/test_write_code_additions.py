"""Write codes added beside the MV17/MV18 tables after the MV16 fake-venue work (DOC rows cited
in the outcome modules): each is a definite answer, never INDETERMINATE."""

import pytest

from trader.adapters.base.gate_face import LatchKind
from trader.adapters.bybit.outcomes import bybit_write_latch, classify_bybit_write
from trader.adapters.okx.outcomes import classify_okx_write, okx_write_latch
from trader_domain.outcomes import OutcomeClass
from trader_domain.venue_write_binding import WriteOperation


@pytest.mark.parametrize("code", [110009, 110092, 110093])
def test_bybit_conditional_refusals_are_rejected(code: int) -> None:
    body = f'{{"retCode":{code},"retMsg":"x","result":{{}}}}'
    outcome = classify_bybit_write(WriteOperation.ORDER_NEW, 200, body)
    assert outcome.outcome_class is OutcomeClass.REJECTED
    assert outcome.exchange_code == code
    assert bybit_write_latch(outcome) is None


def okx_answer(code: int) -> str:
    return (
        f'{{"code":"1","msg":"","data":[{{"sCode":"{code}","sMsg":"x","ordId":"","clOrdId":""}}]}}'
    )


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        (50036, OutcomeClass.REJECTED),
        (50037, OutcomeClass.REJECTED),
        (51112, OutcomeClass.REJECTED),
        (51134, OutcomeClass.REJECTED),
        (51065, OutcomeClass.STATE_CONFLICT),
    ],
)
def test_okx_definite_refusals_are_not_indeterminate(code: int, expected: OutcomeClass) -> None:
    outcome = classify_okx_write(WriteOperation.ORDER_NEW, 200, okx_answer(code))
    assert outcome.outcome_class is expected
    assert outcome.exchange_code == code
    assert okx_write_latch(outcome) is None


def test_okx_a_key_without_permission_halts_every_later_write() -> None:
    outcome = classify_okx_write(WriteOperation.ORDER_NEW, 200, okx_answer(50120))
    assert outcome.outcome_class is OutcomeClass.AUTH_OR_CLOCK
    latch = okx_write_latch(outcome)
    assert latch is not None
    assert latch.kind is LatchKind.HALT
