"""Repaired seals and a forged open report cannot substitute for raw entry gates."""

from dataclasses import replace
from decimal import Decimal
from hashlib import sha256

import pytest

from tests.unit.risk.family_support import family_case, family_spec
from tests.unit.risk.input_support import NOW_UTC_NS, make_position
from tests.unit.risk.test_verify_independence import _case
from trader_domain.canonical_json import canonical_sha256
from trader_domain.contract_family import ContractFamily, SessionGroup
from trader_domain.guard_wire import GuardFacts, encode
from trader_domain.market_models import SessionType
from trader_domain.market_quality import DataState, GlobalState
from trader_domain.risk_evaluate import DerivedInputs, EvaluationPolicy, evaluate
from trader_domain.risk_inputs import CoinMatch, IntegrityFact, RiskInputs, SessionSegment
from trader_domain.risk_intent import TradeIntent
from trader_domain.risk_limits import RiskLimitSet
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_state import RiskState
from trader_domain.risk_verdict import GateReport
from trader_domain.risk_verify import verify_approval
from trader_domain.venues import VenueId, venue_of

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


@pytest.mark.parametrize("subject", ["symbol", "global"])
def test_resealed_future_quality_timestamps_fail_after_valid_baseline_and_seals(
    subject: str,
) -> None:
    case = _case()
    assert _verified(case)
    now = case[1].now_utc_ns
    market = case[1].markets[0]
    depth = market.liquidity.depth
    assert depth is not None
    assert depth.as_of_utc_ns <= now
    if subject == "symbol":
        quality = market.quality.model_copy(update={"as_of_utc_ns": now + 1})
        inputs = case[1].model_copy(
            update={"markets": (market.model_copy(update={"quality": quality}),)}
        )
    else:
        inputs = case[1].model_copy(
            update={
                "global_quality": case[1].global_quality.model_copy(
                    update={"as_of_utc_ns": now + 1}
                )
            }
        )
    # Only raw quality is future-dated: the independent economic depth checks
    # must not mask the raw gate's lower age bound.
    assert inputs.markets[0].liquidity.depth is depth
    resealed = _resealed(case, inputs=inputs)
    answer = resealed[-1]
    assert answer.approval is not None
    answer.approval.verify()
    assert answer.approval.inputs_hash == canonical_sha256(inputs.model_dump())
    assert answer.approval.verdict_hash == answer.verdict.verdict_hash
    assert answer.verdict.gates is not None
    assert answer.verdict.gates.open
    assert not _verified(resealed)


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


@pytest.mark.parametrize("age_ns", [4_999_999_999, 5_000_000_000, 5_000_000_001])
def test_unjudged_depth_gate_age_is_independent_of_longer_economic_age(age_ns: int) -> None:
    original = _case()
    assert original[5].gate_policy is not None
    assert original[5].book_terms.max_price_age_ns == 10_000_000_000
    policy = replace(
        original[5],
        gate_policy=replace(original[5].gate_policy, depth_snapshot_max_age_ns=5_000_000_000),
    )
    case: Case = (*original[:5], policy, evaluate(*original[:5], policy))
    assert _verified(case)
    market = case[1].markets[0]
    depth = market.liquidity.depth
    assert depth is not None
    depth = depth.model_copy(update={"as_of_utc_ns": case[1].now_utc_ns - age_ns})
    judged = market.model_copy(
        update={
            "quality": market.quality.model_copy(update={"book_judged": True}),
            "liquidity": market.liquidity.model_copy(update={"depth": depth}),
        }
    )
    # The exact same depth passes the independent economic checks throughout.
    judged_inputs = case[1].model_copy(update={"markets": (judged,)})
    assert _verified(_resealed(case, inputs=judged_inputs))
    unjudged = judged.model_copy(
        update={"quality": judged.quality.model_copy(update={"book_judged": False})}
    )
    inputs = case[1].model_copy(update={"markets": (unjudged,)})
    assert _verified(_resealed(case, inputs=inputs)) is (age_ns <= 5_000_000_000)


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
    assert type(guard) is GuardFacts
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
    guard = case[5].guard
    assert isinstance(guard, GuardFacts)
    own_venue = venue_of(case[0].venue)
    own = replace(guard.venues[own_venue], total_latch=flag == "total_latch")
    policy = replace(
        case[5],
        guard=replace(
            guard,
            halt=flag == "halt",
            total_latch=flag == "total_latch",
            venues={**guard.venues, own_venue: own},
        ),
    )
    assert not _verified(_resealed(case, policy=policy))


def test_virtual_other_venue_total_latch_does_not_block_the_own_venue() -> None:
    case = _case()
    guard = case[5].guard
    assert type(guard) is GuardFacts
    own_venue = venue_of(case[0].venue)
    assert own_venue is VenueId.BINANCE
    other = replace(guard.venues[own_venue], total_latch=True)
    changed = replace(guard, total_latch=True, venues={**guard.venues, VenueId.BYBIT: other})
    assert _verified(_resealed(case, policy=replace(case[5], guard=changed)))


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


@pytest.mark.parametrize("other_venue", [VenueId.BYBIT, VenueId.OKX])
@pytest.mark.parametrize("permission", [False, None, True])
def test_foreign_p5_withdrawal_detection_is_a_global_raw_veto(
    other_venue: VenueId, permission: bool | None
) -> None:
    case = _case()
    assert _verified(case)
    other = (
        case[1]
        .venue_operating[0]
        .model_copy(
            update={
                "venue_id": other_venue,
                "withdrawal_permission_detected": permission,
                # An unrelated venue's outage is still local. Only positive withdrawal
                # detection globally vetoes the otherwise healthy candidate.
                "network_down": True,
            }
        )
    )
    inputs = case[1].model_copy(update={"venue_operating": (*case[1].venue_operating, other)})
    assert _verified(_resealed(case, inputs=inputs)) is (permission is not True)


def _tradfi_case() -> Case:
    raw = family_case(family_spec("XAU", ContractFamily.TRADIFI_PERPETUAL), price=D(100))
    case = (*raw, evaluate(*raw))
    assert _verified(case)
    return case


@pytest.mark.parametrize(
    "kind",
    [
        "continuous",
        "missing_horizon",
        "gap",
        "overlap",
        "wrong_group",
        "unknown_future",
        "closed_future",
        "unknown_current",
        "closed_current",
        "overlap_inside_long_current",
    ],
)
def test_tradfi_needs_known_unique_open_coverage_through_the_horizon(kind: str) -> None:
    case = _tradfi_case()
    spec, market = case[1].instruments[0], case[1].markets[0]
    now = case[1].now_utc_ns // 1_000_000
    horizon = now + case[2].tradfi_pre_close_cutoff_s * 1000
    first = SessionSegment(
        group=spec.session_group,
        session_type=SessionType.REGULAR,
        start_ms=now - 86_400_000,
        end_ms=now + 900_000,
    )
    following = SessionSegment(
        group=spec.session_group,
        session_type=SessionType.REGULAR,
        start_ms=first.end_ms,
        end_ms=horizon + 1,
    )
    sessions: tuple[SessionSegment, ...]
    if kind == "missing_horizon":
        sessions = (first,)
    elif kind in {"unknown_current", "closed_current"}:
        sessions = (
            first.model_copy(
                update={
                    "end_ms": horizon + 1,
                    "session_type": (
                        SessionType.UNKNOWN if kind == "unknown_current" else SessionType.NO_TRADING
                    ),
                }
            ),
        )
    elif kind == "overlap_inside_long_current":
        sessions = (first.model_copy(update={"end_ms": horizon + 1}), following)
    else:
        changes: dict[str, object] = {}
        if kind == "gap":
            changes["start_ms"] = following.start_ms + 1
        elif kind == "overlap":
            changes["start_ms"] = following.start_ms - 1
        elif kind == "wrong_group":
            changes["group"] = SessionGroup.EQUITY
        elif kind == "unknown_future":
            changes["session_type"] = SessionType.UNKNOWN
        elif kind == "closed_future":
            changes["session_type"] = SessionType.NO_TRADING
        sessions = (first, following.model_copy(update=changes))
    inputs = case[1].model_copy(
        update={"markets": (market.model_copy(update={"sessions": sessions}),)}
    )
    assert _verified(_resealed(case, inputs=inputs)) is (kind == "continuous")


@pytest.mark.parametrize(
    ("offset_ns", "allowed"), [(0, True), (999_999, True), (1_000_000, False), (1_000_001, False)]
)
def test_tradfi_horizon_uses_exact_ns_and_rejects_the_cutoff_equality(
    offset_ns: int, *, allowed: bool
) -> None:
    case = _tradfi_case()
    spec, market = case[1].instruments[0], case[1].markets[0]
    now = case[1].now_utc_ns
    close = now // 1_000_000 + case[2].tradfi_pre_close_cutoff_s * 1000 + 1
    session = SessionSegment(
        group=spec.session_group,
        session_type=SessionType.REGULAR,
        start_ms=now // 1_000_000 - 86_400_000,
        end_ms=close,
    )
    inputs = case[1].model_copy(
        update={
            "now_utc_ns": now + offset_ns,
            "markets": (market.model_copy(update={"sessions": (session,)}),),
        }
    )
    resealed = _resealed(case, inputs=inputs)
    answer = resealed[-1]
    assert answer.approval is not None
    # The adversary also adjusts the executable deadline, leaving every raw fact
    # timestamp unchanged so the nanosecond schedule boundary is the tested veto.
    deadline = inputs.now_utc_ns + case[5].verdict_max_age_ns
    verdict = answer.verdict.model_copy(update={"valid_until_utc_ns": deadline})
    approval = answer.approval.model_copy(
        update={"valid_until_utc_ns": deadline, "verdict_hash": verdict.verdict_hash}
    ).sealed()
    assert _verified((*resealed[:-1], GateAnswer(verdict=verdict, approval=approval))) is allowed
