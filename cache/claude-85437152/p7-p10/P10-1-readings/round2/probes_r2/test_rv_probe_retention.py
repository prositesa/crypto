"""Reviewer probe (scratch copy only, never committed): LR-7 item 8, 4 h + 1 h retention."""

from decimal import Decimal

from tests.unit.trigger.support.plans import SYMBOL, T0, pred
from tests.unit.trigger.test_plan_eval_inputs import Tape
from trader_domain.plan_eval import LastTrade, Tri
from trader_domain.plan_vocab import PredicateKind, PredicateOp, PredicateUnit, PriceSource


def test_rv_a_late_evaluation_inside_the_hour_of_margin_still_finds_its_4h_reference() -> None:
    """One trade a second for 6.8 h (6 x 4096 trades, so the tape trims). A late event 50 min
    behind the newest asks for a 14,400 s RETURN: its reference (E <= t - 14,400 s) lies 4 h 50 min
    behind the newest, inside the 4 h + 1 h the tape keeps, so the answer is known (TRUE)."""
    tape = Tape()
    count = 6 * 4096
    for i in range(count):
        tape.tape.ingest(LastTrade(i, T0 + i * 1_000, T0 + i * 1_000, SYMBOL, Decimal(1000 + i)))
    newest = T0 + (count - 1) * 1_000
    tape.events.append(LastTrade(count, newest, newest, SYMBOL, Decimal(1000 + count - 1)))
    late = newest - 50 * 60_000
    four_hours = pred(
        PredicateKind.RETURN, PredicateOp.GE, "0", PredicateUnit.BPS,
        source=PriceSource.LAST, window_s=14_400,
    )  # fmt: skip
    assert tape.tick(late).value(four_hours) is Tri.TRUE
