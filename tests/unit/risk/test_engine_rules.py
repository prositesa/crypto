"""R9 protective actions are independent of every entry-only dependency."""

from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest

from tests.unit.risk.engine_support import entry_case, management_case, without_guard
from tests.unit.risk.input_support import (
    make_account,
    make_inputs,
    make_position,
    make_working_entry,
)
from tests.unit.risk.support import CLIENT_ORDER_ID, TRADE_ID, make_intent, make_limits
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.guard_wire import GuardFacts
from trader_domain.risk_codes import RiskCode, catalogue_order
from trader_domain.risk_evaluate import check_setting_change, classify_effect, evaluate
from trader_domain.risk_inputs import RiskInputs
from trader_domain.risk_intent import IntentEffect, OrderKind, TradeIntent
from trader_domain.risk_verdict import VerdictDecision


def protective(action: str, **changes: Any) -> TradeIntent:
    fields: dict[str, Any] = {
        "action": action,
        "trade_ref": TRADE_ID,
        "leg": 2,
        "sizing": None,
        "leverage_request": None,
        "margin_type_pref": None,
        "invalidation_price": None,
    }
    if action == "REDUCE":
        fields.update(
            order_kind="MARKET",
            entry_price=None,
            time_in_force=None,
            reduce_fraction="0.5",
            protection=None,
            timeframe=None,
        )
    elif action == "CLOSE":
        fields.update(protection=None, timeframe=None)
    else:
        fields.update(order_kind=None, entry_price=None, time_in_force=None)
    if action == "CANCEL_ENTRY":
        fields.update(target_ref=CLIENT_ORDER_ID, protection=None, timeframe=None)
    fields.update(changes)
    return make_intent(**fields)


@pytest.mark.parametrize("action", ["REDUCE", "CLOSE", "MOVE_PROTECTION", "CANCEL_ENTRY"])
def test_protection_needs_no_limits_state_statistics_or_guard(action: str) -> None:
    intent = protective(action)
    held = make_position(stop_price=Decimal(81000))
    working = make_working_entry(symbol="BTCUSDT", client_order_id=CLIENT_ORDER_ID)
    inputs = make_inputs(
        accounts=(make_account(positions=(held,), working_entries=(working,)),),
        markets=(),
        instruments=(),
        fees=(),
        brackets=(),
    )
    answer = evaluate(intent, inputs, None, None, None, None)
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert answer.verdict.effect is IntentEffect.RISK_REDUCING
    assert answer.verdict.limit_set_hash is None
    assert answer.verdict.limit_set_status is None
    assert answer.approval is None


def test_protection_does_not_even_read_entry_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    intent = protective("CLOSE")
    inputs = make_inputs(accounts=(make_account(positions=(make_position(),)),))
    original = RiskInputs.__getattribute__

    def guarded(self: RiskInputs, name: str) -> Any:
        assert name not in {
            "markets",
            "instruments",
            "brackets",
            "fees",
            "global_quality",
            "operating",
            "reservations",
            "outcomes",
            "live_authorization",
        }
        return original(self, name)

    monkeypatch.setattr(RiskInputs, "__getattribute__", guarded)
    assert (
        evaluate(intent, inputs, None, None, None, None).verdict.decision
        is VerdictDecision.APPROVED
    )


@pytest.mark.parametrize("action", ["REDUCE", "CLOSE", "CANCEL_ENTRY"])
def test_unknown_protective_target_has_only_reduce_only_refusal(action: str) -> None:
    answer = evaluate(protective(action), make_inputs(), None, None, None, None)
    assert answer.verdict.reason_codes == (RiskCode.REDUCE_ONLY_REQUIRED,)
    assert answer.approval is None


@pytest.mark.parametrize(
    ("direction", "old", "new", "expected"),
    [
        (PositionDirection.LONG, "81000", "81518.60", IntentEffect.RISK_REDUCING),
        (PositionDirection.LONG, "82000", "81518.60", IntentEffect.RISK_INCREASING),
        (PositionDirection.SHORT, "84000", "81518.60", IntentEffect.RISK_REDUCING),
        (PositionDirection.SHORT, "81000", "81518.60", IntentEffect.RISK_INCREASING),
    ],
)
def test_stop_tightening_and_widening_classify_from_position_only(
    direction: PositionDirection,
    old: str,
    new: str,
    expected: IntentEffect,
) -> None:
    intent = protective(
        "MOVE_PROTECTION",
        protection={
            "stop": {"trigger_price": new, "working_type": "MARK_PRICE"},
            "take_profits": [],
            "trailing": None,
        },
    )
    inputs = make_inputs(
        accounts=(
            make_account(positions=(make_position(direction=direction, stop_price=Decimal(old)),)),
        ),
        markets=(),
    )
    assert classify_effect(intent, inputs) is expected


def test_failed_entry_without_required_facts_returns_a_closed_verdict() -> None:
    answer = evaluate(make_intent(), make_inputs(), make_limits(), None, None, None)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)


def test_small_manual_entry_passes_full_chain_and_independent_verification() -> None:
    case = entry_case()
    answer = evaluate(*case)
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert answer.verdict.approved_quantity == Decimal("0.001")
    assert answer.verdict.effective_leverage == 1
    assert answer.approval is not None
    answer.approval.verify()
    assert answer.approval.provenance is not None
    assert answer.approval.provenance.origin == case[0].origin
    assert case[-1].ceiling is not None
    assert answer.approval.provenance.ceiling_set_sha256 == case[-1].ceiling.sha256


def test_market_entry_is_converted_to_a_priced_provenance_bound_limit() -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    intent = make_intent(
        origin="MANUAL",
        authority_ref=None,
        authority_kind=None,
        authority_valid_until_utc_ns=None,
        authority_scope=None,
        order_kind="MARKET",
        entry_price=None,
        time_in_force=None,
        sizing={"basis": "RISK_FRACTION", "value": "0.0002"},
    )
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.approval is not None
    assert answer.approval.order_kind is OrderKind.LIMIT
    assert answer.approval.entry_price is not None
    assert inputs.markets[0].mark is not None
    assert answer.approval.entry_price >= inputs.markets[0].mark.mark_price
    assert answer.approval.provenance is not None
    assert answer.approval.entry_price == answer.approval.provenance.worst_entry_price


def test_dry_run_has_no_dispatch_payload_or_reservation() -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    policy = replace(policy, dry_run=True, reservation_id="must-not-escape")
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert answer.verdict.dry_run
    assert answer.verdict.reservation_id is None
    assert answer.approval is None
    assert answer.protection_approval is None


def test_missing_guard_cannot_be_treated_as_an_open_fence() -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    answer = evaluate(intent, inputs, limits, state, derived, without_guard(policy))
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.approval is None


def test_smaller_maintenance_than_published_floor_never_increases_authorized_leverage() -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    assert policy.guard_leverage is not None
    invalid = policy.guard_leverage.model_copy(update={"m_eff": Decimal("0.001")})
    answer = evaluate(
        intent, inputs, limits, state, derived, replace(policy, guard_leverage=invalid)
    )
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.approval is None


def test_stress_numbers_cannot_be_replaced_after_derived_hash_is_recorded() -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    altered = replace(policy.book_terms, stress_moves={})
    answer = evaluate(intent, inputs, limits, state, derived, replace(policy, book_terms=altered))
    assert answer.verdict.decision is VerdictDecision.REJECTED


def test_a_duplicate_approval_never_bypasses_current_state_trip() -> None:
    from trader_domain.risk_state import StateStatus  # noqa: PLC0415

    intent, inputs, limits, state, derived, policy = entry_case()
    prior = evaluate(intent, inputs, limits, state, derived, policy)
    assert prior.approval is not None
    blocked = state.model_copy(update={"status": StateStatus.UNRESTORED})
    answer = evaluate(intent, inputs, limits, blocked, derived, policy, prior=prior)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.approval is None


def test_derived_hash_binds_correlations_even_when_scenarios_are_unchanged() -> None:
    from trader_domain.risk_stats import CorrelationMatrix  # noqa: PLC0415

    _, _, _, _, derived, _ = entry_case()
    altered = CorrelationMatrix(coins=("BTC",), groups={"BTC": "OTHER"}, values={})
    different = replace(derived, cvar_model=replace(derived.cvar_model, matrix=altered))
    assert different.scenario_set_hash == derived.scenario_set_hash
    assert different.derived_hash != derived.derived_hash


@pytest.mark.parametrize(("gap", "expected"), [("100", 1), ("60", 2), ("40", 3)])
def test_joint_gap_and_leverage_search_picks_the_lowest_feasible_integer(
    gap: str,
    expected: int,
) -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    assert policy.guard is not None
    # UNIT_ONLY controlled constraint DATA, not producer-derived or native proof.
    # The original account origin stays; policy_hash binds the resulting facts.
    guard, venue = policy.guard, inputs.instruments[0].venue_id
    assert isinstance(guard, GuardFacts)  # Ordinary UNIT variant has an init-field venues.
    policy = replace(
        policy,
        guard=replace(
            guard,
            headroom_gap_usd=Decimal(gap),
            venues={
                **guard.venues,
                venue: replace(guard.venues[venue], headroom_gap_usd=Decimal(gap)),
            },
        ),
    )
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.approval is not None
    assert answer.approval.quantity == Decimal("0.001")
    assert answer.approval.target_leverage == expected


@pytest.mark.parametrize(
    ("stop", "codes"),
    [
        ("83000", (RiskCode.STOP_WRONG_SIDE, RiskCode.STOP_ALREADY_CROSSED)),
        ("82737.40", (RiskCode.STOP_TOO_TIGHT,)),
    ],
)
def test_stop_geometry_and_cost_sanity_refuse_entries(
    stop: str, codes: tuple[RiskCode, ...]
) -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    assert intent.protection is not None
    assert intent.protection.stop is not None
    intent = intent.model_copy(
        update={
            "protection": intent.protection.model_copy(
                update={
                    "stop": intent.protection.stop.model_copy(
                        update={"trigger_price": Decimal(stop)}
                    )
                }
            )
        }
    )
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert set(codes) <= set(answer.verdict.reason_codes)
    assert answer.approval is None


def test_all_early_failures_are_reported_in_catalogue_order() -> None:
    from trader_domain.risk_state import StateStatus  # noqa: PLC0415

    intent, inputs, limits, state, derived, policy = entry_case()
    intent = intent.model_copy(update={"protection": None, "created_utc_ns": 0})
    state = state.model_copy(update={"status": StateStatus.UNRESTORED})
    policy = replace(policy, gate_codes=(RiskCode.STATS_UNAVAILABLE, RiskCode.FAMILY_NOT_ALLOWED))
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    expected = {
        RiskCode.NO_STOP,
        RiskCode.STALE_INTENT,
        RiskCode.STATE_NOT_RESTORED,
        RiskCode.STATS_UNAVAILABLE,
        RiskCode.FAMILY_NOT_ALLOWED,
    }
    assert answer.verdict.reason_codes == catalogue_order(expected)
    assert answer.approval is None


def test_existing_position_blocks_a_fresh_enter_even_with_an_unrelated_trade_id() -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    account = inputs.accounts[0].model_copy(update={"positions": (make_position(),)})
    inputs = inputs.model_copy(update={"accounts": (account,)})
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert RiskCode.POSITION_CONFLICT in answer.verdict.reason_codes
    assert answer.approval is None


def test_changed_policy_cannot_reuse_an_old_approval() -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    prior = evaluate(intent, inputs, limits, state, derived, policy)
    assert prior.approval is not None
    changed = replace(policy, downward_multipliers=(Decimal(0),))
    assert changed.policy_hash != policy.policy_hash
    answer = evaluate(intent, inputs, limits, state, derived, changed, prior=prior)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.approval is None


def test_widened_protection_keeps_the_whole_position_and_creates_no_entry() -> None:
    intent, inputs, limits, state, derived, policy = management_case()
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert answer.approval is None
    assert answer.verdict.approved_notional_usd is None
    assert answer.verdict.reservation_id is None
    assert answer.protection_approval is not None
    held = inputs.accounts[0].positions[0]
    assert answer.protection_approval.held_quantity == held.quantity
    assert answer.protection_approval.held_leverage == held.leverage
    assert answer.protection_approval.held_margin_type == held.margin_type
    assert answer.protection_approval.trade_ref == held.trade_ref
    answer.protection_approval.verify()


@pytest.mark.parametrize("factor", ["0", "0.001"])
def test_management_rejects_the_whole_move_when_braked_budget_is_insufficient(factor: str) -> None:
    intent, inputs, limits, state, derived, policy = management_case()
    policy = replace(policy, downward_multipliers=(Decimal(factor),))
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.verdict.approved_quantity is None
    assert answer.approval is None
    assert answer.protection_approval is None


def test_management_dry_run_has_no_executable_payload() -> None:
    intent, inputs, limits, state, derived, policy = management_case()
    answer = evaluate(intent, inputs, limits, state, derived, replace(policy, dry_run=True))
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert answer.verdict.dry_run
    assert answer.verdict.reservation_id is None
    assert answer.approval is None
    assert answer.protection_approval is None


def test_indep01_a_double_sizing_defect_is_caught_before_approval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from trader_domain.risk_evaluate import _EntryCase  # noqa: PLC0415

    original = _EntryCase.search

    def broken_search(self: _EntryCase) -> Any:
        result = original(self)
        return replace(result, quantity=result.quantity * 2)

    monkeypatch.setattr(_EntryCase, "search", broken_search)
    answer = evaluate(*entry_case())
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
    assert answer.approval is None


def test_management_preserves_raw_declaration_when_attached_stop_rounds_tighter() -> None:
    intent, inputs, limits, state, derived, policy = management_case()
    assert intent.protection is not None
    assert intent.protection.stop is not None
    intent = intent.model_copy(
        update={
            "protection": intent.protection.model_copy(
                update={
                    "stop": intent.protection.stop.model_copy(
                        update={"trigger_price": Decimal("81518.61")}
                    )
                }
            )
        }
    )
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.protection_approval is not None
    assert answer.protection_approval.stop.trigger_price == Decimal("81518.7")
    assert answer.protection_approval.provenance.declared_stop == Decimal("81518.61")


@pytest.mark.parametrize(
    ("leverage", "margin", "allowed"),
    [
        (2, MarginType.ISOLATED, True),
        (1, MarginType.ISOLATED, False),
        (3, MarginType.ISOLATED, False),
        (2, MarginType.CROSSED, False),
    ],
)
def test_setting_changes_preserve_held_leverage_and_isolation(
    leverage: int, margin: MarginType, allowed: bool
) -> None:
    _, inputs, limits, _, _, _ = entry_case()
    held = make_position(leverage=2)
    account = inputs.accounts[0].model_copy(update={"positions": (held,)})
    inputs = inputs.model_copy(update={"accounts": (account,)})
    codes = check_setting_change(
        inputs, limits, key=held.key, leverage=leverage, margin_type=margin
    )
    assert (not codes) is allowed


def test_setting_hard_leverage_fifty_survives_higher_working_and_venue_caps() -> None:
    _, inputs, limits, _, _, _ = entry_case()
    limits = limits.model_copy(
        update={
            "max_leverage": 125,
            "families": tuple(
                row.model_copy(update={"max_leverage": 125}) for row in limits.families
            ),
        }
    )
    table = inputs.brackets[0].model_copy(
        update={
            "tiers": tuple(
                row.model_copy(update={"max_leverage": 125}) for row in inputs.brackets[0].tiers
            )
        }
    )
    inputs = inputs.model_copy(update={"brackets": (table,)})
    assert (
        check_setting_change(
            inputs,
            limits,
            key=inputs.instruments[0].key,
            leverage=50,
            margin_type=MarginType.ISOLATED,
        )
        == ()
    )
    assert check_setting_change(
        inputs, limits, key=inputs.instruments[0].key, leverage=51, margin_type=MarginType.ISOLATED
    ) == (RiskCode.LIMIT_LEVERAGE,)


@pytest.mark.parametrize(
    ("key", "binding"),
    [
        ("max_position_notional_fraction", RiskCode.LIMIT_POSITION_NOTIONAL),
        ("max_net_exposure_fraction", RiskCode.LIMIT_ACCOUNT_EXPOSURE),
    ],
)
def test_binding_notional_caps_clip_before_independent_verification(
    key: str, binding: RiskCode
) -> None:
    intent, inputs, _, state, derived, policy = entry_case()
    assert intent.sizing is not None
    intent = intent.model_copy(
        update={"sizing": intent.sizing.model_copy(update={"value": Decimal("0.005")})}
    )
    limits = make_limits({f"risk.limits.{key}": Decimal("0.02")})
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.verdict.decision is VerdictDecision.APPROVED_CLIPPED
    assert answer.verdict.binding_constraint is binding
    assert answer.approval is not None
    # $200 allows two .001 BTC steps at $82,760; the third would cost $248.28.
    assert answer.approval.quantity == Decimal("0.002")
    assert answer.verdict.approved_notional_usd == Decimal("165.52")
