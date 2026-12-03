"""Direct R10 gate and stored-context controls for the reviewed mutation gaps.

Passing virtual snapshots come from their own PaperAccount producer. Deliberate
metadata fault injections are confined to negative cases. GateReport assertions
precede the full evaluator, so late independent refusal cannot mask a bad gate.
Display-only PnL is not the actual hashed settlement/outcome history.
"""

import hashlib
import json
import time
from dataclasses import fields, replace
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from tests.unit.domain.market_support import make_record
from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.gate_support import approved_case, projected_quality, with_candidate_quality
from tests.unit.risk.input_support import make_position, make_venue_operating
from trader_domain.canonical_json import canonical_bytes
from trader_domain.contract_family import ContractFamily, SessionGroup
from trader_domain.guard_wire import CanaryFacts
from trader_domain.market_models import SessionType
from trader_domain.market_quality import DataState, InputKind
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
    evaluate,
    evaluate_gates,
)
from trader_domain.risk_inputs import (
    CanaryOtherVenues,
    CanarySource,
    GuardSource,
    RiskInputs,
    SessionSegment,
)
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_limits import RiskLimitSet, RiskMethod
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import GENESIS_HASH, canonical_json
from trader_domain.risk_replay import DecisionContext
from trader_domain.risk_state import RiskState
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.venues import VenueId

D = Decimal
NS_PER_MS = 1_000_000


def _flat_case() -> FamilyCase:
    return family_case(family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL), price=D(100))


def _refused(
    case: FamilyCase, codes: tuple[RiskCode, ...], *, prior: GateAnswer | None = None
) -> None:
    intent, inputs, limits, state, _, policy = case
    report = evaluate_gates(intent, inputs, limits, state, policy)
    assert not report.open
    assert report.codes == codes
    answer = evaluate(*case, prior=prior)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.verdict.reason_codes == codes
    assert answer.verdict.gates == report
    assert answer.approval is None
    assert answer.protection_approval is None


def _context(case: FamilyCase) -> DecisionContext:
    return DecisionContext.capture(
        *case, record_prev_hash=GENESIS_HASH, record_at_utc_ns=case[1].now_utc_ns
    )


def test_benchmark_names_and_unvalidated_display_extras_cannot_enter_risk_inputs() -> None:
    case = _flat_case()
    approved_case(case)
    forbidden = {"bench", "benchmark", "target", "goal", "objective"}
    for model in (RiskInputs, TradeIntent, RiskState, RiskLimitSet, DecisionContext):
        schema = model.model_json_schema()
        objects = [schema, *schema.get("$defs", {}).values()]
        assert not {
            name for obj in objects for name in obj.get("properties", {}) if name in forbidden
        }
    for dataclass_model in (EvaluationPolicy, GatePolicy, DerivedInputs):
        assert not forbidden.intersection(field.name for field in fields(dataclass_model))
    # target_ref is a real execution identity, not a monetary target or dashboard goal.
    assert "target_ref" in TradeIntent.model_fields
    raw = case[1].model_dump(exclude_computed_fields=True)
    for name in sorted(forbidden):
        with pytest.raises(ValidationError, match="extra_forbidden"):
            RiskInputs.model_validate({**raw, name: D(3000)})
    assert case[1].model_dump(exclude_computed_fields=True) == raw


def test_actual_held_symbol_quality_closes_the_raw_gate_before_prior_or_sizing() -> None:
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
    case = family_case(
        candidate, price=D(100), extra_specs=(other,), prices={"ETH": D(100)}, positions=(held,)
    )
    prior = approved_case(case)
    guard, origin = case[5].guard, case[5].guard_origin
    assert guard is not None
    assert origin is not None
    assert guard.venues[VenueId.BINANCE].positions
    assert origin.source is GuardSource.VIRTUAL_ACCOUNT
    symbol, feed = projected_quality(
        judged_utc_ns=case[1].now_utc_ns,
        record=make_record(symbol=other.symbol, pair=other.symbol, base_asset="ETH"),
        states={InputKind.MARK: DataState.STALE},
    )
    inputs = with_candidate_quality(case[1], symbol, feed)
    candidate_market = inputs.market(candidate.key)
    assert candidate_market is not None
    assert candidate_market.quality.state is DataState.FRESH
    assert case[5].guard is guard
    assert case[5].guard_origin is origin
    _refused((case[0], inputs, *case[2:]), (RiskCode.STALE_MARKET_DATA,), prior=prior)


def test_delivery_cutoff_reads_only_injected_now_even_under_a_hostile_host_clock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = family_case(family_spec("BTC", ContractFamily.QUARTERLY_DELIVERY), price=D(100))
    approved_case(case)
    calls: list[None] = []

    def wrong_host_time() -> int:
        calls.append(None)
        return case[1].now_utc_ns + 400 * 86_400_000_000_000

    monkeypatch.setattr(time, "time_ns", wrong_host_time)
    for remaining_ms in (172_800_001, 172_800_000, 172_799_999):
        spec = (
            case[1]
            .instruments[0]
            .model_copy(update={"delivery_ms": case[1].now_utc_ns // NS_PER_MS + remaining_ms})
        )
        inputs = case[1].model_copy(update={"instruments": (spec,)})
        changed = (case[0], inputs, *case[2:])
        if remaining_ms > 172_800_000:
            approved_case(changed)
        else:
            _refused(changed, (RiskCode.DELIVERY_TOO_CLOSE,))
    assert calls == []


@pytest.mark.parametrize("kind", ["continuous", "gap", "homogeneous_wrong_group"])
def test_tradfi_requires_a_gapless_horizon_in_the_instruments_own_group(kind: str) -> None:
    case = family_case(family_spec("XAU", ContractFamily.TRADIFI_PERPETUAL), price=D(100))
    approved_case(case)
    spec, market = case[1].instruments[0], case[1].markets[0]
    now_ms = case[1].now_utc_ns // NS_PER_MS
    horizon_ms = now_ms + case[2].tradfi_pre_close_cutoff_s * 1000
    assert spec.session_group is SessionGroup.COMMODITY
    group = SessionGroup.EQUITY if kind == "homogeneous_wrong_group" else spec.session_group
    first = SessionSegment(
        group=group,
        session_type=SessionType.REGULAR,
        start_ms=now_ms - 86_400_000,
        end_ms=now_ms + 900_000,
    )
    following = SessionSegment(
        group=group,
        session_type=SessionType.REGULAR,
        start_ms=first.end_ms + (kind == "gap"),
        end_ms=horizon_ms + 1,
    )
    # A homogeneous wrong group is schema-valid; mixed groups would be rejected
    # during input validation and would not isolate the session gate.
    changed_market = type(market).model_validate(
        {**market.model_dump(), "sessions": (first, following)}
    )
    inputs = case[1].model_copy(update={"markets": (changed_market,)})
    changed = (case[0], inputs, *case[2:])
    if kind == "continuous":
        approved_case(changed)
    else:
        _refused(changed, (RiskCode.SESSION_CLOSED,))


@pytest.mark.parametrize(
    ("offset_ns", "allowed"), [(0, True), (999_999, True), (1_000_000, False), (1_000_001, False)]
)
def test_tradfi_evaluator_pins_one_ns_before_at_and_after_the_exact_cutoff(
    offset_ns: int,
    *,
    allowed: bool,
) -> None:
    case = family_case(family_spec("XAU", ContractFamily.TRADIFI_PERPETUAL), price=D(100))
    approved_case(case)
    market = case[1].markets[0]
    now_ns = case[1].now_utc_ns
    close_ms = now_ns // NS_PER_MS + case[2].tradfi_pre_close_cutoff_s * 1000 + 1
    session = SessionSegment(
        group=case[1].instruments[0].session_group,
        session_type=SessionType.REGULAR,
        start_ms=now_ns // NS_PER_MS - 86_400_000,
        end_ms=close_ms,
    )
    inputs = case[1].model_copy(
        update={
            "now_utc_ns": now_ns + offset_ns,
            "markets": (market.model_copy(update={"sessions": (session,)}),),
        }
    )
    changed = (case[0], inputs, *case[2:])
    if allowed:
        approved_case(changed)
    else:
        _refused(changed, (RiskCode.SESSION_CLOSED,))


def _canary_case(
    *,
    source: CanarySource,
    mode: CanaryOtherVenues,
    evidence_venue: VenueId,
) -> FamilyCase:
    case = _flat_case()
    book = RiskBook.SIMULATION if source is CanarySource.CIJ else RiskBook.PAPER
    intent = TradeIntent.model_validate({**case[0].model_dump(mode="json"), "book": book})
    inputs = RiskInputs.model_validate({**case[1].model_dump(), "book": book})
    old_guard, ceiling = case[5].guard, case[5].ceiling
    assert old_guard is not None
    assert ceiling is not None
    account = PaperAccount(
        book=book,
        as_of_ns=inputs.now_utc_ns,
        facts_seq=1,
        venues=(
            PaperVenueAccount(
                venue=VenueId.BINANCE,
                pools=tuple(
                    PaperPool(
                        pool_id=f"{pool.venue.value}:{pool.asset}",
                        wallet_balance=pool.wallet_balance,
                        margin_balance=pool.margin_balance,
                        usd_price=D(1),
                    )
                    for pool in inputs.accounts[0].pools
                ),
                positions=(),
                pending_entries=(),
                day_start_equity_usd=D(10_000),
                hwm_nav=D(1),
                nav_units=D(10_000),
                reference_capital_usd=D(10_000),
                fast_realized_pnl_usd=D(0),
                realized_day_pnl_usd=D(0),
                total_hwm_nav=D(1),
            ),
        ),
    )
    guard, origin = paper_guard_snapshot(
        account,
        ceiling,
        PaperSteps(
            venues={VenueId.BINANCE: old_guard.venues[VenueId.BINANCE].steps}, fast=old_guard.steps
        ),
        CanaryFacts(
            active=True,
            evidence_venue=evidence_venue,
            risk_cap_fraction=D(".00125"),
            max_positions_per_venue=2,
        ),
        canary_source=source,
        canary_other_venues=mode,
    )
    state = RiskState.start(
        book=book,
        scope=case[3].scope,
        equity=D(10_000),
        durable=False,
        now_ns=inputs.now_utc_ns,
    )
    return (
        intent,
        inputs,
        case[2],
        state,
        case[4],
        replace(case[5], guard=guard, guard_origin=origin),
    )


@pytest.mark.parametrize("field", ["book", "source"])
def test_guard_origin_mismatch_is_a_direct_gate_refusal_after_a_real_owned_positive(
    field: str,
) -> None:
    case = _flat_case()
    approved_case(case)
    origin = case[5].guard_origin
    assert origin is not None
    # Deliberate negative metadata fault injection. These forged copies are not
    # producer outputs and are never accepted as a legitimate passing source.
    bad_origin = origin.model_copy(
        update={
            field: RiskBook.SIMULATION if field == "book" else GuardSource.SBOX_CLIENT,
        }
    )
    policy = replace(case[5], guard_origin=bad_origin)
    assert policy.guard is case[5].guard
    _refused((*case[:5], policy), (RiskCode.CALC_FAILURE,))


@pytest.mark.parametrize("source", [CanarySource.SBOX_LAST, CanarySource.CIJ])
def test_unavailable_canary_metadata_cannot_authorize_an_active_real_snapshot(
    source: CanarySource,
) -> None:
    inactive = _flat_case()
    approved_case(inactive)
    assert inactive[5].guard_origin is not None
    assert inactive[5].guard_origin.canary_source is CanarySource.UNAVAILABLE
    case = _canary_case(
        source=source,
        mode=CanaryOtherVenues.TRADE_AT_CAP,
        evidence_venue=VenueId.BINANCE,
    )
    approved_case(case)
    origin = case[5].guard_origin
    assert origin is not None
    # The guard+origin came atomically from the producer above. Only the negative
    # metadata now claims UNAVAILABLE while retaining its active canary fact.
    policy = replace(
        case[5], guard_origin=origin.model_copy(update={"canary_source": CanarySource.UNAVAILABLE})
    )
    assert policy.guard is case[5].guard
    _refused((*case[:5], policy), (RiskCode.GUARD_BLOCKED,))


@pytest.mark.parametrize("source", [CanarySource.SBOX_LAST, CanarySource.CIJ])
def test_canary_pause_uses_evidence_venue_and_trade_at_cap_keeps_the_other_venue(
    source: CanarySource,
) -> None:
    capped = _canary_case(
        source=source,
        mode=CanaryOtherVenues.TRADE_AT_CAP,
        evidence_venue=VenueId.BYBIT,
    )
    approved_case(capped)
    own_pause = _canary_case(
        source=source,
        mode=CanaryOtherVenues.PAUSE,
        evidence_venue=VenueId.BINANCE,
    )
    approved_case(own_pause)
    foreign_pause = _canary_case(
        source=source,
        mode=CanaryOtherVenues.PAUSE,
        evidence_venue=VenueId.BYBIT,
    )
    _refused(foreign_pause, (RiskCode.GUARD_BLOCKED,))


@pytest.mark.parametrize("other_venue", [VenueId.BYBIT, VenueId.OKX])
@pytest.mark.parametrize("permission", [False, None, True])
def test_foreign_p5_permission_is_global_only_when_on_and_its_network_fault_stays_local(
    other_venue: VenueId,
    permission: bool | None,
) -> None:
    case = _flat_case()
    approved_case(case)
    other = make_venue_operating(
        venue_id=other_venue,
        network_down=True,
        withdrawal_permission_detected=permission,
    )
    inputs = case[1].model_copy(update={"venue_operating": (*case[1].venue_operating, other)})
    changed = (case[0], inputs, *case[2:])
    if permission is True:
        _refused(changed, (RiskCode.WITHDRAWAL_PERMISSION_DETECTED,))
    else:
        approved_case(changed)


def test_p5_unknown_permission_is_still_a_local_candidate_veto() -> None:
    case = _flat_case()
    approved_case(case)
    own = case[1].venue_operating[0].model_copy(update={"withdrawal_permission_detected": None})
    inputs = case[1].model_copy(update={"venue_operating": (own,)})
    _refused((case[0], inputs, *case[2:]), (RiskCode.WITHDRAWAL_PERMISSION_DETECTED,))


@pytest.mark.parametrize("section", ["policy", "derived"])
def test_d7_exact_method_namespace_rejects_a_rehashed_unrelated_key_the_factory_ignores(
    section: str,
) -> None:
    case = _flat_case()
    expected = approved_case(case)
    context = _context(case)
    assert canonical_json(context.replay().answer) == canonical_json(expected)
    document: dict[str, Any] = json.loads(context.to_bytes())
    values = document["payload"][section]["method"]["values"]
    values["ui.benchmark"] = "3000"
    # The registry factory deliberately ignores other namespaces. Its success
    # isolates the stored codec's stronger EXACT keyset check from that factory.
    assert RiskMethod.from_values(values) == case[5].method
    digest = hashlib.sha256(canonical_bytes(document["payload"])).hexdigest()
    document["context_hash"] = digest
    assert digest != context.context_hash
    with pytest.raises(ValidationError, match="exactly the declared method keys"):
        DecisionContext.from_bytes(canonical_bytes(document), expected_context_hash=digest)
