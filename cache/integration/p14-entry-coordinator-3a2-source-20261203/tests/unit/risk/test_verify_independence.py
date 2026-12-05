"""The independent verifier catches executable defects even when the seals are repaired."""

import ast
from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
from typing import Any, Final

import pytest

from tests.conftest import PROJECT_ROOT
from tests.safebox import samples
from tests.unit.risk.input_support import (
    LVA_ID,
    NOW_UTC_NS,
    make_coin_m_spec,
    make_fees,
    make_inputs,
    make_market,
    make_pool,
    make_position,
    make_reservation,
    make_vau,
)
from tests.unit.risk.op2_support import fast_limits, fast_use
from tests.unit.risk.state_support import state
from tests.unit.risk.support import (
    ARMING_ID,
    DECISION_ID,
    TRADE_ID,
    make_approval,
    make_intent,
    make_limits,
    make_method,
    make_verdict,
)
from tests.unit.risk.test_op2_financial import changed as validated_fields
from trader_domain.canonical_json import canonical_sha256
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import PositionDirection
from trader_domain.guard_wire import (
    AuthorityKind,
    AuthoritySide,
    CeilingKey,
    CeilingView,
    GlobalSteps,
    GuardFacts,
    PositionFact,
    RegisteredAuthority,
    VenueGuardFacts,
    VenueSteps,
    decode,
    encode,
)
from trader_domain.risk_book import BookTerms
from trader_domain.risk_ceilings import (
    PaperAccount,
    PaperPool,
    PaperSteps,
    PaperVenueAccount,
    paper_guard_snapshot,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import (
    DerivedInputs,
    EvaluationPolicy,
    GatePolicy,
    InstrumentDerived,
    evaluate,
    evaluate_gates,
)
from trader_domain.risk_inputs import (
    BracketSource,
    BracketTier,
    CanarySource,
    CoinMappingFacts,
    CoinMatch,
    FundingSample,
    GuardLeverageBound,
    GuardOrigin,
    GuardSource,
    LiveAuthorization,
    RiskInputs,
    VenueActivationFacts,
    VenueStateName,
)
from trader_domain.risk_intent import AuthorityKind as IntentAuthorityKind
from trader_domain.risk_intent import (
    IntentAction,
    IntentEffect,
    IntentOrigin,
    LiveStage,
    RiskBook,
    TradeIntent,
)
from trader_domain.risk_limits import RiskLimitSet
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_state import RiskState
from trader_domain.risk_stats import (
    AtrEstimate,
    CorrelationMatrix,
    CvarModel,
    ScenarioSet,
    VolEstimate,
    VolQuality,
)
from trader_domain.risk_verdict import (
    ApprovalProvenance,
    ApprovedProtectionIntent,
    VerdictDecision,
)
from trader_domain.risk_verify import verify_approval
from trader_domain.venues import VenueId
from trader_safebox import wire

D = Decimal


def _virtual_guard(
    book: RiskBook,
    ceiling: CeilingView,
    registered: dict[str, RegisteredAuthority] | None = None,
) -> tuple[GuardFacts, GuardOrigin]:
    """The flat 10,000 USDT virtual account of ``book`` and its guard snapshot."""
    return paper_guard_snapshot(
        PaperAccount(
            book=book,
            registered_authorities=registered or {},
            venues=(
                PaperVenueAccount(
                    venue=VenueId.BINANCE,
                    pools=(
                        PaperPool(
                            pool_id="USDT",
                            wallet_balance=D(10000),
                            margin_balance=D(10000),
                            usd_price=D(1),
                        ),
                    ),
                    positions=(),
                    pending_entries=(),
                    day_start_equity_usd=D(10000),
                    hwm_nav=D(1),
                    nav_units=D(10000),
                    reference_capital_usd=D(10000),
                    fast_realized_pnl_usd=D(0),
                ),
            ),
            as_of_ns=NOW_UTC_NS,
            facts_seq=1,
        ),
        ceiling,
        PaperSteps(
            venues={
                VenueId.BINANCE: VenueSteps(
                    risk_per_trade=D(".005"), daily_loss=D(".1"), drawdown=D(".15"), last_up_ns=None
                )
            },
            fast=GlobalSteps(fast=D(".02"), last_up_ns=None),
        ),
        None,
        canary_source=CanarySource.UNAVAILABLE,
        canary_other_venues=None,
    )


def _case() -> tuple[
    TradeIntent, RiskInputs, RiskLimitSet, RiskState, DerivedInputs, EvaluationPolicy, GateAnswer
]:
    intent = make_intent(
        origin="MANUAL",
        authority_ref=None,
        authority_kind=None,
        authority_valid_until_utc_ns=None,
        authority_scope=None,
        sizing={"basis": "RISK_FRACTION", "value": "0.00015"},
    )
    inputs, limits, method = make_inputs(), make_limits(), make_method()
    spec = inputs.instruments[0]
    inputs = inputs.model_copy(
        update={
            "coin_mappings": (
                CoinMappingFacts(
                    venue=spec.venue,
                    symbol=spec.symbol,
                    match=CoinMatch.MATCHED,
                    coin=spec.base_asset,
                    multiplier=D(1),
                    reference_symbol=intent.reference_symbol,
                    as_of_ms=NOW_UTC_NS // 1_000_000,
                ),
            ),
            "venue_activations": (
                VenueActivationFacts(
                    venue_id=VenueId.BINANCE,
                    state=VenueStateName.ACTIVE,
                    as_of_utc_ns=NOW_UTC_NS,
                ),
            ),
        }
    ).canonical_snapshot()
    volatility = VolEstimate(
        coin="BTC",
        quality=VolQuality.OK,
        sigma_now=D("0.005"),
        sigma_ref=D("0.005"),
        sigma_1h=D("0.005"),
        sigma_1d=D("0.005"),
        sigma_floor=D("0.005"),
        floored=False,
        readings=720,
    )
    scenarios = ScenarioSet(
        coins=("BTC",),
        days=(1, 2),
        moves=((D("-0.01"),), (D("0.01"),)),
        sigmas={"BTC": D("0.005")},
        short_history=(),
    )
    matrix = CorrelationMatrix(coins=("BTC",), groups={"BTC": "CRYPTO"}, values={})
    derived = DerivedInputs(
        instruments=(
            InstrumentDerived(
                key=spec.key,
                volatility=volatility,
                atr=AtrEstimate(quality=VolQuality.OK, atr=D(100), bars=20),
            ),
        ),
        cvar_model=CvarModel(scenarios=scenarios, matrix=matrix, method=method),
        scenario_set_hash=scenarios.scenario_set_hash,
        stress_moves={
            ("BTC", PositionDirection.LONG): D("0.3"),
            ("BTC", PositionDirection.SHORT): D("0.3"),
        },
    )
    ceiling = decode(CeilingView, wire.encode(samples.ceiling_view()))
    snapshot, origin = _virtual_guard(RiskBook.PAPER, ceiling)
    bound_hash = canonical_sha256(inputs.brackets[0].model_dump())
    policy = EvaluationPolicy(
        method=method,
        book_terms=BookTerms(
            max_account_age_ns=10_000_000_000,
            max_price_age_ns=10_000_000_000,
            stress_moves={
                ("BTC", PositionDirection.LONG): D("0.3"),
                ("BTC", PositionDirection.SHORT): D("0.3"),
            },
            clusters=(("BTC",),),
        ),
        intent_ttl_ns=60_000_000_000,
        verdict_max_age_ns=5_000_000_000,
        max_guard_age_ns=3_000_000_000,
        authority_margin_ns=2_000_000_000,
        stop_slippage_bps=D(0),
        entry_slippage_bps=D(20),
        funding_intervals=3,
        funding=(
            FundingSample(
                symbol=spec.symbol,
                venue=spec.venue,
                predicted_rate=D(0),
                last_rate=D(0),
                as_of_utc_ns=NOW_UTC_NS,
            ),
        ),
        live_stage=LiveStage.FULL,
        reference_equity=None,
        gate_codes=(),
        downward_multipliers=(),
        ceiling=ceiling,
        guard=snapshot,
        guard_leverage=GuardLeverageBound(
            symbol=spec.symbol,
            venue=spec.venue,
            m_eff=D("0.01"),
            bracket_sha256=bound_hash,
            max_leverage=50,
            as_of_utc_ns=NOW_UTC_NS,
        ),
        fence_margin=D("0.02"),
        fast=False,
        dry_run=False,
        reservation_id=None,
        venue_terms=None,
        engine_version="p4-r9",
        gate_policy=GatePolicy(
            instrument_max_age_ns=120_000_000_000,
            depth_snapshot_max_age_ns=10_000_000_000,
            operating_max_age_ns=10_000_000_000,
            fee_max_age_ns=10_000_000_000,
            bracket_max_age_ns=10_000_000_000,
            schedule_max_age_ns=None,
            integrity_enabled=False,
            integrity_max_age_ns=None,
        ),
        guard_origin=origin,
    )
    current = state(equity=D(10_000), now_ns=NOW_UTC_NS)
    assert inputs.markets[0].mark is not None
    provenance = ApprovalProvenance(
        origin=intent.origin,
        reference_symbol=intent.reference_symbol,
        authority_ref=None,
        authority_kind=None,
        declared_stop=D("81518.60"),
        worst_entry_price=D("82760.00"),
        ceiling_set_sha256=ceiling.sha256,
        guard_snapshot_sha256=sha256(encode(snapshot)).hexdigest(),
        guard_facts_seq=snapshot.facts_seq,
        mark_event_ms=inputs.markets[0].mark.as_of_utc_ns // 1_000_000,
        bracket_sha256=bound_hash,
    )
    verdict = make_verdict(
        intent_id=intent.intent_id,
        approved_quantity=D("0.001"),
        approved_notional_usd=D("82.76"),
        approved_notional_fraction=D("0.008276"),
        effective_leverage=1,
        inputs_hash=canonical_sha256(inputs.model_dump()),
        derived_hash=derived.derived_hash,
        policy_hash=policy.policy_hash,
        reservation_id=None,
        valid_until_utc_ns=NOW_UTC_NS + policy.verdict_max_age_ns,
        gates=evaluate_gates(intent, inputs, limits, current, policy),
    )
    approval = make_approval(
        intent_id=intent.intent_id,
        verdict_hash=verdict.verdict_hash,
        quantity=D("0.001"),
        target_leverage=1,
        inputs_hash=verdict.inputs_hash,
        limit_set_hash=verdict.limit_set_hash,
        reservation_id=None,
        valid_until_utc_ns=verdict.valid_until_utc_ns,
        provenance=provenance,
    )
    return (
        intent,
        inputs,
        limits,
        current,
        derived,
        policy,
        GateAnswer(verdict=verdict, approval=approval),
    )


def _management_case() -> tuple[
    TradeIntent, RiskInputs, RiskLimitSet, RiskState, DerivedInputs, EvaluationPolicy, GateAnswer
]:
    entry, inputs, limits, current, derived, policy, answer = _case()
    assert answer.approval is not None
    assert answer.approval.provenance is not None
    assert policy.guard is not None
    assert isinstance(policy.guard, GuardFacts)
    spec = inputs.instruments[0]
    held = make_position(
        quantity=D("0.001"), leverage=1, isolated_wallet=D("82.76"), stop_price=D(82000)
    )
    account = inputs.accounts[0].model_copy(update={"positions": (held,)})
    inputs = inputs.model_copy(update={"accounts": (account,)})
    intent = make_intent(
        origin="MANUAL",
        authority_ref=None,
        authority_kind=None,
        authority_valid_until_utc_ns=None,
        authority_scope=None,
        action=IntentAction.MOVE_PROTECTION,
        trade_ref=TRADE_ID,
        order_kind=None,
        entry_price=None,
        time_in_force=None,
        sizing=None,
        invalidation_price=None,
    )
    fact = PositionFact(
        symbol=spec.symbol,
        s_star=D(82000),
        whole_cover=True,
        x_pos_usd=D(1),
        f_next_usd=D(0),
    )
    snapshot = replace(
        policy.guard,
        venues={
            VenueId.BINANCE: replace(
                policy.guard.venues[VenueId.BINANCE],
                positions=(fact,),
                leverage_in_force={spec.symbol: held.leverage},
            )
        },
        open_count=1,
    )
    policy = replace(policy, guard=snapshot)
    assert inputs.markets[0].mark is not None
    provenance = ApprovalProvenance.model_validate(
        {
            **answer.approval.provenance.model_dump(),
            "guard_snapshot_sha256": sha256(encode(snapshot)).hexdigest(),
            "worst_entry_price": inputs.markets[0].mark.mark_price,
        }
    )
    verdict = make_verdict(
        intent_id=intent.intent_id,
        management_action=IntentAction.MOVE_PROTECTION,
        approved_quantity=held.quantity,
        approved_notional_usd=None,
        approved_notional_fraction=None,
        effective_leverage=held.leverage,
        inputs_hash=canonical_sha256(inputs.model_dump()),
        derived_hash=derived.derived_hash,
        policy_hash=policy.policy_hash,
        reservation_id=None,
        valid_until_utc_ns=answer.verdict.valid_until_utc_ns,
        gates=evaluate_gates(intent, inputs, limits, current, policy),
    )
    protection = ApprovedProtectionIntent(
        intent_id=intent.intent_id,
        verdict_hash=verdict.verdict_hash,
        book=entry.book,
        symbol=spec.symbol,
        venue=spec.venue,
        family=spec.family,
        trade_ref=TRADE_ID,
        position_side=held.direction,
        held_quantity=held.quantity,
        quantity_step=spec.step,
        price_tick=spec.tick,
        stop=answer.approval.stop,
        take_profits=(),
        held_leverage=held.leverage,
        held_margin_type=held.margin_type,
        margin_asset=held.margin_asset,
        limit_set_hash=limits.content_hash,
        inputs_hash=verdict.inputs_hash,
        valid_until_utc_ns=inputs.now_utc_ns + policy.verdict_max_age_ns,
        provenance=provenance,
    ).sealed()
    return (
        intent,
        inputs,
        limits,
        current,
        derived,
        policy,
        GateAnswer(verdict=verdict, approval=None, protection_approval=protection),
    )


def test_verifier_uses_no_risk_calculation_imports() -> None:
    source = PROJECT_ROOT / "src/trader_domain/risk_verify.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    # P4 PLAN R9: risk_verify.py "imports only TYPES from the other risk modules" (P5 E15 adds
    # the native PAPER types; the verifier computes their amounts and guard hash itself)
    permitted = {
        "risk_ceilings": {"PaperNativeGuardFacts"},
        "risk_evaluate": {"DerivedInputs", "EvaluationPolicy"},
        "risk_inputs": {
            "AccountState",
            "NativeAccountState",
            "PaperPoolBalance",
            "PaperWorkingEntry",
            "CanaryOtherVenues",
            "CanarySource",
            "CoinMatch",
            "GuardSource",
            "MarketFacts",
            "ReconciliationStatus",
            "TradeOutcome",
            "VenueStateName",
            "PoolBalance",
            "BracketBasis",
            "BracketSource",
            "BracketTable",
            "BracketTier",
            "InstrumentRiskSpec",
            "RiskInputs",
            "SettlementPool",
        },
        "risk_intent": {
            "IntentAction",
            "IntentEffect",
            "IntentOrigin",
            "OrderKind",
            "RiskBook",
            "TradeIntent",
        },
        "risk_limits": {"RiskLimitSet"},
        "risk_ports": {"GateAnswer"},
        "risk_sizing": {"KellyPhase"},
        "risk_state": {"RiskState", "StateStatus"},
        "risk_verdict": {"VerdictDecision"},
    }
    imports = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module is not None
        and node.module.startswith("trader_domain.risk_")
    ]
    assert imports
    for node in imports:
        assert node.module is not None
        names = permitted[node.module.rsplit(".", 1)[-1]]
        assert {alias.name for alias in node.names} <= names
    assert not any(
        isinstance(node, ast.Import)
        and any(alias.name.startswith("trader_domain.risk_") for alias in node.names)
        for node in ast.walk(tree)
    )


def test_management_checks_whole_held_risk_and_downward_brakes() -> None:
    intent, inputs, limits, current, derived, policy, answer = _management_case()
    assert verify_approval(intent, inputs, limits, current, derived, policy, answer)
    assert answer.protection_approval is not None
    blocked = replace(policy, downward_multipliers=(D(0),))
    verdict = answer.verdict.model_copy(update={"policy_hash": blocked.policy_hash})
    protected = answer.protection_approval.model_copy(
        update={"verdict_hash": verdict.verdict_hash}
    ).sealed()
    assert not verify_approval(
        intent,
        inputs,
        limits,
        current,
        derived,
        blocked,
        GateAnswer(verdict=verdict, approval=None, protection_approval=protected),
    )


def test_guard_maintenance_covers_the_bound_tier_after_entry() -> None:
    intent, inputs, limits, current, derived, policy, answer = _case()
    assert answer.approval is not None
    assert answer.approval.provenance is not None
    assert policy.guard_leverage is not None
    # Entry N=82.76 is in tier 1; the L=1 guard bound N*(1+1/L)=165.52 is in tier 2.
    tiers = (
        BracketTier(
            floor=D(0), cap=D(100), maint_margin_ratio=D("0.005"), cum=D(0), max_leverage=50
        ),
        BracketTier(
            floor=D(100), cap=D(1000000), maint_margin_ratio=D("0.02"), cum=D(0), max_leverage=50
        ),
    )
    table = inputs.brackets[0].model_copy(update={"tiers": tiers})
    inputs = inputs.model_copy(update={"brackets": (table,)})
    bracket_hash = canonical_sha256(table.model_dump())
    provenance = answer.approval.provenance.model_copy(update={"bracket_sha256": bracket_hash})
    for effective, expected in ((D("0.005"), False), (D("0.02"), True)):
        bound = policy.guard_leverage.model_copy(
            update={"m_eff": effective, "bracket_sha256": bracket_hash}
        )
        policy = replace(policy, guard_leverage=bound)
        verdict = answer.verdict.model_copy(
            update={
                "inputs_hash": canonical_sha256(inputs.model_dump()),
                "policy_hash": policy.policy_hash,
            }
        )
        approval = answer.approval.model_copy(
            update={
                "inputs_hash": verdict.inputs_hash,
                "verdict_hash": verdict.verdict_hash,
                "provenance": provenance,
            }
        ).sealed()
        assert (
            verify_approval(
                intent,
                inputs,
                limits,
                current,
                derived,
                policy,
                GateAnswer(verdict=verdict, approval=approval),
            )
            is expected
        )


@pytest.mark.parametrize(
    "newer_source", [BracketSource.CONTRACT_INFO_PUSH, BracketSource.VENUE_PUBLIC_READ]
)
def test_fresher_real_bracket_source_wins_before_source_tie_breaking(
    newer_source: BracketSource,
) -> None:
    intent, inputs, limits, current, derived, policy, answer = _case()
    assert answer.approval is not None
    assert answer.approval.provenance is not None
    assert policy.guard_leverage is not None
    table = inputs.brackets[0]
    signed = table.model_copy(
        update={"source": BracketSource.SIGNED_READ, "as_of_utc_ns": NOW_UTC_NS - 2}
    )
    pushed = table.model_copy(update={"source": newer_source, "as_of_utc_ns": NOW_UTC_NS - 1})
    inputs = inputs.model_copy(update={"brackets": (signed, pushed, table)})
    for cited, expected in ((pushed, True), (signed, False)):
        bracket_hash = canonical_sha256(cited.model_dump())
        bound = policy.guard_leverage.model_copy(update={"bracket_sha256": bracket_hash})
        policy = replace(policy, guard_leverage=bound)
        verdict = answer.verdict.model_copy(
            update={
                "inputs_hash": canonical_sha256(inputs.model_dump()),
                "policy_hash": policy.policy_hash,
            }
        )
        provenance = answer.approval.provenance.model_copy(update={"bracket_sha256": bracket_hash})
        approval = answer.approval.model_copy(
            update={
                "inputs_hash": verdict.inputs_hash,
                "verdict_hash": verdict.verdict_hash,
                "provenance": provenance,
            }
        ).sealed()
        assert (
            verify_approval(
                intent,
                inputs,
                limits,
                current,
                derived,
                policy,
                GateAnswer(verdict=verdict, approval=approval),
            )
            is expected
        )


@pytest.mark.parametrize(
    ("preferred", "other"),
    [
        (BracketSource.SIGNED_READ, BracketSource.VENUE_PUBLIC_READ),
        (BracketSource.VENUE_PUBLIC_READ, BracketSource.CONTRACT_INFO_PUSH),
    ],
)
@pytest.mark.parametrize("reverse", [False, True])
def test_independent_verifier_pins_public_bracket_provenance_at_equal_time(
    preferred: BracketSource, other: BracketSource, *, reverse: bool
) -> None:
    intent, inputs, limits, current, derived, policy, answer = _case()
    assert answer.approval is not None
    assert answer.approval.provenance is not None
    assert policy.guard_leverage is not None
    original = inputs.brackets[0]
    high = original.model_copy(update={"source": preferred, "as_of_utc_ns": NOW_UTC_NS})
    low = original.model_copy(update={"source": other, "as_of_utc_ns": NOW_UTC_NS})
    tables = (low, high, original) if reverse else (high, low, original)
    inputs = inputs.model_copy(update={"brackets": tables})
    for cited, expected in ((high, True), (low, False)):
        bracket_hash = canonical_sha256(cited.model_dump())
        bound = policy.guard_leverage.model_copy(update={"bracket_sha256": bracket_hash})
        policy = replace(policy, guard_leverage=bound)
        verdict = answer.verdict.model_copy(
            update={
                "inputs_hash": canonical_sha256(inputs.model_dump()),
                "policy_hash": policy.policy_hash,
            }
        )
        provenance = answer.approval.provenance.model_copy(update={"bracket_sha256": bracket_hash})
        approval = answer.approval.model_copy(
            update={
                "inputs_hash": verdict.inputs_hash,
                "verdict_hash": verdict.verdict_hash,
                "provenance": provenance,
            }
        ).sealed()
        assert (
            verify_approval(
                intent,
                inputs,
                limits,
                current,
                derived,
                policy,
                GateAnswer(verdict=verdict, approval=approval),
            )
            is expected
        )


@pytest.mark.parametrize(
    ("age_ns", "fresh"),
    [(0, True), (10_000_000_000, True), (10_000_000_001, False), (-1, False)],
    ids=["current", "oldest-admissible", "stale-by-one-ns", "future-by-one-ns"],
)
def test_public_bracket_read_freshness_is_enforced_by_evaluator_and_verifier(
    age_ns: int, *, fresh: bool
) -> None:
    intent, inputs, limits, current, derived, policy, original = _case()
    assert policy.gate_policy is not None
    assert policy.gate_policy.bracket_max_age_ns == 10_000_000_000
    assert policy.guard_leverage is not None
    table = inputs.brackets[0].model_copy(
        update={
            "source": BracketSource.VENUE_PUBLIC_READ,
            "as_of_utc_ns": NOW_UTC_NS - age_ns,
        }
    )
    bracket_hash = canonical_sha256(table.model_dump())
    inputs = inputs.model_copy(update={"brackets": (table,)})
    policy = replace(
        policy,
        guard_leverage=policy.guard_leverage.model_copy(update={"bracket_sha256": bracket_hash}),
    )
    report = evaluate_gates(intent, inputs, limits, current, policy)
    assert report.open is fresh, report.codes
    evaluated = evaluate(intent, inputs, limits, current, derived, policy)
    if fresh:
        assert evaluated.approval is not None, evaluated.verdict.reason_codes
        assert evaluated.approval.provenance is not None
        assert evaluated.approval.provenance.bracket_sha256 == bracket_hash
        assert verify_approval(intent, inputs, limits, current, derived, policy, evaluated)
    else:
        assert RiskCode.CALC_FAILURE in report.codes
        assert evaluated.approval is None
        assert RiskCode.CALC_FAILURE in evaluated.verdict.reason_codes
        # Repair every seal so the independent check must reject the table's timestamp itself.
        assert original.approval is not None
        assert original.approval.provenance is not None
        verdict = original.verdict.model_copy(
            update={
                "inputs_hash": canonical_sha256(inputs.model_dump()),
                "policy_hash": policy.policy_hash,
            }
        )
        provenance = original.approval.provenance.model_copy(
            update={"bracket_sha256": bracket_hash}
        )
        approval = original.approval.model_copy(
            update={
                "inputs_hash": verdict.inputs_hash,
                "verdict_hash": verdict.verdict_hash,
                "provenance": provenance,
            }
        ).sealed()
        assert not verify_approval(
            intent,
            inputs,
            limits,
            current,
            derived,
            policy,
            GateAnswer(verdict=verdict, approval=approval),
        )


def test_live_consent_binds_ceiling_hash_instead_of_current_working_limits() -> None:
    intent, inputs, limits, _, derived, policy, answer = _case()
    assert answer.approval is not None
    assert answer.approval.provenance is not None
    assert policy.guard_leverage is not None
    assert policy.guard is not None
    assert policy.ceiling is not None
    assert policy.ceiling.sha256 != limits.content_hash
    intent = intent.model_copy(update={"book": RiskBook.LIVE})
    current = state(book=RiskBook.LIVE, equity=D(10000), now_ns=NOW_UTC_NS)
    table = inputs.brackets[0].model_copy(
        update={"source": BracketSource.SIGNED_READ, "as_of_utc_ns": NOW_UTC_NS}
    )
    bound_hash = canonical_sha256(table.model_dump())
    # An explicit synthetic safe-box client response, separate from the virtual producer.
    facts = replace(
        decode(VenueGuardFacts, wire.encode(samples.venue_guard_facts(quiet=True))),
        equity_guard_usd=D(10000),
        day_start_equity_usd=D(10000),
        hwm_nav=D(1),
        nav_units=D(10000),
        headroom_daily_usd=D(1000),
        headroom_drawdown_usd=D(1500),
        headroom_fast_usd=D(200),
        funding_reserve_usd=D(0),
        permission_read_at_ns=NOW_UTC_NS,
    )
    snapshot = replace(
        decode(GuardFacts, wire.encode(samples.guard_facts())),
        venues={VenueId.BINANCE: facts},
        headroom_total_usd=D(4000),
        headroom_fast_total_usd=D(200),
        open_count=0,
        human_resumes=(),
        registered_authorities={},
        gap_exposure_usd=D(0),
        headroom_gap_usd=D(4000),
        release_suspect=None,
        ceiling_set_sha256=policy.ceiling.sha256,
        consent_id=LVA_ID,
        facts_seq=policy.guard.facts_seq,
        as_of_ns=NOW_UTC_NS,
    )
    policy = replace(
        policy,
        guard=snapshot,
        guard_origin=GuardOrigin(
            book=RiskBook.LIVE,
            source=GuardSource.SBOX_CLIENT,
            virtual_account_hash=None,
            canary_source=CanarySource.SBOX_LAST,
            canary_other_venues=None,
        ),
        guard_leverage=policy.guard_leverage.model_copy(update={"bracket_sha256": bound_hash}),
    )
    operating = inputs.venue_operating[0].model_copy(update={"live_lock_passed": True})
    assert policy.ceiling is not None
    retained_report = None
    for consent_hash, expected in ((policy.ceiling.sha256, True), (limits.content_hash, False)):
        consent = LiveAuthorization(
            confirmation_id=LVA_ID,
            limit_set_hash=consent_hash,
            stage=LiveStage.FULL,
            confirmed_utc_ns=NOW_UTC_NS,
        )
        inputs = inputs.model_copy(
            update={
                "book": RiskBook.LIVE,
                "brackets": (table,),
                "venue_operating": (operating,),
                "live_authorization": consent,
                "venue_authorizations": (make_vau(limit_set_hash=consent_hash),),
            }
        )
        raw_report = evaluate_gates(intent, inputs, limits, current, policy)
        assert raw_report.open is expected
        if expected:
            retained_report = raw_report
        assert retained_report is not None
        # The adversarial reseal carries the actual positive LIVE report forward;
        # the verifier must reject its now-closed raw consent facts independently.
        verdict = answer.verdict.model_copy(
            update={
                "intent_id": intent.intent_id,
                "book": RiskBook.LIVE,
                "inputs_hash": canonical_sha256(inputs.model_dump()),
                "policy_hash": policy.policy_hash,
                "gates": retained_report,
            }
        )
        provenance = answer.approval.provenance.model_copy(
            update={
                "guard_snapshot_sha256": sha256(encode(snapshot)).hexdigest(),
                "bracket_sha256": bound_hash,
            }
        )
        approval = answer.approval.model_copy(
            update={
                "intent_id": intent.intent_id,
                "book": RiskBook.LIVE,
                "inputs_hash": verdict.inputs_hash,
                "verdict_hash": verdict.verdict_hash,
                "provenance": provenance,
            }
        ).sealed()
        assert (
            verify_approval(
                intent,
                inputs,
                limits,
                current,
                derived,
                policy,
                GateAnswer(verdict=verdict, approval=approval),
            )
            is expected
        )


def test_management_risk_keeps_raw_declared_stop_after_tick_rounding() -> None:
    intent, inputs, limits, current, derived, policy, answer = _management_case()
    assert answer.protection_approval is not None
    assert intent.protection is not None
    assert intent.protection.stop is not None
    raw, attached = D("81518.64"), D("81518.7")
    request = intent.protection.stop.model_copy(update={"trigger_price": raw})
    intent = intent.model_copy(
        update={"protection": intent.protection.model_copy(update={"stop": request})}
    )
    protected = answer.protection_approval
    protected = protected.model_copy(
        update={
            "stop": protected.stop.model_copy(update={"trigger_price": attached}),
            "provenance": protected.provenance.model_copy(update={"declared_stop": raw}),
        }
    ).sealed()
    answer = GateAnswer(verdict=answer.verdict, approval=None, protection_approval=protected)
    assert verify_approval(intent, inputs, limits, current, derived, policy, answer)
    assert inputs.markets[0].mark is not None
    mark = inputs.markets[0].mark.mark_price
    raw_loss = D("0.001") * (mark - raw + D("0.0005") * raw)
    rounded_loss = D("0.001") * (mark - attached + D("0.0005") * attached)
    # A budget strictly between those losses would pass if tick rounding replaced the
    # declared price in risk calculations. The whole held quantity must instead refuse.
    cap = (raw_loss + rounded_loss) / 2 / D(10000)
    working = current.working.model_copy(update={"risk_per_trade": cap})
    current = current.model_copy(update={"working": working})
    assert not verify_approval(intent, inputs, limits, current, derived, policy, answer)


def test_resealed_derived_policy_mismatches_are_independently_refused() -> None:
    intent, inputs, limits, current, derived, policy, answer = _case()
    assert answer.approval is not None
    assert verify_approval(intent, inputs, limits, current, derived, policy, answer)
    different_method = policy.method.model_copy(update={"cvar_tail_multiplier": D(1)})
    connected_matrix = CorrelationMatrix(
        coins=("BTC", "ETH"),
        groups={"BTC": "CRYPTO", "ETH": "CRYPTO"},
        values={("BTC", "ETH"): D("0.9")},
    )
    inconsistent = (
        replace(derived, stress_moves={}),
        replace(derived, cvar_model=replace(derived.cvar_model, method=different_method)),
        replace(derived, cvar_model=replace(derived.cvar_model, matrix=connected_matrix)),
    )
    for changed in inconsistent:
        verdict = answer.verdict.model_copy(update={"derived_hash": changed.derived_hash})
        approval = answer.approval.model_copy(
            update={"verdict_hash": verdict.verdict_hash}
        ).sealed()
        assert not verify_approval(
            intent,
            inputs,
            limits,
            current,
            changed,
            policy,
            GateAnswer(verdict=verdict, approval=approval),
        )


def test_management_requires_known_matching_guard_leverage_after_resealing() -> None:
    intent, inputs, limits, current, derived, policy, answer = _management_case()
    assert policy.guard is not None
    assert isinstance(policy.guard, GuardFacts)
    assert answer.protection_approval is not None
    snapshot = policy.guard
    for levels in ({}, {intent.symbol: 2}):
        changed = replace(
            snapshot,
            venues={
                VenueId.BINANCE: replace(snapshot.venues[VenueId.BINANCE], leverage_in_force=levels)
            },
        )
        policy = replace(policy, guard=changed)
        verdict = answer.verdict.model_copy(update={"policy_hash": policy.policy_hash})
        protected = answer.protection_approval
        provenance = protected.provenance.model_copy(
            update={"guard_snapshot_sha256": sha256(encode(changed)).hexdigest()}
        )
        protected = protected.model_copy(
            update={
                "verdict_hash": verdict.verdict_hash,
                "provenance": provenance,
            }
        ).sealed()
        assert not verify_approval(
            intent,
            inputs,
            limits,
            current,
            derived,
            policy,
            GateAnswer(verdict=verdict, approval=None, protection_approval=protected),
        )


def test_current_authority_deadline_is_checked_independently_of_creation_time() -> None:
    _, inputs, limits, current, derived, policy, answer = _case()
    assert policy.guard is not None
    assert answer.approval is not None
    assert answer.approval.provenance is not None
    intent = make_intent(sizing={"basis": "RISK_FRACTION", "value": "0.00015"})
    assert intent.authority_ref is not None
    snapshot = policy.guard
    for lifetime, expected in ((10_000_000_000, True), (2_500_000_000, False)):
        expiry = intent.created_utc_ns + lifetime
        intent = intent.model_copy(update={"authority_valid_until_utc_ns": expiry})
        assert intent.authority_ref is not None
        authority = RegisteredAuthority(
            kind=AuthorityKind.PLAN,
            symbols=(intent.symbol,),
            families=(),
            excluded_symbols=(),
            exclude_venues=(),
            sides=(AuthoritySide.LONG,),
            size_factor=D(1),
            valid_until_utc_ns=expiry,
        )
        changed = replace(snapshot, registered_authorities={intent.authority_ref: authority})
        policy = replace(policy, guard=changed)
        verdict = answer.verdict.model_copy(
            update={
                "intent_id": intent.intent_id,
                "policy_hash": policy.policy_hash,
            }
        )
        provenance = answer.approval.provenance.model_copy(
            update={
                "origin": intent.origin,
                "authority_ref": intent.authority_ref,
                "authority_kind": intent.authority_kind,
                "guard_snapshot_sha256": sha256(encode(changed)).hexdigest(),
            }
        )
        approval = answer.approval.model_copy(
            update={
                "intent_id": intent.intent_id,
                "verdict_hash": verdict.verdict_hash,
                "provenance": provenance,
            }
        ).sealed()
        assert (
            verify_approval(
                intent,
                inputs,
                limits,
                current,
                derived,
                policy,
                GateAnswer(verdict=verdict, approval=approval),
            )
            is expected
        )


def test_funding_intervals_and_payload_instrument_identity_are_required() -> None:
    intent, inputs, limits, current, derived, policy, answer = _case()
    assert answer.approval is not None
    zero_intervals = replace(policy, funding_intervals=0)
    verdict = answer.verdict.model_copy(update={"policy_hash": zero_intervals.policy_hash})
    approval = answer.approval.model_copy(update={"verdict_hash": verdict.verdict_hash}).sealed()
    assert not verify_approval(
        intent,
        inputs,
        limits,
        current,
        derived,
        zero_intervals,
        GateAnswer(verdict=verdict, approval=approval),
    )
    for fields in ({"margin_asset": "BTC"}, {"family": ContractFamily.QUARTERLY_DELIVERY}):
        verdict = answer.verdict.model_copy(
            update={"margin_asset": fields.get("margin_asset", "USDT")}
        )
        approval = answer.approval.model_copy(
            update={
                **fields,
                "verdict_hash": verdict.verdict_hash,
            }
        ).sealed()
        assert not verify_approval(
            intent,
            inputs,
            limits,
            current,
            derived,
            policy,
            GateAnswer(verdict=verdict, approval=approval),
        )


def test_coin_wallet_k_consumes_account_headroom_without_reducing_trade_budget() -> None:
    intent, inputs, limits, current, derived, policy, answer = _case()
    assert policy.guard is not None
    assert policy.ceiling is not None
    ceiling = policy.ceiling
    assert answer.approval is not None
    assert answer.approval.provenance is not None
    assert answer.verdict.approved_notional_usd is not None
    assert inputs.markets[0].mark is not None
    index = inputs.markets[0].mark.index_price
    equity = D(100000)
    current = state(equity=equity, now_ns=NOW_UTC_NS)
    inverse = make_coin_m_spec()
    coin = make_pool(
        venue=ContractVenue.COIN_M,
        asset="BTC",
        wallet_balance=D("0.2"),
        margin_balance=D("0.2"),
        available_balance=D("0.2"),
    )
    stable_balance = equity - coin.wallet_balance * index
    stable = make_pool(
        wallet_balance=stable_balance,
        margin_balance=stable_balance,
        available_balance=stable_balance,
    )
    account = inputs.accounts[0].model_copy(update={"pools": (stable, coin)})
    reserve = make_reservation(
        symbol=inverse.symbol,
        venue=inverse.venue,
        quantity=D(1),
        entry_price=D("82760"),
        stop_price=D(60000),
        margin_asset="BTC",
        margin=D("0.00121"),
    )
    inputs = inputs.model_copy(
        update={
            "accounts": (account,),
            "instruments": (*inputs.instruments, inverse),
            "fees": (*inputs.fees, make_fees(inverse.symbol, inverse.venue)),
            "markets": (*inputs.markets, make_market(inverse.symbol, inverse.venue)),
            "reservations": (reserve,),
            "coin_mappings": (
                *inputs.coin_mappings,
                CoinMappingFacts(
                    venue=inverse.venue,
                    symbol=inverse.symbol,
                    match=CoinMatch.MATCHED,
                    coin="BTC",
                    multiplier=D(1),
                    reference_symbol=intent.reference_symbol,
                    as_of_ms=NOW_UTC_NS // 1_000_000,
                ),
            ),
        }
    ).canonical_snapshot()
    derived = replace(
        derived,
        instruments=(
            *derived.instruments,
            replace(derived.instruments[0], key=inverse.key),
        ),
    )
    policy = replace(
        policy,
        funding=(
            *policy.funding,
            FundingSample(
                symbol=inverse.symbol,
                venue=inverse.venue,
                predicted_rate=D(0),
                last_rate=D(0),
                as_of_utc_ns=NOW_UTC_NS,
            ),
        ),
    )
    # The undispatched inverse LONG lowers the pool's worst stop to 60,000.
    # Its K is over $4,500, far beyond the $490 trade budget; its own W is only ~$38.
    k = D("0.2") * (index - D(60000)) * D("1.002")
    assert k > D(4000)
    snapshot = policy.guard
    assert snapshot is not None
    steps = PaperSteps(
        venues={VenueId.BINANCE: snapshot.venues[VenueId.BINANCE].steps}, fast=snapshot.steps
    )
    total_loss = ceiling.values[CeilingKey.TOTAL_LOSS]
    assert isinstance(total_loss, D)
    for facts_seq, (total, expected) in enumerate(((D(10000), True), (k / 2, False)), start=2):
        # Historical reference capital controls the lifetime-loss headroom. The
        # undispatched reservation stays outside the published virtual account.
        changed, origin = paper_guard_snapshot(
            PaperAccount(
                book=RiskBook.PAPER,
                venues=(
                    PaperVenueAccount(
                        venue=VenueId.BINANCE,
                        pools=tuple(
                            PaperPool(
                                pool_id=f"{pool.venue.value}:{pool.asset}",
                                wallet_balance=pool.wallet_balance,
                                margin_balance=pool.margin_balance,
                                usd_price=index if pool.asset == "BTC" else D(1),
                                coin_collateral=pool.asset == "BTC",
                            )
                            for pool in account.pools
                        ),
                        positions=(),
                        pending_entries=(),
                        day_start_equity_usd=equity,
                        hwm_nav=D(1),
                        nav_units=equity,
                        reference_capital_usd=(equity - total) / (1 - total_loss),
                        fast_realized_pnl_usd=D(0),
                    ),
                ),
                as_of_ns=NOW_UTC_NS,
                facts_seq=facts_seq,
            ),
            ceiling,
            steps,
            None,
            canary_source=CanarySource.UNAVAILABLE,
            canary_other_venues=None,
        )
        policy = replace(policy, guard=changed, guard_origin=origin)
        verdict = answer.verdict.model_copy(
            update={
                "inputs_hash": canonical_sha256(inputs.model_dump()),
                "derived_hash": derived.derived_hash,
                "policy_hash": policy.policy_hash,
                "approved_notional_fraction": answer.verdict.approved_notional_usd / equity,
                "gates": evaluate_gates(intent, inputs, limits, current, policy),
            }
        )
        provenance = answer.approval.provenance.model_copy(
            update={
                "guard_snapshot_sha256": sha256(encode(changed)).hexdigest(),
                "guard_facts_seq": changed.facts_seq,
            }
        )
        approval = answer.approval.model_copy(
            update={
                "inputs_hash": verdict.inputs_hash,
                "verdict_hash": verdict.verdict_hash,
                "provenance": provenance,
            }
        ).sealed()
        assert (
            verify_approval(
                intent,
                inputs,
                limits,
                current,
                derived,
                policy,
                GateAnswer(verdict=verdict, approval=approval),
            )
            is expected
        )

        evaluated = evaluate(intent, inputs, limits, current, derived, policy)
        assert (evaluated.approval is not None) is expected


def test_add_risk_budget_covers_held_and_new_quantity_as_one_trade() -> None:
    _, inputs, limits, current, derived, policy, answer = _case()
    assert answer.approval is not None
    assert answer.approval.provenance is not None
    assert policy.guard is not None
    assert isinstance(policy.guard, GuardFacts)
    market = inputs.markets[0]
    assert market.mark is not None
    market = market.model_copy(
        update={
            "mark": market.mark.model_copy(update={"mark_price": D(100), "index_price": D(100)}),
            "last_price": D(100),
        }
    )
    held = make_position(
        quantity=D(1),
        entry_price=D(100),
        stop_price=D(99),
        leverage=1,
        isolated_wallet=D(100),
        liquidation_price=D(1),
    )
    inputs = inputs.model_copy(
        update={
            "accounts": (inputs.accounts[0].model_copy(update={"positions": (held,)}),),
            "markets": (market,),
            "fees": (inputs.fees[0].model_copy(update={"maker_rate": D(0), "taker_rate": D(0)}),),
        }
    )
    derived = replace(
        derived,
        instruments=(
            replace(
                derived.instruments[0],
                atr=AtrEstimate(quality=VolQuality.OK, atr=D("0.1"), bars=20),
            ),
        ),
    )
    facts = replace(
        policy.guard.venues[VenueId.BINANCE],
        positions=(
            PositionFact(
                symbol=held.symbol,
                s_star=D(99),
                whole_cover=True,
                x_pos_usd=D("-1.2574"),
                f_next_usd=D(0),
            ),
        ),
        leverage_in_force={held.symbol: 1},
    )
    snapshot = replace(policy.guard, venues={VenueId.BINANCE: facts}, open_count=1)
    policy = replace(policy, guard=snapshot)
    for requested, expected in (("0.02", True), ("0.01", False)):
        intent = make_intent(
            origin="MANUAL",
            authority_ref=None,
            authority_kind=None,
            authority_valid_until_utc_ns=None,
            authority_scope=None,
            action=IntentAction.ADD,
            trade_ref=TRADE_ID,
            entry_price="100",
            invalidation_price=None,
            sizing={"basis": "NOTIONAL_FRACTION", "value": requested},
            protection={
                "stop": {"trigger_price": "99", "working_type": "MARK_PRICE"},
                "take_profits": [],
                "trailing": None,
            },
        )
        verdict = answer.verdict.model_copy(
            update={
                "intent_id": intent.intent_id,
                "approved_quantity": D(1),
                "approved_notional_usd": D(100),
                "approved_notional_fraction": D("0.01"),
                "inputs_hash": canonical_sha256(inputs.model_dump()),
                "derived_hash": derived.derived_hash,
                "policy_hash": policy.policy_hash,
            }
        )
        provenance = answer.approval.provenance.model_copy(
            update={
                "declared_stop": D(99),
                "worst_entry_price": D(100),
                "guard_snapshot_sha256": sha256(encode(snapshot)).hexdigest(),
            }
        )
        approval = answer.approval.model_copy(
            update={
                "intent_id": intent.intent_id,
                "verdict_hash": verdict.verdict_hash,
                "quantity": D(1),
                "entry_price": D(100),
                "stop": answer.approval.stop.model_copy(update={"trigger_price": D(99)}),
                "inputs_hash": verdict.inputs_hash,
                "provenance": provenance,
            }
        ).sealed()
        # Both versions request the same new q=1. At zero costs, new-leg loss=$1,
        # combined loss=$2; only the request implying a $2 whole-trade budget fits.
        assert (
            verify_approval(
                intent,
                inputs,
                limits,
                current,
                derived,
                policy,
                GateAnswer(verdict=verdict, approval=approval),
            )
            is expected
        )


def test_resealed_double_quantity_is_caught_by_independent_budget() -> None:
    intent, inputs, limits, current, derived, policy, answer = _case()
    assert verify_approval(intent, inputs, limits, current, derived, policy, answer)
    assert answer.approval is not None
    verdict = answer.verdict.model_copy(
        update={
            "approved_quantity": D("0.002"),
            "approved_notional_usd": D("165.52"),
            "approved_notional_fraction": D("0.016552"),
        }
    )
    approval = answer.approval.model_copy(
        update={"quantity": D("0.002"), "verdict_hash": verdict.verdict_hash}
    ).sealed()
    forged = GateAnswer(verdict=verdict, approval=approval)
    assert not verify_approval(intent, inputs, limits, current, derived, policy, forged)


def test_missing_provenance_and_wrong_snapshot_fail_even_with_valid_seals() -> None:
    intent, inputs, limits, current, derived, policy, answer = _case()
    assert answer.approval is not None
    assert answer.approval.provenance is not None
    missing = answer.approval.model_copy(update={"provenance": None}).sealed()
    assert not verify_approval(
        intent,
        inputs,
        limits,
        current,
        derived,
        policy,
        GateAnswer(verdict=answer.verdict, approval=missing),
    )
    provenance = answer.approval.provenance.model_copy(update={"guard_facts_seq": 999})
    changed = answer.approval.model_copy(update={"provenance": provenance}).sealed()
    assert not verify_approval(
        intent,
        inputs,
        limits,
        current,
        derived,
        policy,
        GateAnswer(verdict=answer.verdict, approval=changed),
    )


# --- hand-off H-5: the lab's assumed arming (chunk-B residual, decision D5) ----------------------

_LAB = IntentAuthorityKind.LAB_ASSUMED_ARMED
_LAB_BOOKS = (RiskBook.BACKTEST, RiskBook.SIMULATION)
_WHOLE_SHARE: Final = fast_limits(risk_fraction_of_normal=D(1))
_Case = tuple[TradeIntent, RiskInputs, RiskLimitSet, RiskState, DerivedInputs, EvaluationPolicy]


def _authorised(
    book: RiskBook, kind: IntentAuthorityKind, *, registry: AuthorityKind | None = None
) -> _Case:
    """The flat case on the virtual ``book``: an AI entry under ``kind``, its authority registered.

    The guard's registry speaks its own kinds (guard_wire.AuthorityKind: PLAN, ARMING, TWO_LEG,
    DRILL) and has none for the lab's assumption: the arming the lab assumes is registered as an
    ARMING (risk_intent.REGISTERED_KIND). ``registry`` registers another kind under the same id.
    Since Phase 10 task OP2 (K38) an arming, and the lab's assumption of one, draws on the user's
    FAST hard limits: the case carries them, at the whole share of the normal risk so every size
    is the one approved before OP2, and the book's FAST facts (a plan never reads them).
    """
    _, inputs, limits, _, derived, policy, _ = _case()
    assert policy.ceiling is not None
    planned = kind is IntentAuthorityKind.PLAN
    ref = DECISION_ID if planned else ARMING_ID
    intent = make_intent(
        book=book.value,
        authority_ref=ref,
        authority_kind=kind.value,
        sizing={"basis": "RISK_FRACTION", "value": "0.00015"},
    )
    assert intent.authority_valid_until_utc_ns is not None
    if registry is None:
        registry = AuthorityKind.PLAN if planned else AuthorityKind.ARMING
    registered = RegisteredAuthority(
        kind=registry,
        symbols=(intent.reference_symbol,),
        families=(),
        excluded_symbols=(),
        exclude_venues=(),
        sides=(AuthoritySide.LONG,),
        size_factor=D(1),
        valid_until_utc_ns=intent.authority_valid_until_utc_ns,
    )
    snapshot, origin = _virtual_guard(book, policy.ceiling, {ref: registered})
    policy = replace(policy, guard=snapshot, guard_origin=origin, fast_limits=_WHOLE_SHARE)
    inputs = validated_fields(inputs, book=book, fast_use=fast_use())
    current = state(book=book, equity=D(10_000), now_ns=NOW_UTC_NS)
    return intent, inputs, limits, current, derived, policy


def _on_live(case: _Case) -> _Case:
    """The same entry on a consented LIVE book over quiet safe-box facts, its registry kept."""
    intent, inputs, limits, _, derived, policy = case
    ceiling = policy.ceiling
    assert policy.guard is not None
    assert ceiling is not None
    assert policy.guard_leverage is not None
    table = inputs.brackets[0].model_copy(
        update={"source": BracketSource.SIGNED_READ, "as_of_utc_ns": NOW_UTC_NS}
    )
    facts = replace(
        decode(VenueGuardFacts, wire.encode(samples.venue_guard_facts(quiet=True))),
        equity_guard_usd=D(10000),
        day_start_equity_usd=D(10000),
        hwm_nav=D(1),
        nav_units=D(10000),
        headroom_daily_usd=D(1000),
        headroom_drawdown_usd=D(1500),
        headroom_fast_usd=D(200),
        funding_reserve_usd=D(0),
        permission_read_at_ns=NOW_UTC_NS,
    )
    snapshot = replace(
        decode(GuardFacts, wire.encode(samples.guard_facts())),
        venues={VenueId.BINANCE: facts},
        headroom_total_usd=D(4000),
        headroom_fast_total_usd=D(200),
        open_count=0,
        human_resumes=(),
        registered_authorities=dict(policy.guard.registered_authorities),
        gap_exposure_usd=D(0),
        headroom_gap_usd=D(4000),
        release_suspect=None,
        ceiling_set_sha256=ceiling.sha256,
        consent_id=LVA_ID,
        facts_seq=policy.guard.facts_seq,
        as_of_ns=NOW_UTC_NS,
    )
    policy = replace(
        policy,
        guard=snapshot,
        guard_origin=GuardOrigin(
            book=RiskBook.LIVE,
            source=GuardSource.SBOX_CLIENT,
            virtual_account_hash=None,
            canary_source=CanarySource.SBOX_LAST,
            canary_other_venues=None,
        ),
        guard_leverage=policy.guard_leverage.model_copy(
            update={"bracket_sha256": canonical_sha256(table.model_dump())}
        ),
    )
    consent = LiveAuthorization(
        confirmation_id=LVA_ID,
        limit_set_hash=ceiling.sha256,
        stage=LiveStage.FULL,
        confirmed_utc_ns=NOW_UTC_NS,
    )
    operating = inputs.venue_operating[0].model_copy(update={"live_lock_passed": True})
    inputs = inputs.model_copy(
        update={
            "book": RiskBook.LIVE,
            "brackets": (table,),
            "venue_operating": (operating,),
            "live_authorization": consent,
            "venue_authorizations": (make_vau(limit_set_hash=ceiling.sha256),),
        }
    )
    current = state(book=RiskBook.LIVE, equity=D(10_000), now_ns=NOW_UTC_NS)
    intent = intent.model_copy(update={"book": RiskBook.LIVE})
    return intent, inputs, limits, current, derived, policy


@pytest.mark.parametrize("book", [*_LAB_BOOKS, RiskBook.PAPER])
def test_a_registered_brain_plan_approves_the_same_entry_on_every_virtual_book(
    book: RiskBook,
) -> None:
    """The control of the cases below: under a plan of the brains the entry is approved."""
    intent, inputs, limits, current, derived, policy = _authorised(book, IntentAuthorityKind.PLAN)
    report = evaluate_gates(intent, inputs, limits, current, policy)
    assert report.open, report.codes
    answer = evaluate(intent, inputs, limits, current, derived, policy)
    assert answer.approval is not None, answer.verdict.reason_codes
    assert verify_approval(intent, inputs, limits, current, derived, policy, answer)


@pytest.mark.parametrize("book", _LAB_BOOKS)
def test_the_lab_assumed_arming_is_approved_and_verified_on_backtest_and_simulation(
    book: RiskBook,
) -> None:
    """Hand-off H-5 (conflict C4 of the Phase 12-13 plan): the lab measures a code rule as if the
    brains had armed it, so its entry is approved on the lab's books against the ARMING registered
    for the assumption, the independent verifier accepts it, and the approval names the kind."""
    intent, inputs, limits, current, derived, policy = _authorised(book, _LAB)
    report = evaluate_gates(intent, inputs, limits, current, policy)
    assert report.open, report.codes
    answer = evaluate(intent, inputs, limits, current, derived, policy)
    assert answer.verdict.decision is VerdictDecision.APPROVED, answer.verdict.reason_codes
    assert answer.approval is not None
    assert answer.approval.provenance is not None
    assert answer.approval.provenance.authority_kind is _LAB
    assert verify_approval(intent, inputs, limits, current, derived, policy, answer)


@pytest.mark.parametrize(
    "registry", [AuthorityKind.PLAN, AuthorityKind.TWO_LEG, AuthorityKind.DRILL]
)
@pytest.mark.parametrize("book", _LAB_BOOKS)
def test_the_lab_assumed_arming_is_covered_only_by_a_registered_arming(
    book: RiskBook, registry: AuthorityKind
) -> None:
    """Every check against the registry still applies on the lab's books: the same id registered
    as a plan, a two-leg or a drill statement covers no assumed arming."""
    intent, inputs, limits, current, derived, policy = _authorised(book, _LAB, registry=registry)
    report = evaluate_gates(intent, inputs, limits, current, policy)
    assert report.open, report.codes
    answer = evaluate(intent, inputs, limits, current, derived, policy)
    assert answer.verdict.gates == report
    assert answer.verdict.reason_codes == (RiskCode.NO_BRAIN_AUTHORITY,)
    assert answer.approval is None


@pytest.mark.parametrize("live", [False, True])
def test_the_entry_gate_refuses_the_lab_assumed_arming_on_paper_and_live(*, live: bool) -> None:
    """Hand-off H-5: on PAPER and LIVE nothing trades without the brains (amendment 3)."""
    planned = _authorised(RiskBook.PAPER, IntentAuthorityKind.PLAN)
    assumed = _authorised(RiskBook.PAPER, _LAB)
    if live:
        planned, assumed = _on_live(planned), _on_live(assumed)
    intent, inputs, limits, current, _, policy = planned
    assert evaluate_gates(intent, inputs, limits, current, policy).open
    intent, inputs, limits, current, derived, policy = assumed
    report = evaluate_gates(intent, inputs, limits, current, policy)
    assert not report.open
    assert report.codes == (RiskCode.NO_BRAIN_AUTHORITY,)
    answer = evaluate(intent, inputs, limits, current, derived, policy)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.verdict.reason_codes == (RiskCode.NO_BRAIN_AUTHORITY,)
    assert answer.verdict.gates == report
    assert answer.approval is None
    assert answer.protection_approval is None
    # The user's own orders need no brain authority: the gate does not read their fields.
    manual = intent.model_copy(update={"origin": IntentOrigin.MANUAL})
    assert evaluate_gates(manual, inputs, limits, current, policy).open


@pytest.mark.parametrize("book", list(RiskBook))
@pytest.mark.parametrize("action", [IntentAction.ADD, IntentAction.REPLACE_ENTRY])
def test_every_entry_action_under_the_lab_kind_is_gated_by_its_book(
    action: IntentAction, book: RiskBook
) -> None:
    """An ADD and a REPLACE_ENTRY open risk like a new entry: under the lab's assumption the gate
    adds exactly RISK.NO_BRAIN_AUTHORITY on PAPER and LIVE, and nothing on the lab's books, to the
    codes the same intent meets under an arming."""
    virtual = RiskBook.PAPER if book is RiskBook.LIVE else book
    armed = _authorised(virtual, IntentAuthorityKind.ARMING)
    if book is RiskBook.LIVE:
        armed = _on_live(armed)
    intent, inputs, limits, current, _, policy = armed
    assert intent.book is book
    update: dict[str, Any] = {"action": action, "trade_ref": TRADE_ID, "leg": 1}
    if action is IntentAction.REPLACE_ENTRY:
        update["target_ref"] = "x-replace-0001"
    control = intent.model_copy(update=update)
    assumed = control.model_copy(update={"authority_kind": _LAB})
    base = set(evaluate_gates(control, inputs, limits, current, policy).codes)
    codes = set(evaluate_gates(assumed, inputs, limits, current, policy).codes)
    assert RiskCode.NO_BRAIN_AUTHORITY not in base
    refused = set() if book in _LAB_BOOKS else {RiskCode.NO_BRAIN_AUTHORITY}
    assert codes == base | refused


def _resealed(answer: GateAnswer, intent: TradeIntent, policy: EvaluationPolicy) -> GateAnswer:
    """``answer``'s approval moved to ``intent`` with every seal repaired over ``policy.guard``."""
    assert answer.approval is not None
    assert answer.approval.provenance is not None
    assert policy.guard is not None
    verdict = answer.verdict.model_copy(
        update={"intent_id": intent.intent_id, "policy_hash": policy.policy_hash}
    )
    provenance = answer.approval.provenance.model_copy(
        update={
            "origin": intent.origin,
            "authority_ref": intent.authority_ref,
            "authority_kind": intent.authority_kind,
            "guard_snapshot_sha256": sha256(encode(policy.guard)).hexdigest(),
        }
    )
    approval = answer.approval.model_copy(
        update={
            "intent_id": intent.intent_id,
            "verdict_hash": verdict.verdict_hash,
            "provenance": provenance,
        }
    ).sealed()
    return GateAnswer(verdict=verdict, approval=approval)


@pytest.mark.parametrize("live", [False, True])
@pytest.mark.parametrize("kind", [IntentAuthorityKind.ARMING, _LAB])
def test_the_verifier_refuses_a_resealed_lab_approval_on_paper_and_live(
    kind: IntentAuthorityKind, *, live: bool
) -> None:
    """Hand-off H-5 in the verifier, on its own: a real arming approval on PAPER or LIVE, resealed
    for the same entry under the lab's assumption, fails although the registered ARMING still
    matches the assumption; the arming itself, resealed the same way, passes."""
    armed = _authorised(RiskBook.PAPER, IntentAuthorityKind.ARMING)
    claimed = _authorised(RiskBook.PAPER, kind)
    if live:
        armed, claimed = _on_live(armed), _on_live(claimed)
    original, inputs, limits, current, derived, policy = armed
    answer = evaluate(original, inputs, limits, current, derived, policy)
    assert answer.approval is not None, answer.verdict.reason_codes
    assert verify_approval(original, inputs, limits, current, derived, policy, answer)
    intent = claimed[0]
    assert intent.book is (RiskBook.LIVE if live else RiskBook.PAPER)
    assert intent.authority_kind is kind
    assert claimed[5].guard == policy.guard
    forged = _resealed(answer, intent, policy)
    verified = verify_approval(intent, inputs, limits, current, derived, policy, forged)
    assert verified is (kind is not _LAB)


@pytest.mark.parametrize("registry", [AuthorityKind.ARMING, AuthorityKind.PLAN])
@pytest.mark.parametrize("book", _LAB_BOOKS)
def test_the_verifier_matches_the_lab_assumption_only_to_a_registered_arming(
    book: RiskBook, registry: AuthorityKind
) -> None:
    """The verifier's own kind comparison: a lab approval resealed over a registry that holds the
    same id as a plan fails; over the ARMING it was approved against, it passes."""
    intent, inputs, limits, current, derived, policy = _authorised(book, _LAB)
    answer = evaluate(intent, inputs, limits, current, derived, policy)
    assert answer.approval is not None, answer.verdict.reason_codes
    _, _, _, _, _, changed = _authorised(book, _LAB, registry=registry)
    assert changed.guard is not None
    assert changed.guard.registered_authorities[ARMING_ID].kind is registry
    forged = _resealed(answer, intent, changed)
    verified = verify_approval(intent, inputs, limits, current, derived, changed, forged)
    assert verified is (registry is AuthorityKind.ARMING)


_REDUCTIONS: Final[dict[str, dict[str, Any]]] = {
    "CLOSE": {"order_kind": "MARKET", "protection": None, "timeframe": None},
    "REDUCE": {
        "order_kind": "MARKET",
        "reduce_fraction": "0.5",
        "protection": None,
        "timeframe": None,
    },
    "MOVE_PROTECTION": {
        "order_kind": None,
        "protection": {
            "stop": {"trigger_price": "82100.00", "working_type": "MARK_PRICE"},
            "take_profits": [],
            "trailing": None,
        },
    },
}


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.LIVE])
@pytest.mark.parametrize("action", list(_REDUCTIONS))
def test_a_reduction_under_the_lab_assumed_arming_is_never_blocked(
    book: RiskBook, action: str
) -> None:
    """A close, a reduction and a tighter stop never wait for a brain (amendment 3, INV-20)."""
    management, inputs, limits, current, derived, policy, _ = _management_case()
    if book is RiskBook.LIVE:
        _, inputs, limits, current, derived, policy = _on_live(
            (management, inputs, limits, current, derived, policy)
        )
    assert policy.guard_origin is not None
    assert inputs.book is current.book is policy.guard_origin.book is book
    assert inputs.accounts[0].positions
    intent = make_intent(
        book=book.value,
        action=action,
        trade_ref=TRADE_ID,
        leg=1,
        entry_price=None,
        time_in_force=None,
        sizing=None,
        leverage_request=None,
        margin_type_pref=None,
        invalidation_price=None,
        authority_ref=ARMING_ID,
        authority_kind=_LAB.value,
        **_REDUCTIONS[action],
    )
    assert evaluate_gates(intent, inputs, limits, current, policy).codes == ()
    answer = evaluate(intent, inputs, limits, current, derived, policy)
    assert answer.verdict.effect is IntentEffect.RISK_REDUCING
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert answer.verdict.reason_codes == ()


def test_the_verifier_rereads_the_lab_books_without_the_engine_helper() -> None:
    """Hand-off H-5 in the verifier: its own book set, read from the raw intent.

    The behaviour is proven by the resealed approvals above; this pins the form: the re-check is
    an unconditional statement of every AI intent's branch, before the registry is read, and the
    verifier does not call the engine's ``authority_admissible``.
    """
    source = PROJECT_ROOT / "src/trader_domain/risk_verify.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    method = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == "_authority"
    )
    branch = next(
        node
        for node in method.body
        if isinstance(node, ast.If)
        and ast.unparse(node.test) == "self.intent.origin is IntentOrigin.AI"
    )
    statements = [ast.unparse(node) for node in branch.body]
    recheck = statements.index(
        "_require(self.intent.authority_kind is not None and "
        "(self.intent.authority_kind.value != 'LAB_ASSUMED_ARMED' "
        "or self.intent.book in {RiskBook.BACKTEST, RiskBook.SIMULATION}))"
    )
    lookup = next(
        index
        for index, statement in enumerate(statements)
        if "guard.registered_authorities[" in statement
    )
    assert recheck < lookup
    assert not any(
        isinstance(node, ast.Name) and node.id == "authority_admissible" for node in ast.walk(tree)
    )
