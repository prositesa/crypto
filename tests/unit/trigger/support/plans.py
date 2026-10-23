"""Builders of predicates and plans for the trigger tests (product types and oracle records)."""

from dataclasses import replace
from decimal import Decimal
from typing import Final

from tests.unit.trigger.oracles import fraction_eval as oracle
from trader_domain.exchange_models import PositionDirection
from trader_domain.plan_vocab import (
    BarFrame,
    PlanAction,
    PlanOrigin,
    PlanSpec,
    Predicate,
    PredicateKind,
    PredicateOp,
    PredicateUnit,
    PriceSource,
)
from trader_domain.risk_intent import AuthorityKind

T0: Final = 1_792_000_000_000 - 1_792_000_000_000 % 60_000
"""A whole minute (2026-10-14 UTC), the oracle self-test's time axis."""
SYMBOL: Final = "ETHUSDT"
LINEAGE: Final = "lin_test"
BRAIN_MIN_LIFE_MS: Final = 60_000


def pred(  # noqa: PLR0913 - the nine fields of the flat record
    kind: PredicateKind,
    op: PredicateOp,
    value: str,
    unit: PredicateUnit,
    *,
    symbol: str = "NONE",
    source: PriceSource = PriceSource.NONE,
    tf: BarFrame = BarFrame.NONE,
    window_s: int = 0,
    ref: str = "NONE",
) -> Predicate:
    return Predicate(kind, symbol, source, tf, window_s, op, Decimal(value), unit, ref)


def cross_up(level: str, source: PriceSource = PriceSource.LAST) -> Predicate:
    return pred(PredicateKind.PRICE_CROSS, PredicateOp.CROSS_UP, level, PredicateUnit.PRICE, source=source)


def spec(  # noqa: PLR0913 - every field a test may change
    trigger_all: tuple[Predicate, ...] = (),
    *,
    trigger_any: tuple[Predicate, ...] = (),
    invalidation: tuple[Predicate, ...] = (),
    arm: tuple[Predicate, ...] = (),
    arm_window_s: int = 0,
    origin: PlanOrigin = PlanOrigin.BRAIN_PLAN,
    action: PlanAction = PlanAction.ENTRY,
    side: PositionDirection = PositionDirection.LONG,
    created: int = T0,
    activated: int = T0,
    until: int = T0 + 600_000,
    margin: int = 0,
) -> PlanSpec:
    authority = AuthorityKind.PLAN if origin is PlanOrigin.BRAIN_PLAN else AuthorityKind.ARMING
    return PlanSpec(
        origin=origin,
        lineage_id=LINEAGE,
        symbol=SYMBOL,
        side=side,
        action=action,
        authority=authority,
        created_at_ms=created,
        activated_at_ms=activated,
        valid_until_ms=until,
        fire_margin_ms=margin,
        max_entries=1,
        arm=arm,
        arm_window_s=arm_window_s,
        trigger_all=trigger_all or (cross_up("2000"),),
        trigger_any=trigger_any,
        invalidation=invalidation,
        rv="rv_test",
    )


def oplan(  # noqa: PLR0913 - the oracle plan's fields a test sets
    plan_id: str,
    trig_all: tuple[oracle.Pred, ...],
    *,
    symbol: str = SYMBOL,
    side: str = "LONG",
    activated: int = T0,
    until: int = T0 + 600_000,
    **fields: object,
) -> oracle.Plan:
    """An oracle plan the product admits too: a brain plan (authority PLAN) unless ``origin``
    says otherwise, created early enough to live at least 60 s."""
    base = oracle.Plan(
        plan_id,
        symbol,
        side,
        trig_all,
        origin="BRAIN_PLAN",
        created_at=min(activated, until - BRAIN_MIN_LIFE_MS),
        activated_at=activated,
        valid_until=until,
    )
    return replace(base, **fields)  # type: ignore[arg-type]


def ocross(level: str, op: str = "CROSS_UP", source: str = "LAST", symbol: str = "NONE") -> oracle.Pred:
    return oracle.Pred("PRICE_CROSS", op, level, "PRICE", symbol=symbol, source=source)
