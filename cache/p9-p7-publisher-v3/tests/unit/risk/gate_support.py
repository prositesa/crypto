"""Real Phase3 aggregates projected as keyed R10 quality facts."""

from collections.abc import Mapping
from dataclasses import replace
from decimal import Decimal

from pydantic import BaseModel

from tests.unit.domain.market_support import make_record
from tests.unit.domain.quality_support import NOW, make_global, verdict
from tests.unit.risk.family_support import FamilyCase
from trader_domain.canonical_json import canonical_sha256
from trader_domain.contract_family import ContractRecord
from trader_domain.market_quality import (
    SYMBOL_KINDS,
    Admission,
    DataState,
    GlobalState,
    GlobalVerdict,
    InputKind,
    SymbolRequirements,
    aggregate_symbol,
)
from trader_domain.risk_ceilings import (
    PaperAccount,
    PaperPool,
    PaperSteps,
    PaperVenueAccount,
    paper_guard_snapshot,
)
from trader_domain.risk_evaluate import evaluate, evaluate_gates
from trader_domain.risk_inputs import (
    CanarySource,
    GlobalQuality,
    GuardSource,
    RiskInputs,
    SymbolQuality,
    best_bracket_table,
)
from trader_domain.risk_intent import IntentOrigin, RiskBook
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_state import RiskState
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.risk_verify import verify_approval


def approved_case(case: FamilyCase) -> GateAnswer:
    """Prove every gate and the full verifier-backed positive control are open."""
    intent, inputs, limits, state, _, policy = case
    report = evaluate_gates(intent, inputs, limits, state, policy)
    assert report.open, report.codes
    assert report.codes == ()
    answer = evaluate(*case)
    assert answer.verdict.decision in {
        VerdictDecision.APPROVED,
        VerdictDecision.APPROVED_CLIPPED,
    }, answer.verdict.reason_codes
    assert answer.approval is not None
    assert answer.protection_approval is None
    assert verify_approval(*case, answer)
    return answer


def global_verdict(state: GlobalState, *, monotonic_ns: int = NOW) -> GlobalVerdict:
    """Select real global input facts, including a NO_TRADE without a symbol floor."""
    if state is GlobalState.OK:
        return make_global(now=monotonic_ns)
    if state is GlobalState.DEGRADED:
        return make_global(verdict(InputKind.LOOP_LAG, DataState.LAGGING), now=monotonic_ns)
    if state is GlobalState.NO_TRADE:
        return make_global(verdict(InputKind.RECONNECTS, DataState.STALE), now=monotonic_ns)
    if state is GlobalState.UNKNOWN:
        return make_global(verdict(InputKind.RESUME, DataState.UNKNOWN), now=monotonic_ns)
    raise AssertionError("every GlobalState needs explicit raw facts")


def projected_quality(  # noqa: PLR0913 - each independent gate fact is explicit at the call site
    *,
    judged_utc_ns: int,
    record: ContractRecord | None = None,
    states: Mapping[InputKind, DataState] | None = None,
    global_state: GlobalState = GlobalState.OK,
    global_override: GlobalVerdict | None = None,
    admission: Admission = Admission.SCORED,
    provisional: bool = False,
    book_judged: bool = True,
    candles_judged: bool = True,
    omit: tuple[InputKind, ...] = (),
    forged_gate_open: bool | None = None,
) -> tuple[SymbolQuality, GlobalQuality]:
    """Project an actual aggregate, with an explicitly named adversarial flag override.

    judged_utc_ns belongs to the aggregate's original judgment moment, not the
    eventual risk evaluation moment. The paired monotonic judgment is fixed NOW;
    callers vary risk now or this projected UTC value for freshness boundaries.
    """
    chosen = make_record() if record is None else record
    wanted = {} if states is None else states
    feed = global_verdict(global_state) if global_override is None else global_override
    inputs = [
        verdict(kind, wanted.get(kind, DataState.FRESH))
        for kind in SYMBOL_KINDS
        if kind not in omit
    ]
    aggregate = aggregate_symbol(
        chosen,
        admission,
        inputs,
        SymbolRequirements(book=book_judged, candles=candles_judged),
        None if provisional else feed,
        NOW,
    )
    if forged_gate_open is not None:
        aggregate = replace(aggregate, gate_open=forged_gate_open)
    return (
        SymbolQuality.of(aggregate, venue=chosen.venue, as_of_utc_ns=judged_utc_ns),
        GlobalQuality.of(feed, as_of_utc_ns=judged_utc_ns),
    )


def with_candidate_quality(
    inputs: RiskInputs,
    symbol: SymbolQuality,
    feed: GlobalQuality,
) -> RiskInputs:
    """Replace matching keyed facts without accidentally replacing another segment."""
    assert any(market.key == symbol.key for market in inputs.markets)
    return inputs.model_copy(
        update={
            "global_quality": feed,
            "markets": tuple(
                market.model_copy(update={"quality": symbol})
                if market.key == symbol.key
                else market
                for market in inputs.markets
            ),
        }
    )


def _retimed[T: BaseModel](row: T, delta_ns: int) -> T:
    """Shift an explicitly selected synthetic observation, preserving its age."""
    data = row.model_dump()
    if data["as_of_utc_ns"] is not None:
        data["as_of_utc_ns"] += delta_ns
    return type(row).model_validate(data)


def _legacy_decimal(value: object) -> Decimal:
    """These original fixture/oracle operations accept their original Decimal operands."""
    if not isinstance(value, Decimal):
        raise TypeError("the original fixture requires a legacy Decimal balance")
    return value


def retimed_entry_case(case: FamilyCase, *, now_utc_ns: int) -> FamilyCase:
    """Rebuild a flat synthetic PAPER control at a replay clock, before projection.

    This is not an adapter for captured quality: apply the actual Phase3 judgments
    AFTER this builder, with their original paired UTC times. Metadata retains its
    fixture age; synthetic series are rebuilt on closed timeframe boundaries.
    Guard facts and origin come together from a new OWN virtual account. Reject
    persisted/held/authorized cases rather than erase their history or latches.
    Stored derived statistics are unchanged, explicitly not inferred from replay.
    """
    intent, inputs, limits, state, derived, policy = case
    if (
        inputs.book is not RiskBook.PAPER
        or intent.origin is not IntentOrigin.MANUAL
        or len(inputs.accounts) != 1
        or any(account.durable for account in inputs.accounts)
        or any(account.positions or account.working_entries for account in inputs.accounts)
        or inputs.reservations
        or inputs.outcomes
        or inputs.venue_authorizations
        or inputs.live_authorization is not None
        or policy.guard is None
        or policy.ceiling is None
        or policy.guard_origin is None
        or policy.guard_origin.source is not GuardSource.VIRTUAL_ACCOUNT
        or policy.guard_origin.canary_source is not CanarySource.UNAVAILABLE
        or policy.guard.registered_authorities
        or policy.guard.halt
        or policy.guard.sbox_unstable
        or policy.guard.total_latch
        or policy.guard.fast_latch_total
        or any(
            row.daily_latch
            or row.fast_latch
            or row.drawdown_rest_until_ns is not None
            or row.canary.active
            or row.entry_blocked
            or row.unrestored
            or row.stale
            for row in policy.guard.venues.values()
        )
        or state
        != RiskState.start(
            book=inputs.book,
            scope=state.scope,
            equity=state.ledger.equity,
            durable=False,
            now_ns=inputs.now_utc_ns,
        )
    ):
        raise ValueError("retiming needs an unpersisted flat manual PAPER fixture")
    delta_ns = now_utc_ns - inputs.now_utc_ns
    if now_utc_ns < 0 or delta_ns % 1_000_000:
        raise ValueError("fixture retiming requires an exact nonnegative millisecond clock")
    delta_ms = delta_ns // 1_000_000
    markets = []
    for market in inputs.markets:
        liquidity = market.liquidity
        series = market.series
        if series is not None:
            width = series.timeframe.milliseconds
            last = ((series.as_of_utc_ns + delta_ns) // 1_000_000 // width - 1) * width
            series = _retimed(series, delta_ns).model_copy(
                update={
                    "first_open_ms": last - (series.bar_count - 1) * width
                    if series.bar_count
                    else None,
                    "last_open_ms": last if series.bar_count else None,
                }
            )
        markets.append(
            market.model_copy(
                update={
                    "mark": None
                    if market.mark is None
                    else _retimed(market.mark, delta_ns).model_copy(
                        update={
                            "next_funding_ms": market.mark.next_funding_ms + delta_ms
                            if market.mark.next_funding_ms
                            else 0
                        }
                    ),
                    "last_price_as_of_utc_ns": None
                    if market.last_price_as_of_utc_ns is None
                    else market.last_price_as_of_utc_ns + delta_ns,
                    "quality": _retimed(market.quality, delta_ns),
                    "liquidity": liquidity.model_copy(
                        update={
                            name: None
                            if (observation := getattr(liquidity, name)) is None
                            else _retimed(observation, delta_ns)
                            for name in ("volume", "top", "depth", "impact")
                        }
                    ),
                    "series": series,
                    "sessions": None
                    if market.sessions is None
                    else tuple(
                        segment.model_copy(
                            update={
                                "start_ms": segment.start_ms + delta_ms,
                                "end_ms": segment.end_ms + delta_ms,
                            }
                        )
                        for segment in market.sessions
                    ),
                    "sessions_as_of_utc_ns": None
                    if market.sessions_as_of_utc_ns is None
                    else market.sessions_as_of_utc_ns + delta_ns,
                    "integrity": None
                    if market.integrity is None
                    else _retimed(market.integrity, delta_ns),
                }
            )
        )
    retimed = inputs.model_copy(
        update={
            "now_utc_ns": now_utc_ns,
            "accounts": tuple(_retimed(row, delta_ns) for row in inputs.accounts),
            "operating": _retimed(inputs.operating, delta_ns),
            "venue_operating": tuple(_retimed(row, delta_ns) for row in inputs.venue_operating),
            "venue_activations": tuple(_retimed(row, delta_ns) for row in inputs.venue_activations),
            "global_quality": _retimed(inputs.global_quality, delta_ns),
            "instruments": tuple(
                _retimed(row, delta_ns).model_copy(
                    update={
                        "onboard_ms": None if row.onboard_ms is None else row.onboard_ms + delta_ms,
                        "delivery_ms": None
                        if row.delivery_ms is None
                        else row.delivery_ms + delta_ms,
                    }
                )
                for row in inputs.instruments
            ),
            "brackets": tuple(_retimed(row, delta_ns) for row in inputs.brackets),
            "fees": tuple(_retimed(row, delta_ns) for row in inputs.fees),
            "markets": tuple(markets),
            "coin_mappings": tuple(
                row.model_copy(update={"as_of_ms": row.as_of_ms + delta_ms})
                for row in inputs.coin_mappings
            ),
        }
    )
    retimed = RiskInputs.model_validate(retimed.model_dump())
    account = retimed.accounts[0]
    prices = {
        spec.base_asset: market.mark.index_price
        for spec in retimed.instruments
        for market in retimed.markets
        if market.key == spec.key and market.mark is not None
    }
    pools = tuple(
        PaperPool(
            pool_id=f"{pool.venue.value}:{pool.asset}",
            wallet_balance=pool.wallet_balance,
            margin_balance=pool.margin_balance,
            usd_price=Decimal(1) if pool.asset in {"USDT", "USDC"} else prices[pool.asset],
            coin_collateral=pool.asset not in {"USDT", "USDC"},
        )
        for pool in account.pools
    )
    equity = sum(
        (_legacy_decimal(pool.margin_balance) * pool.usd_price for pool in pools), Decimal(0)
    )
    own = PaperAccount(
        book=retimed.book,
        as_of_ns=now_utc_ns,
        facts_seq=policy.guard.facts_seq,
        venues=(
            PaperVenueAccount(
                venue=account.venue_id,
                pools=pools,
                positions=(),
                pending_entries=(),
                day_start_equity_usd=equity,
                hwm_nav=Decimal(1),
                nav_units=equity,
                reference_capital_usd=equity,
                fast_realized_pnl_usd=Decimal(0),
                realized_day_pnl_usd=Decimal(0),
                total_hwm_nav=Decimal(1),
            ),
        ),
    )
    ceiling = replace(policy.ceiling, as_of_ns=policy.ceiling.as_of_ns + delta_ns)
    guard, origin = paper_guard_snapshot(
        own,
        ceiling,
        PaperSteps(
            venues={
                venue: replace(
                    facts.steps,
                    last_up_ns=None
                    if facts.steps.last_up_ns is None
                    else facts.steps.last_up_ns + delta_ns,
                )
                for venue, facts in policy.guard.venues.items()
            },
            fast=replace(
                policy.guard.steps,
                last_up_ns=None
                if policy.guard.steps.last_up_ns is None
                else policy.guard.steps.last_up_ns + delta_ns,
            ),
        ),
        None,
        canary_source=CanarySource.UNAVAILABLE,
        canary_other_venues=None,
    )
    bound = policy.guard_leverage
    if bound is not None:
        table = best_bracket_table(
            retimed.book, tuple(row for row in retimed.brackets if row.key == bound.key)
        )
        assert table is not None
        bound = _retimed(bound, delta_ns).model_copy(
            update={"bracket_sha256": canonical_sha256(table.model_dump())}
        )
    return (
        intent.model_copy(update={"created_utc_ns": intent.created_utc_ns + delta_ns}),
        retimed,
        limits,
        RiskState.start(
            book=retimed.book,
            scope=state.scope,
            equity=equity,
            durable=False,
            now_ns=now_utc_ns,
        ),
        derived,
        replace(
            policy,
            funding=tuple(_retimed(row, delta_ns) for row in policy.funding),
            ceiling=ceiling,
            guard=guard,
            guard_origin=origin,
            guard_leverage=bound,
        ),
    )
