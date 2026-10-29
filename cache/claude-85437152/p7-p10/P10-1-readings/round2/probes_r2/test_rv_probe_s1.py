"""Reviewer probe (scratch copy only, never committed): LR-7 item 3, S1 needs a ref."""

import pytest

from tests.unit.trigger.support.plans import pred
from trader_domain.plan_vocab import (
    Block,
    FaultCode,
    PredicateKind,
    PredicateOp,
    PredicateUnit,
    validate_predicate,
)


@pytest.mark.parametrize("block", [Block.ARM, Block.ALL, Block.INVALIDATION])
@pytest.mark.parametrize("value", ["1", "0"])
def test_rv_btc_shock_without_a_ref_is_refused_in_every_block(block: Block, value: str) -> None:
    """A ref-less S1 would read only the DOWN latch (_token_holds), so an INVALIDATION 'BTC
    shock' would not kill on SHOCK_UP: S1 must name SHOCK_UP or SHOCK_DOWN (OPE-6 item 3)."""
    shock = pred(PredicateKind.BTC_SHOCK, PredicateOp.IS, value, PredicateUnit.STATE)
    faults = validate_predicate(shock, block, "p")
    assert {fault.code for fault in faults} == {FaultCode.REF_REQUIRED}
