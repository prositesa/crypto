"""The same plans, sheets and events for the oracle and for the product.

The oracle (``oracles/fraction_eval.py``) speaks plain records; the product speaks typed values.
``paired`` admits an oracle plan in the product and gives the oracle the product's ``pln_`` id, so
both sort the plans alike and their decision rows can be compared byte for byte. ``product_event``
maps one oracle event onto one product event (a CELL guard keeps its place in the stream as a
guard of a scope no plan reads, because the product takes the cell from the plan's context).
``run_both`` replays one stream through both and returns their decision rows. An oracle fact
carries the unit it is published in (``Event.unit``, PLAN amendment LR-7 item 4) and the product's
``FactUpdate`` gets that same unit; a fact without one fails the test. A fact keeps its coordinates
(``Event.tf``, empty for NONE, and ``Event.window_s``) in the product's ``FactUpdate`` and a state
its timeframe in ``StateUpdate``, so both evaluators read a row only at its own coordinates.

Translations of the oracle's lenient defaults (the product fails closed on each, and the named
tests in test_plan_eval_goldens.py pin that): an oracle plan without ``cost`` gets a cost that
passes G8 (no round-trip cost); the cell is the last CELL guard of the plan's lineage in the
stream (ON when none).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Final

import pytest

from tests.unit.trigger.oracles import fraction_eval as oracle
from trader_domain.arming import (
    ArmingEntry,
    ArmingParams,
    ArmingSheet,
    ArmSides,
    ArmState,
    ExcludedSymbol,
    ExclusionReason,
    RationaleCode,
    ScopeKind,
)
from trader_domain.exchange_models import PositionDirection
from trader_domain.plan_eval import (
    DEFAULT_FIRE_MARGIN_MS,
    AdaptCell,
    BarUpdate,
    BookTop,
    CellState,
    ClockTick,
    CostFacts,
    CoverageFacts,
    Decision,
    EventWindow,
    FactName,
    FactUpdate,
    GuardName,
    GuardUpdate,
    LastTrade,
    MarkUpdate,
    PlanContext,
    StateUpdate,
    StreamGap,
    TriggerEvent,
    TriggerParams,
    decisions_digest,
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

CELL_SCOPE_PREFIX: Final = "CELL:"
PASSING_COST: Final = CostFacts(Decimal(1), Decimal(0), Decimal(1))
"""An oracle plan without ``cost`` is not cost-gated: no round-trip cost passes G8."""
DEFAULT_SOURCES: Final = frozenset({PriceSource.LAST, PriceSource.MID, PriceSource.MARK})


def product_predicate(pred: oracle.Pred) -> Predicate:
    return Predicate(
        PredicateKind(pred.kind),
        pred.symbol,
        PriceSource(pred.source),
        BarFrame(pred.tf),
        pred.window_s,
        PredicateOp(pred.op),
        Decimal(pred.value),
        PredicateUnit(pred.unit),
        pred.ref,
    )


def product_spec(plan: oracle.Plan) -> PlanSpec:
    return PlanSpec(
        origin=PlanOrigin(plan.origin),
        lineage_id=plan.lineage,
        symbol=plan.symbol,
        side=PositionDirection(plan.side),
        action=PlanAction(plan.action),
        authority=AuthorityKind(plan.authority),
        created_at_ms=plan.created_at,
        activated_at_ms=plan.activated_at,
        valid_until_ms=plan.valid_until,
        max_entries=plan.max_entries,
        arm=tuple(product_predicate(p) for p in plan.arm),
        arm_window_s=plan.arm_window_s,
        trigger_all=tuple(product_predicate(p) for p in plan.trig_all),
        trigger_any=tuple(product_predicate(p) for p in plan.trig_any),
        invalidation=tuple(product_predicate(p) for p in plan.inv),
        rv=plan.rv,
    )


def paired(plan: oracle.Plan) -> tuple[oracle.Plan, AdmittedPlan]:
    """The oracle plan renamed to the product's id, and the admitted product plan.

    A plan the product refuses fails the test: a test plan must be valid in both.
    """
    admitted = admit_plan(product_spec(plan))
    if isinstance(admitted, PlanRefusal):
        pytest.fail(f"{plan.plan_id} refused by the product: {admitted.faults}")
    return replace(plan, plan_id=admitted.plan_id), admitted


def product_sheet(sheet: oracle.Sheet) -> ArmingSheet:
    entries = tuple(
        ArmingEntry(
            lineage_id=entry.lineage_id,
            scope_kind=ScopeKind(entry.scope_kind),
            scope_value=entry.scope_value,
            state=ArmState(entry.state),
            sides=ArmSides(entry.sides),
            size_factor=Decimal(entry.size_factor),
            valid_minutes=entry.valid_minutes,
            rationale_code=RationaleCode(entry.rationale_code),
        )
        for entry in sheet.entries
    )
    excluded = tuple(
        ExcludedSymbol(symbol, ExclusionReason(reason)) for symbol, reason in sheet.excluded
    )
    return ArmingSheet(
        sheet.arm_id,
        sheet.decided_at_exch,
        sheet.discussion_ref,
        entries,
        excluded,
        sheet.disarm_all,
    )


def _frame(event: oracle.Event) -> BarFrame:
    """The timeframe a fact or a state is published at (an empty ``tf`` is NONE)."""
    return BarFrame(event.tf) if event.tf else BarFrame.NONE


def _held(event: oracle.Event) -> TriggerEvent:
    head = (event.seq, event.E, event.rx)
    if event.type == "fact":
        if not event.unit:
            pytest.fail(f"the oracle fact {event.name} at seq {event.seq} names no unit")
        unit = PredicateUnit(event.unit)
        return FactUpdate(
            *head,
            event.symbol,
            FactName(event.name),
            _frame(event),
            event.window_s,
            Decimal(event.value),
            unit,
            event.exact,
        )
    if event.type == "state":
        kind = PredicateKind.BTC_SHOCK if event.name == "BTC_STATE" else PredicateKind(event.name)
        return StateUpdate(*head, event.symbol, kind, _frame(event), event.value)
    if event.name == "CELL":
        scope = CELL_SCOPE_PREFIX + event.symbol
        return GuardUpdate(*head, scope, GuardName.DATA_OK, event.value == "ON")
    return GuardUpdate(*head, event.symbol, GuardName(event.name), event.value == "TRUE")


def product_event(event: oracle.Event) -> TriggerEvent:  # noqa: PLR0911 - one return per type
    head = (event.seq, event.E, event.rx)
    if event.type == "trade":
        return LastTrade(*head, event.symbol, Decimal(event.p))
    if event.type == "book":
        return BookTop(*head, event.symbol, Decimal(event.bid), Decimal(event.ask), event.strict)
    if event.type == "mark":
        return MarkUpdate(
            *head, event.symbol, Decimal(event.p), Decimal(event.i), Decimal(event.r), event.T
        )
    if event.type == "bar":
        return BarUpdate(
            *head,
            event.symbol,
            BarFrame(event.tf),
            event.open_ms,
            event.close_ms,
            Decimal(event.q),
            Decimal(event.Q),
            event.closed,
        )
    if event.type == "gap":
        sources = frozenset(PriceSource(s) for s in event.sources) or DEFAULT_SOURCES
        return StreamGap(*head, event.symbol, sources)
    if event.type == "tick":
        return ClockTick(*head)
    return _held(event)


@dataclass(frozen=True)
class World:
    """What the oracle Evaluator takes besides plans and events, for both sides (the fire margin
    is the key plans.fire_margin_ms, 500 unless a test says otherwise). ``covered_until_ms``
    is the end of the event calendar's coverage (None: no calendar was given, so C5 is UNKNOWN)."""

    sheets: tuple[oracle.Sheet, ...] = ()
    catalogue: frozenset[str] = frozenset()
    families: Mapping[str, str] | None = None
    clusters: Mapping[str, str] | None = None
    event_windows: tuple[tuple[int, int], ...] = ()
    fire_margin_ms: int = DEFAULT_FIRE_MARGIN_MS
    covered_until_ms: int | None = None


def _cell(plan: oracle.Plan, events: Sequence[oracle.Event]) -> CellState:
    cells = [
        e.value
        for e in events
        if e.type == "guard" and e.name == "CELL" and e.symbol == plan.lineage
    ]
    return CellState.OFF if cells and cells[-1] == "OFF" else CellState.ON


def context_for(plan: oracle.Plan, events: Sequence[oracle.Event], world: World) -> PlanContext:
    families, clusters = world.families or {}, world.clusters or {}
    cost = PASSING_COST
    params = TriggerParams(fire_margin_ms=world.fire_margin_ms)
    if plan.cost is not None:
        cost = CostFacts(
            Decimal(plan.cost.tp1_dist), Decimal(plan.cost.c_rt), Decimal(plan.cost.d_stop)
        )
        params = replace(params, kappa=Decimal(plan.cost.kappa))
    coverage = CoverageFacts(
        sheets=tuple(product_sheet(sheet) for sheet in world.sheets),
        catalogue=world.catalogue,
        family=families.get(plan.symbol, "CRYPTO"),
        cluster=clusters.get(plan.symbol, "NONE"),
        params=ArmingParams(),
    )
    windows = tuple(EventWindow(a, b) for a, b in world.event_windows)
    return PlanContext(
        AdaptCell(_cell(plan, events), plan.adapt_set_id),
        cost,
        coverage,
        windows,
        params,
        world.covered_until_ms,
    )


def oracle_run(
    plans: Sequence[oracle.Plan], events: Sequence[oracle.Event], world: World
) -> list[oracle.Decision]:
    evaluator = oracle.Evaluator(
        plans,
        sheets=world.sheets,
        catalogue=world.catalogue,
        families=dict(world.families or {}),
        clusters=dict(world.clusters or {}),
        event_windows=world.event_windows,
        covered_until=world.covered_until_ms,
        fire_margin_ms=world.fire_margin_ms,
    )
    return evaluator.run(events)


def product_run(
    plans: Sequence[oracle.Plan], events: Sequence[oracle.Event], world: World
) -> tuple[Decision, ...]:
    """The product's decisions for oracle plans (already paired) on the same stream."""
    admitted: list[AdmittedPlan] = []
    contexts: dict[str, PlanContext] = {}
    for plan in plans:
        renamed, product = paired(plan)
        if renamed.plan_id != plan.plan_id:
            pytest.fail("pass plans through paired() first")
        admitted.append(product)
        contexts[product.plan_id] = context_for(plan, events, world)
    return run_plans(admitted, [product_event(event) for event in events], contexts)


@dataclass(frozen=True)
class BothRuns:
    oracle_rows: list[list[object]]
    product_rows: list[list[object]]
    oracle_hash: str
    product_hash: str
    product: tuple[Decision, ...]


def run_both(
    plans: Sequence[oracle.Plan],
    events: Sequence[oracle.Event],
    world: World = World(),  # noqa: B008
) -> BothRuns:
    """Both evaluators on one stream, with the plans renamed to the product's ids."""
    renamed = [paired(plan)[0] for plan in plans]
    expected = oracle_run(renamed, events, world)
    actual = product_run(renamed, events, world)
    return BothRuns(
        oracle.decision_rows(expected),
        [decision.row() for decision in actual],
        oracle.decisions_hash(expected),
        decisions_digest(actual),
        actual,
    )


def kinds_of(rows: Sequence[Sequence[object]], plan_id: str | None = None) -> list[str]:
    """``KIND`` or ``KIND:code`` of each row (of one plan when ``plan_id`` is given)."""
    return [
        f"{row[2]}:{row[3]}" if row[3] else str(row[2])
        for row in rows
        if plan_id is None or row[1] == plan_id
    ]
