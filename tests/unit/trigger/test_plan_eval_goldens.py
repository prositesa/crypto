"""Goldens and named sequences of the trigger evaluator (plan 6.6 tests, task OP6 lane E).

Expected decisions come from the Fraction oracle only (plan L10): ``data/goldens.json`` is its
output (rebuilt and compared byte for byte below), and every named case here runs the oracle and
the product on the same stream and asks both for the expected decisions. During every replay the
host clock (``SystemClock``) raises (L10).

* G-T01 on CAPTURED BTCUSDT (FX-1): PRICE_CROSS with VOLUME_RATIO fires once; the volume condition
  flips at the 18:53 bar's close, so one plan fires before it and the other only after it.
* G-T02..G-T08, G-T09 (a calm 20,000-event window with 50 plans gives exactly the oracle's 23
  fires) and the FX-3 pump shapes (step, ramp, spike-and-revert cold and hot, thin book, wide
  book, BTC shock, a step inside the warm-up).
* T-SEQ-05 (a backward clock step after expiry), T-SEQ-06 (an unknown clock offset), T-SEQ-07
  (invalidation beats entry on one event), T-SEQ-09 (an OFF cell, stamped), T-SEQ-11 is in
  test_plan_vocab.py.
* The product's fail-closed decisions where the oracle is lenient: a missing cost, a missing
  timeframe or liquidity verdict, a stale bar series.
G-T10 (the Phase 3 weekend.json.gz through the real Replay) needs the core's TriggerEngine wiring
(task OP11) and is not part of lane E.

OP6-R part 1 (PLAN amendment LR-7 items 1 and 4 with LR-10), each on both evaluators: the C5
coverage end (an INVALIDATION on C5 past it SUSPENDs), a V5 DEPTH lower bound in an INVALIDATION
(LE suspends when the bound is at or below the level and lets the plan live above it; an exact
DEPTH is a level) and the pre-activation probe (an observation at or before the activation that
arrives after the first evaluation moves the side and is never a cross).

OP6-R part 2b (PLAN amendment LR-5 and LR-7 item 4 (a)), each on both evaluators: the named
golden of an illiquid symbol whose crossing trade comes 10 s after the one before it (FIRE with
0, 1 or 5 clock ticks and the S1/S2 republish in the silence; MISSED_GAP and no FIRE with a gap
in it), a side older than LAST's max age at activation is a known FALSE (R-1 reversed), and V7
read between BPS and FRACTION through 10,000 (no other kind, no other unit; the lower-bound rule
on the converted value).
"""

import json
import os
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import replace
from decimal import Decimal
from functools import cache
from typing import Final

import pytest

from tests.conftest import PROJECT_ROOT
from tests.unit.trigger.oracles import fraction_eval as oracle
from tests.unit.trigger.support.bridge import (
    BothRuns,
    World,
    context_for,
    kinds_of,
    paired,
    product_event,
    product_run,
    run_both,
)
from tests.unit.trigger.support.events import Stream
from tests.unit.trigger.support.goldens import (
    FX3_WORLD,
    GOLDENS_PATH,
    calm_plans,
    calm_stream,
    goldens_text,
    gt01_plans,
    gt01_stream,
)
from tests.unit.trigger.support.plans import SYMBOL, T0, ocross, oplan
from tests.unit.trigger.support.streams import EPOCH, SHAPES, expand, reference_plans
from trader_domain import clock, plan_eval
from trader_domain.plan_eval import (
    CostFacts,
    Decision,
    DecisionKind,
    PlanContext,
    TriggerParams,
    decisions_digest,
    run_plans,
)
from trader_domain.plan_vocab import PredicateKind

U: Final = T0 + 10_000
"""The short plans' valid_until (the oracle self-test's U)."""
GT01_CLOSE_E: Final = 1_792_090_440_124
"""The E of the captured close of the 18:53 BTCUSDT bar."""


@pytest.fixture(autouse=True)
def _host_clock_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: object, **_kwargs: object) -> int:
        raise AssertionError("a golden replay read the host clock")

    for name in ("now_utc_ns", "now_utc", "monotonic_ns"):
        monkeypatch.setattr(clock.SystemClock, name, refuse)


@cache
def goldens() -> dict[str, object]:
    loaded: dict[str, object] = json.loads(GOLDENS_PATH.read_text(encoding="utf-8"))
    return loaded


def stored(*path: str) -> object:
    node: object = goldens()
    for key in path:
        assert isinstance(node, dict)
        node = node[key]
    return node


def check(
    plans: Sequence[oracle.Plan],
    events: Sequence[oracle.Event],
    expected: dict[str, list[str]],
    world: World = World(),  # noqa: B008 - a frozen value
) -> BothRuns:
    """Both evaluators give the same rows, and each named plan the expected decisions."""
    both = run_both(plans, events, world)
    assert both.product_rows == both.oracle_rows
    assert both.product_hash == both.oracle_hash
    ids = {plan.plan_id: paired(plan)[0].plan_id for plan in plans}
    for name, kinds in expected.items():
        assert kinds_of(both.product_rows, ids[name]) == kinds, name
    return both


# --- the oracle's own output ---------------------------------------------------------------------


def test_the_goldens_file_is_the_oracles_output_byte_for_byte() -> None:
    assert GOLDENS_PATH.read_text(encoding="utf-8") == goldens_text()


# --- G-T01 on captured BTCUSDT -------------------------------------------------------------------


def test_g_t01_price_cross_with_volume_ratio_on_captured_btc_fires_once() -> None:
    events = gt01_stream()
    low, high = gt01_plans()
    decisions = product_run([low, high], events, World())
    rows = [decision.row() for decision in decisions]
    assert rows == stored("gt01", "decisions")
    assert decisions_digest(decisions) == stored("gt01", "decision_hash")
    fired = {row[1]: events[int(str(row[0])) - 1] for row in rows}
    assert {pid: event.E - GT01_CLOSE_E for pid, event in fired.items()} == {
        high.plan_id: -12_372,
        low.plan_id: 1_567,
    }
    assert {event.p for event in fired.values()} == {"82332.10"}


def test_g_t01_the_cross_after_the_close_does_not_fire_a_plan_twice() -> None:
    """VR_GE fired before the close; its level is crossed again at +1567 ms: max_entries 1."""
    events = gt01_stream()
    _, high = gt01_plans()
    both = check([high], events, {high.plan_id: ["FIRE"]})
    assert len(both.product_rows) == 1


# --- FX-3 pump shapes and G-T09 ------------------------------------------------------------------


def _fx3_kind(rows: list[list[object]], plan_id: str) -> tuple[str, int | None]:
    mine = [row for row in rows if row[1] == plan_id and row[2] in {"FIRE", "SKIP"}]
    if not mine:
        return "NONE", None
    row = mine[0]
    kind = "FIRE" if row[2] == "FIRE" else f"SKIP:{row[3]}"
    return kind, int(str(row[0]))


@pytest.mark.parametrize("name", list(SHAPES))
def test_fx3_pump_shapes_give_the_oracles_decisions_and_the_hand_written_class(name: str) -> None:
    shape = SHAPES[name]
    events = expand(shape)
    plans = [paired(plan)[0] for plan in reference_plans()]
    decisions = product_run(plans, events, FX3_WORLD)
    rows = [decision.row() for decision in decisions]
    assert rows == stored("fx3", "shapes", name, "decisions")
    assert decisions_digest(decisions) == stored("fx3", "shapes", name, "decision_hash")
    names = stored("fx3", "plans")
    assert isinstance(names, dict)
    for plan_id, plan_name in names.items():
        want, low, high = shape.expect[plan_name]
        got, seq = _fx3_kind(rows, plan_id)
        if want in {"LATE", "NO_FIRE"}:
            assert got == "NONE", (plan_name, got)
        else:
            assert seq is not None
            assert low is not None
            assert high is not None
            assert got == want, plan_name
            assert low <= events[seq - 1].E - EPOCH <= high


def test_fx3_the_order_of_the_plans_given_never_changes_the_decisions() -> None:
    events = expand(SHAPES["BTC_SHOCK"])
    plans = [paired(plan)[0] for plan in reference_plans()]
    forward = product_run(plans, events, FX3_WORLD)
    backward = product_run(plans[::-1], events, FX3_WORLD)
    assert forward == backward
    assert len({d.seq for d in forward}) == 1
    assert [d.plan_id for d in forward] == sorted(d.plan_id for d in forward)


def test_g_t09_a_calm_window_of_20k_events_and_50_plans_gives_exactly_the_oracles_fires() -> None:
    decisions = product_run(calm_plans(), calm_stream(), World())
    assert decisions_digest(decisions) == stored("gt09", "decision_hash")
    assert sum(1 for d in decisions if d.kind is DecisionKind.FIRE) == stored("gt09", "fires") == 23
    assert len(decisions) == stored("gt09", "decisions")


_DIGEST_CODE: Final = """
from tests.unit.trigger.support.bridge import product_run, World
from tests.unit.trigger.support.goldens import FX3_WORLD, calm_plans, calm_stream
from tests.unit.trigger.support.bridge import paired
from tests.unit.trigger.support.streams import SHAPES, expand, reference_plans
from trader_domain.plan_eval import decisions_digest
plans = [paired(p)[0] for p in reference_plans()]
print(decisions_digest(product_run(plans, expand(SHAPES["STEP"]), FX3_WORLD)))
print(decisions_digest(product_run(calm_plans(), calm_stream(), World())))
"""


@pytest.mark.parametrize("seed", ["0", "4242"])
def test_the_pinned_digests_hold_under_other_hash_seeds(seed: str) -> None:
    """Plan L7: the same digests in fresh interpreters with PYTHONHASHSEED 0 and 4242."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("PYTHON")}
    env["PYTHONHASHSEED"] = seed
    env["PYTHONPATH"] = os.pathsep.join([str(PROJECT_ROOT / "src"), str(PROJECT_ROOT)])
    done = subprocess.run(
        [sys.executable, "-s", "-B", "-c", _DIGEST_CODE],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=PROJECT_ROOT,
        env=env,
        check=True,
        timeout=300,
    )
    step = stored("fx3", "shapes", "STEP", "decision_hash")
    assert done.stdout.split() == [step, stored("gt09", "decision_hash")]


# --- the self-test's named cases, both evaluators ------------------------------------------------


def _bars_then_trades(volume: str) -> Stream:
    s = Stream().guards(e=T0 - 1)
    for i in range(70):
        s.bar(T0 + (i - 70) * 60_000, "1000")
    s.bar(T0, volume)
    for e, p in (
        (60_500, "2005"),
        (61_000, "2009"),
        (62_000, "2011"),
        (63_000, "2008"),
        (64_000, "2012"),
    ):
        s.trade(T0 + e, p)
    return s


def test_g_t01_synthetic_volume_ratio_5_fires_once_and_2_never() -> None:
    plan = oplan(
        "g01",
        (ocross("2010"), oracle.Pred("VOLUME_RATIO", "GE", "3", "RATIO", tf="1m", window_s=60)),
        activated=T0 + 60_000,
    )
    stream = _bars_then_trades("5000")
    both = check([plan], stream.events, {"g01": ["FIRE"]})
    assert both.product_rows[0][0] == stream.events[-3].seq
    check([plan], _bars_then_trades("2000").events, {"g01": []})


def test_a_plan_activated_while_true_waits_for_false_first() -> None:
    level = oracle.Pred("PRICE_LEVEL", "GE", "2010", "PRICE", source="LAST")
    ret = oracle.Pred("RETURN", "GE", "0", "BPS", source="LAST", window_s=1)
    plan = oplan("lvl", (level, ret), activated=T0 + 60_000)
    s = Stream().guards()
    for e, p in ((60_000, "2011"), (61_000, "2012"), (62_000, "2009"), (63_000, "2013")):
        s.trade(T0 + e, p)
    both = check([plan], s.events, {"lvl": ["FIRE"]})
    assert both.product_rows[0][0] == s.seq


def test_g_t02_a_btc_shock_skips_an_alt_entry_while_a_reduce_passes() -> None:
    entry = oplan("g02e", (ocross("2010"),), activated=T0 + 1)
    reduce_ = oplan("g02r", (ocross("2010"),), activated=T0 + 1, action="REDUCE")
    s = Stream().guards(btc="SHOCK_DOWN").trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2011")
    check([entry, reduce_], s.events, {"g02e": ["SKIP:G6_BTC_SHOCK"], "g02r": ["FIRE"]})


def test_g6_shock_up_vetoes_a_short_and_an_unknown_btc_state_skips() -> None:
    short = oplan("short", (ocross("2010", "CROSS_DOWN"),), side="SHORT", activated=T0 + 1)
    s = Stream().guards(btc="SHOCK_UP").trade(T0 + 1_000, "2020").trade(T0 + 2_000, "2005")
    check([short], s.events, {"short": ["SKIP:G6_BTC_SHOCK"]})
    s = Stream().guards(btc="SHOCK_UP").trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2011")
    check([oplan("long", (ocross("2010"),), activated=T0 + 1)], s.events, {"long": ["FIRE"]})
    s = Stream().guards().state(T0, "BTC_STATE", "NORMAL")
    s.events = [e for e in s.events if e.name != "BTC_STATE"]
    s.trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2011")
    check(
        [oplan("blind", (ocross("2010"),), activated=T0 + 1)],
        s.events,
        {"blind": ["SKIP:G6_BTC_UNKNOWN"]},
    )
    s = Stream().guards(("BTCUSDT",), btc="SHOCK_DOWN")
    s.trade(T0 + 1_000, "90000", symbol="BTCUSDT").trade(T0 + 2_000, "90100", symbol="BTCUSDT")
    btc = oplan("btc", (ocross("90050"),), symbol="BTCUSDT", activated=T0 + 1)
    check([btc], s.events, {"btc": ["FIRE"]})


def _short_plan(name: str) -> oracle.Plan:
    return oplan(name, (ocross("2010"),), activated=T0 + 1, until=U)


def test_g_t03_a_late_arrival_expires_the_plan_and_never_fires() -> None:
    s = Stream().guards().trade(T0 + 1_000, "2000").trade(U - 1, "2011", rx=U + 200)
    check([_short_plan("g03")], s.events, {"g03": ["EXPIRE"]})


def test_g_t04_clock_skew_with_e_exactly_at_valid_until_expires() -> None:
    s = Stream().guards().trade(T0 + 1_000, "2000").trade(U, "2011", rx=U - 50)
    check([_short_plan("g04")], s.events, {"g04": ["EXPIRE"]})


def test_valid_until_is_exclusive_and_the_fire_margin_turns_the_edge_into_a_skip() -> None:
    s = Stream().guards().trade(T0 + 1_000, "2000").trade(U - 1, "2011", rx=U - 1)
    check([_short_plan("g04b")], s.events, {"g04b": ["FIRE"]}, World(fire_margin_ms=0))
    check([_short_plan("g04m")], s.events, {"g04m": ["SKIP:G4_MARGIN"]}, World(fire_margin_ms=5))


@pytest.mark.parametrize(
    ("e", "rx", "expected"),
    [
        (U - 600, U - 501, ["FIRE"]),
        (U - 600, U - 500, ["SKIP:G4_MARGIN"]),
        (U - 700, U - 200, ["SKIP:G4_MARGIN"]),
        (U - 500, U - 600, ["SKIP:G4_MARGIN"]),
    ],
    ids=[
        "receipt 1 ms inside",
        "receipt at the margin",
        "receipt late, E early",
        "E at the margin",
    ],
)
def test_g4_judges_max_e_receipt_against_the_default_500_ms_margin(
    e: int, rx: int, expected: list[str]
) -> None:
    """plans.fire_margin_ms (500 by default) is the evaluator's, never the plan's; the bound
    is exclusive and both clocks count."""
    assert TriggerParams().fire_margin_ms == World().fire_margin_ms == 500
    s = Stream().guards().trade(T0 + 1_000, "2000").trade(e, "2011", rx=rx)
    check([_short_plan("g4")], s.events, {"g4": expected})


def test_t_seq_05_a_backward_clock_step_after_expiry_keeps_the_plan_expired() -> None:
    s = Stream().guards().trade(T0 + 1_000, "2000").trade(U + 1, "2000")
    s.trade(U - 500, "2000", rx=U - 400).trade(U - 300, "2011", rx=U - 200)
    check([_short_plan("s05")], s.events, {"s05": ["EXPIRE"]})


def test_t_seq_05_a_late_event_after_expiry_never_revives_a_level_trigger() -> None:
    """M10-04: after EXPIRE, a late trade (E before valid_until) makes the level and the return
    TRUE; an expired plan must stay expired, so nothing fires."""
    level = oracle.Pred("PRICE_LEVEL", "GE", "2011", "PRICE", source="LAST")
    ret = oracle.Pred("RETURN", "GE", "0", "BPS", source="LAST", window_s=1)
    plan = oplan("s05b", (ret, level), activated=T0 + 1, until=U)
    s = Stream().guards().trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2000")
    s.trade(U + 1, "2000").trade(U - 300, "2011", rx=U - 250)
    check([plan], s.events, {"s05b": ["EXPIRE"]})


def test_t_seq_06_an_unknown_clock_offset_gives_skip() -> None:
    s = Stream().guards().trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2011", rx=None)
    check([_short_plan("s06")], s.events, {"s06": ["SKIP:CLOCK_UNKNOWN"]})


def test_t_seq_07_invalidation_beats_entry_on_the_same_event_and_unknown_suspends() -> None:
    inv = (oracle.Pred("PRICE_LEVEL", "GE", "2011", "PRICE", source="LAST"),)
    plan = oplan("s07", (ocross("2010"),), inv=inv, activated=T0 + 1)
    s = Stream().guards().trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2012")
    check([plan], s.events, {"s07": ["INVALIDATE"]})
    unknown = replace(plan, plan_id="s07u", inv=(oracle.Pred("FUNDING", "GE", "10", "BPS"),))
    both = check([unknown], s.events, {"s07u": ["SUSPEND", "SUSPEND"]})
    assert "FIRE" not in kinds_of(both.product_rows)


def test_t_seq_09_an_off_cell_gives_no_intent_stamped_with_rv_and_adapt_set() -> None:
    s = Stream().guards().guard(T0, "CELL", "OFF", symbol="lin_test")
    s.trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2011")
    plan = oplan("s09", (ocross("2010"),), activated=T0 + 1, rv="rv_X1", adapt_set_id="as_Y2")
    both = check([plan], s.events, {"s09": ["SKIP:G5_CELL_OFF"]})
    assert both.product_rows[0][4:] == ["rv_X1", "as_Y2"]


@pytest.mark.parametrize(
    ("at", "next_funding", "fires"),
    [
        (T0 + 1_200_000 - 300_000, T0 + 1_200_000, True),
        (T0 + 1_200_000 - 301_000, T0 + 1_200_000, False),
        (T0 + 1_201_000, T0 + 1_200_000 + 28_800_000, False),
    ],
    ids=["at T-300 s inclusive", "at T-301 s", "after the funding time"],
)
def test_g_t05_funding_and_time_to_funding_across_a_funding_time(
    at: int, next_funding: int, fires: bool
) -> None:
    trig = (
        ocross("2000", "CROSS_DOWN", "MARK"),
        oracle.Pred("FUNDING", "GE", "1", "BPS"),
        oracle.Pred("TIME_TO_FUNDING", "LE", "300", "SECONDS"),
    )
    plan = oplan("g05", trig, side="SHORT", until=T0 + 3_600_000)
    s = Stream().guards().btc(at - 2_500)
    s.mark(at - 2_000, "2001", r="0.00012", t=next_funding)
    s.mark(at, "1999", r="0.00012", t=next_funding)
    check([plan], s.events, {"g05": ["FIRE"] if fires else []})


HOUR: Final = T0 - T0 % 3_600_000 + 3_600_000


@pytest.mark.parametrize(
    ("offset", "fires"),
    [(50 * 60_000, True), (58 * 60_000 + 59_999, True), (59 * 60_000, False)],
    ids=["start inclusive", "inside", "end exclusive"],
)
def test_g_t06_a_time_window_with_start_inclusive_and_end_exclusive(
    offset: int, fires: bool
) -> None:
    trig = (
        oracle.Pred("RETURN", "GE", "0", "BPS", source="LAST", window_s=1),
        oracle.Pred("MINUTE_OF_HOUR", "GE", "50", "RATIO"),
        oracle.Pred("MINUTE_OF_HOUR", "LE", "58", "RATIO"),
    )
    plan = oplan("g06", trig, activated=HOUR, until=HOUR + 3_600_000)
    s = Stream().guards(e=HOUR).btc(HOUR + offset - 2_500)
    for delta, p in ((-2_000, "2000"), (-1_500, "1999"), (-1_000, "1999"), (0, "2001")):
        s.trade(HOUR + offset + delta, p)
    check([plan], s.events, {"g06": ["FIRE"] if fires else []})


@pytest.mark.parametrize(("end", "fires"), [(T0 + 5_000, True), (T0 + 5_001, False)])
def test_c5_event_window_end_is_exclusive(end: int, fires: bool) -> None:
    plan = oplan("g06e", (ocross("2010"), oracle.Pred("EVENT_WINDOW", "IS", "0", "STATE")))
    s = Stream().guards().trade(T0 + 1_000, "2000").trade(T0 + 5_000, "2011")
    world = World(event_windows=((T0, end),), covered_until_ms=T0 + 3_600_000)
    check([plan], s.events, {"g06e": ["FIRE"] if fires else []}, world)


@pytest.mark.parametrize(
    ("covered", "fires"),
    [(T0 + 3_600_000, True), (T0 + 5_001, True), (T0 + 5_000, False), (None, False)],
    ids=["an hour ahead", "one ms ahead", "ends at the cross", "no coverage"],
)
def test_c5_outside_fires_only_inside_the_calendars_coverage(
    covered: int | None, fires: bool
) -> None:
    """LR-10 item 7: an empty calendar IS outside every window while it is covered; at the
    coverage end, and with no coverage at all, the TRIGGER is UNKNOWN and never fires."""
    plan = oplan("c5cov", (ocross("2010"), oracle.Pred("EVENT_WINDOW", "IS", "0", "STATE")))
    s = Stream().guards().trade(T0 + 1_000, "2000").trade(T0 + 5_000, "2011")
    world = World(event_windows=(), covered_until_ms=covered)
    check([plan], s.events, {"c5cov": ["FIRE"] if fires else []}, world)


def test_an_invalidation_on_c5_past_the_coverage_suspends() -> None:
    """LR-10 item 7: C5 IS 1 in an INVALIDATION is FALSE inside the coverage (the plan lives and
    fires) and UNKNOWN from its end on (SUSPEND at every evaluation, no fire)."""
    inside = oracle.Pred("EVENT_WINDOW", "IS", "1", "STATE")
    plan = oplan("c5inv", (ocross("2010"),), inv=(inside,), activated=T0 + 500)
    s = Stream().guards().trade(T0 + 1_000, "2000").trade(T0 + 5_000, "2011")
    covered = World(event_windows=(), covered_until_ms=T0 + 5_001)
    check([plan], s.events, {"c5inv": ["FIRE"]}, covered)
    past = World(event_windows=(), covered_until_ms=T0 + 5_000)
    check([plan], s.events, {"c5inv": ["SUSPEND"]}, past)
    check([plan], s.events, {"c5inv": ["SUSPEND", "SUSPEND"]}, World())
    window = World(event_windows=((T0 + 4_000, T0 + 6_000),), covered_until_ms=T0 + 3_600_000)
    check([plan], s.events, {"c5inv": ["INVALIDATE"]}, window)


@pytest.mark.parametrize(
    ("op", "bound", "exact", "expected"),
    [
        ("LE", "399999", False, ["SUSPEND", "SUSPEND"]),
        ("LE", "400000", False, ["SUSPEND", "SUSPEND"]),
        ("LE", "400001", False, ["FIRE"]),
        ("GE", "399999", False, ["SUSPEND", "SUSPEND"]),
        ("GE", "400000", False, ["INVALIDATE"]),
        ("LE", "399999", True, ["INVALIDATE"]),
        ("LE", "400000", True, ["INVALIDATE"]),
        ("LE", "400001", True, ["FIRE"]),
        ("GE", "399999", True, ["FIRE"]),
        ("GE", "400000", True, ["INVALIDATE"]),
    ],
)
def test_a_depth_invalidation_follows_the_lower_bound_rule_unless_the_depth_is_exact(
    op: str, bound: str, exact: bool, expected: list[str]
) -> None:
    """LR-10 item 5 (a) and (c): a non-exact V5 INVALIDATION LE x suspends when b <= x (the true
    depth may be anything from b up) and lets the plan live when b > x; GE x kills when b >= x
    and suspends below. An exact V5 is a level: TRUE kills, FALSE lets the plan live."""
    depth = oracle.Pred("DEPTH", op, "400000", "USD")
    plan = oplan("lb", (ocross("2010"),), inv=(depth,), activated=T0 + 600)
    s = Stream().guards().fact(T0 + 500, "DEPTH", bound, exact=exact)
    s.trade(T0 + 1_000, "2000").trade(T0 + 1_200, "2011")
    check([plan], s.events, {"lb": expected})


def test_a_liq_flow_below_its_level_in_the_trigger_never_fires() -> None:
    """LR-10 item 5 (a): V6 GE x is UNKNOWN below the level (never a FALSE the edge could start
    from) and TRUE from it up, so the plan fires only on a cross with the sample at the level."""
    flow = oracle.Pred("LIQ_FLOW", "GE", "1000000", "USD")
    plan = oplan("v6", (ocross("2010"), flow), activated=T0 + 600)
    for sample, expected in (("400000", []), ("999999", []), ("1000000", ["FIRE"])):
        s = Stream().guards().fact(T0 + 500, "LIQ_FLOW", sample)
        s.trade(T0 + 1_000, "2000").trade(T0 + 1_200, "2011")
        check([plan], s.events, {"v6": expected})


def _pre_activation_probe() -> Stream:
    """LR-10 item 6 (b): activation at T0 + 1 s; a trade at T0 + 0.5 s (2000, below the level);
    a tick at T0 + 1.5 s (the first evaluation); a trade with E = T0 + 0.9 s at 2011 that
    arrives only now; a trade at T0 + 2 s at 2012."""
    s = Stream().guards().trade(T0 + 500, "2000").tick(T0 + 1_500)
    return s.trade(T0 + 900, "2011").trade(T0 + 2_000, "2012")


def test_golden_pre_activation_probe_an_observation_before_activation_is_never_a_cross() -> None:
    """The price was already beyond 2010 at the activation (the T0 + 0.9 s trade), only the
    evaluator learnt it late: nothing crossed after the activation, so CROSS_UP 2010 never
    FIREs. The late observation still moved the side: the next real cross fires."""
    plan = oplan("probe", (ocross("2010"),), activated=T0 + 1_000)
    probe = _pre_activation_probe()
    both = check([plan], probe.events, {"probe": []})
    assert both.oracle_rows == []
    assert both.product_rows == []
    probe.trade(T0 + 3_000, "2005").trade(T0 + 4_000, "2012")
    later = check([plan], probe.events, {"probe": ["FIRE"]})
    assert later.product_rows[0][0] == probe.events[-1].seq


def test_the_pre_activation_probes_late_trade_sets_the_side_without_a_cross_down_either() -> None:
    """The mirror: CROSS_DOWN 2010 with the side above at activation as first known (2011), a
    late pre-activation trade below it (2000), then trades below: nothing crossed after the
    activation."""
    plan = oplan("probed", (ocross("2010", "CROSS_DOWN"),), side="SHORT", activated=T0 + 1_000)
    s = Stream().guards().trade(T0 + 500, "2011").tick(T0 + 1_500)
    s.trade(T0 + 900, "2000").trade(T0 + 2_000, "1999")
    check([plan], s.events, {"probed": []})
    s.trade(T0 + 3_000, "2015").trade(T0 + 4_000, "2001")
    check([plan], s.events, {"probed": ["FIRE"]})


@pytest.mark.parametrize(
    ("bid", "strict", "fires"),
    [("2009", False, False), ("2009", True, True), ("2008", True, False)],
    ids=["not strict", "strict 4.98 bps", "strict 9.96 bps"],
)
def test_g_t07_spread_on_a_thin_pair_needs_the_strict_top(
    bid: str, strict: bool, fires: bool
) -> None:
    plan = oplan("g07", (ocross("2010"), oracle.Pred("SPREAD", "LE", "5", "BPS")))
    s = Stream().guards().book(T0 + 900, bid, "2010", strict=strict)
    s.trade(T0 + 1_000, "2000").trade(T0 + 1_200, "2011")
    check([plan], s.events, {"g07": ["FIRE"] if fires else []})


def test_g_t08_a_gap_then_reconnect_gives_missed_gap_and_a_later_real_cross_fires() -> None:
    plan = oplan("g08", (ocross("2010"),), activated=T0 + 1)
    s = Stream().guards().trade(T0 + 1_000, "2000").gap(T0 + 1_500, "LAST")
    s.trade(T0 + 5_000, "2015").trade(T0 + 6_000, "2016")
    check([plan], s.events, {"g08": ["MISSED_GAP:PRICE_CROSS#a0"]})
    s.trade(T0 + 7_000, "2005").trade(T0 + 8_000, "2012")
    check([plan], s.events, {"g08": ["MISSED_GAP:PRICE_CROSS#a0", "FIRE"]})
    same_side = Stream().guards().trade(T0 + 1_000, "2000").gap(T0 + 1_500, "LAST")
    same_side.trade(T0 + 5_000, "2005").trade(T0 + 6_000, "2012")
    check([plan], same_side.events, {"g08": ["FIRE"]})


def test_m10_10_a_first_observation_off_an_unknown_side_is_never_a_cross() -> None:
    """The side at activation is unknown (the last trade sat on the level): the first trade above
    sets the side and is no cross, though the other condition turns TRUE on the same trade."""
    level = oracle.Pred("PRICE_LEVEL", "GE", "2011", "PRICE", source="LAST")
    plan = oplan("unk", (ocross("2010"), level))
    s = Stream().guards(e=T0 - 10).trade(T0 - 5, "2010").trade(T0 + 1_000, "2010")
    s.trade(T0 + 2_000, "2011")
    check([plan], s.events, {"unk": []})
    s.trade(T0 + 3_000, "2009").trade(T0 + 4_000, "2012")
    check([plan], s.events, {"unk": ["FIRE"]})


def test_p3_return_in_sigma_units() -> None:
    """z = ln(P/P_ref) / (0.001 x sqrt(5/60)): 2001.7/2000 is z 2.94, 2001.8/2000 is z 3.11."""
    plan = oplan("z1", (oracle.Pred("RETURN", "GE", "3", "SIGMA", source="LAST", window_s=5),))
    s = Stream().guards().fact(T0, "SIGMA_60", "0.001")
    for e, p in ((1_000, "2000"), (2_000, "2000"), (7_000, "2001.7"), (7_500, "2001.8")):
        s.trade(T0 + e, p)
    both = check([plan], s.events, {"z1": ["FIRE"]})
    assert both.product_rows[0][0] == s.seq


ARM_ID: Final = "arm_" + "7" * 26


def _armed_plan(name: str = "tp7") -> oracle.Plan:
    return oplan(
        name,
        (ocross("2010"),),
        activated=T0 + 1,
        origin="RULE",
        authority="ARMING",
        lineage="lin_pump",
    )


def test_no_arming_gives_skip_and_a_covering_arming_gives_fire() -> None:
    s = Stream().guards(lineage="lin_pump").trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2011")
    catalogue = frozenset({"lin_pump"})
    check([_armed_plan()], s.events, {"tp7": ["SKIP:G9_NOT_ARMED"]}, World(catalogue=catalogue))
    sheet = oracle.Sheet(
        ARM_ID, T0, (oracle.Entry("lin_pump", "GLOBAL", "ALL", size_factor="0.5"),)
    )
    both = check([_armed_plan()], s.events, {"tp7": ["FIRE"]}, World((sheet,), catalogue))
    authority = both.product[0].authority
    assert authority is not None
    assert (authority.arm_id, authority.size_factor) == (ARM_ID, Decimal("0.5"))
    assert authority.valid_until_ms == T0 + 3_600_000


def test_an_arming_that_lapses_before_the_receipt_gives_skip() -> None:
    sheet = oracle.Sheet(ARM_ID, T0, (oracle.Entry("lin_pump", "GLOBAL", "ALL", valid_minutes=5),))
    lapse = T0 + 5 * 60_000
    world = World((sheet,), frozenset({"lin_pump"}))
    for rx, expected in ((lapse + 5, "SKIP:G9_ARMING_EXPIRED"), (lapse, "SKIP:G9_ARMING_EXPIRED")):
        s = Stream().guards(lineage="lin_pump").trade(T0 + 1_000, "2000")
        s.trade(lapse - 1_500, "2000").btc(lapse - 1_000).trade(lapse - 10, "2011", rx=rx)
        check([_armed_plan()], s.events, {"tp7": [expected]}, world)
    before = Stream().guards(lineage="lin_pump").trade(T0 + 1_000, "2000")
    before.trade(lapse - 1_500, "2000").btc(lapse - 1_000).trade(lapse - 10, "2011", rx=lapse - 1)
    check([_armed_plan()], before.events, {"tp7": ["FIRE"]}, world)


def test_an_unknown_lineage_or_an_exclusion_skips_with_its_reason() -> None:
    s = Stream().guards(lineage="lin_pump").trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2011")
    excluded = oracle.Sheet(ARM_ID, T0, excluded=((SYMBOL, "NEWS"),))
    check([_armed_plan()], s.events, {"tp7": ["SKIP:G9_UNKNOWN_LINEAGE"]}, World((excluded,)))
    world = World((excluded,), frozenset({"lin_pump"}))
    check([_armed_plan()], s.events, {"tp7": ["SKIP:G9_EXCLUDED"]}, world)


def test_the_arm_window_opens_the_trigger_and_closes_it_again() -> None:
    arm = (oracle.Pred("SURGE_ALARM", "IS", "1", "STATE"),)
    plan = oplan("arm", (ocross("2010"),), arm=arm, arm_window_s=5, activated=T0 + 1)
    s = Stream().guards().trade(T0 + 1_000, "2000").trade(T0 + 1_500, "2011")
    s.state(T0 + 2_000, "SURGE_ALARM", "TRUE", symbol=SYMBOL).trade(T0 + 2_500, "2000")
    s.state(T0 + 2_600, "SURGE_ALARM", "FALSE", symbol=SYMBOL)
    s.trade(T0 + 8_000, "2011").trade(T0 + 9_000, "2000")
    s.state(T0 + 9_500, "SURGE_ALARM", "TRUE", symbol=SYMBOL).trade(T0 + 10_000, "2012")
    check([plan], s.events, {"arm": ["FIRE"]})
    fired = run_both([plan], s.events).product
    assert fired[0].seq == s.seq


def test_after_a_fire_nothing_more_happens_to_the_plan() -> None:
    """M10-09 and M10-13: max_entries 1, and an invalidation after entry is not this plan's."""
    inv = (oracle.Pred("PRICE_LEVEL", "LE", "1990", "PRICE", source="LAST"),)
    plan = oplan("once", (ocross("2010"),), inv=inv, activated=T0 + 1)
    s = Stream().guards().trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2011")
    s.trade(T0 + 3_000, "2000").trade(T0 + 4_000, "2012").trade(T0 + 5_000, "1980")
    check([plan], s.events, {"once": ["FIRE"]})


# --- the product's fail-closed decisions ---------------------------------------------------------


def _product_only(
    plan: oracle.Plan,
    events: list[oracle.Event],
    change: Callable[[PlanContext], PlanContext] = lambda context: context,
) -> list[str]:
    renamed, admitted = paired(plan)
    context = change(context_for(renamed, events, World()))
    decisions: tuple[Decision, ...] = run_plans(
        [admitted], [product_event(e) for e in events], {admitted.plan_id: context}
    )
    return kinds_of([d.row() for d in decisions])


def _edge(
    *, guards: dict[str, str] | None = None, drop: tuple[str, ...] = ()
) -> list[oracle.Event]:
    s = Stream().guards()
    s.events = [e for e in s.events if e.name not in drop]
    for name, value in (guards or {}).items():
        s.guard(T0, name, value)
    s.trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2011")
    return s.events


ENTRY: Final = oplan("entry", (ocross("2010"),), activated=T0 + 1)


@pytest.mark.parametrize(
    ("cost", "kappa", "expected"),
    [
        (None, "3", ["SKIP:G8_COST"]),
        (CostFacts(Decimal("0.009"), Decimal("0.003"), Decimal("0.012")), "3", ["FIRE"]),
        (CostFacts(Decimal("0.0089"), Decimal("0.003"), Decimal("0.012")), "3", ["SKIP:G8_COST"]),
        (CostFacts(Decimal("0.009"), Decimal("0.003"), Decimal("0.0119")), "3", ["SKIP:G8_COST"]),
        (CostFacts(Decimal("0.009"), Decimal("0.003"), Decimal("0.012")), "4", ["SKIP:G8_COST"]),
    ],
    ids=["no cost", "on both bounds", "tp1 below kappa x C_rt", "C_rt above d_stop / 4", "kappa 4"],
)
def test_g8_the_cost_gate_fails_closed(
    cost: CostFacts | None, kappa: str, expected: list[str]
) -> None:
    def change(context: PlanContext) -> PlanContext:
        return replace(context, cost=cost, params=TriggerParams(kappa=Decimal(kappa)))

    assert _product_only(ENTRY, _edge(), change) == expected


def test_g10_and_g7_fail_closed_on_a_missing_or_false_verdict() -> None:
    assert _product_only(ENTRY, _edge(drop=("TF_OK",))) == ["SKIP:G10_TIMEFRAME"]
    assert _product_only(ENTRY, _edge(guards={"TF_OK": "FALSE"})) == ["SKIP:G10_TIMEFRAME"]
    assert _product_only(ENTRY, _edge(drop=("LIQ_OK",))) == ["SKIP:G7_LIQUIDITY"]
    assert _product_only(ENTRY, _edge(drop=("FLAT",))) == ["SKIP:G3_NOT_FLAT"]
    assert _product_only(ENTRY, _edge(drop=("EXEC_OK",))) == ["SKIP:G2_EXEC"]
    assert _product_only(ENTRY, _edge(guards={"DATA_OK": "FALSE"})) == ["SKIP:G1_DATA"]


def _closed_market() -> Stream:
    """Every verdict an entry needs is FALSE or missing: data (symbol and global), the execution
    state (reduce-only), flat, liquidity and the timeframe; BTC in a down shock; the cell OFF."""
    s = Stream().guards(btc="SHOCK_DOWN")
    s.events = [e for e in s.events if e.name not in {"FLAT", "LIQ_OK", "TF_OK"}]
    for scope, guard in ((SYMBOL, "DATA_OK"), ("GLOBAL", "DATA_OK"), (SYMBOL, "EXEC_OK")):
        s.guard(T0, guard, "FALSE", symbol=scope)
    return s.guard(T0, "CELL", "OFF", symbol="lin_test")


@pytest.mark.parametrize("action", ["REDUCE", "CLOSE"])
def test_a_reduce_or_close_waits_only_for_the_receipt_clock_and_g4(action: str) -> None:
    """Plan L3: REDUCE and CLOSE never wait for data, the execution state (reduce-only and the
    delivery cutoff are exactly when they must go), the cell, flat, BTC, liquidity, cost,
    authority or the timeframe; they still need a known receipt clock and G4."""
    name = action.lower()
    reduce_ = replace(ENTRY, plan_id=name, action=action)
    s = _closed_market().trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2011")
    check([reduce_, ENTRY], s.events, {name: ["FIRE"], "entry": ["SKIP:G1_DATA"]})

    def no_cost(context: PlanContext) -> PlanContext:
        return replace(context, cost=None)

    assert _product_only(reduce_, s.events, no_cost) == ["FIRE"]
    blind = _closed_market().trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2011", rx=None)
    check([reduce_], blind.events, {name: ["SKIP:CLOCK_UNKNOWN"]})
    late = oplan(name, (ocross("2010"),), activated=T0 + 1, until=U, action=action)
    near = _closed_market().trade(T0 + 1_000, "2000").trade(U - 600, "2011", rx=U - 400)
    check([late], near.events, {name: ["SKIP:G4_MARGIN"]})


def test_g1_needs_the_global_data_verdict_for_an_entry_and_never_for_a_reduce() -> None:
    s = Stream().guards().guard(T0, "DATA_OK", "FALSE", symbol="GLOBAL")
    s.trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2011")
    reduce_ = replace(ENTRY, plan_id="g1r", action="REDUCE")
    check([ENTRY, reduce_], s.events, {"entry": ["SKIP:G1_DATA"], "g1r": ["FIRE"]})


def test_g7_is_checked_before_g8() -> None:
    failing_cost = oracle.Cost("0.001", "0.003", "0.012", "3")
    both = replace(ENTRY, plan_id="g78", cost=failing_cost)
    s = Stream().guards()
    s.events = [e for e in s.events if e.name != "LIQ_OK"]
    s.trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2011")
    check([both], s.events, {"g78": ["SKIP:G7_LIQUIDITY"]})
    liquid = Stream().guards().trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2011")
    check([both], liquid.events, {"g78": ["SKIP:G8_COST"]})


def _volume_plan() -> oracle.Plan:
    vr = oracle.Pred("VOLUME_RATIO", "GE", "3", "RATIO", tf="1m", window_s=60)
    return oplan("vr", (ocross("2010"), vr), activated=T0 + 60_000)


def test_a_forming_bar_is_never_read() -> None:
    s = Stream().guards(e=T0 - 1)
    for i in range(70):
        s.bar(T0 + (i - 70) * 60_000, "1000")
    s.bar(T0, "1000")
    s.bar(T0 + 60_000, "9000", closed=False)
    s.trade(T0 + 120_500, "2005").trade(T0 + 122_000, "2011")
    check([_volume_plan()], s.events, {"vr": []})


def test_a_stale_bar_series_is_unknown() -> None:
    """The oracle reads any old bar; the product wants the newest within a bar plus 10 s."""
    events = _bars_then_trades("5000").events
    late = [replace(e, E=e.E + 70_000, rx=e.E + 70_100) if e.type == "trade" else e for e in events]
    plan = _volume_plan()
    assert _product_only(plan, events) == ["FIRE"]
    assert _product_only(plan, late) == []


# --- review round 2: the edge at the start, gaps, the ARM, R-5 and R-6, boundaries, states -------


def _crossing(*, tick: int | None = None, side_at: int = T0 - 100) -> Stream:
    """The side at activation is below 2000; the first trade after activation crosses it."""
    s = Stream().guards(e=T0 - 5_000).btc(T0 - 1_000).trade(side_at, "1990")
    if tick is not None:
        s.tick(tick)
    return s.trade(T0 + 500, "2010")


def test_r1_a_cross_on_the_first_evaluated_event_after_activation_fires() -> None:
    """Plan 6.6: CROSS_* is relative to the side at activation and fires on the FALSE-to-TRUE
    step after it; a clock tick evaluated in between changes nothing."""
    plan = oplan("first", (ocross("2000"),))
    for stream in (_crossing(), _crossing(tick=T0 + 10)):
        both = check([plan], stream.events, {"first": ["FIRE"]})
        assert both.product_rows[0][0] == stream.seq


def test_r1_a_stale_side_at_activation_is_a_known_false() -> None:
    """PLAN amendment LR-5 (LR-3 R-1 without "fresh"): the last trade before activation is 10 s
    old there, more than LAST's 5 s, with no gap after it. The side is known, so the cross was a
    known FALSE at activation and the first crossing trade fires, with no evaluation before it
    (the side at activation decides) and with a tick evaluated 10 ms after the activation (the
    cross reads FALSE at the tick)."""
    plan = oplan("stale", (ocross("2000"),))
    for stream in (_crossing(side_at=T0 - 10_000), _crossing(tick=T0 + 10, side_at=T0 - 10_000)):
        both = check([plan], stream.events, {"stale": ["FIRE"]})
        assert both.product_rows[0][0] == stream.seq


def test_r1_a_cross_on_the_event_that_opens_the_arm_window_fires() -> None:
    arm = (oracle.Pred("PRICE_LEVEL", "GE", "2005", "PRICE", source="LAST"),)
    plan = oplan("armx", (ocross("2008"),), arm=arm, arm_window_s=60, activated=T0 + 1)
    s = Stream().guards().trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2010")
    both = check([plan], s.events, {"armx": ["FIRE"]})
    assert both.product_rows[0][0] == s.seq


def test_r2_a_gap_before_the_first_evaluation_forgets_the_side_at_activation() -> None:
    """A gap at or after the trade that gave the side at activation, whether it came before
    activation (A) or is itself the first evaluated event (B): the next trade is MISSED_GAP."""
    plan = oplan("gap", (ocross("2000"),))
    a = Stream().guards(e=T0 - 5_000).trade(T0 - 200, "1990").gap(T0 - 100, "LAST")
    a.tick(T0 + 10).trade(T0 + 500, "2010")
    check([plan], a.events, {"gap": ["MISSED_GAP:PRICE_CROSS#a0"]})
    b = Stream().guards(e=T0 - 5_000).trade(T0 - 200, "1990").gap(T0 + 50, "LAST")
    b.tick(T0 + 60).trade(T0 + 500, "2010")
    check([plan], b.events, {"gap": ["MISSED_GAP:PRICE_CROSS#a0"]})
    then = Stream().guards(e=T0 - 5_000).trade(T0 - 200, "1990").gap(T0 - 100, "LAST")
    then.trade(T0 + 500, "2010").trade(T0 + 1_000, "1995").trade(T0 + 1_500, "2010")
    check([plan], then.events, {"gap": ["MISSED_GAP:PRICE_CROSS#a0", "FIRE"]})
    healed = Stream().guards(e=T0 - 5_000).trade(T0 - 300, "1990").gap(T0 - 200, "LAST")
    healed.trade(T0 - 100, "1990").trade(T0 + 500, "2010")
    check([plan], healed.events, {"gap": ["FIRE"]})


def test_r2_an_observation_at_exactly_the_activation_gives_the_side_at_activation() -> None:
    """The trade at E == activated_at is part of the side at activation: no cross after it."""
    plan = oplan("at_act", (ocross("2000"),))
    s = Stream().guards(e=T0 - 5_000).btc(T0 - 1_000).trade(T0 - 100, "1990").trade(T0, "2010")
    s.trade(T0 + 500, "2011")
    check([plan], s.events, {"at_act": []})


def test_r2_a_trade_from_before_activation_that_arrives_later_never_fires() -> None:
    """A trade with E before the activation is not evaluated (R-4); when it arrives after the
    plan's first evaluation, the next evaluation (a tick, no observation) consumes it: no cross."""
    plan = oplan("pre", (ocross("2000"),))
    s = Stream().guards(e=T0 - 5_000).btc(T0 - 1_000).trade(T0 - 1_000, "1990").tick(T0 + 10)
    s.trade(T0 - 500, "2010").tick(T0 + 20).trade(T0 + 600, "2012")
    check([plan], s.events, {"pre": []})


def test_r2_a_gap_from_an_unknown_side_is_never_a_missed_gap() -> None:
    plan = oplan("blind", (ocross("2000"),))
    s = Stream().guards(e=T0 - 5_000).tick(T0 + 10).gap(T0 + 20, "LAST")
    s.trade(T0 + 500, "2010").trade(T0 + 1_000, "1995").trade(T0 + 1_500, "2010")
    check([plan], s.events, {"blind": ["FIRE"]})


def test_r6_an_arm_cross_during_a_suspension_never_opens_the_window_later() -> None:
    """The ARM crosses 2000 while the invalidation (300 s of history) is UNKNOWN; once it is
    known the old cross must not open the window: adding an invalidation never adds a fire."""
    inv = (oracle.Pred("RETURN", "LE", "-500", "BPS", source="LAST", window_s=300),)
    arm = (ocross("2000"),)
    plan = oplan("late_arm", (ocross("2050"),), arm=arm, arm_window_s=60, inv=inv)
    s = Stream().guards(e=T0 - 5_000).trade(T0 - 10, "1990").trade(T0 + 100_000, "2010")
    s.trade(T0 + 295_000, "2012").trade(T0 + 300_000, "2040").btc(T0 + 305_000)
    s.trade(T0 + 310_000, "2060")
    check([plan], s.events, {"late_arm": ["SUSPEND", "SUSPEND"]})
    control = replace(plan, plan_id="no_inv", inv=())
    check([control], s.events, {"no_inv": []})


def _level_and_return(
    name: str,
    *,
    activated: int = T0 + 1,
    inv: tuple[oracle.Pred, ...] = (),
    arm: tuple[oracle.Pred, ...] = (),
    arm_window_s: int = 0,
) -> oracle.Plan:
    ret = oracle.Pred("RETURN", "GE", "0", "BPS", source="LAST", window_s=1)
    level = oracle.Pred("PRICE_LEVEL", "GE", "2010", "PRICE", source="LAST")
    return oplan(
        name, (ret, level), activated=activated, inv=inv, arm=arm, arm_window_s=arm_window_s
    )


def test_r5_a_suspension_forgets_the_edge() -> None:
    """FALSE with a known invalidation, then the mark goes stale (SUSPEND) while the level turns
    TRUE, then the mark is fresh again: the plan never chases what happened while suspended."""
    plan = _level_and_return("r5", inv=(oracle.Pred("FUNDING", "GE", "10", "BPS"),))
    s = Stream().guards().mark(T0 + 900, "2000", t=T0 + 28_800_000)
    s.trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2000")
    s.trade(T0 + 6_000, "2015").trade(T0 + 6_500, "2016")
    s.mark(T0 + 7_000, "2000", t=T0 + 28_800_000).trade(T0 + 7_200, "2017")
    check([plan], s.events, {"r5": ["SUSPEND", "SUSPEND"]})


def test_r6_outside_the_arm_window_the_edge_is_forgotten() -> None:
    """FALSE inside the window, the window closes, the level turns TRUE, the ARM opens again:
    no fire (the TRIGGER became TRUE while it was not judged)."""
    arm = (oracle.Pred("SURGE_ALARM", "IS", "1", "STATE"),)
    plan = _level_and_return("r6", arm=arm, arm_window_s=5)
    s = Stream().guards().state(T0 + 500, "SURGE_ALARM", "TRUE")
    s.trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2000")
    s.state(T0 + 2_500, "SURGE_ALARM", "FALSE").trade(T0 + 8_000, "2015")
    s.state(T0 + 9_000, "SURGE_ALARM", "TRUE").trade(T0 + 9_500, "2016")
    check([plan], s.events, {"r6": []})


@pytest.mark.parametrize(("at", "expected"), [(6_499, ["FIRE"]), (6_500, [])])
def test_the_arm_window_end_is_exclusive(at: int, expected: list[str]) -> None:
    arm = (oracle.Pred("SURGE_ALARM", "IS", "1", "STATE"),)
    plan = oplan("armend", (ocross("2010"),), arm=arm, arm_window_s=5, activated=T0 + 1)
    s = Stream().guards().state(T0 + 1_000, "SURGE_ALARM", "TRUE").trade(T0 + 1_500, "2000")
    s.state(T0 + 2_000, "SURGE_ALARM", "FALSE").trade(T0 + at, "2011")
    check([plan], s.events, {"armend": expected})


def test_an_event_at_exactly_the_activation_is_evaluated() -> None:
    plan = _level_and_return("act", activated=T0 + 60_000)
    s = Stream().guards().trade(T0 + 59_000, "2000").trade(T0 + 60_000, "2001")
    s.trade(T0 + 61_000, "2012")
    check([plan], s.events, {"act": ["FIRE"]})


def test_a_guard_published_with_a_later_e_is_not_known_at_the_event() -> None:
    s = Stream().guards().trade(T0 + 1_000, "2000").guard(T0 + 5_000, "FLAT", "TRUE")
    s.trade(T0 + 2_000, "2011")
    check([ENTRY], s.events, {"entry": ["SKIP:G3_NOT_FLAT"]})


@pytest.mark.parametrize(
    ("token", "long_kinds", "short_kinds"),
    [
        ("NORMAL", ["FIRE"], ["FIRE"]),
        ("CALM", ["FIRE"], ["FIRE"]),
        ("SHOCK_DOWN", ["SKIP:G6_BTC_SHOCK"], ["FIRE"]),
        ("SHOCK_UP", ["FIRE"], ["SKIP:G6_BTC_SHOCK"]),
        ("SHOCK_BOTH", ["SKIP:G6_BTC_SHOCK"], ["SKIP:G6_BTC_SHOCK"]),
        ("UNKNOWN", ["SKIP:G6_BTC_UNKNOWN"], ["SKIP:G6_BTC_UNKNOWN"]),
        ("WARMING_UP", ["SKIP:G6_BTC_UNKNOWN"], ["SKIP:G6_BTC_UNKNOWN"]),
    ],
)
def test_g6_reads_both_latches_and_fails_closed_on_any_other_token(
    token: str, long_kinds: list[str], short_kinds: list[str]
) -> None:
    long_ = oplan("long", (ocross("2010"),), activated=T0 + 1)
    up = Stream().guards(btc=token).trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2011")
    check([long_], up.events, {"long": long_kinds})
    short = oplan("short", (ocross("2010", "CROSS_DOWN"),), side="SHORT", activated=T0 + 1)
    down = Stream().guards(btc=token).trade(T0 + 1_000, "2020").trade(T0 + 2_000, "2005")
    check([short], down.events, {"short": short_kinds})


@pytest.mark.parametrize(
    ("age", "expected"), [(70_000, ["FIRE"]), (70_001, ["SKIP:G6_BTC_UNKNOWN"])]
)
def test_g6_trusts_the_btc_state_for_one_minute_bar_plus_the_grace(
    age: int, expected: list[str]
) -> None:
    plan = oplan("aged", (ocross("2010"),), activated=T0 + 1)
    s = Stream().guards().trade(T0 + age - 1_000, "2000").trade(T0 + age, "2011")
    check([plan], s.events, {"aged": expected})


BTC: Final = "BTCUSDT"
NO_SHOCK: Final = (
    oracle.Pred("BTC_SHOCK", "IS", "0", "STATE", ref="SHOCK_UP"),
    oracle.Pred("BTC_SHOCK", "IS", "0", "STATE", ref="SHOCK_DOWN"),
)


@pytest.mark.parametrize(
    ("token", "expected"),
    [("NORMAL", ["FIRE"]), ("UNKNOWN", []), ("SHOCK_BOTH", []), ("SHOCK_UP", [])],
)
def test_not_s1_is_unknown_while_the_btc_state_is_and_sees_both_latches(
    token: str, expected: list[str]
) -> None:
    """B2's NO_SHOCK (NOT S1 for both refs) on BTCUSDT, where G6 does not apply."""
    plan = oplan("ns", (ocross("90050"), *NO_SHOCK), symbol=BTC, activated=T0 + 1)
    s = Stream().guards((BTC,), btc=token)
    s.trade(T0 + 1_000, "90000", symbol=BTC).trade(T0 + 2_000, "90100", symbol=BTC)
    check([plan], s.events, {"ns": expected})


@pytest.mark.parametrize(
    ("token", "expected"), [("RANGE", ["FIRE"]), ("STRESS", []), ("UNKNOWN", []), ("CALM", [])]
)
def test_not_s3_is_unknown_for_a_token_outside_the_k13_groups(
    token: str, expected: list[str]
) -> None:
    not_stress = oracle.Pred("REGIME_IS", "IS", "0", "STATE", ref="STRESS")
    plan = oplan("nr", (ocross("2010"), not_stress), activated=T0 + 1)
    s = Stream().guards().state(T0, "REGIME_IS", token)
    s.trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2011")
    check([plan], s.events, {"nr": expected})


def test_r2_a_gap_at_the_same_e_as_the_side_observation_forgets_it() -> None:
    plan = oplan("same_e", (ocross("2000"),))
    s = Stream().guards(e=T0 - 5_000).trade(T0 - 200, "1990").gap(T0 - 200, "LAST")
    s.trade(T0 + 500, "2010")
    check([plan], s.events, {"same_e": ["MISSED_GAP:PRICE_CROSS#a0"]})


def test_r5_the_arm_is_not_used_while_the_plan_is_suspended() -> None:
    """SURGE_ALARM turns TRUE and FALSE again while the invalidation is UNKNOWN (a stale mark):
    the 30 s window never opens, so the cross 2 s after the mark is fresh again is not judged."""
    arm = (oracle.Pred("SURGE_ALARM", "IS", "1", "STATE"),)
    inv = (oracle.Pred("FUNDING", "GE", "10", "BPS"),)
    plan = oplan("arm_held", (ocross("2010"),), arm=arm, arm_window_s=30, inv=inv, activated=T0 + 1)
    s = Stream().guards().mark(T0 + 500, "2000", t=T0 + 28_800_000).trade(T0 + 1_000, "2000")
    s.state(T0 + 5_000, "SURGE_ALARM", "TRUE").state(T0 + 5_500, "SURGE_ALARM", "FALSE")
    s.mark(T0 + 6_000, "2000", t=T0 + 28_800_000)
    s.trade(T0 + 6_500, "2000").trade(T0 + 7_000, "2011")
    check([plan], s.events, {"arm_held": ["SUSPEND", "SUSPEND"]})


def _one_second_return() -> oracle.Pred:
    return oracle.Pred("RETURN", "GE", "0", "BPS", source="LAST", window_s=1)


def _first_cross_stream() -> Stream:
    """Below 2005 and fresh at activation; the first trade after it crosses 2005 and 2010."""
    s = Stream().guards(e=T0 - 5_000).btc(T0 - 1_000).trade(T0 - 600, "2000")
    return s.trade(T0 - 100, "2000").trade(T0 + 500, "2011")


def test_r1_an_any_group_of_crosses_that_were_false_seeds_the_edge() -> None:
    plan = oplan("any_x", (_one_second_return(),), trig_any=(ocross("2005"),))
    check([plan], _first_cross_stream().events, {"any_x": ["FIRE"]})


def test_r1_only_crosses_of_the_trigger_seed_the_edge() -> None:
    """A FALSE cross of the INVALIDATION, or of an ANY group that also holds an UNKNOWN
    condition, proves nothing about the TRIGGER at activation: the plan waits for a FALSE."""
    level = oracle.Pred("PRICE_LEVEL", "GE", "2010", "PRICE", source="LAST")
    inv_x = oplan("inv_x", (_one_second_return(), level), inv=(ocross("1900", "CROSS_DOWN"),))
    funding = oracle.Pred("FUNDING", "GE", "0", "BPS")
    mixed = oplan("mixed", (_one_second_return(),), trig_any=(ocross("2005"), funding))
    check([inv_x, mixed], _first_cross_stream().events, {"inv_x": [], "mixed": []})


# --- OP6-R part 2b: LR-5, the stale-symbol cross cadence -----------------------------------------

THIN: Final = "THINUSDT"
"""An illiquid symbol: its crossing trade comes 10 s after the trade before it."""


def _illiquid(ticks: int, *, republish: bool = False, gap: bool = False) -> Stream:
    """PLAN amendment LR-5: THINUSDT trades at 2000 at T0 + 1 s, then nothing until its trade at
    2011 at T0 + 11 s (it crosses 2010). In the silence, every event more than LAST's 5 s after
    the last trade: the S1/S2 republish of LR-4 (BTC NORMAL, BTC_CALM FALSE) at T0 + 6.1 s, a gap
    of its LAST stream at T0 + 6.2 s, then ``ticks`` clock ticks a second apart from T0 + 6.5 s."""
    s = Stream().guards((THIN,)).trade(T0 + 1_000, "2000", symbol=THIN)
    if republish:
        s.btc(T0 + 6_100).state(T0 + 6_100, "BTC_CALM", "FALSE", symbol="GLOBAL")
    if gap:
        s.gap(T0 + 6_200, "LAST", symbol=THIN)
    for i in range(ticks):
        s.tick(T0 + 6_500 + i * 1_000)
    return s.trade(T0 + 11_000, "2011", symbol=THIN)


@pytest.mark.parametrize(
    ("ticks", "republish"),
    [
        pytest.param(0, False, id="quiet"),
        pytest.param(1, False, id="tick1"),
        pytest.param(5, False, id="ticks5"),
        pytest.param(0, True, id="republish"),
        pytest.param(1, True, id="tick1_republish"),
        pytest.param(5, True, id="ticks5_republish"),
    ],
)
def test_golden_lr5_an_illiquid_symbols_cross_fires_whatever_its_silence_held(
    ticks: int, republish: bool
) -> None:
    """LR-5: the side known from the trade 10 s before the cross does not age, so every
    evaluation in the silence (a tick, the S1/S2 republish) reads the cross FALSE and the
    crossing trade is the FALSE-to-TRUE edge: FIRE at that trade, the same decision as with
    nothing evaluated in between ("quiet")."""
    plan = oplan("thin", (ocross("2010"),), symbol=THIN, activated=T0 + 1)
    stream = _illiquid(ticks, republish=republish)
    both = check([plan], stream.events, {"thin": ["FIRE"]})
    assert both.product_rows[0][0] == stream.seq


@pytest.mark.parametrize("ticks", [0, 1, 5], ids=["quiet", "tick1", "ticks5"])
def test_golden_lr5_a_gap_in_the_silence_gives_missed_gap_and_no_fire(ticks: int) -> None:
    """LR-5 keeps the gap rule (R-2) and the CONTINUITY RULE's gaps: a gap of the stream in the
    silence forgets the side, so the trade on the other side of 2010 is a MISSED_GAP, never a
    cross, with or without the ticks and the republish around the gap."""
    plan = oplan("thin", (ocross("2010"),), symbol=THIN, activated=T0 + 1)
    stream = _illiquid(ticks, republish=True, gap=True)
    check([plan], stream.events, {"thin": ["MISSED_GAP:PRICE_CROSS#a0"]})


# --- OP6-R part 2b: LR-7 item 4 (a), V7 read between BPS and FRACTION ----------------------------


def _fact_then_cross(name: str, value: str, unit: str, *, scope: str = SYMBOL) -> Stream:
    """The fact published at T0 in ``unit``; trades at 2000 (T0 + 1 s) and 2011 (T0 + 2 s)."""
    s = Stream().guards().fact(T0, name, value, unit=unit, symbol=scope)
    return s.trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2011")


def _guarded_cross(name: str, inv: oracle.Pred) -> oracle.Plan:
    """CROSS_UP 2010 with ``inv`` as its INVALIDATION: TRUE kills it at the first trade, FALSE
    lets it fire at the cross, UNKNOWN suspends it at both trades."""
    return oplan(name, (ocross("2010"),), inv=(inv,), activated=T0 + 1)


@pytest.mark.parametrize(
    ("unit", "value", "pred_unit", "level", "expected"),
    [
        pytest.param("FRACTION", "0.005", "BPS", "50", ["INVALIDATE"], id="fraction_in_bps_at"),
        pytest.param("FRACTION", "0.005", "BPS", "50.0001", ["FIRE"], id="fraction_in_bps_below"),
        pytest.param("BPS", "50", "FRACTION", "0.005", ["INVALIDATE"], id="bps_in_fraction_at"),
        pytest.param("BPS", "50", "FRACTION", "0.0050001", ["FIRE"], id="bps_in_fraction_below"),
        pytest.param("BPS", "50", "BPS", "50", ["INVALIDATE"], id="bps_as_published"),
        pytest.param("RATIO", "0.005", "BPS", "50", ["SUSPEND", "SUSPEND"], id="ratio_no_reading"),
        pytest.param("USD", "50", "BPS", "50", ["SUSPEND", "SUSPEND"], id="usd_no_reading"),
    ],
)
def test_v7_reads_a_fraction_fact_in_bps_and_a_bps_fact_in_fraction(
    unit: str, value: str, pred_unit: str, level: str, expected: list[str]
) -> None:
    """LR-7 item 4 (a): V7 OI_CHANGE takes BPS and FRACTION, so a fact published in one is read
    by a predicate in the other through the exact factor 10,000 (0.005 is 50 bps, not a hair
    more); a V7 fact in any other unit is no reading. As an INVALIDATION ``GE level``: TRUE
    kills the plan, FALSE lets it fire, UNKNOWN suspends it."""
    oi = oracle.Pred("OI_CHANGE", "GE", level, pred_unit)
    stream = _fact_then_cross("OI_CHANGE", value, unit)
    check([_guarded_cross("v7", oi)], stream.events, {"v7": expected})


@pytest.mark.parametrize(
    ("pred", "unit", "value", "own", "scope"),
    [
        pytest.param(
            oracle.Pred("HOUR_TO_DATE", "GE", "50", "BPS"),
            "FRACTION",
            "0.005",
            "50",
            SYMBOL,
            id="p4_bps_fraction_fact",
        ),
        pytest.param(
            oracle.Pred("BREADTH", "GE", "0.6", "FRACTION"),
            "BPS",
            "6000",
            "0.6",
            "GLOBAL",
            id="s10_fraction_bps_fact",
        ),
    ],
)
def test_a_unit_mismatch_of_a_kind_with_one_unit_stays_unknown(
    pred: oracle.Pred, unit: str, value: str, own: str, scope: str
) -> None:
    """LR-7 item 4 (a) converts only for a kind that takes both units: P4 (BPS only) never reads
    a FRACTION fact and S10 (FRACTION only) never a BPS one, though the value is the same; the
    fact published in the kind's own unit is read (TRUE kills the plan)."""
    plan = _guarded_cross("one_unit", pred)
    mismatch = _fact_then_cross(pred.kind, value, unit, scope=scope)
    check([plan], mismatch.events, {"one_unit": ["SUSPEND", "SUSPEND"]})
    published = _fact_then_cross(pred.kind, own, pred.unit, scope=scope)
    check([plan], published.events, {"one_unit": ["INVALIDATE"]})


@pytest.mark.parametrize(
    ("op", "level", "exact", "expected"),
    [
        pytest.param("GE", "50", False, ["INVALIDATE"], id="bound_reaches_ge"),
        pytest.param("GE", "50.0001", False, ["SUSPEND", "SUSPEND"], id="bound_below_ge"),
        pytest.param("LE", "49.9999", False, ["FIRE"], id="bound_above_le"),
        pytest.param("LE", "50", False, ["SUSPEND", "SUSPEND"], id="bound_at_le"),
        pytest.param("GE", "50.0001", True, ["FIRE"], id="exact_ge"),
        pytest.param("LE", "50", True, ["INVALIDATE"], id="exact_le"),
    ],
)
def test_the_lower_bound_rule_decides_on_the_converted_value(
    monkeypatch: pytest.MonkeyPatch, op: str, level: str, exact: bool, expected: list[str]
) -> None:
    """LR-7 item 4 (a) with item 4 (b): no kind of the table is both a lower bound and in two
    units today (V5 and V6 are USD), so both evaluators are told that V7 is a lower bound unless
    exact, as V5 is: a FRACTION fact 0.005 is then a bound of 50 bps, and GE and LE are decided
    on 50 by the lower-bound rule (never on 0.005); published exact, it is a level."""
    kinds = frozenset({PredicateKind.DEPTH, PredicateKind.OI_CHANGE})
    monkeypatch.setattr(plan_eval, "EXACT_OR_LOWER_BOUND_KINDS", kinds)
    monkeypatch.setattr(oracle, "BOUND_UNLESS_EXACT", ("DEPTH", "OI_CHANGE"))
    oi = oracle.Pred("OI_CHANGE", op, level, "BPS")
    s = Stream().guards().fact(T0, "OI_CHANGE", "0.005", unit="FRACTION", exact=exact)
    s.trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2011")
    check([_guarded_cross("v7lb", oi)], s.events, {"v7lb": expected})
