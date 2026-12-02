"""Plan-to-intent originals and journal DATA; these fixtures attest no authority issuer.

Public builders are shared by the execution-book tests. RegisteredAuthority and
Arming coverage here are explicit test DATA, never a financial grant or dispatch.
"""

import base64
import hashlib
import json
from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest

from tests.unit.trigger.support.plans import spec
from trader_domain.arming import Authority, ScopeKind
from trader_domain.contract_family import ContractFamily
from trader_domain.guard_wire import AuthorityKind as RegisteredKind
from trader_domain.guard_wire import AuthoritySide, RegisteredAuthority
from trader_domain.plan_eval import INITIAL_STATE, intent_of_plan
from trader_domain.plan_intent import PlanAuthority, PlanIntentIds, PlanIntentInputs
from trader_domain.plan_records import (
    ExecutionPlanRecord,
    ExecutionPlanRequest,
    ExecutionPlanStatus,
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


def changed_template(inputs: PlanIntentInputs, **changes: Any) -> PlanIntentInputs:
    """Revalidate real schema operands instead of bypassing a model constructor."""
    document = inputs.template.model_dump(mode="json")
    document.update(changes)
    return PlanIntentInputs(
        **{
            **{name: getattr(inputs, name) for name in type(inputs).model_fields},
            "template": TradeIntent.model_validate(document),
        }
    )


def test_intent_is_new_with_supplied_strategy_and_independent_identity_oracle() -> None:
    plan, authority, inputs, ids = intent_case()
    result = intent_of_plan(plan, authority, inputs, ids)
    assert (result.trade_ref, result.target_ref, result.leg) == ("NEW", "NONE", 0)
    assert result.trigger_ref == f"{plan.plan_id}#7"
    assert result.strategy_version_id == "brk_vol@v1.2#9f3a1c22"
    assert plan.spec.rv == "rv_test"
    assert result.decision_id == "arm_01JB0000000000000000000000"
    assert result.opportunity_id == "opp_01JC0000000000000000000000"
    body = {
        "v": 2,
        "strategy_version_id": "brk_vol@v1.2#9f3a1c22",
        "book": "PAPER",
        "venue": "USD_M",
        "symbol": "ETHUSDT",
        "action": "ENTER_LONG",
        "trade_ref": "NEW",
        "target_ref": "NONE",
        "trigger_ref": f"{plan.plan_id}#7",
        "leg": 0,
    }
    wire = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )
    encoded = base64.b32encode(hashlib.sha256(wire).digest()).decode("ascii")
    crockford = encoded.translate(
        str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567", "0123456789ABCDEFGHJKMNPQRSTVWXYZ")
    )
    assert result.intent_id == "ti_" + crockford[:26]
    assert result.created_utc_ns == NOW_NS
    assert inputs.template.trigger_ref == "original_template"


def test_same_occurrence_replays_identity_and_next_occurrence_is_distinct() -> None:
    plan, authority, inputs, ids = intent_case()
    first = intent_of_plan(plan, authority, inputs, ids)
    replay_inputs = PlanIntentInputs(
        **{
            **{name: getattr(inputs, name) for name in type(inputs).model_fields},
            "now_utc_ns": NOW_NS + 1,
        }
    )
    replay = intent_of_plan(plan, authority, replay_inputs, ids)
    next_ids = PlanIntentIds(**{**ids.model_dump(), "occurrence": 8})
    following = intent_of_plan(plan, authority, inputs, next_ids)
    assert replay.intent_id == first.intent_id
    assert replay.created_utc_ns == first.created_utc_ns + 1
    assert following.trigger_ref == f"{plan.plan_id}#8"
    assert following.intent_id != first.intent_id


def test_authority_narrows_record_deadline_and_factor_without_restamping_grant() -> None:
    plan, authority, inputs, ids = intent_case()
    result = intent_of_plan(plan, authority, inputs, ids)
    assert authority.factor == Decimal("0.5")
    assert authority.not_after(plan) == (PLAN_AT_MS + 240_000) * 1_000_000
    assert result.authority_valid_until_utc_ns == (PLAN_AT_MS + 300_000) * 1_000_000
    assert result.authority_scope == authority.scope
    assert result.entry_price == Decimal(2000)
    assert result.sizing is not None
    assert result.sizing.value == Decimal("0.001")
    assert result.protection is not None
    assert result.protection.stop is not None
    assert result.protection.stop.trigger_price == Decimal(1900)


@pytest.mark.parametrize("field", ["symbols", "sides", "families", "excluded_symbols"])
def test_authority_scope_must_equal_the_registered_lookup(field: str) -> None:
    _plan, authority, _inputs, _ids = intent_case()
    changes: dict[str, Any] = {
        "symbols": ("BTCUSDT",),
        "sides": (AuthoritySide.SHORT,),
        "families": (),
        "excluded_symbols": ("ETHUSDT",),
    }
    if field == "families":
        changes[field] = (ContractFamily.CRYPTO_PERPETUAL,)
    row = replace(authority.registered, **{field: changes[field]})
    with pytest.raises(ValueError, match="scope/factor/expiry"):
        PlanAuthority(
            reference=authority.reference,
            registered=row,
            scope=authority.scope,
            coverage=authority.coverage,
        )


@pytest.mark.parametrize("change", ["reference", "expiry", "factor"])
def test_current_coverage_can_only_narrow_the_registered_grant(change: str) -> None:
    _plan, authority, _inputs, _ids = intent_case()
    assert authority.coverage is not None
    changes: dict[str, dict[str, Any]] = {
        "reference": {"arm_id": "arm_01JA0000000000000000000000"},
        "expiry": {"valid_until_ms": REGISTERED_UNTIL_MS + 1},
        "factor": {"size_factor": Decimal(1)},
    }
    widened = replace(authority.coverage, **changes[change])
    with pytest.raises(ValueError, match="only narrow"):
        PlanAuthority(
            reference=authority.reference,
            registered=authority.registered,
            scope=authority.scope,
            coverage=widened,
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("strategy_version_id", "brk_vol@v1.3#9f3a1c22"),
        ("decision_id", "arm_01JA0000000000000000000000"),
        ("authority_ref", "arm_01JA0000000000000000000000"),
        ("authority_valid_until_utc_ns", (REGISTERED_UNTIL_MS + 1) * 1_000_000),
    ],
)
def test_registry_and_authority_identity_mismatch_is_refused(field: str, value: object) -> None:
    plan, authority, inputs, ids = intent_case()
    changed = changed_template(inputs, **{field: value})
    with pytest.raises(ValueError, match="do not match"):
        intent_of_plan(plan, authority, changed, ids)


@pytest.mark.parametrize("value", ["IOC", "FOK", "GTC"])
def test_normal_entries_require_post_only_templates(value: str) -> None:
    plan, authority, inputs, ids = intent_case()
    changed = changed_template(inputs, time_in_force=value)
    with pytest.raises(ValueError, match="post-only"):
        intent_of_plan(plan, authority, changed, ids)


def test_missing_sizing_is_refused_by_the_original_intent_schema() -> None:
    _plan, _authority, inputs, _ids = intent_case()
    with pytest.raises(ValueError, match="sizing is required"):
        changed_template(inputs, sizing=None)


def test_missing_stop_cannot_become_a_plan_entry() -> None:
    plan, authority, inputs, ids = intent_case()
    changed = changed_template(
        inputs, protection={"stop": None, "take_profits": [], "trailing": None}
    )
    with pytest.raises(ValueError, match="protective stop"):
        intent_of_plan(plan, authority, changed, ids)


def test_code_rule_needs_coverage_and_brain_plan_uses_its_registered_plan() -> None:
    plan, authority, inputs, ids = intent_case()
    without = PlanAuthority(
        reference=authority.reference,
        registered=authority.registered,
        scope=authority.scope,
        coverage=None,
    )
    with pytest.raises(ValueError, match="current ArmingBook coverage"):
        intent_of_plan(plan, without, inputs, ids)
    brain_plan, brain_authority, brain_inputs, brain_ids = intent_case(origin=PlanOrigin.BRAIN_PLAN)
    produced = intent_of_plan(brain_plan, brain_authority, brain_inputs, brain_ids)
    assert produced.authority_ref == "dec_01JA0000000000000000000000"
    assert brain_authority.not_after(brain_plan) == (PLAN_AT_MS + 300_000) * 1_000_000


def test_activation_and_expiry_are_original_inclusive_and_exclusive_boundaries() -> None:
    plan, authority, inputs, ids = intent_case()
    before = PlanIntentInputs(
        **{
            **{name: getattr(inputs, name) for name in type(inputs).model_fields},
            "now_utc_ns": PLAN_AT_MS * 1_000_000 - 1,
        }
    )
    with pytest.raises(ValueError, match="not activated"):
        intent_of_plan(plan, authority, before, ids)
    at = PlanIntentInputs(
        **{
            **{name: getattr(inputs, name) for name in type(inputs).model_fields},
            "now_utc_ns": PLAN_AT_MS * 1_000_000,
        }
    )
    assert intent_of_plan(plan, authority, at, ids).created_utc_ns == PLAN_AT_MS * 1_000_000
    last = authority.not_after(plan) - MARGIN_NS
    inside = PlanIntentInputs(
        **{
            **{name: getattr(inputs, name) for name in type(inputs).model_fields},
            "now_utc_ns": last - 1,
        }
    )
    assert intent_of_plan(plan, authority, inside, ids).created_utc_ns == last - 1
    expired = PlanIntentInputs(
        **{
            **{name: getattr(inputs, name) for name in type(inputs).model_fields},
            "now_utc_ns": last,
        }
    )
    with pytest.raises(ValueError, match="expired"):
        intent_of_plan(plan, authority, expired, ids)


def test_execution_request_and_record_roundtrip_preserve_data_without_approval() -> None:
    request, record = execution_request(), execution_record()
    decoded_request = ExecutionPlanRequest.model_validate_json(request.model_dump_json())
    decoded = ExecutionPlanRecord.model_validate_json(record.model_dump_json())
    assert decoded_request == request
    assert decoded == record
    assert decoded.status is ExecutionPlanStatus.TRIGGERED
    assert decoded.fire_seq == 7
    assert decoded.fire_ref_price == Decimal(2000)
    assert decoded.fire_adapt_set_id == "ads_01JC0000000000000000000000"
    assert decoded.intent is not None
    assert decoded.intent.trigger_ref == f"{decoded.plan_id}#7"
    assert decoded.not_after_utc_ns == (PLAN_AT_MS + 240_000) * 1_000_000
    assert not {"approval", "reservation_id", "risk_verdict"}.intersection(
        json.loads(record.model_dump_json())
    )


@pytest.mark.parametrize(
    "change", ["authority", "intent", "fire_seq", "fire_ref_price", "fire_adapt_set_id", "deadline"]
)
def test_triggered_record_requires_observed_authority_original_fire_and_deadline(
    change: str,
) -> None:
    record = execution_record()
    document = record.model_dump()
    document.update(
        request=record.request,
        authority=record.authority,
        evaluator_state=record.evaluator_state,
        intent=record.intent,
    )
    if change == "deadline":
        document["not_after_utc_ns"] = (PLAN_UNTIL_MS + 1) * 1_000_000
    else:
        document[change] = None
    with pytest.raises(ValueError, match=r"authority|fire|never extends"):
        ExecutionPlanRecord.model_validate(document)


def test_actual_op2_fields_preserve_recorded_deadline_factor_and_identity() -> None:
    plan, authority, inputs, ids = intent_case()
    result = intent_of_plan(plan, authority, inputs, ids)
    assert result.lineage_id == "lin_test"
    assert result.plan_id == plan.plan_id
    assert result.budget_class is not None
    assert result.budget_class.value == "FAST"
    assert result.authority_size_factor == Decimal("0.5")
    assert result.not_after_utc_ns == (PLAN_AT_MS + 240_000) * 1_000_000
    assert result.authority_valid_until_utc_ns == (PLAN_AT_MS + 300_000) * 1_000_000
    assert result.fire_ref_price == Decimal(2000)
    assert result.adapt_set_id == "ads_01JC0000000000000000000000"
    document = json.loads(result.model_dump_json())
    assert document["authority_size_factor"] == "0.5"
    assert document["fire_ref_price"] == "2000"
    assert document["not_after_utc_ns"] == (PLAN_AT_MS + 240_000) * 1_000_000
    assert inputs.template.not_after_utc_ns is None
    assert inputs.template.plan_id is None
    # Price/clock/provenance are recorded revisions, never new identity operands.
    changed = PlanIntentInputs(
        template=inputs.template,
        now_utc_ns=inputs.now_utc_ns + 1,
        fire_ref_price=Decimal(2001),
        adapt_set_id="genesis",
        authority_margin_ns=inputs.authority_margin_ns,
    )
    revised = intent_of_plan(plan, authority, changed, ids)
    assert revised.intent_id == result.intent_id
    assert revised.fire_ref_price == Decimal(2001)
    assert revised.adapt_set_id == "genesis"
    assert revised.not_after_utc_ns == result.not_after_utc_ns


def test_plan_authority_uses_original_normal_budget_and_json_money_codec() -> None:
    plan, authority, inputs, ids = intent_case(origin=PlanOrigin.BRAIN_PLAN)
    result = intent_of_plan(plan, authority, inputs, ids)
    assert result.budget_class is not None
    assert result.budget_class.value == "NORMAL"
    assert result.authority_size_factor == Decimal("0.75")
    assert result.not_after_utc_ns == (PLAN_AT_MS + 300_000) * 1_000_000
    assert result.sizing == inputs.template.sizing
    assert result.protection == inputs.template.protection
    assert result.entry_price == inputs.template.entry_price


@pytest.mark.parametrize("book", ["BACKTEST", "SIMULATION", "PAPER"])
def test_producer_preserves_explicit_book_with_its_registered_plan_authority(book: str) -> None:
    plan, authority, inputs, ids = intent_case(origin=PlanOrigin.BRAIN_PLAN)
    actual = changed_template(inputs, book=book)
    result = intent_of_plan(plan, authority, actual, ids)
    assert result.book.value == book
    assert result.authority_ref == authority.reference
    assert result.budget_class is not None
    assert result.budget_class.value == "NORMAL"


@pytest.mark.parametrize("book", ["BACKTEST", "SIMULATION"])
def test_original_lab_assumed_kind_needs_actual_registered_operands_and_only_virtual_books(
    book: str,
) -> None:
    plan, authority, inputs, ids = intent_case()
    virtual = changed_template(inputs, book=book, authority_kind="LAB_ASSUMED_ARMED")
    actual = PlanAuthority(
        reference=authority.reference,
        registered=authority.registered,
        scope=authority.scope,
        coverage=None,
    )
    result = intent_of_plan(plan, actual, virtual, ids)
    assert result.book.value == book
    assert result.authority_kind is not None
    assert result.authority_kind.value == "LAB_ASSUMED_ARMED"
    assert result.authority_ref == "arm_01JB0000000000000000000000"
    assert result.budget_class is not None
    assert result.budget_class.value == "FAST"
    assert result.not_after_utc_ns == (PLAN_AT_MS + 300_000) * 1_000_000


@pytest.mark.parametrize("book", ["PAPER", "LIVE"])
def test_original_p4_rule_refuses_lab_assumption_in_real_authority_books(book: str) -> None:
    plan, authority, inputs, ids = intent_case()
    actual = changed_template(inputs, book=book, authority_kind="LAB_ASSUMED_ARMED")
    with pytest.raises(ValueError, match="not admissible"):
        intent_of_plan(plan, authority, actual, ids)
