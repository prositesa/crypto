"""Original funding prefixes and reachable native liquidation, without guessed order.

VenueCore.funding does not prepare pending native orders. These controls first
fill the original entry through its actual accepted call, then apply funding.
They do not claim a pending entry fills inside that funding call.
"""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

from tests.unit.lab.test_reference_finance import finance_case, runner
from trader_domain.clock import NS_PER_S
from trader_domain.replay_events import AggTradePrint, FundingSettled, event_order_key
from trader_domain.risk_money import FundingModel
from trader_lab.finance import ReferenceFinanceSnapshot
from trader_lab.lifecycle import reference_lifecycle_prefix
from trader_lab.runner import AddressedCase

D = Decimal


def funding_after(event: AggTradePrint, seconds: int, rate: str) -> FundingSettled:
    return FundingSettled(
        exchange_ns=event.exchange_ns + seconds * NS_PER_S,
        available_ns=event.available_ns + seconds * NS_PER_S,
        key=event.key,
        family=event.family,
        epoch_id=event.epoch_id,
        source_ref=f"synthetic-original-liquidating-funding-{seconds}",
        seq=event.seq + seconds,
        rate=D(rate),
        interval_ns=8 * 3600 * NS_PER_S,
        funding_model=FundingModel.DISCRETE,
    )


def liquidated_source(*, flat_tail: bool = False) -> tuple[ReferenceFinanceSnapshot, ...]:
    job, event, operands, finance = finance_case()
    # A deliberately adverse synthetic rate exercises the owner's explicit
    # funding-bankruptcy path. Its amount/close/fees are produced by Core.
    income = funding_after(event, 1, "100")
    events = (event, income, funding_after(event, 2, "0.001")) if flat_tail else (event, income)
    result = runner(job, operands, finance).replay(
        (events,), (AddressedCase(event_order_key(event), operands),)
    )
    return result.financial


def test_original_funding_prefix_precedes_its_native_liquidation_in_the_same_public_call() -> None:
    for snapshot in liquidated_source():
        assert len(snapshot.engine.fills) == 2
        entry, close = snapshot.engine.fills
        income = snapshot.engine.income[0]
        assert income.fill_count_at_income == 1
        assert entry.utc_ns < income.utc_ns == close.utc_ns
        assert close.liquidation
        assert snapshot.engine.quantity == 0
        boundary_index, boundary = next(
            (index, boundary)
            for index, boundary in enumerate(snapshot.boundaries)
            if boundary.source_event_kind == "FUNDING_SETTLED"
        )
        assert boundary.kind == "PUBLIC_EVENT"
        assert boundary.fill_count == 2
        assert boundary.income_count == 1
        assert snapshot.boundaries[boundary_index - 1].fill_count == 1
        assert snapshot.boundaries[boundary_index - 1].income_count == 0
        prefix = reference_lifecycle_prefix(snapshot)
        assert not prefix.issues
        assert prefix.open_episode is None
        assert len(prefix.closed) == 1
        episode = prefix.closed[0]
        assert episode.entry_fill_indices == (0,)
        assert episode.exit_fill_indices == (1,)
        assert episode.funding_indices == (0,)
        assert episode.last_boundary == boundary_index
        assert episode.ending_wallet is not None
        assert episode.ending_wallet.fraction() == Fraction(boundary.wallet_after)
        posted = sum(
            (Fraction(fill.realized_pnl) - Fraction(fill.commission) for fill in (entry, close)),
            Fraction(income.amount),
        )
        assert episode.ending_wallet.fraction() - episode.opening_wallet.fraction() == posted


def test_missing_original_income_prefix_keeps_only_the_completed_pre_funding_entry() -> None:
    for snapshot in liquidated_source():
        income = snapshot.engine.income[0]
        # Original CoreSnapshot supports this omitted legacy optional field.
        # A missing source ordering fact cannot be silently replaced by zero.
        legacy = replace(
            snapshot,
            engine=replace(snapshot.engine, income=(replace(income, fill_count_at_income=None),)),
        )
        prefix = reference_lifecycle_prefix(legacy)
        assert prefix.issues == ("NATIVE_FUNDING_FILL_PREFIX_MISSING",)
        assert not prefix.closed
        assert prefix.open_episode is not None
        assert prefix.open_episode.entry_fill_indices == (0,)
        assert not prefix.open_episode.exit_fill_indices
        assert not prefix.open_episode.funding_indices
        assert prefix.open_episode.ending_wallet is None
        assert (
            snapshot.boundaries[prefix.consumed_boundaries].source_event_kind == "FUNDING_SETTLED"
        )


def test_later_missing_income_prefix_preserves_the_original_completed_episode() -> None:
    for snapshot in liquidated_source(flat_tail=True):
        complete = reference_lifecycle_prefix(snapshot)
        assert not complete.issues
        assert len(complete.closed) == 1
        first, flat = snapshot.engine.income
        assert first.fill_count_at_income == 1
        assert flat.fill_count_at_income == 2
        assert flat.amount == 0
        legacy = replace(
            snapshot,
            engine=replace(
                snapshot.engine,
                income=(first, replace(flat, fill_count_at_income=None)),
            ),
        )
        prefix = reference_lifecycle_prefix(legacy)
        assert prefix.issues == ("NATIVE_FUNDING_FILL_PREFIX_MISSING",)
        assert prefix.closed == complete.closed
        assert prefix.open_episode is None
        assert prefix.consumed_boundaries == len(snapshot.boundaries) - 1


def test_real_zero_fill_funding_prefix_remains_available_without_an_entry_episode() -> None:
    job, event, operands, finance = finance_case()
    income = funding_after(event, 1, "0.001")
    result = runner(job, operands, finance).replay(((event, income),), ())
    for snapshot in result.financial:
        assert not snapshot.engine.fills
        assert snapshot.engine.income[0].fill_count_at_income == 0
        assert snapshot.engine.income[0].amount == 0
        prefix = reference_lifecycle_prefix(snapshot)
        assert not prefix.issues
        assert not prefix.closed
        assert prefix.open_episode is None
        assert prefix.consumed_boundaries == len(snapshot.boundaries)
