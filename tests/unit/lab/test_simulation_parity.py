"""BT14 feed-port controls, not acceptance of the full simulation campaign.

The configured-job cases retain the original Risk/Guard/DbJournal/Exec/OMS graph.
The paired Core case compares only the original financial prefix for these inputs.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_tool_simulation import simulation_case
from tests.unit.sim import NOW, core, frame, order, simulation
from tests.unit.sim.test_venue_core_fm2 import fm2_profile, trade
from trader.adapters.sim.exchange import SimExchange
from trader.adapters.sim.scripts import FaultScript
from trader.adapters.sim.settings import SimCapital, SimSettings
from trader.execution.engine import ExecStatus
from trader.execution.protection import ProtectionStatus
from trader.simulation.recorded import RecordedSimulationFeed, SimulationFeedInterruptedError
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.exchange_models import TimeInForce
from trader_domain.exec_machine import OrderState
from trader_domain.replay_events import AggTradePrint, event_order_key

if TYPE_CHECKING:
    from pathlib import Path

    from trader.sys.service.tool_simulation import ConfiguredSimulationJob
    from trader_domain.replay_merge import OrderKey
    from trader_domain.venue_core import MarketFrame
    from trader_domain.venue_profile import VenueProfile


@dataclass(frozen=True)
class BookBinding:
    before_event: OrderKey
    frame: MarketFrame
    book_sequence: int | None


def recorded_print(
    p: VenueProfile,
    *,
    event_ns: int,
    available_ns: int,
    price: Decimal = Decimal(99),
    quantity: Decimal = Decimal(4),
) -> AggTradePrint:
    return AggTradePrint(
        exchange_ns=event_ns,
        available_ns=available_ns,
        key=p.key,
        family=p.family,
        epoch_id="public-synthetic-epoch",
        source_ref="public-synthetic-print-file",
        seq=23,
        trade_id="public-synthetic-trade-23",
        price=price,
        quantity=quantity,
        buyer_maker=True,
    )


def fm2_exchange(p: VenueProfile) -> SimExchange:
    return SimExchange(
        SimSettings(
            scope=p.capabilities.scope,
            profiles=(p,),
            capital=(
                SimCapital(
                    key=p.key,
                    wallet=Decimal(100000),
                    isolated_collateral=Decimal(10000),
                    leverage=10,
                ),
            ),
            dual_side_position=False,
            multi_assets_margin=False,
            closed_client_id_reusable=False,
        ),
        ManualClock(NOW),
        FaultScript(()),
    )


async def refuse_native_input(
    feed: RecordedSimulationFeed,
    event: AggTradePrint,
    binding: BookBinding,
    refused_input: str,
    *,
    deadline_ns: int,
) -> None:
    if refused_input == "DUPLICATE_TRADE":
        await feed.trade(
            event,
            native_sequence=72,
            source_event_ref="duplicate-native-print-72",
            deadline_ns=deadline_ns,
        )
    else:
        if refused_input == "MISSING_BOOK":
            bad_binding = replace(binding, book_sequence=None)
        elif refused_input == "STALE_BOOK":
            bad_binding = replace(binding, book_sequence=500)
        else:
            bad_binding = replace(
                binding,
                frame=replace(
                    binding.frame,
                    asks=(replace(binding.frame.asks[0], quantity=Decimal("0.0001")),),
                ),
            )
        await feed.book(
            event,
            bad_binding,
            source_event_ref="refused-native-book",
            deadline_ns=deadline_ns,
        )


def test_faults_off_original_core_prefix_keeps_native_book_print_and_readiness() -> None:
    p = fm2_profile(latency_ns=100)
    exchange = fm2_exchange(p)
    original, clock = core(p)
    book = frame(bids=(("99", "3"),))
    exchange.observe(p.key, book, book_sequence=500)
    original.observe(book, book_sequence=500)
    request = order(p, quantity="2", price="99", tif=TimeInForce.GTX)
    accepted = exchange.cores[p.key].accept(request)
    original.accept(request)

    # The print arrives after readiness but occurred before it: it cannot fill.
    early = trade(71, event_utc_ns=NOW + 99)
    exchange.observe_trade(p.key, early, available_ns=NOW + 101)
    clock.advance_ns(100)
    original.advance()
    clock.advance_ns(1)
    original.observe_trade(early)
    assert not exchange.cores[p.key].orders[accepted.order_id].fills
    assert exchange.cores[p.key].export_state() == original.export_state()

    current = trade(72, event_utc_ns=NOW + 100)
    exchange.observe_trade(p.key, current, available_ns=NOW + 102)
    clock.advance_ns(1)
    original.observe_trade(current)
    state = exchange.cores[p.key].export_state()
    assert state == original.export_state()
    assert exchange.cores[p.key].orders[accepted.order_id].executed_quantity == 1
    assert state.fill_audits[0].book_sequence == 500
    assert state.fill_audits[0].trade_sequence == 72
    assert state.fill_audits[0].source_event_ref == "original:72"
    assert not exchange.faults.remaining


@pytest.mark.parametrize("availability", [NOW - 1, NOW + 1])
def test_trade_availability_refusal_precedes_clock_and_financial_change(
    availability: int,
) -> None:
    p = fm2_profile()
    # The public v1 factory cannot supply a native FM2 sequence at its initial book.
    exchange, _ = simulation()
    before = exchange.clock.now_utc_ns(), exchange.cores[p.key].export_state()
    with pytest.raises(ValueError, match="availability"):
        exchange.observe_trade(p.key, trade(71, event_utc_ns=NOW + 2), available_ns=availability)
    assert (exchange.clock.now_utc_ns(), exchange.cores[p.key].export_state()) == before


def test_recorded_ports_reach_real_oms_and_protection_without_fabricated_approval(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        p = fm2_profile()
        async with simulation_case(tmp_path, supplied_profile=p, initial_book_sequence=500) as (
            job,
            intent,
            _source,
        ):
            deadline = job.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            admitted = await job.submit(intent, deadline_ns=deadline)
            assert admitted.report.status is ExecStatus.RECORDED
            assert admitted.report.order_state is OrderState.ACKED
            price = intent.entry_price
            assert price is not None
            at = job.clock.now_utc_ns() + NS_PER_MS
            event = recorded_print(
                p, event_ns=at, available_ns=at + 1, price=price, quantity=Decimal(1000)
            )
            feed = RecordedSimulationFeed(job, check_budget=lambda: None)
            binding = BookBinding(
                event_order_key(event),
                frame(
                    sequence=2,
                    now=at,
                    mark=str(price),
                    contract=str(price),
                    bids=((str(price), "3"),),
                    asks=((str(price + 1), "10"),),
                ),
                501,
            )
            applied_book = await feed.book(
                event, binding, source_event_ref="public-synthetic-book-501", deadline_ns=deadline
            )
            assert applied_book.native_sequence == 501
            assert applied_book.source_ref == "public-synthetic-book-501"
            applied = await feed.trade(
                event, native_sequence=71, source_event_ref="native-print-71", deadline_ns=deadline
            )
            assert applied.event_key == event_order_key(event)
            assert applied.native_sequence == 71  # Never the archive ordering seq=23.
            assert applied.applied_utc_ns == at + 1
            assert job.clock.now_utc_ns() == at + 1
            saved = tuple(key for key in job.journal.load_keys() if key.purpose.value == "PRIMARY")
            assert len(saved) == 1
            actual = job.order(saved[0])
            assert actual is not None
            assert actual.state is OrderState.FILLED
            assert job.journal.dispatch_state(saved[0]) == "OUTCOME"
            assert (
                job.protection.cover("trd_" + intent.intent_id.removeprefix("ti_")).status
                is ProtectionStatus.VERIFIED
            )
            assert job.exchange.cores[p.key].fill_audits[0].source_event_ref == "native-print-71"
            assert not job.exchange.faults.remaining

    asyncio.run(scenario())


def test_owned_feed_rechecks_original_deadline_after_waiting_for_ownership(tmp_path: Path) -> None:
    async def scenario() -> None:
        p = fm2_profile()
        async with simulation_case(tmp_path, supplied_profile=p, initial_book_sequence=500) as (
            job,
            _intent,
            _source,
        ):
            started = asyncio.Event()
            before = job.exchange.cores[p.key].export_state()
            deadline = job.physical_clock.monotonic_ns() + 1

            async def apply() -> None:
                started.set()
                await job.observe_frame(
                    p.key,
                    frame(sequence=2, now=job.clock.now_utc_ns() + 1),
                    book_sequence=501,
                    deadline_ns=deadline,
                )

            async with job.ownership:
                task = asyncio.create_task(apply())
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    await started.wait()
                job.clock.advance_ns(1)
            with pytest.raises(TimeoutError, match="SIMULATION_DRIVER_BUDGET_EXPIRED"):
                await task
            assert job.exchange.cores[p.key].export_state() == before

    asyncio.run(scenario())


def test_book_binding_refusal_and_post_apply_budget_retain_actual_completed_input(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        p = fm2_profile()
        async with simulation_case(tmp_path, supplied_profile=p, initial_book_sequence=500) as (
            job,
            _intent,
            _source,
        ):
            at = job.clock.now_utc_ns() + 1
            event = recorded_print(p, event_ns=at, available_ns=at)
            binding = BookBinding(event_order_key(event), frame(sequence=2, now=at), 501)
            budget_calls = 0

            def budget() -> None:
                nonlocal budget_calls
                budget_calls += 1
                if budget_calls == 2:
                    raise TimeoutError("original-processing-budget")

            feed = RecordedSimulationFeed(job, check_budget=budget)
            deadline = job.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            before = job.exchange.cores[p.key].export_state()
            with pytest.raises(ValueError, match="original book binding"):
                await RecordedSimulationFeed(job, check_budget=lambda: None).book(
                    event,
                    replace(binding, frame=frame(sequence=2, now=at + 1)),
                    source_event_ref="public-synthetic-book-501",
                    deadline_ns=deadline,
                )
            assert job.exchange.cores[p.key].export_state() == before
            with pytest.raises(SimulationFeedInterruptedError) as interrupted:
                await feed.book(
                    event,
                    binding,
                    source_event_ref="public-synthetic-book-501",
                    deadline_ns=deadline,
                )
            assert isinstance(interrupted.value.cause, TimeoutError)
            assert interrupted.value.applied.native_sequence == 501
            assert interrupted.value.applied.applied_utc_ns == at
            assert job.exchange.cores[p.key].frame == binding.frame

    asyncio.run(scenario())


def test_cancelled_feed_observer_leaves_original_driver_owned_until_job_close(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        p = fm2_profile()
        async with simulation_case(tmp_path, supplied_profile=p, initial_book_sequence=500) as (
            job,
            _intent,
            _source,
        ):
            at = job.clock.now_utc_ns() + 1
            book = frame(sequence=2, now=at)
            entered = asyncio.Event()
            deadline = job.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS

            async def apply() -> None:
                entered.set()
                await job.observe_frame(p.key, book, book_sequence=501, deadline_ns=deadline)

            async with job.ownership:
                observer = asyncio.create_task(apply())
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    await entered.wait()
                observer.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await observer
                assert job.clock.now_utc_ns() == at - 1
            # The original job close owns and drains its shielded driver.
        assert job.retired
        assert job.exchange.cores[p.key].frame == book

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "refused_input", ["DUPLICATE_TRADE", "MISSING_BOOK", "STALE_BOOK", "BAD_LOT"]
)
def test_refused_native_input_cannot_advance_a_real_pending_entry_before_rejection(
    tmp_path: Path, refused_input: str
) -> None:
    async def scenario() -> None:
        p = fm2_profile(latency_ns=100)
        failures: list[ValueError] = []
        owned_jobs: list[ConfiguredSimulationJob] = []

        async def lifetime() -> None:
            async with simulation_case(
                tmp_path, first_cross=True, supplied_profile=p, initial_book_sequence=500
            ) as (job, intent, _source):
                owned_jobs.append(job)
                deadline = job.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                price = intent.entry_price
                assert price is not None
                feed = RecordedSimulationFeed(job, check_budget=lambda: None)
                first = recorded_print(
                    p,
                    event_ns=job.clock.now_utc_ns(),
                    available_ns=job.clock.now_utc_ns(),
                    price=price,
                )
                await feed.trade(
                    first,
                    native_sequence=72,
                    source_event_ref="native-print-72",
                    deadline_ns=deadline,
                )
                admitted = await job.submit(intent, deadline_ns=deadline)
                assert admitted.report.status is ExecStatus.RECORDED
                saved = tuple(
                    key for key in job.journal.load_keys() if key.purpose.value == "PRIMARY"
                )
                assert len(saved) == 1
                engine = job.exchange.cores[p.key]
                native = next(
                    row for row in engine.orders.values() if row.request.dispatch_key == saved[0]
                )
                assert native.ready_ns > job.clock.now_utc_ns()
                assert not native.fills
                at = native.ready_ns + 100
                event = recorded_print(p, event_ns=at, available_ns=at + 1, price=price)
                valid_book = frame(
                    sequence=2,
                    now=at,
                    mark=str(price),
                    contract=str(price),
                    bids=((str(price - 1), "10"),),
                    asks=((str(price), "10"),),
                )
                binding = BookBinding(event_order_key(event), valid_book, 501)

                def state() -> tuple[object, ...]:
                    return (
                        job.clock.now_utc_ns(),
                        job.clock.monotonic_ns(),
                        engine.export_state(),
                        job.order(saved[0]),
                        job.journal.dispatch_state(saved[0]),
                        tuple(job.exchange.log),
                    )

                before = state()
                with pytest.raises(ValueError, match="FM2") as refused:
                    await refuse_native_input(
                        feed, event, binding, refused_input, deadline_ns=deadline
                    )
                failures.append(refused.value)
                assert state() == before
                assert refused.value in job.operation_errors
                if refused_input == "DUPLICATE_TRADE":
                    await feed.trade(
                        event,
                        native_sequence=73,
                        source_event_ref="native-print-73",
                        deadline_ns=deadline,
                    )
                else:
                    await feed.book(
                        event,
                        binding,
                        source_event_ref="native-book-501",
                        deadline_ns=deadline,
                    )
                actual = job.order(saved[0])
                assert actual is not None
                assert actual.state is OrderState.FILLED
                assert engine.fills
                assert (
                    job.protection.cover("trd_" + intent.intent_id.removeprefix("ti_")).status
                    is ProtectionStatus.VERIFIED
                )

        with pytest.raises(ExceptionGroup, match="SIMULATION_JOB_FAILED") as retired_errors:
            await lifetime()
        assert len(failures) == 1
        assert retired_errors.value.exceptions == tuple(failures)
        assert owned_jobs[0].retired

    asyncio.run(scenario())


def test_duplicate_print_cannot_fill_native_delayed_ioc_or_advance_cash_and_time() -> None:
    # Synthetic native input only: this case does not invent a Risk approval.
    p = fm2_profile(latency_ns=100)
    exchange = fm2_exchange(p)
    exchange.observe(p.key, frame(), book_sequence=500)
    exchange.observe_trade(p.key, trade(72), available_ns=NOW)
    engine = exchange.cores[p.key]
    pending = engine.accept(order(p, price="101", tif=TimeInForce.IOC))
    assert not pending.fills
    assert pending.ready_ns == NOW + 100
    before = exchange.clock.now_utc_ns(), exchange.clock.monotonic_ns(), engine.export_state()
    with pytest.raises(ValueError, match="trade sequence did not advance"):
        exchange.observe_trade(p.key, trade(72, event_utc_ns=NOW + 200), available_ns=NOW + 200)
    assert (
        exchange.clock.now_utc_ns(),
        exchange.clock.monotonic_ns(),
        engine.export_state(),
    ) == before
    exchange.observe_trade(p.key, trade(73, event_utc_ns=NOW + 200), available_ns=NOW + 200)
    assert engine.orders[pending.order_id].executed_quantity == 1
    assert exchange.clock.now_utc_ns() == NOW + 200
