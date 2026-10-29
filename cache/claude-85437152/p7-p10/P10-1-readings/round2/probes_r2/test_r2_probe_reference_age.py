"""Round-2 probe (scratch copy only, never committed): R-3, the window reference has no age."""

from tests.unit.trigger.support.plans import T0, pred
from tests.unit.trigger.test_plan_eval_inputs import Tape
from trader_domain.plan_eval import Tri
from trader_domain.plan_vocab import PredicateKind, PredicateOp, PredicateUnit, PriceSource


def test_r2_a_return_on_an_illiquid_stream_reads_a_reference_20_minutes_older_than_t_minus_w() -> None:
    """The newest trade is fresh; the last trade at or before t - 300 s lies 20 min before it.
    R-3 reads it with no age, so the 300 s RETURN is known (TRUE here), never UNKNOWN."""
    t = T0 + 20 * 60_000 + 300_000
    tape = Tape().trade(T0, "2000").trade(t, "2010")
    five_minutes = pred(
        PredicateKind.RETURN, PredicateOp.GE, "0", PredicateUnit.BPS,
        source=PriceSource.LAST, window_s=300,
    )  # fmt: skip
    assert tape.value(five_minutes) is Tri.TRUE
