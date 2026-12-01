"""PROPERTY FILE 1 (plan L8): the L0 properties of the trigger evaluator (task OP6, lane E).

Generated streams of strict trades on two symbols and BTCUSDT (prices on a cent grid around
100.00, receipt lags up to 300 ms, out-of-order receipts allowed), with optional clock ticks
before a trade (halfway through its gap, or after a 6 s silence of every symbol: PLAN amendment
LR-5, an evaluation while every cross side is older than LAST's max age), and generated cross
plans:

* TP-1 no FIRE at or after valid_until (on the receipt clock, the fire margin included);
* TP-4 determinism: the same decisions twice, and whatever order the plans are given in;
* TP-5 events of an unrelated symbol change no fire or skip; BTC events change only plans with a
  BTC predicate;
* TP-6 removing a plan never creates a fire, and adding an INVALIDATION to a plan (with an ARM
  cross) never creates one;
* TP-7 no coverage means no intent: a code rule without a covering arming never fires;
* TP-8 UNKNOWN never fires (a predicate whose input never arrives);
* TP-9 no look-ahead: perturbing events after t never changes a decision at or before t;
* and the product decides exactly as the Fraction oracle on every generated stream.

Properties only, no ``max_examples`` (plan L8); the named, deterministic kills of the safety
mutations are in test_plan_eval_goldens.py (plan L9).
"""

from dataclasses import replace
from decimal import Decimal
from typing import Final

from hypothesis import given
from hypothesis import strategies as st

from tests.unit.trigger.oracles import fraction_eval as oracle
from tests.unit.trigger.support.bridge import World, run_both
from tests.unit.trigger.support.plans import T0
from trader_domain.arming import ArmingParams
from trader_domain.exchange_models import PositionDirection
from trader_domain.plan_eval import (
    AdaptCell,
    CellState,
    ClockTick,
    CostFacts,
    CoverageFacts,
    Decision,
    DecisionKind,
    GuardName,
    GuardUpdate,
    LastTrade,
    PlanContext,
    StateUpdate,
    TriggerEvent,
    run_plans,
)
from trader_domain.plan_vocab import (
    AdmittedPlan,
    BarFrame,
    PlanAction,
    PlanOrigin,
    PlanRefusal,
    PlanSpec,
    Predicate,
    PredicateKind,
    PredicateOp,
    PredicateUnit,
    PriceSource,
    admit_plan,
)
from trader_domain.risk_intent import AuthorityKind

SYMBOLS: Final = ("AAAUSDT", "BBBUSDT", "BTCUSDT")
TRADED: Final = SYMBOLS[:2]
LINEAGE: Final = "lin_prop"
CONTEXT: Final = PlanContext(
    AdaptCell(CellState.ON, "as_prop"),
    CostFacts(Decimal(1), Decimal(0), Decimal(1)),
    CoverageFacts((), frozenset({LINEAGE}), "CRYPTO", "NONE", ArmingParams()),
)
BRAIN_LIFE_MS: Final = 60_000


def _cents(value: int) -> Decimal:
    return Decimal(value).scaleb(-2)


def _guards() -> list[TriggerEvent]:
    rows: list[TriggerEvent] = [
        GuardUpdate(0, T0 - 1, T0 - 1, "GLOBAL", GuardName.DATA_OK, holds=True)
    ]
    rows.append(
        StateUpdate(1, T0 - 1, T0 - 1, "GLOBAL", PredicateKind.BTC_SHOCK, BarFrame.NONE, "NORMAL")
    )
    for symbol in SYMBOLS:
        rows += [
            GuardUpdate(len(rows), T0 - 1, T0 - 1, symbol, guard, holds=True) for guard in GuardName
        ]
    return rows


GUARDS: Final = tuple(_guards())


SILENCE_MS: Final = 6_000
"""A silence of every symbol longer than LAST's 5 s max age (PLAN amendment LR-5)."""
HALFWAY_TICK: Final = 1
SILENT_TICK: Final = 2
TICK_CHOICES: Final = 3
"""Before each trade: no clock tick, a tick halfway through its gap, or a 6 s silence of every
symbol ending in a tick (an evaluation while every side is older than LAST's max age)."""


@st.composite
def streams(draw: st.DrawFn) -> list[TriggerEvent]:
    """One drawn integer per trade: its gap (0..400 ms), symbol, optional clock tick before it,
    price step (-3..3 cents) and receipt lag (0..300 ms), so a stream costs few draws."""
    top = 401 * 3 * TICK_CHOICES * 7 * 301 - 1
    codes = draw(st.lists(st.integers(0, top), min_size=1, max_size=30))
    events: list[TriggerEvent] = list(GUARDS)
    price = dict.fromkeys(SYMBOLS, 10_000)
    e = T0
    for code in codes:
        rest, dt = divmod(code, 401)
        rest, which = divmod(rest, 3)
        rest, tick = divmod(rest, TICK_CHOICES)
        lag, step = divmod(rest, 7)
        if tick == SILENT_TICK:
            e += SILENCE_MS
            events.append(ClockTick(len(events), e, e))
        elif tick == HALFWAY_TICK:
            events.append(ClockTick(len(events), e + dt // 2, e + dt // 2))
        e += dt
        symbol = SYMBOLS[which]
        price[symbol] += step - 3
        events.append(LastTrade(len(events), e, e + lag, symbol, _cents(price[symbol])))
    return events


def _cross(op: PredicateOp, cents: int, symbol: str = "NONE") -> Predicate:
    unit = PredicateUnit.PRICE
    return Predicate(
        PredicateKind.PRICE_CROSS,
        symbol,
        PriceSource.LAST,
        BarFrame.NONE,
        0,
        op,
        _cents(cents),
        unit,
        "NONE",
    )


BTC_RISING: Final = Predicate(
    PredicateKind.RETURN,
    "BTCUSDT",
    PriceSource.LAST,
    BarFrame.NONE,
    1,
    PredicateOp.GE,
    Decimal(0),
    PredicateUnit.BPS,
    "NONE",
)
NEVER_KNOWN: Final = Predicate(
    PredicateKind.FUNDING,
    "NONE",
    PriceSource.NONE,
    BarFrame.NONE,
    0,
    PredicateOp.GE,
    Decimal(0),
    PredicateUnit.BPS,
    "NONE",
)


@st.composite
def plan_specs(draw: st.DrawFn, origin: PlanOrigin = PlanOrigin.BRAIN_PLAN) -> list[PlanSpec]:
    specs: list[PlanSpec] = []
    for _ in range(draw(st.integers(1, 4))):
        up = draw(st.booleans())
        trigger = [
            _cross(
                PredicateOp.CROSS_UP if up else PredicateOp.CROSS_DOWN,
                10_000 + draw(st.integers(-3, 3)),
            )
        ]
        if draw(st.booleans()):
            trigger.append(BTC_RISING)
        activated = T0 + draw(st.integers(0, 3_000))
        until = activated + draw(st.integers(1, 9_000))
        brain = origin is PlanOrigin.BRAIN_PLAN
        specs.append(
            PlanSpec(
                origin=origin,
                lineage_id=LINEAGE,
                symbol=TRADED[draw(st.integers(0, 1))],
                side=PositionDirection.LONG if up else PositionDirection.SHORT,
                action=PlanAction.ENTRY if draw(st.integers(0, 3)) else PlanAction.REDUCE,
                authority=AuthorityKind.PLAN if brain else AuthorityKind.ARMING,
                created_at_ms=until - BRAIN_LIFE_MS if brain else activated,
                activated_at_ms=activated,
                valid_until_ms=until,
                max_entries=1,
                arm=(),
                arm_window_s=0,
                trigger_all=tuple(trigger),
                trigger_any=(),
                invalidation=(),
                rv="rv_prop",
            )
        )
    return specs


def admitted(specs: list[PlanSpec]) -> list[AdmittedPlan]:
    plans: list[AdmittedPlan] = []
    for spec in specs:
        plan = admit_plan(spec)
        assert not isinstance(plan, PlanRefusal), plan
        if plan.plan_id not in {p.plan_id for p in plans}:
            plans.append(plan)
    return plans


def run(plans: list[AdmittedPlan], events: list[TriggerEvent]) -> tuple[Decision, ...]:
    return run_plans(plans, events, dict.fromkeys((p.plan_id for p in plans), CONTEXT))


def acts(decisions: tuple[Decision, ...]) -> set[tuple[int, str, str, str]]:
    return {
        (d.seq, d.plan_id, d.kind.value, d.code)
        for d in decisions
        if d.kind in {DecisionKind.FIRE, DecisionKind.SKIP}
    }


@given(streams(), plan_specs())
def test_tp1_no_fire_at_or_after_valid_until(
    events: list[TriggerEvent], specs: list[PlanSpec]
) -> None:
    admitted_plans = admitted(specs)
    plans = {p.plan_id: p.spec for p in admitted_plans}
    by_seq = {event.seq: event for event in events}
    for decision in run(admitted_plans, events):
        if decision.kind is DecisionKind.FIRE:
            event = by_seq[decision.seq]
            clock = max(event.exch_ms, event.receipt_ms or 0)
            spec = plans[decision.plan_id]
            assert clock < spec.valid_until_ms - CONTEXT.params.fire_margin_ms


@given(streams(), plan_specs())
def test_tp4_the_same_decisions_twice_and_in_any_plan_order(
    events: list[TriggerEvent], specs: list[PlanSpec]
) -> None:
    plans = admitted(specs)
    first = run(plans, events)
    assert run(plans, events) == first
    assert run(plans[::-1], events) == first


@given(streams(), plan_specs())
def test_tp5_events_of_an_unrelated_symbol_change_no_fire(
    events: list[TriggerEvent], specs: list[PlanSpec]
) -> None:
    plans = [p for p in admitted(specs) if p.spec.symbol == TRADED[0]]
    without_b = [e for e in events if not (isinstance(e, LastTrade) and e.symbol == TRADED[1])]
    assert acts(run(plans, without_b)) == acts(run(plans, events))
    no_btc_predicate = [p for p in plans if BTC_RISING not in p.spec.trigger_all]
    without_btc = [e for e in events if not (isinstance(e, LastTrade) and e.symbol == "BTCUSDT")]
    assert acts(run(no_btc_predicate, without_btc)) == acts(run(no_btc_predicate, events))


@given(streams(), plan_specs(), st.integers(0, 3))
def test_tp6_removing_a_plan_never_creates_a_fire(
    events: list[TriggerEvent], specs: list[PlanSpec], drop: int
) -> None:
    plans = admitted(specs)
    fewer = [p for i, p in enumerate(plans) if i != drop % len(plans)]
    fires = {(d.seq, d.plan_id) for d in run(plans, events) if d.kind is DecisionKind.FIRE}
    assert {(d.seq, d.plan_id) for d in run(fewer, events) if d.kind is DecisionKind.FIRE} <= fires


INVALIDATION_WINDOWS_S: Final = (1, 5, 10)


@st.composite
def armed_specs(draw: st.DrawFn) -> PlanSpec:
    """A cross plan whose TRIGGER window an ARM cross opens for 1..5 s."""
    up = draw(st.booleans())
    op = PredicateOp.CROSS_UP if up else PredicateOp.CROSS_DOWN
    activated = T0 + draw(st.integers(0, 3_000))
    until = activated + draw(st.integers(1_000, 15_000))
    return PlanSpec(
        origin=PlanOrigin.BRAIN_PLAN,
        lineage_id=LINEAGE,
        symbol=TRADED[draw(st.integers(0, 1))],
        side=PositionDirection.LONG if up else PositionDirection.SHORT,
        action=PlanAction.ENTRY,
        authority=AuthorityKind.PLAN,
        created_at_ms=until - BRAIN_LIFE_MS,
        activated_at_ms=activated,
        valid_until_ms=until,
        max_entries=1,
        arm=(_cross(op, 10_000 + draw(st.integers(-3, 3))),),
        arm_window_s=draw(st.integers(1, 5)),
        trigger_all=(_cross(op, 10_000 + draw(st.integers(-3, 3))),),
        trigger_any=(),
        invalidation=(),
        rv="rv_prop",
    )


@st.composite
def invalidations(draw: st.DrawFn) -> Predicate:
    """A return of the plan's own price over 1, 5 or 10 s: UNKNOWN until that much history
    exists (SUSPEND), then FALSE or TRUE."""
    bps = draw(st.integers(-30, 30))
    return Predicate(
        PredicateKind.RETURN,
        "NONE",
        PriceSource.LAST,
        BarFrame.NONE,
        draw(st.sampled_from(INVALIDATION_WINDOWS_S)),
        draw(st.sampled_from((PredicateOp.GE, PredicateOp.LE))),
        Decimal(bps),
        PredicateUnit.BPS,
        "NONE",
    )


@given(streams(), armed_specs(), invalidations())
def test_tp6_adding_an_invalidation_never_creates_a_fire(
    events: list[TriggerEvent], spec: PlanSpec, invalidation: Predicate
) -> None:
    plain = admitted([spec])
    guarded = admitted([replace(spec, invalidation=(invalidation,))])
    fires = {d.seq for d in run(plain, events) if d.kind is DecisionKind.FIRE}
    assert {d.seq for d in run(guarded, events) if d.kind is DecisionKind.FIRE} <= fires


@given(streams(), plan_specs(PlanOrigin.RULE))
def test_tp7_a_code_rule_without_a_covering_arming_never_fires(
    events: list[TriggerEvent], specs: list[PlanSpec]
) -> None:
    entries = [
        d for d in run(admitted(specs), events) if d.kind in {DecisionKind.FIRE, DecisionKind.SKIP}
    ]
    plans = {p.plan_id: p.spec for p in admitted(specs)}
    for decision in entries:
        if plans[decision.plan_id].action is PlanAction.ENTRY:
            assert decision.kind is DecisionKind.SKIP
            assert decision.code in {"G9_NOT_ARMED", "G4_MARGIN"}


@given(streams(), plan_specs())
def test_tp8_unknown_never_fires(events: list[TriggerEvent], specs: list[PlanSpec]) -> None:
    blind = [replace(spec, trigger_all=(*spec.trigger_all, NEVER_KNOWN)) for spec in specs]
    assert [d for d in run(admitted(blind), events) if d.kind is DecisionKind.FIRE] == []


@given(streams(), plan_specs(), st.integers(0, 29), st.integers(1, 5))
def test_tp9_no_look_ahead(
    events: list[TriggerEvent], specs: list[PlanSpec], cut: int, bump: int
) -> None:
    plans = admitted(specs)
    trades = [e for e in events if isinstance(e, LastTrade)]
    edge = trades[cut % len(trades)].seq
    changed = [
        replace(e, price=e.price + _cents(bump)) if isinstance(e, LastTrade) and e.seq > edge else e
        for e in events
    ]
    before = [d for d in run(plans, events) if d.seq <= edge]
    assert [d for d in run(plans, changed) if d.seq <= edge] == before


def _oracle_plan(plan: AdmittedPlan) -> oracle.Plan:
    spec = plan.spec
    preds = tuple(
        oracle.Pred(
            p.kind.value,
            p.op.value,
            str(p.value),
            p.unit.value,
            symbol=p.symbol,
            source=p.source.value,
            window_s=p.window_s,
        )
        for p in spec.trigger_all
    )
    return oracle.Plan(
        plan.plan_id,
        spec.symbol,
        spec.side.value,
        preds,
        origin=spec.origin.value,
        lineage=spec.lineage_id,
        action=spec.action.value,
        created_at=spec.created_at_ms,
        activated_at=spec.activated_at_ms,
        valid_until=spec.valid_until_ms,
        rv=spec.rv,
        adapt_set_id="as_prop",
    )


def _oracle_event(event: TriggerEvent) -> oracle.Event:
    if isinstance(event, ClockTick):
        return oracle.Event(event.seq, "tick", event.exch_ms, event.receipt_ms)
    if isinstance(event, LastTrade):
        return oracle.Event(
            event.seq, "trade", event.exch_ms, event.receipt_ms, event.symbol, p=str(event.price)
        )
    if isinstance(event, GuardUpdate):
        return oracle.Event(
            event.seq,
            "guard",
            event.exch_ms,
            event.receipt_ms,
            event.scope,
            name=event.guard.value,
            value="TRUE",
        )
    assert isinstance(event, StateUpdate)
    return oracle.Event(
        event.seq,
        "state",
        event.exch_ms,
        event.receipt_ms,
        "GLOBAL",
        name="BTC_STATE",
        value=event.token,
    )


@given(streams(), plan_specs(), st.integers(0, 600))
def test_the_product_decides_exactly_as_the_oracle(
    events: list[TriggerEvent], specs: list[PlanSpec], margin: int
) -> None:
    plans = [_oracle_plan(plan) for plan in admitted(specs)]
    stream = [_oracle_event(event) for event in events]
    cell = oracle.Event(len(stream), "guard", T0 - 1, T0 - 1, LINEAGE, name="CELL", value="ON")
    both = run_both(plans, [*stream, replace(cell, E=T0 - 1)], World(fire_margin_ms=margin))
    assert both.product_rows == both.oracle_rows
