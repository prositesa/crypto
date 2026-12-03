"""Actual entry/funding/native stop exit prefixes; no fabricated trade reference."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

from pydantic import TypeAdapter

from tests.unit.lab.test_reference_finance import finance_case, next_case, runner
from trader_domain.clock import NS_PER_S
from trader_domain.lab_spec import JobSpec
from trader_domain.replay_events import FundingSettled, event_order_key
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_money import FundingModel
from trader_domain.risk_records import content_hash
from trader_domain.venue_core import LiquidityLevel, MarketFrame
from trader_lab.finance import ReferenceBook, ReferenceFinanceSnapshot
from trader_lab.job import recorded_wire
from trader_lab.lifecycle import (
    BoundReferenceClosureCandidate,
    bind_reference_closure_candidate,
    reference_lifecycle_prefix,
)
from trader_lab.runner import AddressedCase

D = Decimal


def closed_source() -> tuple[JobSpec, InstrumentRiskSpec, tuple[ReferenceFinanceSnapshot, ...]]:
    job, event, operands, finance = finance_case()
    assert operands.limits is not None
    job = job.model_copy(
        update={
            "context": job.context.model_copy(
                update={
                    "limit_set_hash": operands.limits.content_hash,
                }
            )
        }
    )
    following, _ = next_case(event, operands)
    assert operands.intent.protection is not None
    assert operands.intent.protection.stop is not None
    stop = D(operands.intent.protection.stop.trigger_price)
    tick = operands.inputs.instruments[0].tick
    funding = FundingSettled(
        exchange_ns=event.exchange_ns + NS_PER_S // 2,
        available_ns=event.available_ns + NS_PER_S // 2,
        key=event.key,
        family=event.family,
        epoch_id=event.epoch_id,
        source_ref="synthetic-original-native-funding",
        seq=event.seq + 1,
        rate=D("0.001"),
        interval_ns=8 * 3600 * NS_PER_S,
        funding_model=FundingModel.DISCRETE,
    )
    frame = MarketFrame(
        2,
        following.available_ns,
        stop - tick,
        stop - tick,
        (LiquidityLevel(stop - 2 * tick, D(1)),),
        (LiquidityLevel(stop, D(1)),),
    )
    finance = replace(
        finance,
        books=(
            *finance.books,
            ReferenceBook(event_order_key(following), frame, 501),
        ),
    )
    result = runner(job, operands, finance).replay(
        ((event, funding, following),), (AddressedCase(event_order_key(event), operands),)
    )
    return job, operands.inputs.instruments[0], result.financial


def test_native_conditional_child_funding_and_posted_cash_form_one_actual_closed_quantity() -> None:
    job, instrument, snapshots = closed_source()
    for snapshot in snapshots:
        prefix = reference_lifecycle_prefix(snapshot)
        assert not prefix.issues
        assert prefix.open_episode is None
        assert len(prefix.closed) == 1
        source = prefix.closed[0]
        assert source.trade_ref is None
        assert "NATIVE_TRADE_REFERENCE_MISSING" in source.missing_bindings
        assert source.entry_quantity == source.exit_quantity
        assert source.funding_indices == (0,)
        assert source.exit_fill_indices
        exit_fill = snapshot.engine.fills[source.exit_fill_indices[0]]
        assert any(algo.child_order_id == exit_fill.order_id for algo in snapshot.engine.algos)
        candidate = bind_reference_closure_candidate(
            source,
            snapshot,
            job=job,
            batch_id=content_hash("synthetic independently registered lifecycle batch"),
            instrument=instrument,
        )
        assert candidate is not None
        native = sum(
            (
                Fraction(fill.realized_pnl) - Fraction(fill.commission)
                for fill in snapshot.engine.fills
            ),
            Fraction(0),
        )
        native += sum((Fraction(income.amount) for income in snapshot.engine.income), Fraction(0))
        assert candidate.native_cash_change.fraction() == native
        assert candidate.net_r.fraction() == native / candidate.original_risk.risk_unit.fraction()
        assert candidate.missing_bindings == source.missing_bindings
        assert recorded_wire(TypeAdapter(BoundReferenceClosureCandidate), candidate)


def test_open_entry_has_no_closed_r_candidate_and_unbound_history_stays_explicit() -> None:
    job, event, operands, finance = finance_case()
    result = runner(job, operands, finance).replay(
        ((event,),), (AddressedCase(event_order_key(event), operands),)
    )
    snapshot = result.financial[0]
    prefix = reference_lifecycle_prefix(snapshot)
    assert not prefix.closed
    assert prefix.open_episode is not None
    assert (
        bind_reference_closure_candidate(
            prefix.open_episode,
            snapshot,
            job=job,
            batch_id=content_hash("synthetic independently registered open batch"),
            instrument=operands.inputs.instruments[0],
        )
        is None
    )
    # An old actual snapshot can have no admitted source history. It is DATA,
    # not a reason to manufacture an event sequence or a closed-trade result.
    unbound = reference_lifecycle_prefix(replace(snapshot, boundaries=(), boundary_limit=None))
    assert not unbound.closed
    assert unbound.issues == ("FINANCIAL_TRACE_UNBOUND",)
