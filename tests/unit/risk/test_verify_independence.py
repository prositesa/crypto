"""The independent verifier catches executable defects even when the seals are repaired."""

import ast
from dataclasses import replace
from decimal import Decimal
from hashlib import sha256

from tests.conftest import PROJECT_ROOT
from tests.safebox import samples
from tests.unit.risk.input_support import NOW_UTC_NS, make_inputs, make_position
from tests.unit.risk.state_support import guard, state
from tests.unit.risk.support import (
    make_approval,
    make_intent,
    make_limits,
    make_method,
    make_verdict,
    TRADE_ID,
)
from trader_domain.canonical_json import canonical_sha256
from trader_domain.exchange_models import PositionDirection
from trader_domain.guard_wire import CeilingView, PositionFact, decode, encode
from trader_domain.risk_book import BookTerms
from trader_domain.risk_evaluate import DerivedInputs, EvaluationPolicy, InstrumentDerived
from trader_domain.risk_inputs import BracketTier, FundingSample, GuardLeverageBound, RiskInputs
from trader_domain.risk_intent import IntentAction, LiveStage, TradeIntent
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
from trader_domain.risk_verdict import ApprovalProvenance, ApprovedProtectionIntent
from trader_domain.risk_verify import verify_approval
from trader_domain.venues import VenueId
from trader_safebox import wire

D = Decimal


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
    snapshot = guard(as_of_ns=NOW_UTC_NS, ceiling_set_sha256=ceiling.sha256, open_count=0)
    quiet = replace(
        snapshot.venues[VenueId.BINANCE],
        equity_guard_usd=D(10_000),
        headroom_daily_usd=D(10_000),
        headroom_drawdown_usd=D(10_000),
        headroom_fast_usd=D(10_000),
        leverage_in_force={},
        positions=(),
        canary=replace(
            snapshot.venues[VenueId.BINANCE].canary,
            active=False,
            evidence_venue=None,
            risk_cap_fraction=None,
        ),
    )
    snapshot = replace(
        snapshot,
        venues={VenueId.BINANCE: quiet},
        headroom_total_usd=D(10_000),
        headroom_gap_usd=D(10_000),
    )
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
            m_eff=D("0.005"),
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


def test_verifier_uses_no_risk_calculation_imports() -> None:
    source = PROJECT_ROOT / "src/trader_domain/risk_verify.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    permitted = {
        "risk_evaluate": {"DerivedInputs", "EvaluationPolicy"},
        "risk_inputs": {
            "AccountState",
            "TradeOutcome",
            "PoolBalance",
            "BracketBasis",
            "BracketSource",
            "BracketTable",
            "BracketTier",
            "InstrumentRiskSpec",
            "RiskInputs",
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
