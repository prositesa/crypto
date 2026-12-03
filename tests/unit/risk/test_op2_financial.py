"""Original OP2 financial consumers on explicit synthetic snapshots, never native admission."""

from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
from typing import Any

import pytest
from pydantic import BaseModel

from tests.unit.config.support import valid_bootstrap
from tests.unit.risk.engine_support import entry_case, management_case, registered_for
from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.input_support import NOW_UTC_NS
from tests.unit.risk.support import ARMING_ID, ULID_A
from tests.unit.risk.test_paper_config_source import _risk_selection
from tests.unit.risk.test_paper_native_context import paper_native_case
from trader.admin.ctl import virtual_account as native
from trader.config.errors import ConfigError
from trader.config.keys import PHASE_10_RISK_KEYS, default_registry
from trader.config.settings import Settings, build_settings
from trader.risk.paper_config import PaperConfigurationUnavailable
from trader_domain import risk_replay
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.contract_family import ContractFamily
from trader_domain.guard_wire import GuardFacts
from trader_domain.paper_config import (
    PAPER_OP2_KEYS,
    PAPER_RISK_KEYS,
    PAPER_RISK_OP2_KEYS,
    native_paper_risk_selection_from_record,
    native_paper_risk_selection_record,
    same_paper_risk_selection,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import classify_effect, evaluate, fast_day_loss
from trader_domain.risk_inputs import DepthFact, FastBookUse, RiskInputs
from trader_domain.risk_intent import AuthorityKind, IntentEffect, RiskBook, TradeIntent
from trader_domain.risk_limits import (
    FAST_DAILY_LOSS_KEY,
    FAST_LIMIT_KEYS,
    FAST_MAX_OPEN_POSITIONS_KEY,
    FAST_RISK_FRACTION_KEY,
    FastLimits,
)
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import GENESIS_HASH
from trader_domain.risk_replay import (
    DecisionContext,
    DecisionContextV2,
    DecisionContextV3,
    capture_decision_context,
)
from trader_domain.risk_verify import verify_approval
from trader_domain.venues import VenueId

D = Decimal
DAY = 86_400 * NS_PER_S
ONE = D(1)


def changed[T: BaseModel](original: T, **updates: Any) -> T:
    """Construct the actual input fields afresh; nested native DTOs retain their types."""
    return type(original).model_validate(
        {**{name: getattr(original, name) for name in type(original).model_fields}, **updates}
    )


def op2_case(
    kind: AuthorityKind = AuthorityKind.ARMING,
    *,
    registered: Decimal = ONE,
    recorded: str = "1",
) -> FamilyCase:
    """100-dollar BTC, a 99-dollar stop, zero fees and a 200-dollar normal request."""
    intent, inputs, limits, state, derived, policy = family_case(
        family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL), price=D(100), notional=D(200)
    )
    reference = ("arm_" if kind is AuthorityKind.ARMING else "dec_") + ULID_A
    intent = TradeIntent.model_validate(
        {
            **intent.model_dump(mode="json"),
            "origin": "AI",
            "authority_ref": reference,
            "authority_kind": kind.value,
            "authority_valid_until_utc_ns": NOW_UTC_NS + 60 * NS_PER_S,
            "authority_scope": {
                "symbols": ["BTCUSDT"],
                "clusters": [],
                "families": [],
                "excluded_symbols": [],
                "sides": ["LONG"],
            },
            "budget_class": "FAST" if kind is AuthorityKind.ARMING else "NORMAL",
            "authority_size_factor": recorded,
        }
    )
    assert isinstance(policy.guard, GuardFacts)
    guard = replace(
        policy.guard,
        registered_authorities={reference: registered_for(intent, size_factor=registered)},
    )
    policy = replace(
        policy,
        guard=guard,
        fast_limits=FastLimits(
            risk_fraction_of_normal=D(".5"), max_open_positions=2, daily_loss_fraction=D(".005")
        ),
    )
    inputs = changed(
        inputs,
        fast_use=FastBookUse(
            open_trades=0,
            day_loss_usd=D(0),
            day_start_equity_usd=D(10_000),
            as_of_utc_ns=NOW_UTC_NS,
        ),
    )
    return intent, inputs, limits, state, derived, policy


def assert_quantity(case: FamilyCase, quantity: str) -> None:
    answer = evaluate(*case)
    assert answer.approval is not None, answer.verdict.reason_codes
    assert answer.verdict.approved_quantity == D(quantity)
    assert verify_approval(*case, answer)


@pytest.mark.parametrize(
    ("kind", "quantity"), [(AuthorityKind.PLAN, "2"), (AuthorityKind.ARMING, "1")]
)
def test_op2_authority_class_applies_fast_fraction_once(kind: AuthorityKind, quantity: str) -> None:
    assert_quantity(op2_case(kind), quantity)


@pytest.mark.parametrize(
    ("registered", "recorded", "quantity"),
    [("1", "0.5", "1"), ("0.25", "0.5", "0.5"), ("0.5", "0.25", "0.5")],
)
def test_op2_recorded_factor_is_the_minimum_not_a_second_multiplier(
    registered: str, recorded: str, quantity: str
) -> None:
    assert_quantity(
        op2_case(AuthorityKind.PLAN, registered=D(registered), recorded=recorded), quantity
    )


@pytest.mark.parametrize(("count", "allowed"), [(1, True), (2, False)])
def test_op2_fast_position_limit_has_an_exact_boundary(count: int, allowed: bool) -> None:
    case = op2_case()
    assert case[1].fast_use is not None
    inputs = changed(case[1], fast_use=changed(case[1].fast_use, open_trades=count))
    changed_case = (case[0], inputs, *case[2:])
    answer = evaluate(*changed_case)
    assert (answer.approval is not None) is allowed
    assert (RiskCode.FAST_POSITIONS_MAX in answer.verdict.reason_codes) is not allowed
    if allowed:
        assert verify_approval(*changed_case, answer)


@pytest.mark.parametrize(("loss", "allowed"), [("49.99999999", True), ("50", False)])
def test_op2_fast_daily_loss_stops_at_the_smallest_cap(loss: str, allowed: bool) -> None:
    case = op2_case()
    assert case[1].fast_use is not None
    inputs = changed(case[1], fast_use=changed(case[1].fast_use, day_loss_usd=D(loss)))
    changed_case = (case[0], inputs, *case[2:])
    answer = evaluate(*changed_case)
    assert (answer.approval is not None) is allowed
    assert (RiskCode.FAST_DAILY_LOSS in answer.verdict.reason_codes) is not allowed
    if allowed:
        assert verify_approval(*changed_case, answer)


def test_op2_prior_utc_day_loss_does_not_become_a_new_days_loss() -> None:
    midnight = (NOW_UTC_NS // DAY + 1) * DAY
    use = FastBookUse(
        open_trades=0,
        day_loss_usd=D(50),
        day_start_equity_usd=D(10_000),
        as_of_utc_ns=midnight - 1,
    )
    assert fast_day_loss(use, midnight - 1) == D(50)
    assert fast_day_loss(use, midnight) == D(0)


@pytest.mark.parametrize("missing", ["limits", "use", "future", "stale"])
def test_op2_unknown_fast_facts_refuse_without_financial_defaults(missing: str) -> None:
    case = op2_case()
    inputs, policy = case[1], case[5]
    use = inputs.fast_use
    assert use is not None
    if missing == "limits":
        policy = replace(policy, fast_limits=None)
    elif missing == "use":
        inputs = changed(inputs, fast_use=None)
    else:
        stamp = (
            NOW_UTC_NS + 1
            if missing == "future"
            else NOW_UTC_NS - policy.book_terms.max_account_age_ns - 1
        )
        inputs = changed(inputs, fast_use=changed(use, as_of_utc_ns=stamp))
    answer = evaluate(case[0], inputs, *case[2:5], policy)
    assert answer.approval is None
    assert RiskCode.CALC_FAILURE in answer.verdict.reason_codes


def test_op2_normal_authority_does_not_consume_unknown_or_exhausted_fast_facts() -> None:
    case = op2_case(AuthorityKind.PLAN)
    assert_quantity(
        (case[0], changed(case[1], fast_use=None), *case[2:5], replace(case[5], fast_limits=None)),
        "2",
    )


def partial_case(value: str, age_ns: int) -> FamilyCase:
    case = op2_case(AuthorityKind.PLAN)
    market = case[1].markets[0]
    fact = DepthFact(
        value_usd=D(value), coverage_bps=25, exact=False, as_of_utc_ns=NOW_UTC_NS - age_ns
    )
    liquidity = changed(market.liquidity, depth=None, bid_depth=fact, ask_depth=fact)
    market = changed(
        market, liquidity=liquidity, quality=changed(market.quality, book_judged=False)
    )
    inputs = changed(case[1], markets=(market,))
    assert case[5].gate_policy is not None
    policy = replace(
        case[5], gate_policy=replace(case[5].gate_policy, partial_depth_max_age_ns=1000 * NS_PER_MS)
    )
    return case[0], inputs, *case[2:5], policy


@pytest.mark.parametrize(("depth", "quantity"), [("500", "0.5"), ("1000", "1"), ("2000", "2")])
def test_op2_partial_depth_is_a_lower_bound_used_without_extrapolation(
    depth: str, quantity: str
) -> None:
    # 10% of the observed side divided by the 100-dollar unit price. No band rescaling.
    assert_quantity(partial_case(depth, 1000 * NS_PER_MS), quantity)


@pytest.mark.parametrize("age_ns", [1000 * NS_PER_MS + 1, -1])
def test_op2_partial_depth_original_timestamp_controls_freshness(age_ns: int) -> None:
    case = partial_case("2000", age_ns)
    answer = evaluate(*case)
    assert answer.approval is None
    assert RiskCode.MISSING_ORDER_BOOK in answer.verdict.reason_codes
    assert not verify_approval(*case, evaluate(*partial_case("2000", 0)))


def test_op2_fresh_whole_depth_keeps_the_legacy_path() -> None:
    case = op2_case(AuthorityKind.PLAN)
    market = case[1].markets[0]
    bad = DepthFact(value_usd=D(0), coverage_bps=1, exact=False, as_of_utc_ns=0)
    inputs = changed(
        case[1],
        markets=(
            changed(market, liquidity=changed(market.liquidity, bid_depth=bad, ask_depth=bad)),
        ),
    )
    assert_quantity((case[0], inputs, *case[2:]), "2")


@pytest.mark.parametrize(("current", "expected"), [(10, 10), (50, 1)])
def test_op2_fast_keeps_only_a_same_quantity_feasible_current_leverage(
    current: int, expected: int
) -> None:
    case = op2_case()
    guard = case[5].guard
    assert isinstance(guard, GuardFacts)
    facts = guard.venues[VenueId.BINANCE]
    guard = replace(
        guard, venues={VenueId.BINANCE: replace(facts, leverage_in_force={"BTCUSDT": current})}
    )
    case = (*case[:5], replace(case[5], guard=guard))
    answer = evaluate(*case)
    assert answer.approval is not None, answer.verdict.reason_codes
    assert answer.verdict.approved_quantity == D(1)
    assert answer.verdict.effective_leverage == expected
    assert verify_approval(*case, answer)


def test_op2_not_after_is_an_immutable_approval_horizon_and_exact_expiry() -> None:
    case = op2_case(AuthorityKind.PLAN)
    intent = TradeIntent.model_validate(
        {**case[0].model_dump(mode="json"), "not_after_utc_ns": NOW_UTC_NS + 1}
    )
    bounded = (intent, *case[1:])
    answer = evaluate(*bounded)
    assert answer.approval is not None
    assert answer.approval.valid_until_utc_ns == NOW_UTC_NS + 1
    assert answer.verdict.valid_until_utc_ns == NOW_UTC_NS + 1
    assert verify_approval(*bounded, answer)
    expired = TradeIntent.model_validate(
        {**intent.model_dump(mode="json"), "not_after_utc_ns": NOW_UTC_NS}
    )
    refused = evaluate(expired, *case[1:])
    assert refused.approval is None
    assert RiskCode.STALE_INTENT in refused.verdict.reason_codes
    assert not verify_approval(expired, *case[1:], answer)


def test_op2_v2_replay_carries_fast_limits_and_partial_depth_age() -> None:
    case = op2_case()
    assert case[5].gate_policy is not None
    case = (
        *case[:5],
        replace(
            case[5],
            gate_policy=replace(case[5].gate_policy, partial_depth_max_age_ns=1000 * NS_PER_MS),
        ),
    )
    answer = evaluate(*case)
    assert answer.approval is not None
    assert isinstance(case[5].guard, GuardFacts)
    context = DecisionContextV2.capture(
        *case,
        original_ceiling=case[5].ceiling,
        original_guard=case[5].guard,
        expected_answer=answer,
        release_sha256="d" * 64,
        record_prev_hash=GENESIS_HASH,
        record_at_utc_ns=NOW_UTC_NS,
    )
    restored = DecisionContextV2.from_bytes(
        context.to_bytes(), expected_context_hash=context.context_hash
    )
    policy = restored.evaluation_policy()
    assert policy.fast_limits == case[5].fast_limits
    assert policy.gate_policy is not None
    assert policy.gate_policy.partial_depth_max_age_ns == 1000 * NS_PER_MS
    replay = restored.replay(
        expected_context_hash=context.context_hash,
        expected_release_sha256="d" * 64,
        expected_record_bytes=context.cited_record().to_json().encode("ascii"),
    )
    assert replay.answer == answer


@pytest.mark.parametrize("missing", FAST_LIMIT_KEYS)
def test_op2_fast_limits_never_fill_a_missing_selected_value(missing: str) -> None:
    values = {
        FAST_RISK_FRACTION_KEY: D(".5"),
        FAST_MAX_OPEN_POSITIONS_KEY: 2,
        FAST_DAILY_LOSS_KEY: D(".005"),
    }
    del values[missing]
    with pytest.raises(ValueError, match="missing"):
        FastLimits.from_values(values)


def test_op2_actual_settings_adapter_and_selected_origins_carry_the_same_extension() -> None:
    settings = build_settings(valid_bootstrap())
    terms = native.policy_terms_from_settings(settings)
    selected = native._risk_selection(settings, (), RiskBook.PAPER)
    assert (
        terms.fast_limits
        == selected.fast_limits
        == FastLimits(
            risk_fraction_of_normal=D(".5"), max_open_positions=2, daily_loss_fraction=D(".005")
        )
    )
    assert terms.gate_policy is not None
    assert (
        terms.gate_policy.partial_depth_max_age_ns
        == selected.controls.partial_depth_max_age_ns
        == 1000 * NS_PER_MS
    )
    assert tuple(origin.key for origin in selected.origins) == PAPER_RISK_OP2_KEYS
    record = native_paper_risk_selection_record(selected)
    restored = native_paper_risk_selection_from_record(record)
    assert same_paper_risk_selection(selected, restored)


def test_op2_legacy_configured_record_has_no_invented_extension() -> None:
    legacy = _risk_selection()
    record = native_paper_risk_selection_record(legacy)
    values = record["values"]
    assert isinstance(values, dict)
    assert set(values) == set(PAPER_RISK_KEYS)
    assert legacy.fast_limits is None
    assert legacy.controls.partial_depth_max_age_ns is None
    assert same_paper_risk_selection(legacy, native_paper_risk_selection_from_record(record))


@pytest.mark.parametrize("missing", PAPER_OP2_KEYS)
def test_op2_partial_configured_extensions_are_not_mixed_with_legacy(missing: str) -> None:
    settings = build_settings(valid_bootstrap())
    values = dict(settings.values)
    del values[missing]
    incomplete = Settings(settings.bootstrap, values, settings.versions)
    with pytest.raises(PaperConfigurationUnavailable, match="incomplete OP2"):
        native.policy_terms_from_settings(incomplete)


def test_op2_registered_limits_keep_the_approved_human_ranges() -> None:
    keys = {key.name: key for key in PHASE_10_RISK_KEYS}
    assert tuple(keys) == PAPER_OP2_KEYS
    for name, invalid in (
        (FAST_MAX_OPEN_POSITIONS_KEY, -1),
        (FAST_MAX_OPEN_POSITIONS_KEY, 7),
        (FAST_RISK_FRACTION_KEY, D(0)),
        (FAST_DAILY_LOSS_KEY, D(0)),
    ):
        with pytest.raises(ConfigError):
            default_registry().parse_value(keys[name], str(invalid))


@pytest.mark.parametrize(("loss", "allowed"), [("39.99999999", True), ("40", False)])
def test_op2_fast_daily_loss_also_obeys_a_tighter_working_step(loss: str, allowed: bool) -> None:
    case = op2_case()
    assert case[1].fast_use is not None
    inputs = changed(case[1], fast_use=changed(case[1].fast_use, day_loss_usd=D(loss)))
    state = changed(case[3], working=changed(case[3].working, fast=D(".004")))
    changed_case = (*case[:1], inputs, case[2], state, *case[4:])
    answer = evaluate(*changed_case)
    assert (answer.approval is not None) is allowed
    assert (RiskCode.FAST_DAILY_LOSS in answer.verdict.reason_codes) is not allowed
    if allowed:
        assert verify_approval(*changed_case, answer)


def test_op2_arming_uses_existing_fast_guard_latches_even_with_standard_policy() -> None:
    case = op2_case()
    assert case[5].fast is False
    guard = case[5].guard
    assert isinstance(guard, GuardFacts)
    case = (*case[:5], replace(case[5], guard=replace(guard, fast_latch_total=True)))
    answer = evaluate(*case)
    assert answer.approval is None
    assert RiskCode.GUARD_BLOCKED in answer.verdict.reason_codes


@pytest.mark.parametrize(("age_ns", "band"), [(6 * NS_PER_S, "0.005"), (0, "0.01")])
def test_op2_ineligible_whole_sample_cannot_override_a_fresh_partial_lower_bound(
    age_ns: int, band: str
) -> None:
    # The whole sample is large enough for qty2 but its own age/band makes it ineligible.
    # Fresh side observations of500 permit only0.5 at10%depth/100-dollar unit.
    case = partial_case("500", 0)
    whole_market = op2_case(AuthorityKind.PLAN)[1].markets[0]
    assert whole_market.liquidity.depth is not None
    whole = changed(
        whole_market.liquidity.depth,
        as_of_utc_ns=NOW_UTC_NS - age_ns,
        band_fraction=D(band),
    )
    market = case[1].markets[0]
    inputs = changed(
        case[1], markets=(changed(market, liquidity=changed(market.liquidity, depth=whole)),)
    )
    assert_quantity((case[0], inputs, *case[2:]), "0.5")


@pytest.mark.parametrize("verify_answer", [True, False])
def test_op2_native_v3_carries_selected_operands_through_capture_roundtrip_and_replay(
    verify_answer: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Existing genuine native PAPER calculation fixture; this grants no runtime issuer custody.
    settings = build_settings(valid_bootstrap())
    selected = native._risk_selection(settings, (), RiskBook.PAPER)
    case = paper_native_case()
    assert case[5].gate_policy is not None
    assert selected.fast_limits is not None
    policy = replace(
        case[5],
        fast_limits=selected.fast_limits,
        gate_policy=replace(
            case[5].gate_policy,
            partial_depth_max_age_ns=selected.controls.partial_depth_max_age_ns,
        ),
    )
    case = (*case[:5], policy)
    answer = evaluate(*case)
    assert answer.approval is not None, answer.verdict.reason_codes
    original = evaluate
    evaluations = []

    def observed(*args: Any, **kwargs: Any) -> GateAnswer:
        evaluations.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(risk_replay, "evaluate_stored", observed)
    context = capture_decision_context(
        *case,
        original_ceiling=policy.ceiling,
        original_guard=policy.guard,
        expected_answer=answer,
        release_sha256="d" * 64,
        record_prev_hash=GENESIS_HASH,
        record_at_utc_ns=case[1].now_utc_ns,
        verify_answer=verify_answer,
    )
    assert isinstance(context, DecisionContextV3)
    assert len(evaluations) == int(verify_answer)
    decoded = DecisionContextV3.from_bytes(
        context.to_bytes(), expected_context_hash=context.context_hash
    )
    restored = decoded.evaluation_policy()
    assert restored.fast_limits == selected.fast_limits
    assert restored.gate_policy is not None
    assert (
        restored.gate_policy.partial_depth_max_age_ns == selected.controls.partial_depth_max_age_ns
    )
    assert restored.policy_hash == policy.policy_hash
    assert decoded.payload.native_paper == case[1].native_paper
    replayed = decoded.replay(
        expected_context_hash=context.context_hash,
        expected_release_sha256="d" * 64,
        expected_record_bytes=context.cited_record().to_json().encode("ascii"),
    )
    assert replayed.answer == answer


def op2_widening_case(*, max_open_positions: int) -> FamilyCase:
    """The original fully funded held long; only its real proposed wider stop is armed."""
    intent, inputs, limits, state, derived, policy = management_case()
    # Validate the complete original fixture before adding any OP2 operands. This
    # keeps the actual MOVE_PROTECTION null fields and held/guard coordinates.
    inputs = RiskInputs.model_validate_json(inputs.model_dump_json())
    intent = TradeIntent.model_validate(
        {
            **intent.model_dump(mode="json"),
            "origin": "AI",
            "authority_ref": ARMING_ID,
            "authority_kind": "ARMING",
            "authority_valid_until_utc_ns": NOW_UTC_NS + 60 * NS_PER_S,
            "authority_scope": {
                "symbols": [intent.reference_symbol],
                "clusters": [],
                "families": [],
                "excluded_symbols": [],
                "sides": ["LONG"],
            },
            "budget_class": "FAST",
        }
    )
    assert isinstance(policy.guard, GuardFacts)
    guard = replace(
        policy.guard,
        registered_authorities={ARMING_ID: registered_for(intent)},
    )
    policy = replace(
        policy,
        guard=guard,
        fast_limits=FastLimits(
            risk_fraction_of_normal=D("0.5"),
            max_open_positions=max_open_positions,
            daily_loss_fraction=D("0.005"),
        ),
    )
    inputs = changed(
        inputs,
        fast_use=FastBookUse(
            open_trades=1,
            day_loss_usd=D(0),
            day_start_equity_usd=D(10_000),
            as_of_utc_ns=NOW_UTC_NS,
        ),
    )
    return intent, inputs, limits, state, derived, policy


@pytest.mark.parametrize(("count_limit", "allowed"), [(1, True), (0, False)])
def test_op2_zero_count_closes_actual_protection_widening(
    count_limit: int, *, allowed: bool
) -> None:
    case = op2_widening_case(max_open_positions=count_limit)
    assert classify_effect(case[0], case[1]) is IntentEffect.RISK_INCREASING
    # Widening opens no trade: reaching the positive cap1 does not bar it.
    answer = evaluate(*case)
    assert answer.verdict.effect is IntentEffect.RISK_INCREASING
    assert (RiskCode.FAST_POSITIONS_MAX in answer.verdict.reason_codes) is not allowed
    assert (answer.protection_approval is not None) is allowed
    assert answer.approval is None
    if allowed:
        assert verify_approval(*case, answer)


@pytest.mark.parametrize("action", ["REDUCE", "CLOSE", "MOVE_PROTECTION"])
def test_op2_zero_count_keeps_original_reductions_outside_fast_facts(action: str) -> None:
    case = op2_widening_case(max_open_positions=0)
    document = case[0].model_dump(mode="json")
    if action == "MOVE_PROTECTION":
        # Original held stop82000, new stop82500: an actual tightening below the mark.
        document["protection"] = {
            "stop": {"trigger_price": "82500", "working_type": "MARK_PRICE"},
            "take_profits": [],
            "trailing": None,
        }
    else:
        document.update(
            action=action,
            order_kind="MARKET",
            protection=None,
            timeframe=None,
            reduce_fraction="0.5" if action == "REDUCE" else None,
        )
    intent = TradeIntent.model_validate(document)
    inputs = changed(case[1], fast_use=None)
    assert classify_effect(intent, inputs) is IntentEffect.RISK_REDUCING
    answer = evaluate(intent, inputs, *case[2:])
    assert answer.verdict.effect is IntentEffect.RISK_REDUCING
    assert answer.verdict.reason_codes == ()
    assert answer.protection_approval is None


def test_op2_v1_capture_refuses_unrepresentable_fast_only_policy() -> None:
    case = op2_case()
    assert case[5].fast_limits is not None
    assert case[5].gate_policy is not None
    assert case[5].gate_policy.partial_depth_max_age_ns is None
    with pytest.raises(ValueError, match="v1 cannot store the FAST limits"):
        DecisionContext.capture(
            *case,
            record_prev_hash=GENESIS_HASH,
            record_at_utc_ns=NOW_UTC_NS,
        )


def test_op2_v1_none_policy_keeps_actual_legacy_bytes(capsys: pytest.CaptureFixture[str]) -> None:
    case = entry_case()
    assert case[5].fast_limits is None
    assert case[1].fast_use is None
    assert case[0].budget_class is None
    original = DecisionContext.capture(
        *case, record_prev_hash=GENESIS_HASH, record_at_utc_ns=NOW_UTC_NS
    )
    data = original.to_bytes()
    restored = DecisionContext.from_bytes(data, expected_context_hash=original.context_hash)
    assert restored.payload.policy.restore().fast_limits is None
    assert restored.to_bytes() == data
    # The first official Linux control records this actual digest; it is not an
    # invented golden or a product-source checksum. The successor must match it.
    with capsys.disabled():
        print(  # noqa: T201 -- Retain the actual public compatibility digest in the official Linux log.
            "OP2_V1_NONE_CANONICAL_BYTES_SHA256=" + sha256(data).hexdigest()
        )
