"""Original P10 FIRE operands through its single production intent producer.

The three builder bodies and constants are exact a2d8ac8eaf test fixture source.
Registered/arming values are explicit codec DATA, never native admission proof.
"""

from decimal import Decimal

from tests.unit.trigger.support.plans import spec
from trader_domain.arming import Authority, ScopeKind
from trader_domain.guard_wire import AuthorityKind as RegisteredKind
from trader_domain.guard_wire import AuthoritySide, RegisteredAuthority
from trader_domain.plan_eval import INITIAL_STATE, intent_of_plan
from trader_domain.plan_intent import PlanAuthority, PlanIntentIds, PlanIntentInputs
from trader_domain.plan_records import (
    ExecutionPlanRecord,
    ExecutionPlanRequest,
    ExecutionPlanStatus,
    PendingPlanFire,
    PlanTransition,
)
from trader_domain.plan_vocab import AdmittedPlan, PlanOrigin, admit_plan
from trader_domain.risk_intent import AuthorityScope, TradeIntent

PLAN_AT_MS = 1_792_000_000_000

PLAN_UNTIL_MS = PLAN_AT_MS + 600_000

REGISTERED_UNTIL_MS = PLAN_AT_MS + 300_000

COVERAGE_UNTIL_MS = PLAN_AT_MS + 240_000

NOW_NS = (PLAN_AT_MS + 1_000) * 1_000_000

MARGIN_NS = 50_000_000

STRATEGY_ID = "brk_vol@v1.2#9f3a1c22"

ARMING_REF = "arm_01JB0000000000000000000000"

DECISION_REF = "dec_01JA0000000000000000000000"

OPPORTUNITY_REF = "opp_01JC0000000000000000000000"


def intent_case(
    *,
    origin: PlanOrigin = PlanOrigin.RULE,
) -> tuple[AdmittedPlan, PlanAuthority, PlanIntentInputs, PlanIntentIds]:
    """Fresh valid operands with independently supplied identities and money fields."""
    plan = admit_plan(
        spec(origin=origin, created=PLAN_AT_MS, activated=PLAN_AT_MS, until=PLAN_UNTIL_MS)
    )
    assert isinstance(plan, AdmittedPlan)
    reference = DECISION_REF if origin is PlanOrigin.BRAIN_PLAN else ARMING_REF
    kind = RegisteredKind.PLAN if origin is PlanOrigin.BRAIN_PLAN else RegisteredKind.ARMING
    scope = AuthorityScope.model_validate(
        {
            "symbols": ["ETHUSDT"],
            "clusters": [],
            "families": [],
            "excluded_symbols": [],
            "sides": ["LONG"],
        }
    )
    registered = RegisteredAuthority(
        kind=kind,
        symbols=("ETHUSDT",),
        families=(),
        excluded_symbols=(),
        exclude_venues=(),
        sides=(AuthoritySide.LONG,),
        size_factor=Decimal("0.75"),
        valid_until_utc_ns=REGISTERED_UNTIL_MS * 1_000_000,
    )
    covered = (
        None
        if origin is PlanOrigin.BRAIN_PLAN
        else Authority(reference, COVERAGE_UNTIL_MS, ScopeKind.SYMBOL, "ETHUSDT", Decimal("0.5"))
    )
    authority = PlanAuthority(
        reference=reference, registered=registered, scope=scope, coverage=covered
    )
    ids = PlanIntentIds(
        strategy_version_id=STRATEGY_ID,
        decision_id=reference,
        opportunity_id=OPPORTUNITY_REF,
        occurrence=7,
    )
    template = TradeIntent.model_validate(
        {
            "book": "PAPER",
            "origin": "AI",
            "strategy_version_id": STRATEGY_ID,
            "decision_id": reference,
            "opportunity_id": OPPORTUNITY_REF,
            "venue": "USD_M",
            "symbol": "ETHUSDT",
            "reference_symbol": "ETHUSDT",
            "action": "ENTER_LONG",
            "trade_ref": "NEW",
            "target_ref": "NONE",
            "trigger_ref": "original_template",
            "leg": 0,
            "order_kind": "LIMIT",
            "entry_price": "2000",
            "time_in_force": "GTX",
            "sizing": {"basis": "RISK_FRACTION", "value": "0.001"},
            "reduce_fraction": None,
            "leverage_request": None,
            "margin_type_pref": None,
            "protection": {
                "stop": {"trigger_price": "1900", "working_type": "MARK_PRICE"},
                "take_profits": [],
                "trailing": None,
            },
            "invalidation_price": "1890",
            "timeframe": "1h",
            "raw_confidence": None,
            "risk_reward": None,
            "expected_value_r": None,
            "evidence_refs": [],
            "authority_ref": reference,
            "authority_kind": kind.value,
            "authority_valid_until_utc_ns": REGISTERED_UNTIL_MS * 1_000_000,
            "authority_scope": scope,
            "created_utc_ns": NOW_NS - 1,
        }
    )
    inputs = PlanIntentInputs(
        template=template,
        now_utc_ns=NOW_NS,
        fire_ref_price=Decimal(2000),
        adapt_set_id="ads_01JC0000000000000000000000",
        authority_margin_ns=MARGIN_NS,
    )
    return plan, authority, inputs, ids


def execution_request() -> ExecutionPlanRequest:
    """Original conditional plan/template; no RiskGate result is fabricated."""
    plan, _authority, inputs, ids = intent_case()
    return ExecutionPlanRequest(
        plan=plan.spec,
        template=inputs.template,
        ids=ids,
        family="CRYPTO",
        cluster="L1",
        adapt_set_id="ads_01JC0000000000000000000000",
    )


def execution_record() -> ExecutionPlanRecord:
    """A decoded TRIGGERED DATA fixture with the actual deterministic producer."""
    plan, authority, inputs, ids = intent_case()
    return ExecutionPlanRecord(
        request=execution_request(),
        revision=2,
        status=ExecutionPlanStatus.TRIGGERED,
        observed_utc_ns=NOW_NS,
        authority=authority,
        not_after_utc_ns=COVERAGE_UNTIL_MS * 1_000_000,
        evaluator_state=INITIAL_STATE,
        fire_seq=7,
        fire_ref_price=inputs.fire_ref_price,
        fire_adapt_set_id=inputs.adapt_set_id,
        intent=intent_of_plan(plan, authority, inputs, ids),
        reason=None,
    )


def pending_fire() -> PendingPlanFire:
    """One actual production-built FIRE row, not evidence that TX1 committed."""
    record = execution_record()
    return PendingPlanFire(
        transitions=(PlanTransition(previous_revision=record.revision - 1, record=record),)
    )
