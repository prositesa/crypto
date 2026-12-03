"""Original closed-bar kernel and registered virtual-rule context, using synthetic DATA.

The authority fixtures use the existing validated intent/registered-row constructors.
They create no PAPER/LIVE grant and make no real registration or financial-admission claim.
"""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest
from pydantic import TypeAdapter

from tests.unit.lab.test_recorded_job import decode, packet
from tests.unit.risk.engine_support import registered_for
from tests.unit.risk.support import make_intent
from tests.unit.trigger.support.plans import pred
from trader_domain.arming import Authority, ScopeKind
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import PositionDirection
from trader_domain.guard_wire import AuthorityKind as RegisteredKind
from trader_domain.guard_wire import AuthoritySide
from trader_domain.plan_eval import (
    BASELINE_BARS,
    BarUpdate,
    ClockTick,
    ClosedBar,
    Decision,
    DecisionKind,
    GuardName,
    GuardUpdate,
    LastTrade,
    PlanContext,
    PlanState,
    SkipCode,
    Tri,
    TriggerEvent,
    TriggerTape,
    VirtualRuleAuthority,
    closed_bar_condition,
    evaluate,
    run_plans,
)
from trader_domain.plan_intent import PlanAuthority
from trader_domain.plan_vocab import (
    AdmittedPlan,
    BarFrame,
    PlanOrigin,
    PredicateKind,
    PredicateOp,
    PredicateUnit,
    admit_plan,
)
from trader_domain.risk_intent import AuthorityKind, RiskBook
from trader_domain.venues import venue_of
from trader_lab.job import recorded_wire


def virtual_case() -> tuple[AdmittedPlan, tuple[TriggerEvent, ...], PlanContext]:
    """Retain the original concrete publication stream; bind an actual typed LAB assumption."""
    recording, _ = packet()
    original = decode(recording)
    prior = original.plans[0]
    plan = admit_plan(replace(prior.spec, origin=PlanOrigin.RULE, authority=AuthorityKind.ARMING))
    assert isinstance(plan, AdmittedPlan)
    reference = "arm_" + "0" * 26
    template = make_intent(
        book="BACKTEST",
        authority_kind="LAB_ASSUMED_ARMED",
        authority_ref=reference,
        decision_id=reference,
        reference_symbol=plan.spec.symbol,
        authority_valid_until_utc_ns=plan.spec.valid_until_ms * NS_PER_MS,
    )
    assert template.authority_scope is not None
    grant = PlanAuthority(
        reference=reference,
        registered=registered_for(template),
        scope=template.authority_scope,
        coverage=None,
    )
    virtual = VirtualRuleAuthority(
        book=RiskBook.BACKTEST,
        kind=AuthorityKind.LAB_ASSUMED_ARMED,
        authority=grant,
        key=template.instrument_key,
        family=ContractFamily.CRYPTO_PERPETUAL,
    )
    context = original.contexts[prior.plan_id]
    context = replace(
        context,
        coverage=replace(context.coverage, catalogue=frozenset({plan.spec.lineage_id})),
        virtual_rule_authority=virtual,
    )
    return plan, original.triggers, context


def decisions(
    plan: AdmittedPlan, events: tuple[TriggerEvent, ...], context: PlanContext
) -> tuple[Decision, ...]:
    return run_plans((plan,), events, {plan.plan_id: context})


@pytest.mark.parametrize(
    ("recent", "baseline", "count", "lag_ms", "expected"),
    [
        (Decimal(200), Decimal(100), BASELINE_BARS + 1, 0, Tri.TRUE),
        (Decimal(100), Decimal(100), BASELINE_BARS + 1, 0, Tri.FALSE),
        (Decimal(200), Decimal(0), BASELINE_BARS + 1, 0, Tri.UNKNOWN),
        (Decimal(200), Decimal(100), BASELINE_BARS, 0, Tri.UNKNOWN),
        (Decimal(200), Decimal(100), BASELINE_BARS + 1, 70_001, Tri.UNKNOWN),
    ],
)
def test_public_volume_condition_matches_actual_plan_evaluation_on_original_closed_bars(
    recent: Decimal, baseline: Decimal, count: int, lag_ms: int, expected: Tri
) -> None:
    recording, _ = packet()
    original = decode(recording)
    predicate = pred(
        PredicateKind.VOLUME_RATIO,
        PredicateOp.GE,
        "1.5",
        PredicateUnit.RATIO,
        tf=BarFrame.M1,
        window_s=60,
    )
    frame_ms = BarFrame.M1.milliseconds
    now_ms = count * frame_ms + lag_ms
    prior = original.plans[0]
    plan = admit_plan(
        replace(
            prior.spec,
            created_at_ms=0,
            activated_at_ms=0,
            valid_until_ms=now_ms + frame_ms,
            trigger_all=(predicate,),
        )
    )
    assert isinstance(plan, AdmittedPlan)
    context = original.contexts[prior.plan_id]
    tape = TriggerTape()
    for index in range(count):
        opening = index * frame_ms
        volume = recent if index == count - 1 else baseline
        tape.ingest(
            BarUpdate(
                index,
                opening + frame_ms - 1,
                opening + frame_ms,
                plan.spec.symbol,
                BarFrame.M1,
                opening,
                opening + frame_ms - 1,
                volume,
                Decimal(0),
                closed=True,
            )
        )
    held = tape.closed_bars(plan.spec.symbol, BarFrame.M1, now_ms)
    event = ClockTick(count, now_ms, now_ms)
    tape.ingest(event)
    direct = closed_bar_condition(predicate, held, now_ms, bar_grace_ms=context.params.bar_grace_ms)
    result = evaluate(plan, PlanState(previous=Tri.FALSE), tape, event, context)
    assert direct is expected
    assert result.state.previous is direct
    # Future DATA never changes the actual as-of prefix served by the tape.
    future = ClosedBar(now_ms + frame_ms, now_ms + 2 * frame_ms - 1, Fraction(10_000), Fraction(0))
    assert (
        closed_bar_condition(
            predicate, (*held, future), now_ms, bar_grace_ms=context.params.bar_grace_ms
        )
        is direct
    )


def test_registered_backtest_assumption_produces_real_rule_fire_without_arming_sheet() -> None:
    plan, events, context = virtual_case()
    assert context.coverage.sheets == ()
    assert context.virtual_rule_authority is not None
    assert context.virtual_rule_authority.authority.coverage is None
    rows = decisions(plan, events, context)
    assert tuple(row.kind for row in rows) == (DecisionKind.FIRE,)
    assert rows[0].authority is None
    legacy = decisions(plan, events, replace(context, virtual_rule_authority=None))
    assert tuple(row.kind for row in legacy) == (DecisionKind.SKIP,)
    assert legacy[0].code == SkipCode.G9_NOT_ARMED.value


@pytest.mark.parametrize("fault", ["symbol", "side", "venue", "catalogue"])
def test_virtual_registration_scope_and_native_venue_are_checked_at_original_evaluation(
    fault: str,
) -> None:
    plan, events, context = virtual_case()
    virtual = context.virtual_rule_authority
    assert virtual is not None
    authority = virtual.authority
    if fault == "symbol":
        other = "ETHUSDT" if plan.spec.symbol != "ETHUSDT" else "BTCUSDT"
        authority = authority.model_copy(
            update={
                "scope": authority.scope.model_copy(update={"symbols": (other,)}),
                "registered": replace(authority.registered, symbols=(other,)),
            }
        )
    elif fault == "side":
        other_side = (
            PositionDirection.SHORT
            if plan.spec.side is PositionDirection.LONG
            else PositionDirection.LONG
        )
        authority = authority.model_copy(
            update={
                "scope": authority.scope.model_copy(update={"sides": (other_side,)}),
                "registered": replace(
                    authority.registered, sides=(AuthoritySide(other_side.value),)
                ),
            }
        )
    elif fault == "venue":
        authority = authority.model_copy(
            update={
                "registered": replace(
                    authority.registered, exclude_venues=(venue_of(virtual.key.segment),)
                ),
            }
        )
    else:
        context = replace(context, coverage=replace(context.coverage, catalogue=frozenset()))
    authority = PlanAuthority.model_validate(authority)
    context = replace(context, virtual_rule_authority=replace(virtual, authority=authority))
    rows = decisions(plan, events, context)
    assert tuple(row.kind for row in rows) == (DecisionKind.SKIP,)
    assert rows[0].code == SkipCode.G9_NOT_ARMED.value


def test_virtual_authority_expiry_is_exclusive_at_the_original_receipt_clock() -> None:
    plan, original, context = virtual_case()
    last = original[-1]
    assert isinstance(last, LastTrade)
    receipt = last.exch_ms + 1
    events = (*original[:-1], replace(last, receipt_ms=receipt))
    virtual = context.virtual_rule_authority
    assert virtual is not None
    grant = virtual.authority
    expired = grant.model_copy(
        update={
            "registered": replace(grant.registered, valid_until_utc_ns=receipt * NS_PER_MS),
        }
    )
    context = replace(
        context,
        virtual_rule_authority=replace(virtual, authority=PlanAuthority.model_validate(expired)),
    )
    rows = decisions(plan, events, context)
    assert tuple(row.kind for row in rows) == (DecisionKind.SKIP,)
    assert rows[0].code == SkipCode.G9_ARMING_EXPIRED.value
    assert events[-1].exch_ms == last.exch_ms
    assert events[-1].receipt_ms == receipt


def test_virtual_grant_does_not_bypass_original_quality_guard() -> None:
    plan, original, context = virtual_case()
    events = tuple(
        replace(event, holds=False)
        if isinstance(event, GuardUpdate)
        and event.scope == "GLOBAL"
        and event.guard is GuardName.DATA_OK
        else event
        for event in original
    )
    rows = decisions(plan, events, context)
    assert tuple(row.kind for row in rows) == (DecisionKind.SKIP,)
    assert rows[0].code == SkipCode.G1_DATA.value


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION, RiskBook.LIVE])
def test_virtual_rule_context_is_backtest_only(book: RiskBook) -> None:
    _, _, context = virtual_case()
    virtual = context.virtual_rule_authority
    assert virtual is not None
    with pytest.raises(ValueError, match="BACKTEST"):
        replace(virtual, book=book)


@pytest.mark.parametrize("kind", [AuthorityKind.PLAN, AuthorityKind.ARMING])
def test_virtual_context_requires_the_original_lab_assumed_kind(kind: AuthorityKind) -> None:
    _, _, context = virtual_case()
    virtual = context.virtual_rule_authority
    assert virtual is not None
    with pytest.raises(ValueError, match="registered BACKTEST grant"):
        replace(virtual, kind=kind)


@pytest.mark.parametrize("fault", ["reference", "registered_kind", "coverage"])
def test_virtual_context_requires_original_lab_reference_registry_kind_and_absent_coverage(
    fault: str,
) -> None:
    _, _, context = virtual_case()
    virtual = context.virtual_rule_authority
    assert virtual is not None
    authority = virtual.authority
    if fault == "reference":
        authority = authority.model_copy(update={"reference": "dec_" + "0" * 26})
    elif fault == "registered_kind":
        authority = authority.model_copy(
            update={"registered": replace(authority.registered, kind=RegisteredKind.PLAN)}
        )
    else:
        covering = Authority(
            authority.reference,
            authority.registered.valid_until_utc_ns // NS_PER_MS,
            ScopeKind.SYMBOL,
            authority.scope.symbols[0],
            authority.registered.size_factor,
        )
        authority = authority.model_copy(update={"coverage": covering})
    authority = PlanAuthority.model_validate(authority)
    with pytest.raises(ValueError, match="registered BACKTEST grant"):
        replace(virtual, authority=authority)


def test_legacy_context_canonical_wire_omits_the_absent_virtual_field() -> None:
    recording, _ = packet()
    original = decode(recording)
    context = original.contexts[original.plans[0].plan_id]
    assert context.virtual_rule_authority is None
    wire = recorded_wire(TypeAdapter(PlanContext), context)
    assert wire == recording.plans[0].context_wire
    fields = loads_strict(wire.encode("ascii"))
    assert isinstance(fields, dict)
    assert set(fields) == {"cell", "cost", "coverage", "calendar", "params", "covered_until_ms"}
    assert (
        recorded_wire(TypeAdapter(PlanContext), replace(context, virtual_rule_authority=None))
        == wire
    )
