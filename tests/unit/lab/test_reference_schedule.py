"""Native ready/GTD clocks compose original Core calls; no matcher is substituted."""

from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.lab.test_backtest_runner import PROCESSING_DEADLINE
from tests.unit.lab.test_reference_fast import fast_case
from tests.unit.lab.test_reference_finance import finance_case, runner
from tests.unit.lab.test_reference_lifecycle_order import funding_after
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_domain.exchange_models import OrderStatus, TimeInForce
from trader_domain.lab_spec import JobSpec
from trader_domain.replay_events import AggTradePrint, event_order_key
from trader_domain.risk_evaluate import decide
from trader_domain.venue_core import LiquidityLevel, MarketFrame, VenueCore
from trader_lab.finance import ReferenceBook, ReferenceFinanceInput
from trader_lab.runner import (
    AddressedCase,
    BacktestMode,
    BacktestRunner,
    KernelOperands,
    RunnerCancelledError,
    RunnerDeadlineError,
)

D = Decimal


def pending_case() -> tuple[JobSpec, AggTradePrint, KernelOperands, ReferenceFinanceInput, int]:
    job, event, operands, finance = finance_case()
    window = operands.execution.protection_deadline_mono_ns - operands.execution.now_mono_ns
    delay = window // 4
    assert delay > 0
    finance = replace(
        finance,
        base=finance.base.model_copy(update={"latency_ns": delay}),
        stress=finance.stress.model_copy(update={"latency_ns": delay}),
    )
    return job, event, operands, finance, delay


def later_print(event: AggTradePrint, delay: int) -> AggTradePrint:
    return event.model_copy(
        update={
            "exchange_ns": event.exchange_ns + delay,
            "available_ns": event.available_ns + delay,
            "seq": event.seq + 1,
            "trade_id": f"synthetic-original-scheduled-print-{delay}",
        }
    )


def test_pending_native_entry_meets_old_book_at_its_ready_time_before_actual_funding() -> None:
    job, event, operands, finance, delay = pending_case()
    funding = funding_after(event, 1, "0.001")
    result = runner(job, operands, finance).replay(
        ((event, funding),), (AddressedCase(event_order_key(event), operands),)
    )
    for snapshot in result.financial:
        entry = next(row for row in snapshot.boundaries if row.kind == "ENTRY_ACCEPT")
        assert entry.fill_count == 0
        ready = next(row for row in snapshot.boundaries if row.kind == "ORDER_ADVANCE")
        assert ready.processed_ns == ready.event_ns == event.available_ns + delay
        assert ready.available_ns is None
        assert ready.source_event_key is None
        assert ready.source_event_kind is None
        assert ready.source_ref == snapshot.engine.orders[0].order_id
        assert snapshot.engine.fills[0].utc_ns == ready.event_ns < funding.exchange_ns
        assert snapshot.engine.fills[0].price == finance.books[0].frame.asks[0].price
        assert snapshot.engine.income[0].fill_count_at_income == 1
        assert snapshot.engine.income[0].amount < 0


def test_equal_ready_book_uses_the_new_original_book_before_matching() -> None:
    job, event, operands, finance, delay = pending_case()
    following = later_print(event, delay)
    old = finance.books[0].frame
    ask = old.asks[0].price - finance.base.price_tick
    frame = MarketFrame(
        2,
        following.available_ns,
        old.mark_price,
        ask,
        (LiquidityLevel(ask - finance.base.price_tick, D(1)),),
        (LiquidityLevel(ask, D(1)),),
    )
    finance = replace(
        finance, books=(*finance.books, ReferenceBook(event_order_key(following), frame, 501))
    )
    result = runner(job, operands, finance).replay(
        ((event, following),), (AddressedCase(event_order_key(event), operands),)
    )
    for snapshot in result.financial:
        assert not any(row.kind == "ORDER_ADVANCE" for row in snapshot.boundaries)
        assert snapshot.engine.fills[0].utc_ns == following.available_ns
        assert snapshot.engine.fills[0].price == ask
        applied = next(
            row
            for row in snapshot.boundaries
            if row.kind == "BOOK_BOUNDARY" and row.source_sequence == 501
        )
        assert applied.fill_count == 1
        assert applied.processed_ns == applied.event_ns == frame.utc_ns


def test_equal_ready_funding_prepares_native_order_before_separate_income_call() -> None:
    job, event, operands, finance, delay = pending_case()
    funding = funding_after(event, 1, "0.001").model_copy(
        update={
            "exchange_ns": event.exchange_ns + delay,
            "available_ns": event.available_ns + delay,
        }
    )
    result = runner(job, operands, finance).replay(
        ((event, funding),), (AddressedCase(event_order_key(event), operands),)
    )
    for snapshot in result.financial:
        advance_index = next(
            index for index, row in enumerate(snapshot.boundaries) if row.kind == "ORDER_ADVANCE"
        )
        advance = snapshot.boundaries[advance_index]
        income = next(row for row in snapshot.boundaries if row.income_count == 1)
        assert advance.processed_ns == funding.available_ns
        assert advance.source_event_key == event_order_key(funding)
        assert advance.available_ns == funding.available_ns
        assert advance.fill_count == 1
        assert advance.income_count == 0
        assert income.kind == "PUBLIC_EVENT"
        assert income.fill_count == 1
        assert snapshot.engine.income[0].fill_count_at_income == 1
        assert snapshot.engine.income[0].amount < 0
        # Actual protection was attached between the two public engine calls.
        assert any(
            row.kind == "CONDITIONAL"
            for row in snapshot.boundaries[advance_index + 1 : snapshot.boundaries.index(income)]
        )


def test_resting_gtx_is_scheduled_once_without_retry_ticks() -> None:
    case = fast_case()
    delay = (
        case.operands.execution.protection_deadline_mono_ns - case.operands.execution.now_mono_ns
    ) // 4
    original = replace(
        case.original,
        base=case.original.base.model_copy(update={"latency_ns": delay}),
        stress=case.original.stress.model_copy(update={"latency_ns": delay}),
    )
    second, third = later_print(case.event, 2 * delay), later_print(case.event, 3 * delay)
    third = third.model_copy(update={"seq": second.seq + 1})
    result = runner(case.job, case.operands, original).replay(
        ((case.event, second, third),),
        (AddressedCase(event_order_key(case.event), case.operands),),
    )
    for snapshot in result.financial:
        advances = [row for row in snapshot.boundaries if row.kind == "ORDER_ADVANCE"]
        assert len(advances) == 1
        assert advances[0].processed_ns == case.event.available_ns + delay
        assert not snapshot.engine.fills
        assert len(snapshot.engine.maker_queues) == 1
        assert snapshot.engine.orders[0].resting
        assert snapshot.engine.orders[0].status is OrderStatus.NEW


@pytest.mark.parametrize("stop", ["mono", "utc", "cancel"])
def test_each_same_ready_profile_checks_original_lifetime_and_retains_first_real_fill(
    stop: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    job, event, operands, finance, delay = pending_case()
    clock = ManualClock(0)
    cancelled = False
    assert operands.intent.sizing is not None
    bounded = BacktestRunner(
        job,
        BacktestMode.REFERENCE,
        clock,
        bar_capacity=60,
        reference_risk_fraction=D(operands.intent.sizing.value),
        deadline_mono_ns=PROCESSING_DEADLINE,
        deadline_utc_ns=10 * PROCESSING_DEADLINE,
        cancelled=lambda: cancelled,
        finance=finance,
        financial_boundary_limit=32,
    )
    original = VenueCore.advance

    def after_advance(self: VenueCore) -> None:
        nonlocal cancelled
        original(self)
        if self.clock.now_utc_ns() == event.available_ns + delay and self.fills:
            if stop == "mono":
                clock.advance_ns(PROCESSING_DEADLINE)
            elif stop == "utc":
                clock.step_utc_ns(10 * PROCESSING_DEADLINE)
            else:
                cancelled = True

    monkeypatch.setattr(VenueCore, "advance", after_advance)
    expected = RunnerCancelledError if stop == "cancel" else RunnerDeadlineError
    with pytest.raises(expected) as caught:
        bounded.replay(
            ((event, funding_after(event, 1, "0.001")),),
            (AddressedCase(event_order_key(event), operands),),
        )
    assert isinstance(caught.value, (RunnerCancelledError, RunnerDeadlineError))
    assert len(caught.value.completed) == 2
    base, stress = caught.value.finance
    assert len(base.engine.fills) == 1
    assert not stress.engine.fills
    assert not base.engine.income
    assert not stress.engine.income
    assert base.boundaries[-1].kind == "ORDER_ADVANCE"
    assert base.boundaries[-1].processed_ns == event.available_ns + delay
    assert base.boundaries[-1].available_ns is None
    assert not any(row.kind == "ORDER_ADVANCE" for row in stress.boundaries)


def test_resting_native_gtd_expires_at_original_request_time_before_later_publication() -> None:
    job, event, operands, finance = finance_case()
    intent = operands.intent.model_copy(
        update={
            "time_in_force": TimeInForce.GTC,
            "entry_price": format(event.price - finance.base.price_tick, "f"),
        }
    )
    answer = decide(
        intent,
        operands.inputs,
        operands.limits,
        operands.state,
        operands.derived,
        operands.policy,
    )
    assert answer.approval is not None
    operands = replace(operands, intent=intent)
    finance = replace(finance, leverage=answer.approval.target_leverage)
    expiry = (event.available_ns // NS_PER_S + operands.execution.gtd_s) * NS_PER_S
    job = job.model_copy(
        update={
            "experiment": job.experiment.model_copy(
                update={
                    "window": job.experiment.window.model_copy(update={"end_ns": expiry + NS_PER_S})
                }
            )
        }
    )
    following = later_print(event, expiry - event.available_ns + NS_PER_MS)
    result = runner(job, operands, finance).replay(
        ((event, following),), (AddressedCase(event_order_key(event), operands),)
    )
    for snapshot in result.financial:
        order = snapshot.engine.orders[0]
        assert order.request.good_till_date_ms is not None
        assert order.request.good_till_date_ms * NS_PER_MS == expiry
        assert order.updated_ns == expiry
        assert order.status is OrderStatus.CANCELED
        assert order.expiry_reason == "GTD"
        assert not snapshot.engine.fills
        advance = next(row for row in snapshot.boundaries if row.kind == "ORDER_ADVANCE")
        assert advance.processed_ns == expiry
        assert advance.available_ns is None


def test_resting_gtx_cancels_at_original_monotonic_ttl_before_later_print() -> None:
    case = fast_case()
    operands = replace(case.operands, execution=replace(case.operands.execution, gtx_ttl_s=1))
    following = later_print(case.event, 2 * NS_PER_S)
    result = runner(case.job, operands, case.original).replay(
        ((case.event, following),),
        (AddressedCase(event_order_key(case.event), operands),),
    )
    due_mono_ns = operands.execution.now_mono_ns + operands.execution.gtx_ttl_s * NS_PER_S
    due_utc_ns = case.job.experiment.window.start_ns + due_mono_ns
    assert case.event.available_ns < due_utc_ns < following.available_ns
    for snapshot in result.financial:
        order = snapshot.engine.orders[0]
        assert order.status is OrderStatus.CANCELED
        assert order.updated_ns == due_utc_ns
        assert not snapshot.engine.fills
        cancel = next(row for row in snapshot.boundaries if row.kind == "CANCEL")
        assert cancel.processed_ns == due_utc_ns
        assert cancel.source_ref == order.order_id
        assert cancel.available_ns is None
        assert cancel.source_event_key is None
        assert cancel.source_event_kind is None
