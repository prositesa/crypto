"""Repaired seals and a forged open report cannot substitute for raw entry gates."""

from dataclasses import replace
from decimal import Decimal
from hashlib import sha256

import pytest

from tests.unit.risk.family_support import family_case, family_spec
from tests.unit.risk.input_support import NOW_UTC_NS, make_position
from tests.unit.risk.test_verify_independence import _case
from trader_domain.canonical_json import canonical_sha256
from trader_domain.contract_family import ContractFamily
from trader_domain.guard_wire import encode
from trader_domain.market_quality import DataState, GlobalState
from trader_domain.risk_evaluate import DerivedInputs, EvaluationPolicy, evaluate
from trader_domain.risk_inputs import CoinMatch, IntegrityFact, RiskInputs
from trader_domain.risk_intent import TradeIntent
from trader_domain.risk_limits import RiskLimitSet
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_state import RiskState
from trader_domain.risk_verdict import GateReport
from trader_domain.risk_verify import verify_approval
from trader_domain.venues import venue_of

type Case = tuple[
    TradeIntent, RiskInputs, RiskLimitSet, RiskState, DerivedInputs, EvaluationPolicy, GateAnswer
]
D = Decimal


def _verified(case: Case) -> bool:
    return verify_approval(*case)


def _resealed(
    case: Case, *, inputs: RiskInputs | None = None, policy: EvaluationPolicy | None = None
) -> Case:
    intent, old_inputs, limits, current, derived, old_policy, answer = case
    inputs = old_inputs if inputs is None else inputs
    policy = old_policy if policy is None else policy
    assert answer.approval is not None
    assert answer.approval.provenance is not None
    provenance = answer.approval.provenance
    if policy.guard is not None:
        provenance = provenance.model_copy(
            update={
                "guard_snapshot_sha256": sha256(encode(policy.guard)).hexdigest(),
                "guard_facts_seq": policy.guard.facts_seq,
            }
        )
    verdict = answer.verdict.model_copy(
        update={
            "inputs_hash": canonical_sha256(inputs.model_dump()),
            "policy_hash": policy.policy_hash,
            "gates": GateReport(codes=(), notes=()),
        }
    )
    approval = answer.approval.model_copy(
        update={
            "inputs_hash": verdict.inputs_hash,
            "verdict_hash": verdict.verdict_hash,
            "provenance": provenance,
        }
    ).sealed()
    return (
        intent,
        inputs,
        limits,
        current,
        derived,
        policy,
        GateAnswer(verdict=verdict, approval=approval),
    )


@pytest.mark.parametrize(
    "state",
    [
        DataState.STALE,
        DataState.GAP,
        DataState.DESYNC,
        DataState.CROSSED,
        DataState.INVALID,
        DataState.DISCONNECTED,
        DataState.UNKNOWN,
    ],
)
def test_resealed_open_report_never_authorizes_bad_raw_symbol_state(state: DataState) -> None:
    case = _case()
    assert _verified(case)
    market = case[1].markets[0]
    quality = market.quality.model_copy(update={"state": state, "gate_open": True, "ntc_codes": ()})
    inputs = case[1].model_copy(
        update={"markets": (market.model_copy(update={"quality": quality}),)}
    )
    assert not _verified(_resealed(case, inputs=inputs))


@pytest.mark.parametrize("state", [GlobalState.NO_TRADE, GlobalState.UNKNOWN])
def test_raw_global_state_closes_a_resealed_open_report(state: GlobalState) -> None:
    case = _case()
    assert _verified(case)
    inputs = case[1].model_copy(
        update={
            "global_quality": case[1].global_quality.model_copy(
                update={"state": state, "ntc_codes": ()}
            )
        }
    )
    assert not _verified(_resealed(case, inputs=inputs))


@pytest.mark.parametrize("flag", ["excluded", "provisional"])
def test_symbol_exclusion_and_provisional_status_are_independent_vetoes(flag: str) -> None:
    case = _case()
    assert _verified(case)
    market = case[1].markets[0]
    quality = market.quality.model_copy(update={flag: True, "gate_open": True})
    inputs = case[1].model_copy(
        update={"markets": (market.model_copy(update={"quality": quality}),)}
    )
    assert not _verified(_resealed(case, inputs=inputs))


@pytest.mark.parametrize(("extra_age", "expected"), [(-1, True), (0, True), (1, False)])
def test_raw_quality_age_is_inclusive_and_not_the_approval_ttl(
    extra_age: int, *, expected: bool
) -> None:
    case = _case()
    assert _verified(case)
    market = case[1].markets[0]
    age = case[5].method.verdict_max_age_ms * 1_000_000 + extra_age
    quality = market.quality.model_copy(update={"as_of_utc_ns": NOW_UTC_NS - age})
    inputs = case[1].model_copy(
        update={"markets": (market.model_copy(update={"quality": quality}),)}
    )
    assert _verified(_resealed(case, inputs=inputs)) is expected


@pytest.mark.parametrize("depth_kind", ["missing", "old", "future"])
def test_unjudged_book_requires_a_fresh_depth_sample(depth_kind: str) -> None:
    case = _case()
    assert _verified(case)
    assert case[5].gate_policy is not None
    market = case[1].markets[0]
    depth = market.liquidity.depth
    assert depth is not None
    if depth_kind == "missing":
        depth = None
    else:
        at = (
            NOW_UTC_NS - case[5].gate_policy.depth_snapshot_max_age_ns - 1
            if depth_kind == "old"
            else NOW_UTC_NS + 1
        )
        depth = depth.model_copy(update={"as_of_utc_ns": at})
    market = market.model_copy(
        update={
            "quality": market.quality.model_copy(update={"book_judged": False, "gate_open": True}),
            "liquidity": market.liquidity.model_copy(update={"depth": depth}),
        }
    )
    assert not _verified(_resealed(case, inputs=case[1].model_copy(update={"markets": (market,)})))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("ai_available", None),
        ("ai_available", False),
        ("db_ok", False),
        ("audit_ok", None),
        ("malformed_ai_response", True),
    ],
)
def test_raw_operating_faults_are_not_overridden_by_empty_gate_codes(
    field: str, value: object
) -> None:
    case = _case()
    assert _verified(case)
    inputs = case[1].model_copy(
        update={"operating": case[1].operating.model_copy(update={field: value})}
    )
    assert not _verified(_resealed(case, inputs=inputs))


@pytest.mark.parametrize(
    "field",
    [
        "network_down",
        "exchange_degraded",
        "exchange_inconsistent",
        "withdrawal_permission_detected",
    ],
)
def test_candidate_venue_raw_faults_are_independently_checked(field: str) -> None:
    case = _case()
    assert _verified(case)
    operating = case[1].venue_operating[0].model_copy(update={field: True})
    assert not _verified(
        _resealed(case, inputs=case[1].model_copy(update={"venue_operating": (operating,)}))
    )


@pytest.mark.parametrize("field", ["one_way", "single_asset_ok", "trading_locked"])
def test_candidate_account_modes_do_not_trust_the_open_report(field: str) -> None:
    case = _case()
    assert _verified(case)
    account = case[1].accounts[0]
    modes = account.modes.model_copy(update={field: field == "trading_locked"})
    inputs = case[1].model_copy(update={"accounts": (account.model_copy(update={"modes": modes}),)})
    assert not _verified(_resealed(case, inputs=inputs))


@pytest.mark.parametrize("match", [CoinMatch.UNMAPPED, CoinMatch.CONFLICT, CoinMatch.ALIAS_SUSPECT])
def test_candidate_mapping_must_be_matched_before_sizing(match: CoinMatch) -> None:
    case = _case()
    assert _verified(case)
    mapping = case[1].coin_mappings[0].model_copy(update={"match": match})
    assert not _verified(
        _resealed(case, inputs=case[1].model_copy(update={"coin_mappings": (mapping,)}))
    )


@pytest.mark.parametrize("field", ["gate_policy", "guard_origin"])
def test_unknown_gate_configuration_or_guard_provenance_never_approves(field: str) -> None:
    case = _case()
    assert _verified(case)
    policy = (
        replace(case[5], gate_policy=None)
        if field == "gate_policy"
        else replace(case[5], guard_origin=None)
    )
    assert not _verified(_resealed(case, policy=policy))


@pytest.mark.parametrize("flag", ["entry_blocked", "daily_latch", "unrestored", "stale"])
def test_virtual_own_guard_blockers_apply_despite_recovered_positive_headroom(flag: str) -> None:
    case = _case()
    assert _verified(case)
    guard = case[5].guard
    assert guard is not None
    venue = venue_of(case[0].venue)
    own = guard.venues[venue]
    assert own.headroom_daily_usd > 0
    facts = replace(
        own,
        entry_blocked=flag == "entry_blocked",
        daily_latch=flag == "daily_latch",
        unrestored=flag == "unrestored",
        stale=flag == "stale",
    )
    policy = replace(case[5], guard=replace(guard, venues={venue: facts}))
    assert not _verified(_resealed(case, policy=policy))


@pytest.mark.parametrize("flag", ["halt", "total_latch"])
def test_virtual_global_guard_blockers_apply_to_the_same_virtual_book(flag: str) -> None:
    case = _case()
    assert _verified(case)
    assert case[5].guard is not None
    policy = replace(
        case[5],
        guard=replace(case[5].guard, halt=flag == "halt", total_latch=flag == "total_latch"),
    )
    assert not _verified(_resealed(case, policy=policy))


@pytest.mark.parametrize(
    ("present", "flagged", "expected"),
    [(False, False, False), (True, True, False), (True, False, True)],
)
def test_enabled_integrity_requires_its_own_current_unflagged_fact(
    *, present: bool, flagged: bool, expected: bool
) -> None:
    case = _case()
    assert _verified(case)
    assert case[5].gate_policy is not None
    gates = replace(case[5].gate_policy, integrity_enabled=True, integrity_max_age_ns=1_000_000_000)
    policy = replace(case[5], gate_policy=gates)
    market = case[1].markets[0]
    fact = (
        IntegrityFact(symbol=market.symbol, flagged=flagged, as_of_utc_ns=NOW_UTC_NS)
        if present
        else None
    )
    inputs = case[1].model_copy(
        update={"markets": (market.model_copy(update={"integrity": fact}),)}
    )
    assert _verified(_resealed(case, inputs=inputs, policy=policy)) is expected


def test_another_held_instruments_quality_is_checked_after_resealing() -> None:
    candidate = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
    other = family_spec("ETH", ContractFamily.CRYPTO_PERPETUAL)
    held = make_position(
        symbol=other.symbol,
        quantity=D(1),
        entry_price=D(100),
        stop_price=D(99),
        leverage=1,
        isolated_wallet=D(100),
    )
    raw = family_case(
        candidate,
        price=D(100),
        extra_specs=(other,),
        prices={"ETH": D(100)},
        positions=(held,),
    )
    answer = evaluate(*raw)
    case = (*raw, answer)
    assert _verified(case)
    markets = tuple(
        market.model_copy(
            update={
                "quality": market.quality.model_copy(
                    update={"state": DataState.STALE, "gate_open": True, "ntc_codes": ()}
                )
            }
        )
        if market.key == other.key
        else market
        for market in raw[1].markets
    )
    assert not _verified(_resealed(case, inputs=raw[1].model_copy(update={"markets": markets})))


def test_duplicate_keyed_rows_are_revalidated_before_independent_gates() -> None:
    case = _case()
    assert _verified(case)
    inputs = case[1].model_copy(update={"accounts": (*case[1].accounts, case[1].accounts[0])})
    assert not _verified(_resealed(case, inputs=inputs))
