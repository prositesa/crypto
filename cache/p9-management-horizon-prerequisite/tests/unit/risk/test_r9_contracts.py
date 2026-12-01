"""R9's observed funding, guard bounds and sealed approval facts remain explicit and exact."""

from decimal import ROUND_UP, Context, Decimal, localcontext
from typing import Any

import pytest
from pydantic import ValidationError

from tests.unit.risk.support import (
    HASH_A,
    HASH_B,
    HASH_C,
    approval_fields,
    make_approval,
    make_intent,
    make_verdict,
    verdict_fields,
)
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import MarginType, Side
from trader_domain.risk_book import ScopeKind
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import (
    ASSUMED_AUTHORITY_BOOKS,
    FundingSample,
    GuardLeverageBound,
    authority_admissible,
)
from trader_domain.risk_intent import (
    AuthorityKind,
    IntentEffect,
    IntentOrigin,
    OrderKind,
    RiskBook,
)
from trader_domain.risk_records import (
    GENESIS_HASH,
    RecordIntegrityError,
    canonical_json,
    content_hash,
)
from trader_domain.risk_verdict import (
    ApprovalProvenance,
    ApprovedOrderIntent,
    RiskVerdict,
    VerdictDecision,
    check_record,
)

D = Decimal


def provenance(**overrides: Any) -> ApprovalProvenance:
    intent = make_intent()
    fields: dict[str, Any] = {
        "origin": intent.origin,
        "reference_symbol": intent.reference_symbol,
        "authority_ref": intent.authority_ref,
        "authority_kind": intent.authority_kind,
        "declared_stop": D("81518.60"),
        "worst_entry_price": D("82760.00"),
        "ceiling_set_sha256": HASH_A,
        "guard_snapshot_sha256": HASH_B,
        "guard_facts_seq": 7,
        "mark_event_ms": intent.created_utc_ns // 1_000_000,
        "bracket_sha256": HASH_C,
    }
    fields.update(overrides)
    return ApprovalProvenance(**fields)


@pytest.mark.parametrize("rate", [D("-1.25"), D("-0.0004"), D(0), D("0.0006"), D("1.25")])
def test_funding_is_an_observed_signed_rate_without_a_fee_range(rate: Decimal) -> None:
    sample = FundingSample(
        symbol="BTCUSDT",
        venue=ContractVenue.USD_M,
        predicted_rate=rate,
        last_rate=-rate,
        as_of_utc_ns=make_intent().created_utc_ns,
    )
    assert sample.predicted_rate == rate
    assert sample.last_rate == -rate
    assert FundingSample.model_validate_json(sample.model_dump_json()) == sample


@pytest.mark.parametrize("bad", [D("NaN"), D("Infinity"), D("-Infinity"), 0.001, True])
def test_unknown_or_inexact_funding_cannot_become_a_zero_rate(bad: object) -> None:
    fields = {
        "symbol": "BTCUSDT",
        "venue": ContractVenue.USD_M,
        "predicted_rate": D("-0.0004"),
        "last_rate": D("0.0006"),
        "as_of_utc_ns": make_intent().created_utc_ns,
    }
    for name in ("predicted_rate", "last_rate"):
        with pytest.raises(ValidationError):
            FundingSample.model_validate({**fields, name: bad})
        with pytest.raises(ValidationError):
            FundingSample.model_validate(
                {key: value for key, value in fields.items() if key != name}
            )


def test_guard_bound_requires_an_observed_positive_maintenance_ratio() -> None:
    fields = {
        "symbol": "BTCUSDT",
        "venue": ContractVenue.USD_M,
        "m_eff": D("0.005"),
        "bracket_sha256": HASH_C,
        "max_leverage": 20,
        "as_of_utc_ns": make_intent().created_utc_ns,
    }
    bound = GuardLeverageBound.model_validate(fields)
    assert bound.m_eff == D("0.005")
    for bad in (D(0), D("-0.001"), D("NaN"), 0.005, True):
        with pytest.raises(ValidationError):
            GuardLeverageBound.model_validate({**fields, "m_eff": bad})
    with pytest.raises(ValidationError):
        GuardLeverageBound.model_validate(
            {key: value for key, value in fields.items() if key != "m_eff"}
        )


@pytest.mark.parametrize(
    "overrides",
    [
        {"authority_ref": None},
        {"authority_kind": None},
        {"authority_kind": AuthorityKind.ARMING},
        {"authority_kind": AuthorityKind.LAB_ASSUMED_ARMED},
        {"authority_ref": "not-a-registered-authority-id"},
        {"origin": IntentOrigin.MANUAL},
        {"origin": IntentOrigin.MANUAL, "authority_ref": None},
        {"reference_symbol": "BTC-USDT-SWAP"},
    ],
)
def test_provenance_refuses_contradictory_origin_or_authority(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        provenance(**overrides)


def test_manual_provenance_has_no_brain_authority_and_arming_has_its_own_prefix() -> None:
    manual = provenance(origin=IntentOrigin.MANUAL, authority_ref=None, authority_kind=None)
    assert manual.authority_ref is manual.authority_kind is None
    planned = provenance()
    assert planned.authority_ref is not None
    armed = provenance(
        authority_ref=planned.authority_ref.replace("dec_", "arm_", 1),
        authority_kind=AuthorityKind.ARMING,
    )
    assert armed.authority_kind is AuthorityKind.ARMING


@pytest.mark.parametrize("book", list(RiskBook))
@pytest.mark.parametrize("kind", [*AuthorityKind, None])
def test_only_backtest_and_simulation_admit_the_lab_assumed_arming(
    book: RiskBook, kind: AuthorityKind | None
) -> None:
    """Hand-off H-5 (P4 amendment 4): PAPER and LIVE refuse it, a brain's own kind passes
    everywhere, and a missing kind is left to ``authority_ref_valid``."""
    lab = book in {RiskBook.BACKTEST, RiskBook.SIMULATION}
    expected = lab or kind is not AuthorityKind.LAB_ASSUMED_ARMED
    assert authority_admissible(book, kind) is expected


def test_the_lab_books_are_exactly_backtest_and_simulation() -> None:
    assert frozenset({RiskBook.BACKTEST, RiskBook.SIMULATION}) == ASSUMED_AUTHORITY_BOOKS


def test_legacy_approval_remains_readable_but_new_provenance_is_sealed() -> None:
    legacy = make_approval()
    assert legacy.provenance is None
    legacy.verify()
    approval = make_approval(provenance=provenance())
    approval.verify()
    assert ApprovedOrderIntent.model_validate_json(canonical_json(approval)) == approval
    changed = approval.model_copy(update={"provenance": provenance(guard_facts_seq=8)})
    with pytest.raises(RecordIntegrityError):
        changed.verify()


def test_actual_r2_wire_hashes_survive_readback_without_invented_metadata() -> None:
    old_verdict = verdict_fields()
    old_verdict["utilization"] = [
        {name: value for name, value in use.model_dump().items() if name != "binding_scope"}
        for use in old_verdict["utilization"]
    ]
    wire_verdict_hash = content_hash(old_verdict)
    restored = RiskVerdict.model_validate(old_verdict)
    assert restored.verdict_hash == wire_verdict_hash
    assert "binding_scope" not in restored.to_record()
    utilization = restored.to_record()["utilization"]
    assert isinstance(utilization, list)
    first = utilization[0]
    assert isinstance(first, dict)
    assert "binding_scope" not in first

    old_approval = approval_fields(verdict_hash=wire_verdict_hash)
    old_approval["approval_hash"] = content_hash(old_approval)
    restored_approval = ApprovedOrderIntent.model_validate(old_approval)
    restored_approval.verify()
    assert restored_approval.provenance is None
    forged = {**old_approval, "quantity": D("0.031")}
    with pytest.raises(RecordIntegrityError):
        ApprovedOrderIntent.model_validate(forged).verify()


@pytest.mark.parametrize(
    "overrides",
    [
        {"entry_price": D("82760.10")},
        {"target_margin_type": MarginType.CROSSED},
        {"order_kind": OrderKind.MARKET, "entry_price": None, "time_in_force": None},
        {"provenance": {"declared_stop": "82760.00"}},
    ],
)
def test_approval_and_its_guard_provenance_cannot_disagree(overrides: dict[str, Any]) -> None:
    changes = dict(overrides)
    if "provenance" in changes:
        changes["provenance"] = provenance(**changes["provenance"])
    with pytest.raises(ValidationError):
        ApprovedOrderIntent(**approval_fields(provenance=provenance()) | changes)


@pytest.mark.parametrize("side", [Side.BUY, Side.SELL])
def test_attached_protection_can_tighten_but_cannot_loosen_its_declared_stop(side: Side) -> None:
    declared = D("81518.60") if side is Side.BUY else D("84000.00")
    sign = 1 if side is Side.BUY else -1
    base = make_approval(side=side, provenance=provenance(declared_stop=declared), take_profits=())
    with localcontext(Context(prec=5, rounding=ROUND_UP)):
        for tighter in (False, True):
            stop_price = D(str(declared)) + D(sign * (10 if tighter else -10))
            stop = base.stop.model_copy(update={"trigger_price": stop_price})
            changed = base.model_copy(update={"stop": stop}).sealed()
            if tighter:
                changed.verify()
            else:
                with pytest.raises(RecordIntegrityError, match="rules"):
                    changed.verify()


def test_limit_scope_is_in_the_verdict_and_utilization_hashes() -> None:
    before = make_verdict()
    use = before.utilization[0].model_copy(update={"binding_scope": ScopeKind.AGGREGATE})
    after = RiskVerdict.model_validate(
        {**before.model_dump(), "binding_scope": ScopeKind.AGGREGATE, "utilization": (use,)}
    )
    assert after.verdict_hash != before.verdict_hash
    again = RiskVerdict.model_validate_json(canonical_json(after))
    assert again.binding_scope is ScopeKind.AGGREGATE
    assert again.utilization[0].binding_scope is ScopeKind.AGGREGATE
    with pytest.raises(ValidationError):
        RiskVerdict.model_validate({**before.model_dump(), "binding_scope": "GLOBAL"})


def test_unavailable_limits_are_truthful_for_reductions_and_rejections_only() -> None:
    missing = {"limit_set_hash": None, "limit_set_status": None}
    fields = verdict_fields(
        **missing,
        effect=IntentEffect.RISK_REDUCING,
        approved_quantity=None,
        approved_notional_usd=None,
        approved_notional_fraction=None,
        effective_leverage=None,
        margin_type=None,
        margin_asset=None,
        valid_until_utc_ns=None,
        reservation_id=None,
    )
    reduced = RiskVerdict.model_validate(fields)
    record = check_record(make_intent(), reduced, prev_hash=GENESIS_HASH, at_utc_ns=1)
    record.verify()
    assert record.verdict["limit_set_hash"] is record.verdict["limit_set_status"] is None
    RiskVerdict.model_validate(
        {
            **fields,
            "effect": IntentEffect.RISK_INCREASING,
            "decision": VerdictDecision.REJECTED,
            "reason_codes": (RiskCode.CALC_FAILURE,),
        }
    )
    with pytest.raises(ValidationError):
        make_verdict(**missing)
    with pytest.raises(ValidationError):
        RiskVerdict.model_validate({**fields, "limit_set_hash": HASH_A})
