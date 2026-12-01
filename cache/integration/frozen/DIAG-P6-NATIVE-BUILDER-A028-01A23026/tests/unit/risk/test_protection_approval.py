"""A widening is sealed position management, with no invented entry or reservation."""

from decimal import Decimal, localcontext
from typing import Any

import pytest
from pydantic import ValidationError

from tests.unit.risk.support import (
    CREATED_UTC_NS,
    HASH_A,
    HASH_B,
    HASH_C,
    TRADE_ID,
    ULID_B,
    make_approval,
    make_intent,
    make_verdict,
)
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import (
    IntentAction,
    IntentEffect,
    IntentOrigin,
    RiskBook,
    TradeIntent,
    WorkingType,
)
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import GENESIS_HASH, RecordIntegrityError, content_hash
from trader_domain.risk_verdict import (
    ApprovalProvenance,
    ApprovedProtectionIntent,
    RiskVerdict,
    StopPlan,
    TakeProfitPlan,
    VerdictDecision,
    check_record,
)

D = Decimal


def _intent() -> TradeIntent:
    return make_intent(
        action="MOVE_PROTECTION",
        trade_ref=TRADE_ID,
        order_kind=None,
        entry_price=None,
        time_in_force=None,
        sizing=None,
        invalidation_price=None,
    )


def _verdict(**changes: Any) -> RiskVerdict:
    fields: dict[str, Any] = {
        "intent_id": _intent().intent_id,
        "management_action": IntentAction.MOVE_PROTECTION,
        "approved_notional_usd": None,
        "approved_notional_fraction": None,
        "reservation_id": None,
    }
    fields.update(changes)
    return make_verdict(**fields)


def _fields(**changes: Any) -> dict[str, Any]:
    verdict, intent = _verdict(), _intent()
    fields: dict[str, Any] = {
        "intent_id": intent.intent_id,
        "verdict_hash": verdict.verdict_hash,
        "book": verdict.book,
        "symbol": intent.symbol,
        "venue": intent.venue,
        "family": ContractFamily.CRYPTO_PERPETUAL,
        "trade_ref": intent.trade_ref,
        "position_side": PositionDirection.LONG,
        "held_quantity": D(".030"),
        "quantity_step": D(".001"),
        "price_tick": D(".1"),
        "stop": StopPlan(
            order_type="STOP_MARKET",
            trigger_price=D("81518.6"),
            working_type=WorkingType.MARK_PRICE,
            close_position=True,
            quantity=None,
        ),
        "take_profits": (),
        "held_leverage": verdict.effective_leverage,
        "held_margin_type": verdict.margin_type,
        "margin_asset": verdict.margin_asset,
        "limit_set_hash": verdict.limit_set_hash,
        "inputs_hash": verdict.inputs_hash,
        "valid_until_utc_ns": verdict.valid_until_utc_ns,
        "provenance": ApprovalProvenance(
            origin=intent.origin,
            reference_symbol=intent.reference_symbol,
            authority_ref=intent.authority_ref,
            authority_kind=intent.authority_kind,
            declared_stop=D("81518.6"),
            worst_entry_price=D("82760"),
            ceiling_set_sha256=HASH_A,
            guard_snapshot_sha256=HASH_B,
            guard_facts_seq=7,
            mark_event_ms=CREATED_UTC_NS // 1_000_000,
            bracket_sha256=HASH_C,
        ),
    }
    fields.update(changes)
    return fields


def _approval(**changes: Any) -> ApprovedProtectionIntent:
    return ApprovedProtectionIntent(**_fields(**changes)).sealed()


def test_protection_approval_executes_only_its_position_management_contract() -> None:
    approval = _approval()
    approval.verify()
    answer = GateAnswer(verdict=_verdict(), approval=None, protection_approval=approval)
    assert answer.approval is None
    assert answer.protection_approval == approval
    assert approval.key == _intent().instrument_key
    assert approval.venue_id.value == "BINANCE"
    assert approval.action is IntentAction.MOVE_PROTECTION
    assert {
        "order_kind",
        "entry_price",
        "time_in_force",
        "reservation_id",
        "preconditions",
    }.isdisjoint(approval.model_dump())
    again = GateAnswer.model_validate_json(answer.model_dump_json())
    assert again == answer


@pytest.mark.parametrize(
    "field",
    [
        "trade_ref",
        "position_side",
        "held_quantity",
        "held_leverage",
        "held_margin_type",
        "margin_asset",
        "limit_set_hash",
        "inputs_hash",
        "valid_until_utc_ns",
        "provenance",
        "stop",
    ],
)
def test_unknown_management_facts_never_become_an_executable_approval(field: str) -> None:
    fields = _fields()
    with pytest.raises(ValidationError):
        ApprovedProtectionIntent(**{**fields, field: None})
    with pytest.raises(ValidationError):
        ApprovedProtectionIntent(**{key: value for key, value in fields.items() if key != field})


@pytest.mark.parametrize(
    "changes",
    [
        {"trade_ref": "NEW"},
        {"position_side": PositionDirection.FLAT},
        {"held_margin_type": MarginType.CROSSED},
        {"held_quantity": D(".0305")},
        {"reservation_id": "fake-entry-reservation"},
        {"order_kind": "LIMIT"},
        {"action": IntentAction.ENTER_LONG},
    ],
)
def test_a_management_contract_cannot_invent_position_identity_or_entry_fields(
    changes: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError):
        _approval(**changes)


@pytest.mark.parametrize("quantity", [D(".029"), D(".031")])
def test_explicit_stop_quantity_must_cover_exactly_the_current_held_quantity(
    quantity: Decimal,
) -> None:
    stop = _approval().stop.model_copy(update={"close_position": False, "quantity": quantity})
    with pytest.raises(ValidationError, match="exactly the whole held quantity"):
        _approval(stop=stop)
    whole = stop.model_copy(update={"quantity": D(".030")})
    _approval(stop=whole).verify()


def test_management_provenance_binds_the_actual_stop_but_allows_remaining_profit_lock() -> None:
    approval = _approval()
    wrong = approval.provenance.model_copy(update={"declared_stop": D("81518.7")})
    with pytest.raises(ValidationError, match="declared provenance"):
        _approval(provenance=wrong)
    stop = approval.stop.model_copy(update={"trigger_price": D(83000)})
    provenance = approval.provenance.model_copy(update={"declared_stop": D(83000)})
    # A long's wider stop may still retain a profit above its old entry price.
    _approval(stop=stop, provenance=provenance).verify()
    with pytest.raises(ValidationError, match="mark-triggered"):
        _approval(
            stop=approval.stop.model_copy(update={"working_type": WorkingType.CONTRACT_PRICE})
        )


@pytest.mark.parametrize(
    ("side", "attached", "looser"),
    [
        (PositionDirection.LONG, "81518.7", "81518.6"),
        (PositionDirection.SHORT, "81518.6", "81518.7"),
    ],
)
def test_raw_management_declaration_survives_only_tighter_tick_rounding(
    side: PositionDirection, attached: str, looser: str
) -> None:
    old = _approval()
    provenance = old.provenance.model_copy(update={"declared_stop": D("81518.65")})
    stop = old.stop.model_copy(update={"trigger_price": D(attached)})
    _approval(position_side=side, stop=stop, provenance=provenance).verify()
    with pytest.raises(ValidationError, match="at least as tight"):
        _approval(
            position_side=side,
            stop=stop.model_copy(update={"trigger_price": D(looser)}),
            provenance=provenance,
        )


def test_managed_take_profits_are_step_tick_aligned_and_never_overclose() -> None:
    tp = TakeProfitPlan(order_type="TAKE_PROFIT_MARKET", trigger_price=D(90000), quantity=D(".015"))
    with localcontext() as context:
        context.prec = 2
        _approval(take_profits=(tp, tp)).verify()
    with pytest.raises(ValidationError, match="more than the held quantity"):
        _approval(take_profits=(tp, tp.model_copy(update={"quantity": D(".016")})))
    with pytest.raises(ValidationError, match="not on the step"):
        _approval(take_profits=(tp.model_copy(update={"quantity": D(".0155")}),))
    with pytest.raises(ValidationError, match="not on the tick"):
        _approval(take_profits=(tp.model_copy(update={"trigger_price": D("90000.05")}),))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("trade_ref", f"trd_{ULID_B}"),
        ("held_quantity", D(".031")),
        ("inputs_hash", HASH_C),
        ("book", RiskBook.SIMULATION),
        ("valid_until_utc_ns", CREATED_UTC_NS),
    ],
)
def test_seal_detects_every_meaningful_management_payload_change(field: str, value: object) -> None:
    changed = _approval().model_copy(update={field: value})
    with pytest.raises(RecordIntegrityError, match="hash"):
        changed.verify()


def test_unsealed_or_resealed_invalid_protection_never_passes_gate() -> None:
    with pytest.raises(ValidationError, match="hash"):
        GateAnswer(
            verdict=_verdict(),
            approval=None,
            protection_approval=ApprovedProtectionIntent(**_fields()),
        )
    forged = _approval().model_copy(update={"position_side": PositionDirection.FLAT}).sealed()
    with pytest.raises(RecordIntegrityError, match="rules"):
        forged.verify()


@pytest.mark.parametrize(
    "changes",
    [
        {"verdict_hash": HASH_A},
        {"book": RiskBook.SIMULATION},
        {"venue": ContractVenue.BYBIT_LINEAR},
        {"held_quantity": D(".031")},
        {"held_leverage": 3},
        {"margin_asset": "USDC"},
        {"limit_set_hash": HASH_C},
        {"inputs_hash": HASH_C},
        {"valid_until_utc_ns": CREATED_UTC_NS},
    ],
)
def test_gate_requires_exact_verdict_identity_and_current_held_facts(
    changes: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError, match="another verdict or position"):
        GateAnswer(verdict=_verdict(), approval=None, protection_approval=_approval(**changes))


def test_no_fake_entry_or_dual_payload_can_stand_in_for_management() -> None:
    with pytest.raises(ValidationError, match="management action"):
        GateAnswer(verdict=_verdict(), approval=make_approval())
    with pytest.raises(ValidationError, match="mutually exclusive"):
        GateAnswer(verdict=_verdict(), approval=make_approval(), protection_approval=_approval())
    with pytest.raises(ValidationError, match="management action"):
        GateAnswer(verdict=make_verdict(), approval=None, protection_approval=_approval())


def test_dry_run_and_rejection_never_carry_a_management_payload() -> None:
    dry = _verdict(dry_run=True)
    assert GateAnswer(verdict=dry, approval=None).protection_approval is None
    with pytest.raises(ValidationError, match="exactly with"):
        GateAnswer(
            verdict=dry, approval=None, protection_approval=_approval(verdict_hash=dry.verdict_hash)
        )
    rejected = _verdict(
        decision=VerdictDecision.REJECTED,
        reason_codes=(RiskCode.CALC_FAILURE,),
        approved_quantity=None,
        effective_leverage=None,
        margin_type=None,
        margin_asset=None,
        valid_until_utc_ns=None,
    )
    assert GateAnswer(verdict=rejected, approval=None).protection_approval is None
    with pytest.raises(ValidationError, match="exactly with"):
        GateAnswer(
            verdict=rejected,
            approval=None,
            protection_approval=_approval(verdict_hash=rejected.verdict_hash),
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"reservation_id": "new-risk-reservation"},
        {"approved_quantity": None},
        {"approved_notional_usd": D(100)},
        {"approved_notional_fraction": D(".01")},
        {
            "decision": VerdictDecision.APPROVED_CLIPPED,
            "reason_codes": (RiskCode.SIZE_CLIPPED, RiskCode.LIMIT_RISK_PER_TRADE),
            "binding_constraint": RiskCode.LIMIT_RISK_PER_TRADE,
        },
        {"effect": IntentEffect.RISK_REDUCING},
    ],
)
def test_management_verdict_never_sizes_a_new_entry_or_clips_held_quantity(
    changes: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError):
        _verdict(**changes)


def test_management_action_is_hashed_and_check_record_binds_the_intent_action() -> None:
    verdict = _verdict()
    assert verdict.to_record()["management_action"] == "MOVE_PROTECTION"
    check_record(_intent(), verdict, prev_hash=GENESIS_HASH, at_utc_ns=CREATED_UTC_NS).verify()
    other = verdict.model_copy(update={"intent_id": make_intent().intent_id})
    with pytest.raises(ValueError, match="intent action"):
        check_record(make_intent(), other, prev_hash=GENESIS_HASH, at_utc_ns=CREATED_UTC_NS)
    fake_entry = make_verdict(intent_id=_intent().intent_id)
    with pytest.raises(ValueError, match="explicit management action"):
        check_record(_intent(), fake_entry, prev_hash=GENESIS_HASH, at_utc_ns=CREATED_UTC_NS)


def test_legacy_gate_serialization_and_verdict_hashes_do_not_gain_management_none() -> None:
    verdict, approval = make_verdict(), make_approval()
    answer = GateAnswer(verdict=verdict, approval=approval)
    assert answer.model_dump() == {
        "verdict": verdict.model_dump(),
        "approval": approval.model_dump(),
    }
    assert "management_action" not in verdict.to_record()
    assert "management_action" not in verdict.model_dump()
    assert "policy_hash" not in verdict.model_dump()
    assert "policy_hash" not in verdict.to_record()
    expected = verdict.to_record()
    assert content_hash(expected) == verdict.verdict_hash
    again = RiskVerdict.model_validate({**expected, "management_action": None})
    assert again.verdict_hash == verdict.verdict_hash


def test_r9_policy_hash_is_optional_for_legacy_but_binds_a_new_verdict() -> None:
    verdict = make_verdict()
    stamped = RiskVerdict.model_validate({**verdict.model_dump(), "policy_hash": HASH_C})
    assert stamped.policy_hash == stamped.to_record()["policy_hash"] == HASH_C
    assert stamped.verdict_hash != verdict.verdict_hash
    assert RiskVerdict.from_record(stamped.to_record()).policy_hash == HASH_C


def test_gate_does_not_trust_a_model_copy_that_forges_management_notional() -> None:
    forged = _verdict().model_copy(update={"approved_notional_usd": D(100)})
    approval = _approval(verdict_hash=forged.verdict_hash)
    with pytest.raises(ValidationError, match="approved_notional_usd is null"):
        GateAnswer(verdict=forged, approval=None, protection_approval=approval)


def test_manual_management_is_sealed_without_fabricated_brain_authority() -> None:
    provenance = _approval().provenance.model_copy(
        update={"origin": IntentOrigin.MANUAL, "authority_ref": None, "authority_kind": None}
    )
    _approval(provenance=provenance).verify()
