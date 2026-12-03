"""R10 typed normal forms bind calculation, prior reuse and complete audit bytes.

Wire guard receipts and chronological sequences retain their declared order.
These contracts do not claim the separate full persisted-context replay/golden gate.
"""

import json
import os
import subprocess
import sys
from dataclasses import replace
from decimal import ROUND_UP, Context, Decimal, getcontext, localcontext
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.gate_support import approved_case
from tests.unit.risk.input_support import (
    make_account,
    make_bybit_spec,
    make_fees,
    make_market,
    make_outcome,
    make_pool,
    make_position,
    make_reservation,
    make_venue_operating,
    make_working_entry,
)
from tests.unit.risk.support import ULID_A, ULID_B, ULID_C
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import PositionDirection
from trader_domain.market_models import SessionType
from trader_domain.risk_book import RiskScope, book_exposures, book_metrics
from trader_domain.risk_ceilings import (
    PaperAccount,
    PaperPool,
    PaperPosition,
    PaperSteps,
    PaperVenueAccount,
    paper_guard_snapshot,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import EvaluationPolicy, evaluate
from trader_domain.risk_inputs import (
    AccountState,
    CanaryOtherVenues,
    CanarySource,
    GuardSource,
    ReservationView,
    RiskInputs,
    SessionSegment,
    synthetic_paper_table,
)
from trader_domain.risk_intent import IntentAction, RiskBook, TradeIntent
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import GENESIS_HASH, canonical_json, content_hash
from trader_domain.risk_state import RiskState
from trader_domain.risk_stats import clusters
from trader_domain.risk_verdict import VerdictDecision, check_record
from trader_domain.risk_verify import verify_approval
from trader_domain.venues import InstrumentKey, VenueId

D = Decimal


def _approved_case() -> FamilyCase:
    specs = tuple(
        family_spec(coin, ContractFamily.CRYPTO_PERPETUAL) for coin in ("BTC", "ETH", "XRP")
    )
    held = tuple(
        make_position(
            symbol=spec.symbol,
            quantity=D(".1"),
            entry_price=D(100),
            stop_price=D(99),
            isolated_wallet=D(10),
            leverage=1,
            liquidation_price=D(60),
            trade_ref=f"trd_{identity}",
        )
        for spec, identity in zip(specs[1:], (ULID_B, ULID_C), strict=True)
    )
    raw = family_case(
        specs[0],
        price=D(100),
        extra_specs=specs[1:],
        prices={"ETH": D(100), "XRP": D(100)},
        pools=(
            make_pool(wallet_balance=D(9000), margin_balance=D(9000), available_balance=D(9000)),
            make_pool(
                asset="USDC",
                wallet_balance=D(1000),
                margin_balance=D(1000),
                available_balance=D(1000),
            ),
        ),
        positions=held,
    )
    # Undispatched own reservations belong to R9, not PaperAccount.pending_entries.
    # Their small actual economics are retained, not replaced by a fabricated guard.
    reservations = tuple(
        make_reservation(
            reservation_id=f"res_{identity}",
            intent_id=f"ti_{identity}",
            symbol=spec.symbol,
            quantity=D(".001"),
            entry_price=D(100),
            stop_price=D(99),
            margin=D(".1"),
            trade_ref=None,
            dispatched=False,
        )
        for spec, identity in zip(specs[1:], (ULID_B, ULID_C), strict=True)
    )
    inputs = raw[1].model_copy(update={"reservations": reservations}).canonical_snapshot()
    assert len({row.intent_id for row in reservations}) == len(reservations)
    assert raw[0].intent_id not in {row.intent_id for row in reservations}
    assert sum((Fraction(p.quantity) * 100 for p in held), Fraction(0)) == 20
    assert sum((Fraction(r.quantity) * 100 for r in reservations), Fraction(0)) == Fraction(1, 5)
    case = (raw[0], inputs, *raw[2:])
    answer = evaluate(*case)
    assert answer.approval is not None
    assert verify_approval(*case, answer)
    return case


def _fingerprint(case: FamilyCase, answer: GateAnswer) -> tuple[str, str, str]:
    assert answer.approval is not None
    record = check_record(
        case[0], answer.verdict, prev_hash=GENESIS_HASH, at_utc_ns=case[1].now_utc_ns
    )
    record.verify()
    return canonical_json(answer.verdict), canonical_json(answer.approval), canonical_json(record)


def _virtual_multi_account(inputs: RiskInputs, policy: EvaluationPolicy) -> PaperAccount:
    assert policy.ceiling is not None
    assert policy.guard is not None
    assert not inputs.outcomes  # This control's virtual books have no closed trades.
    # This is a conservative OWN virtual close ledger, not copied GuardFacts.
    # At the99 stop, the unchanged .002 slip allowance gives98.802. The
    # unchanged .0006 fee ceiling is charged on that exit; entry fees are already
    # in each explicit post-entry wallet. All three held legs are linear longs.
    fee = policy.ceiling.f_v
    slip = policy.ceiling.slippage_allowance
    assert slip == D(".002")
    venues = []
    for account in inputs.accounts:
        assert type(account) is AccountState
        equity = sum((pool.margin_balance for pool in account.pools), D(0))
        positions = []
        for position in account.positions:
            assert position.direction is PositionDirection.LONG
            assert position.stop_price == D(99)
            assert fee[account.venue_id] == D(".0006")
            close = position.stop_price * (1 - slip)
            cash = position.quantity * (
                close - position.entry_price - close * fee[account.venue_id]
            )
            assert Fraction(cash) == Fraction(position.quantity) * Fraction("-1.2572812")
            positions.append(
                PaperPosition(
                    symbol=position.symbol,
                    pool_id=f"{position.venue.value}:{position.margin_asset}",
                    side=position.direction,
                    notional_usd=position.quantity * D(100),
                    x_pos_usd=cash,
                    isolated_margin_usd=position.isolated_wallet or D(0),
                    s_star=position.stop_price,
                    whole_cover=True,
                    leverage=position.leverage,
                    predicted_rate=D(0),
                    last_rate=D(0),
                    liquidation_price=position.liquidation_price,
                )
            )
        venues.append(
            PaperVenueAccount(
                venue=account.venue_id,
                pools=tuple(
                    PaperPool(
                        pool_id=f"{pool.venue.value}:{pool.asset}",
                        wallet_balance=pool.wallet_balance,
                        margin_balance=pool.margin_balance,
                        usd_price=D(1),
                    )
                    for pool in account.pools
                ),
                positions=tuple(positions),
                pending_entries=(),  # only dispatched entries belong here
                day_start_equity_usd=equity,
                hwm_nav=D(1),
                nav_units=equity,
                reference_capital_usd=equity,
                fast_realized_pnl_usd=D(0),
                realized_day_pnl_usd=D(0),
                total_hwm_nav=D(1),
            )
        )
    return PaperAccount(
        book=inputs.book,
        as_of_ns=inputs.now_utc_ns,
        facts_seq=policy.guard.facts_seq,
        venues=tuple(venues),
    )


def _legacy_account(account: object) -> AccountState:
    """Narrow the original fixture without copying or changing its values."""
    assert type(account) is AccountState
    return account


def _multi_account_case() -> FamilyCase:
    """Two own virtual venues and actual prior approvals for a venue-scoped decision."""
    original = _approved_case()
    own = _legacy_account(original[1].accounts[0])
    specs = original[1].instruments
    # Retain the captured Bybit row, including its original raw "Trading"
    # status. This fixture counts an existing position there, not a new entry;
    # adapter status normalization for Bybit entries is separate MV work.
    other_specs = (make_bybit_spec(),)
    raw = family_case(
        specs[0],
        price=D(100),
        extra_specs=(*specs[1:], *other_specs),
        prices={"ETH": D(100), "XRP": D(100)},
        pools=own.pools,
        positions=own.positions,
    )
    intent, inputs, limits, _, derived, policy = raw
    other = make_account(
        venue_id=VenueId.BYBIT,
        pools=tuple(
            pool.model_copy(update={"venue": ContractVenue.BYBIT_LINEAR}) for pool in own.pools
        ),
        positions=(
            make_position(
                symbol="BTCUSDT",
                venue=ContractVenue.BYBIT_LINEAR,
                quantity=D(".2"),
                entry_price=D(100),
                stop_price=D(99),
                isolated_wallet=D(20),
                leverage=1,
                liquidation_price=D(60),
                trade_ref=f"trd_{ULID_A}",
            ),
        ),
    )
    inputs = inputs.model_copy(
        update={
            "accounts": (*inputs.accounts, other),
            "venue_operating": (
                *inputs.venue_operating,
                make_venue_operating(venue_id=VenueId.BYBIT),
            ),
        }
    ).canonical_snapshot()
    matrix = derived.cvar_model.matrix
    matrix = replace(matrix, values={**matrix.values, ("BTC", "ETH"): D(".8")})
    derived = replace(derived, cvar_model=replace(derived.cvar_model, matrix=matrix))
    terms = replace(
        policy.book_terms, clusters=clusters(matrix, threshold=policy.method.cluster_rho)
    )
    assert terms.clusters == (("BTC", "ETH"), ("XRP",))
    assert policy.ceiling is not None
    assert policy.guard is not None
    virtual = _virtual_multi_account(inputs, policy)
    guard, origin = paper_guard_snapshot(
        virtual,
        policy.ceiling,
        PaperSteps(
            venues={
                account.venue_id: policy.guard.venues[VenueId.BINANCE].steps
                for account in inputs.accounts
            },
            fast=policy.guard.steps,
        ),
        None,
        canary_source=CanarySource.UNAVAILABLE,
        canary_other_venues=None,
    )
    policy = replace(policy, book_terms=terms, guard=guard, guard_origin=origin)
    state = RiskState.start(
        book=inputs.book,
        scope=RiskScope.of_venue(VenueId.BINANCE),
        equity=D(10_000),
        durable=False,
        now_ns=inputs.now_utc_ns,
    )
    assert set(guard.venues) == {VenueId.BINANCE, VenueId.BYBIT}
    assert origin.book is inputs.book
    assert origin.source is GuardSource.VIRTUAL_ACCOUNT
    assert not guard.live_on
    # Produce real, independently verified, earlier BINANCE ETH/XRP ADDs.
    # Their50USD notionals meet that segment's captured50USD minimum. The
    # second approval sees the first own reservation; neither was dispatched.
    reservations: list[ReservationView] = []
    for spec, identity in zip(specs[1:], (ULID_B, ULID_C), strict=True):
        assert intent.sizing is not None
        earlier = TradeIntent.model_validate_json(
            canonical_json(
                intent.model_copy(
                    update={
                        "venue": spec.venue,
                        "symbol": spec.symbol,
                        "reference_symbol": spec.symbol,
                        "action": IntentAction.ADD,
                        "trade_ref": next(p.trade_ref for p in own.positions if p.key == spec.key),
                        # ADD sizing names the60USD total: existing10 + new50.
                        "sizing": intent.sizing.model_copy(update={"value": D(".006")}),
                    }
                )
            )
        )
        assert earlier.protection is not None
        assert earlier.protection.stop is not None
        table = inputs.bracket_tables(spec.key)[0]
        assert policy.guard_leverage is not None
        prior_policy = replace(
            policy,
            reservation_id=f"res_{identity}",
            guard_leverage=policy.guard_leverage.model_copy(
                update={
                    "venue": spec.venue,
                    "symbol": spec.symbol,
                    "bracket_sha256": content_hash(table),
                }
            ),
        )
        prior_inputs = inputs.model_copy(update={"reservations": tuple(reservations)})
        prior = approved_case((earlier, prior_inputs, limits, state, derived, prior_policy))
        approval = prior.approval
        assert approval is not None
        assert approval.entry_price == D(100)
        assert approval.quantity == D(".5")
        assert approval.target_leverage == 1
        reservations.append(
            make_reservation(
                reservation_id=approval.reservation_id,
                intent_id=approval.intent_id,
                book=approval.book,
                venue=approval.venue,
                symbol=approval.symbol,
                trade_ref=earlier.trade_ref,
                direction=PositionDirection.LONG,
                quantity=approval.quantity,
                entry_price=approval.entry_price,
                stop_price=earlier.protection.stop.trigger_price,
                margin_asset=approval.margin_asset,
                margin=approval.quantity * approval.entry_price / approval.target_leverage,
                valid_until_utc_ns=approval.valid_until_utc_ns,
                dispatched=False,
            )
        )
    inputs = inputs.model_copy(
        update={"reservations": tuple(reservations), "now_utc_ns": inputs.now_utc_ns + 1}
    ).canonical_snapshot()
    assert len({row.intent_id for row in reservations}) == len(reservations)
    assert intent.intent_id not in {row.intent_id for row in reservations}
    assert all(row.valid_until_utc_ns > inputs.now_utc_ns for row in reservations)
    metrics = book_metrics(
        scope=RiskScope.aggregate(),
        equity=D(20_000),
        exposures=book_exposures(inputs, policy.book_terms),
    )
    assert Fraction(metrics.gross) == 140  # held10+10+20, reserved50+50
    assert Fraction(metrics.margin) == 140
    assert metrics.position_count == len(own.positions) + len(other.positions)
    case = intent, inputs, limits, state, derived, policy
    approved_case(case)
    return case


@pytest.mark.parametrize(
    "permutation",
    [
        "accounts",
        "venue_operating",
        "instruments",
        "markets",
        "fees",
        "brackets",
        "coin_mappings",
        "reservations",
        "pools",
        "positions",
        "cluster_members",
        "clusters",
        "combined",
    ],
)
def test_approved_two_account_permutations_preserve_complete_audit_and_prior(
    permutation: str,
) -> None:
    case = _multi_account_case()
    before = approved_case(case)
    outer = (
        "accounts",
        "venue_operating",
        "instruments",
        "markets",
        "fees",
        "brackets",
        "coin_mappings",
        "reservations",
    )
    inputs, policy, derived = case[1], case[5], case[4]
    selected: tuple[str, ...]
    if permutation in (*outer, "combined"):
        selected = outer if permutation == "combined" else (permutation,)
        inputs = inputs.model_copy(
            update={field: tuple(reversed(getattr(inputs, field))) for field in selected}
        )
    if permutation in {"pools", "positions", "combined"}:
        selected = ("pools", "positions") if permutation == "combined" else (permutation,)
        inputs = inputs.model_copy(
            update={
                "accounts": tuple(
                    account.model_copy(
                        update={
                            field: tuple(reversed(getattr(account, field))) for field in selected
                        }
                    )
                    for account in inputs.accounts
                )
            }
        )
    if permutation in {"cluster_members", "clusters", "combined"}:
        groups = policy.book_terms.clusters
        if permutation in {"cluster_members", "combined"}:
            groups = tuple(tuple(reversed(group)) for group in groups)
        if permutation in {"clusters", "combined"}:
            groups = tuple(reversed(groups))
        policy = replace(policy, book_terms=replace(policy.book_terms, clusters=groups))
    if permutation == "combined":
        policy = replace(
            policy,
            funding=tuple(reversed(policy.funding)),
            book_terms=replace(
                policy.book_terms,
                stress_moves=dict(reversed(tuple(policy.book_terms.stress_moves.items()))),
            ),
        )
        derived = replace(derived, instruments=tuple(reversed(derived.instruments)))
    permuted = case[0], inputs, case[2], case[3], derived, policy
    assert policy.guard is case[5].guard
    assert policy.guard_origin is case[5].guard_origin
    assert content_hash(inputs) == content_hash(case[1])
    assert policy.policy_hash == case[5].policy_hash
    assert derived.derived_hash == case[4].derived_hash
    fresh = approved_case(permuted)
    assert _fingerprint(permuted, fresh) == _fingerprint(case, before)
    assert verify_approval(*permuted, before)
    assert evaluate(*permuted, prior=before) is before


def test_two_account_positive_has_complete_keyed_facts_and_authentic_global_guard() -> None:
    intent, inputs, _, state, derived, policy = _multi_account_case()
    expected = {
        InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
        InstrumentKey(ContractVenue.USD_M, "ETHUSDT"),
        InstrumentKey(ContractVenue.USD_M, "XRPUSDT"),
        InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT"),
    }
    assert {row.key for row in inputs.instruments} == expected
    assert {row.key for row in inputs.markets} == expected
    assert {row.key for row in inputs.fees} == expected
    assert {row.key for row in inputs.brackets} == expected
    assert {row.key for row in inputs.coin_mappings} == expected
    assert {row.key for row in derived.instruments} == expected
    assert {row.key for row in policy.funding} == expected
    assert {account.venue_id for account in inputs.accounts} == {VenueId.BINANCE, VenueId.BYBIT}
    assert all(len(account.pools) == 2 for account in inputs.accounts)
    assert state.scope == RiskScope.of_venue(VenueId.BINANCE)
    assert state.ledger.equity == D(10_000)
    assert policy.guard is not None
    assert policy.guard_origin is not None
    assert policy.guard_origin.virtual_account_hash is not None
    assert set(policy.guard.venues) == {VenueId.BINANCE, VenueId.BYBIT}
    assert policy.guard.open_count == sum(len(account.positions) for account in inputs.accounts)
    assert all(facts.equity_guard_usd == D(10_000) for facts in policy.guard.venues.values())
    other = inputs.account(VenueId.BYBIT)
    assert other is not None
    assert other.positions[0].symbol == intent.symbol
    assert other.positions[0].key != intent.instrument_key
    assert all(reserve.intent_id != intent.intent_id for reserve in inputs.reservations)
    assert (
        sum((reserve.quantity * reserve.entry_price for reserve in inputs.reservations), D(0))
        == 100
    )


def _rich_inputs() -> RiskInputs:
    inputs = _approved_case()[1]
    bybit = ContractVenue.BYBIT_LINEAR
    other_spec = make_bybit_spec()
    table = synthetic_paper_table(other_spec.key, ContractFamily.CRYPTO_PERPETUAL)
    assert table is not None
    other = make_account(venue_id=VenueId.BYBIT, pools=(make_pool(venue=bybit),))
    own = inputs.accounts[0].model_copy(
        update={
            "working_entries": tuple(
                make_working_entry(
                    symbol=symbol,
                    price=D(100),
                    stop_price=D(99),
                    quantity=D(".001"),
                    client_order_id=f"ent-{identity}",
                )
                for symbol, identity in (("ETHUSDT", ULID_B), ("XRPUSDT", ULID_C))
            )
        }
    )
    return inputs.model_copy(
        update={
            "accounts": (own, other),
            "venue_operating": (
                *inputs.venue_operating,
                make_venue_operating(venue_id=VenueId.BYBIT),
            ),
            "instruments": (*inputs.instruments, other_spec),
            "markets": (*inputs.markets, make_market(venue=bybit)),
            "fees": (*inputs.fees, make_fees(venue=bybit)),
            "brackets": (*inputs.brackets, table),
            "coin_mappings": (
                *inputs.coin_mappings,
                inputs.coin_mappings[0].model_copy(update={"venue": bybit}),
            ),
            "outcomes": (
                make_outcome(trade_ref=f"trd_{ULID_A}"),
                make_outcome(trade_ref=f"trd_{ULID_B}"),
            ),
        }
    ).canonical_snapshot()


def test_complete_answer_and_audit_bytes_are_repeatable_and_read_back() -> None:
    case = _approved_case()
    first, second = evaluate(*case), evaluate(*case)
    assert _fingerprint(case, first) == _fingerprint(case, second)
    restored = RiskInputs.model_validate_json(canonical_json(case[1]))
    replay_case = (case[0], restored, *case[2:])
    assert _fingerprint(replay_case, evaluate(*replay_case)) == _fingerprint(case, first)


@pytest.mark.parametrize(
    "field", ["instruments", "markets", "fees", "brackets", "coin_mappings", "reservations"]
)
def test_semantic_collection_order_preserves_approval_audit_and_prior_identity(field: str) -> None:
    case = _approved_case()
    before = evaluate(*case)
    inputs = case[1].model_copy(update={field: tuple(reversed(getattr(case[1], field)))})
    permuted = (case[0], inputs, *case[2:])
    assert content_hash(inputs) == content_hash(case[1])
    fresh = evaluate(*permuted)
    assert _fingerprint(permuted, fresh) == _fingerprint(case, before)
    assert evaluate(*permuted, prior=before) is before


@pytest.mark.parametrize("field", ["pools", "positions"])
def test_nested_account_order_preserves_economic_result_and_authentic_guard(field: str) -> None:
    case = _approved_case()
    before = evaluate(*case)
    own = case[1].accounts[0]
    own = own.model_copy(update={field: tuple(reversed(getattr(own, field)))})
    inputs = case[1].model_copy(update={"accounts": (own,)})
    permuted = (case[0], inputs, *case[2:])
    assert permuted[5].guard is case[5].guard
    assert permuted[5].guard_origin is case[5].guard_origin
    assert _fingerprint(permuted, evaluate(*permuted)) == _fingerprint(case, before)
    assert evaluate(*permuted, prior=before) is before


def test_rich_normal_form_keeps_segments_distinct_and_sorts_only_semantic_collections() -> None:
    inputs = _rich_inputs()
    updates = {
        field: tuple(reversed(getattr(inputs, field)))
        for field in (
            "accounts",
            "venue_operating",
            "instruments",
            "markets",
            "fees",
            "brackets",
            "coin_mappings",
            "reservations",
            "outcomes",
        )
    }
    updates["accounts"] = tuple(
        account.model_copy(
            update={
                field: tuple(reversed(getattr(account, field)))
                for field in ("pools", "positions", "working_entries")
            }
        )
        for account in reversed(inputs.accounts)
    )
    permuted = inputs.model_copy(update=updates)
    assert content_hash(permuted) == content_hash(inputs)
    normalized = permuted.canonical_snapshot()
    assert canonical_json(normalized) == canonical_json(inputs)
    assert tuple(account.venue_id for account in normalized.accounts) == (
        VenueId.BINANCE,
        VenueId.BYBIT,
    )
    btc = tuple(spec for spec in normalized.instruments if spec.symbol == "BTCUSDT")
    assert {spec.venue for spec in btc} == {ContractVenue.USD_M, ContractVenue.BYBIT_LINEAR}
    assert len(normalized.accounts[0].positions) == len(normalized.reservations) == 2


@pytest.mark.parametrize(
    "field",
    ["accounts", "instruments", "markets", "fees", "brackets", "coin_mappings", "reservations"],
)
def test_duplicate_forgery_is_revalidated_before_prior_reuse(field: str) -> None:
    case = _approved_case()
    prior = evaluate(*case)
    rows = getattr(case[1], field)
    forged = case[1].model_copy(update={field: (*rows, rows[0])})
    with pytest.raises(ValidationError):
        forged.canonical_snapshot()
    answer = evaluate(case[0], forged, *case[2:], prior=prior)
    assert answer is not prior
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
    assert answer.approval is None
    assert not verify_approval(case[0], forged, *case[2:], prior)


def test_chronological_sessions_are_preserved_and_backward_schedule_is_never_repaired() -> None:
    case = family_case(family_spec("XAU", ContractFamily.TRADIFI_PERPETUAL), price=D(100))
    market = case[1].markets[0]
    assert market.sessions is not None
    first = market.sessions[0].model_copy(update={"end_ms": case[1].now_utc_ns // 1_000_000 + 1000})
    second = SessionSegment(
        group=first.group,
        session_type=SessionType.REGULAR,
        start_ms=first.end_ms,
        end_ms=first.end_ms + 86_400_000,
    )
    ordered = (
        case[1]
        .model_copy(update={"markets": (market.model_copy(update={"sessions": (first, second)}),)})
        .canonical_snapshot()
    )
    assert ordered.markets[0].sessions == (first, second)
    backward = ordered.model_copy(
        update={"markets": (ordered.markets[0].model_copy(update={"sessions": (second, first)}),)}
    )
    with pytest.raises(ValidationError):
        backward.canonical_snapshot()


def test_tier_intervals_are_not_a_semantic_set_that_normalization_may_reorder() -> None:
    inputs = _approved_case()[1]
    old = inputs.brackets[0]
    first = old.tiers[0].model_copy(update={"cap": D(100)})
    second = old.tiers[0].model_copy(update={"floor": D(100)})
    table = old.model_copy(update={"tiers": (first, second)})
    ordered = inputs.model_copy(
        update={"brackets": (table, *inputs.brackets[1:])}
    ).canonical_snapshot()
    selected = ordered.bracket_tables(table.key)[0]
    assert selected.tiers == (first, second)
    backward = ordered.model_copy(
        update={
            "brackets": (
                selected.model_copy(update={"tiers": (second, first)}),
                *ordered.brackets[1:],
            )
        }
    )
    with pytest.raises(ValidationError):
        backward.canonical_snapshot()


def test_funding_maps_clusters_and_stored_derived_order_preserve_the_full_record() -> None:
    case = _approved_case()
    old = evaluate(*case)
    terms = replace(
        case[5].book_terms,
        stress_moves=dict(reversed(tuple(case[5].book_terms.stress_moves.items()))),
        clusters=tuple(reversed(case[5].book_terms.clusters)),
    )
    policy = replace(case[5], book_terms=terms, funding=tuple(reversed(case[5].funding)))
    derived = replace(case[4], instruments=tuple(reversed(case[4].instruments)))
    assert policy.policy_hash == case[5].policy_hash
    assert derived.derived_hash == case[4].derived_hash
    changed = (*case[:4], derived, policy)
    assert _fingerprint(changed, evaluate(*changed)) == _fingerprint(case, old)
    assert evaluate(*changed, prior=old) is old


@pytest.mark.parametrize(
    "field",
    [
        "instrument_max_age_ns",
        "depth_snapshot_max_age_ns",
        "operating_max_age_ns",
        "fee_max_age_ns",
        "bracket_max_age_ns",
        "schedule_max_age_ns",
        "integrity_enabled",
        "integrity_max_age_ns",
    ],
)
def test_every_explicit_gate_setting_is_bound_and_a_changed_policy_cannot_reuse_prior(
    field: str,
) -> None:
    case = _approved_case()
    prior = evaluate(*case)
    gates = case[5].gate_policy
    assert gates is not None
    old = getattr(gates, field)
    new = not old if isinstance(old, bool) else (1 if old is None else old + 1)
    updates: dict[str, Any] = {field: new}
    changed = replace(case[5], gate_policy=replace(gates, **updates))
    assert changed.policy_hash != case[5].policy_hash
    answer = evaluate(*case[:5], changed, prior=prior)
    assert answer is not prior
    assert not verify_approval(*case[:5], changed, prior)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("book", RiskBook.SIMULATION),
        ("source", GuardSource.SBOX_CLIENT),
        ("virtual_account_hash", "a" * 64),
        ("canary_source", CanarySource.SBOX_LAST),
        ("canary_other_venues", CanaryOtherVenues.PAUSE),
    ],
)
def test_guard_source_and_virtual_identity_metadata_are_policy_bound(
    field: str, value: object
) -> None:
    case = _approved_case()
    origin = case[5].guard_origin
    assert origin is not None
    changed = replace(case[5], guard_origin=origin.model_copy(update={field: value}))
    assert changed.policy_hash != case[5].policy_hash
    prior = evaluate(*case)
    assert not verify_approval(*case[:5], changed, prior)
    assert evaluate(*case[:5], changed, prior=prior) is not prior


@pytest.mark.parametrize("duplicate", [D(".5"), D(".50")])
def test_downward_factor_hash_normal_form_retains_numeric_equal_duplicate_factors(
    duplicate: Decimal,
) -> None:
    case = _approved_case()
    factors = (D(".5"), D(".8"), duplicate)
    assert Fraction(factors[0]) * Fraction(factors[1]) * Fraction(factors[2]) == Fraction(1, 5)
    assert Fraction(factors[0]) * Fraction(factors[1]) == Fraction(2, 5)
    first = replace(case[5], downward_multipliers=factors)
    reordered = replace(case[5], downward_multipliers=(factors[1], factors[0], factors[2]))
    deduplicated = replace(case[5], downward_multipliers=(D(".8"), D(".5")))
    assert len(first.downward_multipliers) == 3
    assert first.downward_multipliers.count(D(".5")) == 2
    assert tuple(map(str, first.downward_multipliers)) == tuple(
        map(str, reordered.downward_multipliers)
    )
    assert first.policy_hash == reordered.policy_hash
    assert first.policy_hash != deduplicated.policy_hash


@pytest.mark.parametrize("duplicate", [D(".8"), D(".80")])
def test_approved_downward_factor_permutations_keep_multiplicity_and_full_audit(
    duplicate: Decimal,
) -> None:
    case = _approved_case()
    factors = (D(".8"), D(".9"), duplicate)
    # One requested base unit x .8 x .9 x .8 = .576 base units /57.6USD,
    # above the captured50USD minimum. Omitting one duplicate gives .72.
    assert case[1].instruments[0].min_notional == D(50)
    assert Fraction(factors[0]) * Fraction(factors[1]) * Fraction(factors[2]) == Fraction(72, 125)
    first = replace(case[5], downward_multipliers=factors)
    reordered = replace(case[5], downward_multipliers=(factors[2], factors[1], factors[0]))
    deduplicated = replace(case[5], downward_multipliers=(factors[0], factors[1]))
    a, b = evaluate(*case[:5], first), evaluate(*case[:5], reordered)
    assert a.approval is not None
    assert b.approval is not None
    assert Fraction(a.approval.quantity) == Fraction(72, 125)
    assert Fraction(a.approval.quantity) * 100 == Fraction(288, 5)
    assert verify_approval(*case[:5], first, a)
    assert verify_approval(*case[:5], reordered, b)
    # The public constructor retains Decimal encodings and multiplicity in one
    # stable tuple, even when equal numeric values arrive in opposite order.
    assert len(first.downward_multipliers) == len(reordered.downward_multipliers) == 3
    assert first.downward_multipliers.count(D(".8")) == 2
    assert tuple(map(str, first.downward_multipliers)) == tuple(
        map(str, reordered.downward_multipliers)
    )
    assert _fingerprint(case, a) == _fingerprint(case, b)
    assert evaluate(*case[:5], reordered, prior=a) is a
    without_duplicate = evaluate(*case[:5], deduplicated)
    assert without_duplicate.approval is not None
    assert Fraction(without_duplicate.approval.quantity) == Fraction(18, 25)


def test_actual_construction_and_approval_are_independent_of_a_hostile_decimal_context() -> None:
    case = _approved_case()
    expected = _fingerprint(case, evaluate(*case))
    ambient = str(getcontext())
    with localcontext(Context(prec=6, rounding=ROUND_UP, Emin=-9, Emax=9)):
        constructed = _approved_case()
        assert _fingerprint(constructed, evaluate(*constructed)) == expected
    assert str(getcontext()) == ambient


def test_hash_seeds_in_fresh_unisolated_children_preserve_complete_audit_bytes() -> None:
    root = Path(__file__).resolve().parents[3]
    program = """
import json,os
from tests.unit.risk.test_r10_gate_contracts import _approved_case,_fingerprint
from trader_domain import risk_evaluate
case=_approved_case()
print(json.dumps(dict(seed=os.environ['PYTHONHASHSEED'],module=risk_evaluate.__file__,
                     fingerprint=_fingerprint(case,risk_evaluate.evaluate(*case)))))
"""
    expected = None
    for seed in ("0", "1", "4242"):
        # D3 explicitly requires no -I: its environment flag would discard the seed.
        child = subprocess.run(
            [sys.executable, "-B", "-c", program],
            cwd=root,
            env={**os.environ, "PYTHONHASHSEED": seed},
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=60,
        )
        assert child.returncode == 0, child.stderr
        result = json.loads(child.stdout)
        assert result["seed"] == seed
        assert Path(result["module"]).resolve() == root / "src/trader_domain/risk_evaluate.py"
        if expected is None:
            expected = result["fingerprint"]
        assert result["fingerprint"] == expected
