"""Real service factory controls; only the external public peer supplies test DATA."""

from __future__ import annotations

import asyncio
import subprocess
import sys
import threading
from contextlib import asynccontextmanager, contextmanager, nullcontext
from dataclasses import replace
from pathlib import Path
from types import FunctionType
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.marketdata.support import run_async
from tests.unit.risk.engine_support import entry_case, on_book
from tests.unit.risk.support import TRADE_ID, make_intent
from tests.unit.service import test_native_paper_service as service_cases
from tests.unit.service.test_native_paper_financial_source import actual_core
from tests.unit.service.test_native_paper_fresh_bootstrap import _note_original_funding_pair_failure
from tests.unit.service.test_native_paper_initial_state import observe_original_setup_failure
from tests.unit.service.test_native_paper_order_records import _declared_quote_statistics_peer
from trader.risk import engine as risk_engine
from trader.risk import inputs as risk_inputs
from trader.risk.inputs import CollectorUnavailable
from trader.risk.native_paper import NativeMarketQuotes
from trader.store import runtime as store_runtime
from trader.store.repos.paper import PaperRepository
from trader.sys.service import paper_financial_source, paper_inputs, paper_runtime, paper_service
from trader.sys.service.paper_funding import NativePaperFunding
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader.sys.service.paper_service import NativePaperService, NativePaperServiceUnavailableError
from trader_domain.candles import Timeframe
from trader_domain.clock import SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.paper_financial import native_paper_projection
from trader_domain.risk_inputs import ReconciliationStatus
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator
    from types import CodeType

    from trader.config.settings import Settings
    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread
    from trader_domain.risk_intent import TradeIntent


def _closing_intent() -> TradeIntent:
    return make_intent(
        action="CLOSE",
        book="PAPER",
        origin="MANUAL",
        trade_ref=TRADE_ID,
        authority_ref=None,
        authority_kind=None,
        authority_valid_until_utc_ns=None,
        authority_scope=None,
        sizing=None,
        leverage_request=None,
        margin_type_pref=None,
        invalidation_price=None,
        protection=None,
        timeframe=None,
    )


async def _join_actual_core_worker[T](
    worker: asyncio.Task[T], cancellations: list[asyncio.CancelledError]
) -> T:
    while not worker.done():
        try:
            await asyncio.shield(worker)
        except asyncio.CancelledError as error:
            if worker.done() and worker.cancelled():
                break
            if not cancellations:
                cancellations.append(error)
    return worker.result()


@asynccontextmanager
async def _offloop_actual_core(
    directory: Path, clock: SystemClock
) -> AsyncIterator[tuple[Settings, store_runtime.ExecutionStoreRuntime, WriterThread]]:
    manager = actual_core(directory, clock)
    cancellations: list[asyncio.CancelledError] = []
    opening = asyncio.create_task(asyncio.to_thread(manager.__enter__))
    try:
        values = await _join_actual_core_worker(opening, cancellations)
    except BaseException as error:
        if cancellations and error is not cancellations[0]:
            raise BaseExceptionGroup(
                "actual Core entry failed after observer cancellation", [cancellations[0], error]
            ) from None
        raise
    interrupted = cancellations[0] if cancellations else None
    failure: BaseException | None = interrupted
    try:
        if interrupted is None:
            yield values
    except BaseException as error:
        failure = error
        raise
    finally:
        closing = asyncio.create_task(
            asyncio.to_thread(
                manager.__exit__,
                None if failure is None else type(failure),
                failure,
                None if failure is None else failure.__traceback__,
            )
        )
        try:
            await _join_actual_core_worker(closing, cancellations)
        except BaseException as error:
            first = (
                failure if failure is not None else (cancellations[0] if cancellations else None)
            )
            if first is not None and error is not first:
                raise BaseExceptionGroup("actual Core cleanup failed", [first, error]) from None
            raise
        if interrupted is not None:
            raise interrupted
        if failure is None and cancellations:
            raise cancellations[0]


@asynccontextmanager
async def _factory_case(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, ready_quotes: bool = False
) -> AsyncIterator[NativePaperService]:
    with (
        loopback_rig() as rig,
        peer.LoopbackStreams() as streams,
    ):
        clock = rig.clock
        assert type(clock) is SystemClock
        async with (
            _offloop_actual_core(tmp_path, clock) as (settings, store, _core),
            service_cases._public(rig, streams, monkeypatch) as (source, parts, wiring),
        ):
            service = NativePaperService(
                settings,
                store,
                public_source=source,
                public_parts=parts,
                wiring=wiring,
                keys=(service_cases.BTC,),
            )
            with (
                _declared_quote_statistics_peer((rig, streams, settings, store))
                if ready_quotes
                else nullcontext()
            ):
                try:
                    with _note_original_funding_pair_failure(), observe_original_setup_failure():
                        assert type(await service.start()) is NativePaperRuntime
                    if ready_quotes:
                        market = service.market_runtime
                        assert market is not None
                        await market.hub.start()
                        deadline = rig.clock.monotonic_ns() + service_cases.FUNCTIONAL_NS
                        while market.hub.listing(ContractVenue.USD_M) is None:
                            assert rig.clock.monotonic_ns() < deadline, (
                                "original listing unavailable"
                            )
                            await asyncio.sleep(0.02)
                        watched = market.hub.watch((service_cases.BTC.symbol,))
                        assert service_cases.BTC.symbol in (*watched.added, *watched.already)
                        assert not watched.unknown
                        assert not watched.not_trading
                        assert not watched.over_limit
                    yield service
                finally:
                    await service.close()


async def _wait_subject_event[T](event: asyncio.Event, subject: asyncio.Task[T]) -> None:
    waiter = asyncio.create_task(event.wait())
    try:
        done, _ = await asyncio.wait(
            (waiter, subject),
            timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
            return_when=asyncio.FIRST_COMPLETED,
        )
        if subject in done:
            subject.result()  # Preserve the actual failure instead of waiting on an absent event.
        assert event.is_set(), "bounded original functional stage was not reached"
    finally:
        waiter.cancel()
        await asyncio.gather(waiter, return_exceptions=True)


@contextmanager
def _count_original_reads(extra: tuple[CodeType, ...] = ()) -> Iterator[list[CodeType]]:
    codes = (
        paper_inputs._RefreshingCollector._capture_native_paper.__code__,
        paper_inputs._NativePorts.refresh.__code__,
        *extra,
    )
    rows: list[CodeType] = []
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(before) if name is None)
    monitor.use_tool_id(tool, "native-paper-factory-read-boundary")

    def started(code: CodeType, _offset: int) -> None:
        rows.append(code)

    previous = monitor.register_callback(tool, monitor.events.PY_START, started)
    try:
        for code in codes:
            monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield rows
    finally:
        for code in codes:
            monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, previous)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == before


def test_real_factory_reduction_captures_once_without_public_reads_or_financial_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _factory_case(tmp_path, monkeypatch) as service:
            preview = service.preview_inputs
            runtime = service.runtime
            assert preview is not None
            assert runtime is not None
            repository = runtime.require_started_repository()
            snapshot = repository.read(RiskBook.PAPER)
            assert snapshot is not None
            paper = runtime._paper
            assert type(paper) is PaperRepository
            before = await paper.native_flat_history()
            with _count_original_reads() as rows:
                packet = await preview.collect(_closing_intent(), snapshot.stamp)
            assert rows == [paper_inputs._RefreshingCollector._capture_native_paper.__code__]
            assert packet.inputs.native_paper is not None
            assert packet.limits is None
            assert packet.policy is None
            assert packet.stage_a is None
            assert preview._pending == {}
            assert preview.parts.quotes._cache == {}
            after = await paper.native_flat_history()
            assert after is not before
            assert (
                after.scopes,
                after.latest,
                after.financial,
                after.risk,
                after.fingerprint,
            ) == (
                before.scopes,
                before.latest,
                before.financial,
                before.risk,
                before.fingerprint,
            )

    run_async(scenario())


def test_real_factory_scope_drains_before_caller_lifetime_ends(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _factory_case(tmp_path, monkeypatch) as service:
            preview = service.preview_inputs
            runtime = service.runtime
            assert preview is not None
            assert runtime is not None
            snapshot = runtime.require_started_repository().read(RiskBook.PAPER)
            assert snapshot is not None
            returned, release = asyncio.Event(), asyncio.Event()

            async def borrower() -> None:
                await preview.collect(_closing_intent(), snapshot.stamp)
                returned.set()
                await release.wait()

            task = asyncio.create_task(borrower())
            try:
                await _wait_subject_event(returned, task)
                assert not task.done()
                await preview.quiesce()
                assert not task.done()
                assert preview._pending == {}
                with pytest.raises(CollectorUnavailable, match="PAPER_INPUTS_LIFETIME_ENDED"):
                    await preview.collect(_closing_intent(), snapshot.stamp)
            finally:
                release.set()
                await task

    run_async(scenario())


def test_real_factory_bad_entry_callback_refuses_entry_but_cannot_block_close(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _factory_case(tmp_path, monkeypatch) as service:
            preview = service.preview_inputs
            runtime = service.runtime
            assert preview is not None
            assert runtime is not None
            snapshot = runtime.require_started_repository().read(RiskBook.PAPER)
            assert snapshot is not None
            original = paper_inputs._NativePorts.refresh
            calls: list[object] = []

            async def donor(*args: object) -> None:
                calls.extend(args)

            assert type(original) is FunctionType
            try:
                monkeypatch.setattr(paper_inputs._NativePorts, "refresh", donor)
                with (
                    _count_original_reads() as rows,
                    pytest.raises(
                        NativePaperServiceUnavailableError,
                        match="PAPER_INPUTS_ORIGINAL_ENTRY_GRAPH_REQUIRED",
                    ),
                ):
                    await preview.collect(on_book(entry_case(), RiskBook.PAPER)[0], snapshot.stamp)
                assert calls == []
                assert rows == [paper_inputs._RefreshingCollector._capture_native_paper.__code__]
                with _count_original_reads() as reduction_rows:
                    reduced = await preview.collect(_closing_intent(), snapshot.stamp)
                assert reduced.policy is None
                assert reduction_rows == [
                    paper_inputs._RefreshingCollector._capture_native_paper.__code__
                ]
                assert calls == []
            finally:
                monkeypatch.setattr(paper_inputs._NativePorts, "refresh", original)
            packet = await preview.collect(_closing_intent(), snapshot.stamp)
            assert packet.policy is None

    run_async(scenario())


def test_real_factory_projects_same_cut_reconciliation_and_keeps_absent_flags_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _factory_case(tmp_path, monkeypatch) as service:
            preview = service.preview_inputs
            runtime = service.runtime
            assert preview is not None
            assert runtime is not None
            repository = runtime.require_started_repository()
            snapshot = repository.read(RiskBook.PAPER)
            assert snapshot is not None
            source = await repository.capture_source_async(snapshot.stamp)
            accounts = native_paper_projection(source).accounts
            token = preview.ports.accounts.set(accounts)
            try:
                for account in accounts:
                    facts = preview.ports.operating(account.venue_id)
                    assert facts is not None
                    assert facts.as_of_utc_ns == account.as_of_utc_ns
                    assert facts.reconciliation is ReconciliationStatus.CLEAN
                    assert account.reconciled is True
                    assert facts.network_down is None
                    assert facts.exchange_degraded is None
                    assert facts.exchange_inconsistent is None
                    assert facts.withdrawal_permission_detected is None
                    assert facts.live_lock_passed is None
            finally:
                preview.ports.accounts.reset(token)
            assert preview.ports.completeness(service_cases.BTC, Timeframe.H1) is None

    run_async(scenario())


def test_factory_rejects_nonparts_before_reading_donated_attributes() -> None:
    calls: list[str] = []

    class Donor:
        def __getattr__(self, name: str) -> object:
            calls.append(name)
            raise AssertionError("a donor field was read")

    with pytest.raises(CollectorUnavailable, match="PAPER_INPUTS_ORIGINAL_PARTS_REQUIRED"):
        paper_inputs.construct_native_paper_inputs(
            cast("paper_inputs.NativePaperInputParts", Donor())
        )
    assert calls == []


@contextmanager
def _collection_and_drain_entered() -> Iterator[tuple[asyncio.Event, asyncio.Event]]:
    events = (asyncio.Event(), asyncio.Event())
    codes = (
        paper_inputs._RefreshingCollector._capture_native_paper.__code__,
        paper_inputs.NativePaperInputs.quiesce.__code__,
    )
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(before) if name is None)
    monitor.use_tool_id(tool, "native-paper-factory-scope-events")

    def started(code: CodeType, _offset: int) -> None:
        events[codes.index(code)].set()

    previous = monitor.register_callback(tool, monitor.events.PY_START, started)
    try:
        for code in codes:
            monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield events
    finally:
        for code in codes:
            monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, previous)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == before


@asynccontextmanager
async def _held_actual_paper_writer(runtime: NativePaperRuntime) -> AsyncIterator[None]:
    paper = runtime._paper
    assert type(paper) is PaperRepository
    loop = asyncio.get_running_loop()
    entered, release = asyncio.Event(), threading.Event()

    def held(writer: WriterConnection) -> None:
        assert writer is paper.owner._writer
        loop.call_soon_threadsafe(entered.set)
        assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

    worker = asyncio.create_task(paper.owner.run(held))
    try:
        await _wait_subject_event(entered, worker)
        yield
    finally:
        release.set()
        await worker


def test_real_factory_cancelled_observer_retains_collection_until_original_read_returns(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _factory_case(tmp_path, monkeypatch) as service:
            preview, runtime = service.preview_inputs, service.runtime
            assert preview is not None
            assert runtime is not None
            snapshot = runtime.require_started_repository().read(RiskBook.PAPER)
            assert snapshot is not None
            with _collection_and_drain_entered() as (collect_entered, drain_entered):
                async with _held_actual_paper_writer(runtime):
                    collect = asyncio.create_task(
                        preview.collect(_closing_intent(), snapshot.stamp)
                    )
                    await _wait_subject_event(collect_entered, collect)
                    assert preview._pending
                    issued_pending = preview._pending
                    object.__setattr__(preview, "_pending", {})

                    observing = asyncio.Event()

                    async def observe() -> None:
                        observing.set()
                        await asyncio.shield(collect)

                    observer = asyncio.create_task(observe())
                    await _wait_subject_event(observing, observer)
                    observer.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await observer
                    assert not collect.done()
                    assert issued_pending
                    assert preview._pending == {}
                    drain = asyncio.create_task(preview.quiesce())
                    await _wait_subject_event(drain_entered, drain)
                    assert not drain.done()
                    assert issued_pending
                packet = await collect
                await drain
                assert packet.policy is None
                assert issued_pending == {}
                assert preview._pending == {}

    run_async(scenario())


def test_real_factory_censuses_every_book_key_before_any_public_refresh(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _factory_case(tmp_path, monkeypatch) as service:
            preview = service.preview_inputs
            assert preview is not None
            second = InstrumentKey(ContractVenue.USD_M, "ETHUSDT")
            assert preview.parts.keys == (service_cases.BTC,)
            assert second not in preview.parts.keys
            with (
                _count_original_reads((NativeMarketQuotes.refresh.__code__,)) as rows,
                pytest.raises(CollectorUnavailable, match="PAPER_INPUTS_UNREGISTERED_BOOK_KEY"),
            ):
                await preview.ports.refresh((service_cases.BTC, second))
            assert rows == [paper_inputs._NativePorts.refresh.__code__]
            assert preview.parts.quotes._cache == {}
            calls: list[str] = []

            class DonorKeys:
                def __iter__(self) -> Iterator[InstrumentKey]:
                    calls.append("iter")
                    raise AssertionError("non-tuple keys were iterated")

                def __len__(self) -> int:
                    calls.append("len")
                    raise AssertionError("non-tuple key length was read")

            nominated = replace(preview.parts, keys=cast("tuple[InstrumentKey, ...]", DonorKeys()))
            with pytest.raises(
                CollectorUnavailable, match="PAPER_INPUTS_SAME_CONFIGURATION_REQUIRED"
            ):
                paper_inputs.construct_native_paper_inputs(nominated)
            assert calls == []

    run_async(scenario())


@pytest.mark.parametrize("target", ["_require", "classify_effect"])
def test_real_factory_capture_return_reauthenticates_before_original_callbacks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    async def scenario() -> None:
        async with _factory_case(tmp_path, monkeypatch) as service:
            preview, runtime = service.preview_inputs, service.runtime
            assert preview is not None
            assert runtime is not None
            repository = runtime.require_started_repository()
            snapshot = repository.read(RiskBook.PAPER)
            assert snapshot is not None
            original = vars(risk_inputs)[target]
            calls: list[object] = []
            returned: list[object] = []

            def donor(*args: object) -> None:
                calls.extend(args)
                raise AssertionError("a donated post-capture callback ran")

            code = type(repository).capture_source_async.__code__
            monitor = sys.monitoring
            before = tuple(monitor.get_tool(index) for index in range(6))
            tool = next(index for index, name in enumerate(before) if name is None)
            monitor.use_tool_id(tool, "native-paper-factory-capture-return")

            def completed(_code: CodeType, _offset: int, value: object) -> None:
                returned.append(value)
                monkeypatch.setattr(risk_inputs, target, donor)

            previous = monitor.register_callback(tool, monitor.events.PY_RETURN, completed)
            try:
                monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
                with pytest.raises(
                    NativePaperServiceUnavailableError,
                    match="PAPER_INPUTS_ORIGINAL_CORE_CHAIN_REQUIRED",
                ):
                    await preview.collect(_closing_intent(), snapshot.stamp)
                assert len(returned) == 1
                assert calls == []
                assert preview._pending == {}
                assert repository._works == {}
            finally:
                monitor.set_local_events(tool, code, 0)
                monitor.register_callback(tool, monitor.events.PY_RETURN, previous)
                monitor.free_tool_id(tool)
                monkeypatch.setattr(risk_inputs, target, original)
                assert tuple(monitor.get_tool(index) for index in range(6)) == before
            assert (await preview.collect(_closing_intent(), snapshot.stamp)).policy is None

    run_async(scenario())


def test_real_factory_core_operation_alias_refuses_before_scope_or_callback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _factory_case(tmp_path, monkeypatch) as service:
            preview, runtime = service.preview_inputs, service.runtime
            assert preview is not None
            assert runtime is not None
            snapshot = runtime.require_started_repository().read(RiskBook.PAPER)
            assert snapshot is not None
            original = paper_service._native_inputs_core_current
            calls: list[object] = []

            def donor(*args: object) -> None:
                calls.extend(args)
                raise AssertionError("a donated core operation ran")

            try:
                monkeypatch.setattr(paper_service, "_native_inputs_core_current", donor)
                with (
                    _count_original_reads() as rows,
                    pytest.raises(NativePaperServiceUnavailableError),
                ):
                    await preview.collect(_closing_intent(), snapshot.stamp)
                assert calls == []
                assert rows == []
                assert preview._pending == {}
            finally:
                monkeypatch.setattr(paper_service, "_native_inputs_core_current", original)
            assert (await preview.collect(_closing_intent(), snapshot.stamp)).policy is None

    run_async(scenario())


def test_real_factory_rejects_replaced_parts_before_their_runtime_getter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _factory_case(tmp_path, monkeypatch) as service:
            preview, runtime = service.preview_inputs, service.runtime
            assert preview is not None
            assert runtime is not None
            snapshot = runtime.require_started_repository().read(RiskBook.PAPER)
            assert snapshot is not None
            original = preview.parts
            calls: list[str] = []

            class Donor:
                @property
                def runtime(self) -> object:
                    calls.append("runtime")
                    raise AssertionError("an unissued parts getter ran")

            try:
                preview.parts = cast("paper_inputs.NativePaperInputParts", Donor())
                with pytest.raises(
                    NativePaperServiceUnavailableError, match="PAPER_INPUTS_ISSUED_PARTS_REQUIRED"
                ):
                    await preview.collect(_closing_intent(), snapshot.stamp)
                assert calls == []
                assert preview._pending == {}
            finally:
                preview.parts = original
            assert (await preview.collect(_closing_intent(), snapshot.stamp)).policy is None

    run_async(scenario())


def test_real_factory_rejects_changed_owner_lookup_before_original_body_self_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _factory_case(tmp_path, monkeypatch) as service:
            preview, runtime = service.preview_inputs, service.runtime
            assert preview is not None
            assert runtime is not None
            snapshot = runtime.require_started_repository().read(RiskBook.PAPER)
            assert snapshot is not None
            collect = preview.collect
            calls: list[str] = []

            def donor(owner: object, name: str) -> object:
                calls.append(name)
                return object.__getattribute__(owner, name)

            try:
                monkeypatch.setattr(paper_inputs.NativePaperInputs, "__getattribute__", donor)
                with pytest.raises(
                    NativePaperServiceUnavailableError,
                    match="PAPER_INPUTS_ORIGINAL_CORE_CHAIN_REQUIRED",
                ):
                    await collect(_closing_intent(), snapshot.stamp)
                assert calls == []
            finally:
                monkeypatch.delattr(paper_inputs.NativePaperInputs, "__getattribute__")
            assert (await preview.collect(_closing_intent(), snapshot.stamp)).policy is None

    run_async(scenario())


def test_real_factory_duplicate_construction_never_calls_donated_funding_constructor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _factory_case(tmp_path, monkeypatch) as service:
            preview = service.preview_inputs
            assert preview is not None
            original = vars(paper_financial_source)["NativePaperFunding"]
            assert original is NativePaperFunding
            calls: list[object] = []

            def donor(*args: object, **kwargs: object) -> object:
                calls.extend((*args, kwargs))
                raise AssertionError("a donated Funding constructor ran")

            try:
                monkeypatch.setattr(paper_financial_source, "NativePaperFunding", donor)
                with pytest.raises(
                    NativePaperServiceUnavailableError,
                    match="PAPER_INPUTS_SERVICE_CONSTRUCTION_ONCE",
                ):
                    paper_service._native_inputs_construct(service, preview.parts)
                assert calls == []
            finally:
                monkeypatch.setattr(paper_financial_source, "NativePaperFunding", original)
            preview = service.preview_inputs
            assert preview is not None
            assert preview.ports.funding(service_cases.BTC) is not None

    run_async(scenario())


def test_real_factory_uses_original_source_funding_instead_of_donated_owner_map(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _factory_case(tmp_path, monkeypatch) as service:
            preview = service.preview_inputs
            assert preview is not None
            calls: list[str] = []

            class Donor:
                def __getattr__(self, name: str) -> object:
                    calls.append(name)
                    raise AssertionError("a donated funding owner was consulted")

            object.__setattr__(preview.ports, "funding_owners", {service_cases.BTC: Donor()})
            sample = preview.ports.funding(service_cases.BTC)
            assert sample is not None
            assert sample.symbol == service_cases.BTC.symbol
            assert calls == []
            await preview.quiesce()
            assert calls == []

    run_async(scenario())


def test_real_factory_health_uses_earlier_source_core_owner_and_rejects_same_clock_swap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _factory_case(tmp_path, monkeypatch) as service:
            preview, runtime = service.preview_inputs, service.runtime
            assert preview is not None
            assert runtime is not None
            operating = preview.collector._operating
            assert type(operating) is paper_inputs._Operating
            facts = operating.operating()
            assert facts is not None
            assert facts.db_ok is True
            assert facts.audit_ok is True
            assert facts.ai_available is facts.malformed_ai_response is None
            store = runtime.require_configuration_store()
            original = store._core
            assert original is not None
            donor_directory = tmp_path / "same-clock-other-core"
            donor_directory.mkdir()
            async with _offloop_actual_core(donor_directory, preview.parts.clock) as (
                _,
                _,
                other_core,
            ):
                assert other_core is not original
                try:
                    store._core = other_core
                    with pytest.raises(
                        paper_financial_source.NativePaperFinancialUnavailableError,
                        match="PAPER_FINANCIAL_ORIGINAL_CORE_LIFETIME_CHANGED",
                    ):
                        operating.operating()
                finally:
                    store._core = original
            restored = operating.operating()
            assert restored is not None
            assert restored.db_ok is restored.audit_ok is True

    run_async(scenario())


def test_real_service_close_drains_issued_scope_after_preview_field_replacement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _factory_case(tmp_path, monkeypatch) as service:
            preview, runtime = service.preview_inputs, service.runtime
            assert preview is not None
            assert runtime is not None
            snapshot = runtime.require_started_repository().read(RiskBook.PAPER)
            assert snapshot is not None
            issued_pending = preview._pending
            with _collection_and_drain_entered() as (collect_entered, drain_entered):
                async with _held_actual_paper_writer(runtime):
                    collect = asyncio.create_task(
                        preview.collect(_closing_intent(), snapshot.stamp)
                    )
                    await _wait_subject_event(collect_entered, collect)
                    assert issued_pending
                    object.__setattr__(preview, "_pending", {})
                    service._preview_inputs = None
                    closing = asyncio.create_task(service.close())
                    await _wait_subject_event(drain_entered, closing)
                    assert not closing.done()
                    assert issued_pending
                packet = await collect
                await closing
            assert packet.policy is None
            assert issued_pending == {}
            assert service._runtime is None
            assert service._closed

    run_async(scenario())


def _donate_before_source_lookup(
    changed: pytest.MonkeyPatch,
    target: str,
    engine: risk_engine.RiskEngine,
    calls: list[str],
) -> None:
    class SysDonor:
        @property
        def modules(self) -> object:
            calls.append("modules")
            return sys.modules

    class SourceDonor:
        @property
        def collect(self) -> object:
            calls.append("collect")
            raise AssertionError("donated Source getter ran")

    def source_getter(_owner: object) -> object:
        calls.append("source_getter")
        raise AssertionError("donated collect descriptor ran")

    def source_lookup(owner: object, name: str) -> object:
        calls.append("source_lookup")
        return object.__getattribute__(owner, name)

    def engine_hash(_owner: object) -> int:
        calls.append("engine_hash")
        raise AssertionError("candidate Engine hash ran")

    def type_donor(value: object) -> type:
        calls.append("type")
        return type(value)

    changes = {
        "input_sys": (paper_inputs, "sys", SysDonor()),
        "input_type": (paper_inputs, "type", type_donor),
        "source_getter": (paper_inputs.NativePaperInputs, "collect", property(source_getter)),
        "source_lookup": (paper_inputs.NativePaperInputs, "__getattribute__", source_lookup),
        "engine_source": (engine, "_source", SourceDonor()),
        "engine_repository": (engine, "_repository", object()),
        "engine_hash": (type(engine), "__hash__", engine_hash),
    }
    owner, name, replacement = changes[target]
    changed.setattr(owner, name, replacement, raising=False)


@pytest.mark.parametrize(
    "target",
    [
        "input_sys",
        "input_type",
        "source_getter",
        "source_lookup",
        "engine_source",
        "engine_repository",
        "engine_hash",
    ],
)
def test_issued_engine_authenticates_before_source_lookup_or_candidate_hash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    async def scenario() -> None:
        async with _factory_case(tmp_path, monkeypatch) as service:
            preview, runtime = service.preview_inputs, service.runtime
            assert preview is not None
            assert runtime is not None
            engine = preview.risk
            snapshot = runtime.require_started_repository().read(RiskBook.PAPER)
            assert snapshot is not None
            paper = runtime._paper
            assert type(paper) is PaperRepository
            before = await paper.native_flat_history()
            calls: list[str] = []

            with _count_original_reads() as healthy:
                packet = await risk_engine._collect_preview_packet(
                    engine, _closing_intent(), snapshot.stamp, None
                )
            assert packet.policy is None
            assert healthy == [paper_inputs._RefreshingCollector._capture_native_paper.__code__]
            with monkeypatch.context() as changed:
                _donate_before_source_lookup(changed, target, engine, calls)
                with (
                    _count_original_reads() as refused,
                    pytest.raises(NativePaperServiceUnavailableError),
                ):
                    await risk_engine._collect_preview_packet(
                        engine, _closing_intent(), snapshot.stamp, None
                    )
                assert refused == []
                assert calls == []
            assert (
                await risk_engine._collect_preview_packet(
                    engine, _closing_intent(), snapshot.stamp, None
                )
            ).policy is None
            assert preview._pending == {}
            after = await paper.native_flat_history()
            assert after is not before
            assert (
                after.scopes,
                after.latest,
                after.financial,
                after.risk,
                after.fingerprint,
            ) == (
                before.scopes,
                before.latest,
                before.financial,
                before.risk,
                before.fingerprint,
            )

    run_async(scenario())


def test_unissued_provider_row_refuses_before_donated_closure_values_length(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _factory_case(tmp_path, monkeypatch) as service:
            preview, runtime = service.preview_inputs, service.runtime
            assert preview is not None
            assert runtime is not None
            snapshot = runtime.require_started_repository().read(RiskBook.PAPER)
            assert snapshot is not None
            binding = sys.modules["trader.admin.ctl.paper_clock_binding"]
            declaration = vars(binding)["_PAPER_SERVICE_BRIDGE_ORIGINALS"]
            checker = tuple.__getitem__(declaration, 6)
            calls: list[str] = []

            class ValuesDonor:
                def __len__(self) -> int:
                    calls.append("len")
                    raise AssertionError("unissued role values were consumed")

            forged_role = (*checker[:4], ValuesDonor())
            forged = tuple.__new__(type(declaration), (*declaration[:6], forged_role))
            with monkeypatch.context() as changed:
                changed.setattr(binding, "_PAPER_SERVICE_BRIDGE_ORIGINALS", forged)
                with pytest.raises(ValueError, match="PAPER_SERVICE_PROVIDER_COMPLETION_REQUIRED"):
                    await preview.collect(_closing_intent(), snapshot.stamp)
                assert calls == []
            assert (await preview.collect(_closing_intent(), snapshot.stamp)).policy is None
            assert preview._pending == {}

    run_async(scenario())


@pytest.mark.parametrize("target", ["funding", "core_guard", "store_canonical"])
def test_funding_code_donation_at_original_quote_return_refuses_before_funding_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    async def scenario() -> None:
        async with _factory_case(tmp_path, monkeypatch, ready_quotes=True) as service:
            preview = service.preview_inputs
            assert preview is not None
            original = (
                NativePaperFunding.refresh
                if target == "funding"
                else paper_service._native_inputs_core_current
                if target == "core_guard"
                else store_runtime._PAPER_SERVICE_PROVIDER_CANONICAL
            )
            assert isinstance(original, FunctionType)
            original_code = original.__code__
            quote_code = NativeMarketQuotes.refresh.__code__
            returned: list[object] = []

            async def donor(*_args: object, **_kwargs: object) -> None:
                raise AssertionError("post-quote donated Funding callback ran")

            def synchronous_donor(*_args: object, **_kwargs: object) -> None:
                raise AssertionError("post-quote donated Funding callback ran")

            assert donor.__closure__ is None
            assert synchronous_donor.__closure__ is None
            selected_code = synchronous_donor.__code__ if target == "core_guard" else donor.__code__
            donated_code = (
                selected_code
                if target == "store_canonical"
                else selected_code.replace(co_freevars=original_code.co_freevars)
            )
            monitor = sys.monitoring
            before = tuple(monitor.get_tool(index) for index in range(6))
            tool = next(index for index, name in enumerate(before) if name is None)
            monitor.use_tool_id(tool, "native-paper-funding-post-quote")

            def completed(_code: CodeType, _offset: int, result: object) -> None:
                returned.append(result)
                if target == "store_canonical":
                    monkeypatch.setattr(store_runtime, "_PAPER_SERVICE_PROVIDER_CANONICAL", donor)
                else:
                    monkeypatch.setattr(original, "__code__", donated_code)

            previous = monitor.register_callback(tool, monitor.events.PY_RETURN, completed)
            try:
                monitor.set_local_events(tool, quote_code, monitor.events.PY_RETURN)
                with (
                    _count_original_reads((donated_code,)) as calls,
                    pytest.raises(
                        NativePaperServiceUnavailableError,
                        match=(
                            "PAPER_INPUTS_ORIGINAL_ENTRY_GRAPH_REQUIRED"
                            if target == "funding"
                            else "PAPER_SERVICE_ORIGINAL_DEFINING_OPERATION_REQUIRED"
                            if target == "core_guard"
                            else "PAPER_INPUTS_STORE_DEFINING_COMPLETION_REQUIRED"
                        ),
                    ),
                ):
                    await preview.ports.refresh((service_cases.BTC,))
                assert len(returned) == 1
                assert donated_code not in calls
                assert service_cases.BTC.symbol in preview.parts.quotes._cache
            finally:
                monitor.set_local_events(tool, quote_code, 0)
                monitor.register_callback(tool, monitor.events.PY_RETURN, previous)
                monitor.free_tool_id(tool)
                monkeypatch.setattr(original, "__code__", original_code)
                if target == "store_canonical":
                    monkeypatch.setattr(
                        store_runtime, "_PAPER_SERVICE_PROVIDER_CANONICAL", original
                    )
                assert tuple(monitor.get_tool(index) for index in range(6)) == before
            await preview.ports.refresh((service_cases.BTC,))
            assert preview.ports.funding(service_cases.BTC) is not None

    run_async(scenario())


def test_constructor_transport_replacement_refuses_before_its_self_getter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _factory_case(tmp_path, monkeypatch) as service:
            preview, runtime = service.preview_inputs, service.runtime
            assert preview is not None
            assert runtime is not None
            origin = runtime._store_paper_origin
            assert origin is not None
            original = origin.collector
            selector = original.__func__
            assert isinstance(selector, FunctionType)
            calls: list[str] = []

            class Donor:
                @property
                def __self__(self) -> object:
                    calls.append("self")
                    raise AssertionError("unissued transport getter ran")

            try:
                object.__setattr__(origin, "collector", Donor())
                with pytest.raises(
                    RuntimeError, match="PAPER_RUNTIME_ORIGINAL_STORE_RESULT_REQUIRED"
                ):
                    paper_runtime._COLLECTOR_STORE_ORIGIN(runtime, selector)
                assert calls == []
            finally:
                object.__setattr__(origin, "collector", original)
            snapshot = runtime.require_started_repository().read(RiskBook.PAPER)
            assert snapshot is not None
            assert (await preview.collect(_closing_intent(), snapshot.stamp)).policy is None

    run_async(scenario())


@pytest.mark.parametrize(
    ("first_import", "donation"),
    [
        ("store", "none"),
        ("native", "none"),
        ("store", "canonical"),
        ("store", "paired"),
        ("native", "parent"),
        ("store", "constructor"),
    ],
)
def test_earlier_store_publication_survives_import_order_and_refuses_cold_aliases(
    first_import: str, donation: str
) -> None:
    # A fresh interpreter is necessary: existing module completions are intentionally once-only.
    script = """
import importlib
import sys
from types import FunctionType
sys.path.insert(0, sys.argv[1])
calls = []
def donor(*args):
    calls.append(args)
    raise AssertionError("cold donated operation ran")
if sys.argv[2] == "native":
    importlib.import_module("trader.risk.native_paper")
parent = importlib.import_module("trader.risk")
if sys.argv[3] == "parent":
    old = parent._NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA
    def template_for_parent(events):
        def callback(*args):
            events.append(args)
            raise AssertionError("coherent parent donor ran")
        return callback
    template = template_for_parent(calls)
    fake = FunctionType(template.__code__, parent.__dict__, closure=template.__closure__)
    cells = fake.__closure__
    role = (
        fake, fake.__code__, fake.__globals__, cells,
        tuple(cell.cell_contents for cell in cells or ()), None, None, (),
    )
    parent._declare_native_operating_execution_origin = fake
    operations = ((old[5][0][0], role), old[5][1])
    parent._NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA = (*old[:5], operations, old[6])
    try:
        importlib.import_module("trader.store.runtime")
    except RuntimeError as error:
        assert str(error) == "PAPER_INPUTS_STORE_DEFINING_PARENT_REQUIRED", repr(error)
    else:
        raise AssertionError("coherent parent replacement was accepted")
    assert calls == [], calls
    raise SystemExit(0)
store = importlib.import_module("trader.store.runtime")
if sys.argv[3] == "constructor":
    importlib.import_module("trader.risk.engine")
    original_constructor = store.ExecutionStoreRuntime.open_paper_repository
    original_constructor.__code__ = donor.__code__.replace(
        co_freevars=original_constructor.__code__.co_freevars
    )
    try:
        importlib.import_module("trader.sys.service.paper_runtime")
    except Exception as error:
        assert type(error).__name__ == "InvalidCommit", repr(error)
        assert str(error) == "PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED", repr(error)
    else:
        raise AssertionError("late constructor snapshot was accepted")
    assert calls == [], calls
    raise SystemExit(0)
original = store._PAPER_SERVICE_PROVIDER_CANONICAL
if sys.argv[3] != "none":
    if sys.argv[3] == "paired":
        declaration = store._PAPER_SERVICE_OPEN_ORIGINALS
        cells = donor.__closure__
        checker = (
            donor, donor.__code__, donor.__globals__, cells,
            tuple(c.cell_contents for c in cells or ()),
        )
        store._PAPER_SERVICE_OPEN_ORIGINALS = tuple.__new__(
            type(declaration), (*declaration[:6], checker)
        )
    store._PAPER_SERVICE_PROVIDER_CANONICAL = donor
try:
    importlib.import_module("trader.risk.engine")
except Exception as error:
    if sys.argv[3] == "none":
        raise
    assert type(error).__name__ == "InvalidCommit", repr(error)
    assert str(error) == "PAPER_INPUTS_STORE_DEFINING_COMPLETION_REQUIRED", repr(error)
else:
    assert sys.argv[3] == "none", "cold donation was accepted"
assert calls == [], calls
if sys.argv[3] == "none":
    native = importlib.import_module("trader.risk.native_paper")
    assert len(native._NATIVE_OPERATING_EXECUTION_ORIGIN) == 4
    assert len(parent._NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA) == 7
    assert len(parent._NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA[5]) == 2
    assert len(parent._NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA[6]) == 2
    try:
        parent._declare_native_operating_execution_origin()
    except RuntimeError as error:
        assert str(error) == "PAPER_OPERATING_EXECUTION_DEFINING_EOF_REQUIRED"
    else:
        raise AssertionError("late application declaration accepted")
"""
    source_root = Path(__file__).resolve().parents[3] / "src"
    completed = subprocess.run(
        [sys.executable, "-I", "-B", "-c", script, str(source_root), first_import, donation],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
