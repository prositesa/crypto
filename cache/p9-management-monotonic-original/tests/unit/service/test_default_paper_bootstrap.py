"""Default PAPER consumer boundaries; DATA selection is not financial approval.

The retained-readiness case uses an actual unstarted public Source/Hub/HTTP and
actual Store. It does not claim a completed default startup or promote test ports.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from contextlib import contextmanager, nullcontext
from typing import TYPE_CHECKING

import pytest

from tests.conftest import PROJECT_ROOT
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.domain.market_support import make_record
from tests.unit.marketdata.support import listing_of, run_async
from tests.unit.scaffold.test_hypothesis import run_bounded
from tests.unit.service.test_native_paper_contract_prices import (
    _transport_diagnostics,
    _TransportWatch,
)
from tests.unit.service.test_native_paper_financial_source import (
    actual_core,
    actual_unstarted_public_source,
    core_census,
)
from tests.unit.service.test_paper_profiles import _core
from trader.adapters.base.transport import (
    HttpTransport,
    Scrubber,
    StreamSettings,
    TransportKind,
    TransportSettings,
    create_stream_transport,
    create_transport,
)
from trader.adapters.base.transport.httpx2_transport import _original_paper_funding_transport_state
from trader.admin.ctl.clock_service import BinanceClockBundle, BinanceNativeClockParts
from trader.admin.ctl.market_real_wiring import AsyncioWaiter, BinanceMarketWiring
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.marketdata.session import MarketHub
from trader.sys.service import execution_bootstrap as bootstrap_module
from trader.sys.service.execution_bootstrap import (
    ProductionExecutionBootstrap,
    _paper_keys,
)
from trader.sys.service.paper_service import NativePaperService
from trader.sys.service.runtime_inputs import (
    RuntimeInputsPendingError,
    RuntimeInputsUnavailableError,
)
from trader_domain.clock import ManualClock, SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import Listing
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from collections.abc import Iterator
    from contextlib import AbstractAsyncContextManager, AbstractContextManager
    from pathlib import Path
    from types import CodeType

    from tests.unit.binance_read.rig import LoopbackRig
    from trader.adapters.binance.settings import BinanceReadSettings
    from trader.admin.ctl.market_wiring import MarketRuntime
    from trader.store.runtime import ExecutionStoreRuntime
    from trader_domain.clock import Clock
    from trader_domain.risk_inputs import InstrumentRiskListing
    from trader_domain.stream_seam import StreamTransport


@contextmanager
def _readiness_entries() -> Iterator[tuple[asyncio.Event, list[CodeType]]]:
    entered = asyncio.Event()
    calls: list[CodeType] = []
    code = MarketHub.wait_until_ready.__code__
    monitor = sys.monitoring
    previous = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, value in enumerate(previous) if value is None)

    def started(actual: CodeType, _offset: int) -> None:
        assert actual is code
        calls.append(actual)
        entered.set()

    monitor.use_tool_id(tool, "default-paper-original-readiness")
    monitor.register_callback(tool, monitor.events.PY_START, started)
    monitor.set_local_events(tool, code, monitor.events.PY_START)
    try:
        yield entered, calls
    finally:
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == previous


def _retain_actual_unstarted_graph(
    owner: ProductionExecutionBootstrap, source: BinanceMarketSource
) -> None:
    bundle, hub = source._bundle, source._hub
    assert type(bundle) is BinanceClockBundle
    assert type(hub) is MarketHub
    parts = BinanceNativeClockParts(
        settings=bundle._settings,
        transport=bundle._transport,
        clock=owner._clock,
        budgets=bundle._budgets,
    )
    owner._public = BinanceMarketWiring.production(owner._settings)
    owner._hub = hub
    owner._paper_public_bundle = bundle
    owner._paper_public_source = source
    owner._paper_public_parts = parts
    owner._paper_budgets = bundle._budgets
    owner._paper_waiter = AsyncioWaiter(owner._clock)


async def _join_startup_witness_task[T](
    task: asyncio.Task[T],
    failures: list[BaseException],
    *,
    cancelled_expected: bool = False,
) -> None:
    while not task.done():
        try:
            # wait() observes the original Task without propagating caller cancellation to it.
            await asyncio.wait((task,))
        except asyncio.CancelledError as error:
            failures.append(error)  # Always external cancellation of this cleanup caller.
    if task.cancelled():
        try:
            task.result()  # Retrieve the Task's own cancellation separately from our caller's.
        except asyncio.CancelledError as error:
            if not cancelled_expected:
                failures.append(error)
    else:
        outcome = task.exception()
        if outcome is not None:
            failures.append(outcome)


async def _retire_startup_witness[T](
    owner: ProductionExecutionBootstrap,
    *,
    observer: asyncio.Task[T] | None,
    closing: asyncio.Task[None] | None,
    primary: BaseException | None,
    observer_cancelled_expected: bool = False,
) -> None:
    failures: list[BaseException] = []
    if observer is not None:
        cancelled_here = not observer.done()
        if cancelled_here:
            observer.cancel()
        await _join_startup_witness_task(
            observer,
            failures,
            cancelled_expected=cancelled_here or observer_cancelled_expected,
        )
    if closing is not None:
        await _join_startup_witness_task(closing, failures)
    retirement = asyncio.create_task(owner.reap())
    await _join_startup_witness_task(retirement, failures)
    reaping = owner._reaping
    if reaping is not None:
        await _join_startup_witness_task(reaping, failures)  # Same physical owner, even on abort.
    retained: list[BaseException] = [] if primary is None else [primary]
    for error in failures:
        if all(error is not previous for previous in retained):
            retained.append(error)
    if len(retained) > (0 if primary is None else 1):
        raise BaseExceptionGroup("Startup witness or independent retirement failed", retained)


def _assert_paper_never_admitted(
    owner: ProductionExecutionBootstrap, store: ExecutionStoreRuntime
) -> None:
    assert owner._paper_service is None
    assert owner._paper_ready_runtime is None
    assert owner.inputs is None
    assert vars(store)["_paper"] is None


def test_key_selection_keeps_every_supported_listed_contract_not_reference_or_watch_limit() -> None:
    records = tuple(
        make_record(
            symbol=f"COIN{number}USDT", pair=f"COIN{number}USDT", base_asset=f"COIN{number}"
        )
        for number in range(80)
    )
    excluded = (
        make_record(symbol="HALTEDUSDT", pair="HALTEDUSDT", status_raw="BREAK"),
        make_record(symbol="QUOTEUSDC", pair="QUOTEUSDC", quote_asset="USDC", margin_asset="USDC"),
        make_record(symbol="FUTUREUSDT", pair="FUTUREUSDT", contract_type_raw="CURRENT_QUARTER"),
    )
    listing = listing_of(*records, *excluded)
    assert _paper_keys(listing) == tuple(
        InstrumentKey(ContractVenue.USD_M, record.symbol) for record in records
    )
    assert len(_paper_keys(listing)) == 80
    assert all("BTC" not in key.symbol for key in _paper_keys(listing))


@pytest.mark.parametrize("damage", ["absent_supported", "foreign_venue"])
def test_unsupported_universe_refuses_without_selecting_a_reference_fallback(damage: str) -> None:
    if damage == "foreign_venue":
        listing = Listing(venue=ContractVenue.COIN_M, records=(), fetched_utc_ns=1)
        expected = "PAPER_CURRENT_USDM_LISTING_REQUIRED"
    else:
        listing = listing_of(make_record(status_raw="BREAK"))
        expected = "PAPER_SUPPORTED_FUNDED_UNIVERSE_REQUIRED"
    with pytest.raises(RuntimeInputsUnavailableError, match="^" + expected + "$"):
        _paper_keys(listing)


def test_actual_default_owner_missing_public_graph_creates_no_paper_or_live_inputs(
    tmp_path: Path,
) -> None:
    clock = SystemClock()
    with actual_core(tmp_path, clock) as (settings, store, writer):
        before = core_census(writer)
        owner = ProductionExecutionBootstrap(settings, store)

        async def scenario() -> None:
            try:
                with pytest.raises(
                    RuntimeInputsUnavailableError, match=r"^PAPER_PUBLIC_STARTUP_OWNER_REQUIRED$"
                ):
                    await owner.start_paper()
                assert owner.inputs is None
                assert owner._paper_startup is None
                assert owner._paper_service is None
                assert vars(store)["_paper"] is None
            finally:
                await owner.reap()
            assert owner.workers_retired

        run_async(scenario())
        assert core_census(writer) == before


def test_cancelled_public_observer_keeps_same_original_readiness_until_physical_retirement(
    tmp_path: Path,
) -> None:
    """Actual owner/Hub wait, not a fake readiness result or a financial grant."""
    clock = SystemClock()
    with actual_core(tmp_path, clock) as (settings, store, writer):
        before = core_census(writer)
        owner = ProductionExecutionBootstrap(settings, store)

        async def scenario() -> None:
            async with actual_unstarted_public_source(clock) as source:
                _retain_actual_unstarted_graph(owner, source)
                bundle = source._bundle
                with _readiness_entries() as (entered, calls):
                    observer = None
                    closing = None
                    try:
                        observer = asyncio.create_task(owner.start_paper())
                        await entered.wait()
                        retained = owner._paper_startup
                        assert retained is not None
                        passive = owner._paper_passive_wait
                        assert passive is not None
                        observer.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await observer
                        assert owner._paper_startup is retained
                        assert not retained.done()
                        assert owner._paper_service is None
                        assert owner.inputs is None
                        assert vars(store)["_paper"] is None
                        closing = asyncio.create_task(owner.reap())
                        await asyncio.sleep(0)  # One scheduler turn, not a poll/deadline extension.
                        assert not closing.done()
                        before_retired = owner.workers_retired
                        assert before_retired is False
                        assert _original_paper_funding_transport_state(bundle._transport) == (
                            clock,
                            False,
                        )
                        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                            await closing
                        assert owner.workers_retired
                        assert owner._paper_passive_wait is None
                        assert passive.done()
                        assert passive.cancelled()
                        assert owner._paper_startup is retained
                        assert retained.done()
                        assert retained.result() is None
                        assert _original_paper_funding_transport_state(bundle._transport) == (
                            clock,
                            False,
                        )  # Borrowed graph stays with its owner.
                        assert len(calls) == 1
                    finally:
                        await _retire_startup_witness(
                            owner,
                            observer=observer,
                            closing=closing,
                            primary=sys.exception(),
                            observer_cancelled_expected=True,
                        )

        run_async(scenario())
        assert core_census(writer) == before


def test_completed_one_shot_public_failure_keeps_same_cause_without_wait_or_ready(
    tmp_path: Path,
) -> None:
    clock = SystemClock()
    with actual_core(tmp_path, clock) as (settings, store, writer):
        before = core_census(writer)
        owner = ProductionExecutionBootstrap(settings, store)

        async def scenario() -> None:
            async with actual_unstarted_public_source(clock) as source:
                _retain_actual_unstarted_graph(owner, source)
                original = RuntimeInputsPendingError("DECLARED_PUBLIC_DATA_UNAVAILABLE")

                async def unavailable() -> InstrumentRiskListing:
                    raise original

                try:
                    public_read = asyncio.create_task(unavailable())
                    owner._paper_public_read = public_read
                    with pytest.raises(RuntimeInputsPendingError) as failed:
                        await public_read
                    assert failed.value is original
                    with _readiness_entries() as (_entered, calls):
                        first = None
                        retained = None
                        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                            for _ in range(2):
                                with pytest.raises(RuntimeInputsPendingError) as refused:
                                    await owner.start_paper()
                                assert refused.value.args == ("PAPER_PUBLIC_RISK_READ_UNAVAILABLE",)
                                assert refused.value.__cause__ is original
                                if first is None:
                                    first = refused.value
                                    retained = owner._paper_startup
                                else:
                                    assert refused.value is first
                                    assert owner._paper_startup is retained
                        assert calls == []
                        assert owner._paper_public_read is public_read
                        assert not public_read.cancelled()
                        assert public_read.exception() is original
                        _assert_paper_never_admitted(owner, store)
                finally:
                    await _retire_startup_witness(
                        owner, observer=None, closing=None, primary=sys.exception()
                    )
                assert owner.workers_retired

        run_async(scenario())
        assert core_census(writer) == before


def test_tool_book_stop_retires_passive_startup_but_retains_pending_public_read(
    tmp_path: Path,
) -> None:
    clock = SystemClock()
    with actual_core(tmp_path, clock) as (settings, store, writer):
        before = core_census(writer)
        owner = ProductionExecutionBootstrap(settings, store)

        async def scenario() -> None:
            async with actual_unstarted_public_source(clock) as source:
                _retain_actual_unstarted_graph(owner, source)
                release = asyncio.Event()
                original = RuntimeInputsPendingError("DECLARED_PUBLIC_READ_UNAVAILABLE")

                async def pending_read() -> InstrumentRiskListing:
                    await release.wait()
                    raise original

                public_read = asyncio.create_task(pending_read())
                owner._paper_public_read = public_read
                observer = None
                closing = None
                try:
                    with _readiness_entries() as (entered, calls):
                        observer = asyncio.create_task(owner.start_paper())
                        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                            await entered.wait()
                            retained, passive = owner._paper_startup, owner._paper_passive_wait
                            assert retained is not None
                            assert passive is not None
                            assert not public_read.done()
                            closing = asyncio.create_task(owner.quiesce_tool_books())
                            assert await asyncio.shield(retained) is None
                            assert await observer is None
                            assert owner._paper_startup is retained
                            assert owner._paper_passive_wait is None
                            assert passive.done()
                            assert passive.cancelled()
                            assert not owner.closed_now()  # Book-only stop, not a global revoke.
                            assert not public_read.done()
                            assert not public_read.cancelled()
                            # The actual retained read still borrows the graph.
                            assert not closing.done()
                            _assert_paper_never_admitted(owner, store)
                            release.set()
                            await closing
                        assert len(calls) == 1
                        assert public_read.done()
                        assert not public_read.cancelled()
                        assert public_read.exception() is original
                finally:
                    release.set()
                    await _retire_startup_witness(
                        owner, observer=observer, closing=closing, primary=sys.exception()
                    )
                assert owner.workers_retired

        run_async(scenario())
        assert core_census(writer) == before


@contextmanager
def _expire_before_passive_child(
    owner: ProductionExecutionBootstrap, clock: ManualClock
) -> Iterator[tuple[list[int], list[CodeType]]]:
    loop = asyncio.get_running_loop()
    monitor = sys.monitoring
    previous = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, value in enumerate(previous) if value is None)
    admission = ProductionExecutionBootstrap._await_paper_passive.__code__
    readiness = MarketHub.wait_until_ready.__code__
    advanced: list[int] = []
    calls: list[CodeType] = []

    def advance_before_child() -> None:
        deadline = owner._paper_deadline
        assert deadline is not None
        clock.advance_ns(deadline - clock.monotonic_ns() + 1)
        advanced.append(clock.monotonic_ns())

    def started(code: CodeType, _offset: int) -> None:
        if code is admission and not advanced:
            # Queued before consume() is created: the child starts after original expiry.
            loop.call_soon(advance_before_child)
        elif code is readiness:
            calls.append(code)
            raise AssertionError("readiness admitted after original startup deadline")

    monitor.use_tool_id(tool, "paper-passive-original-deadline")
    try:
        monitor.register_callback(tool, monitor.events.PY_START, started)
        monitor.set_local_events(tool, admission, monitor.events.PY_START)
        monitor.set_local_events(tool, readiness, monitor.events.PY_START)
        yield advanced, calls
    finally:
        monitor.set_local_events(tool, admission, 0)
        monitor.set_local_events(tool, readiness, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == previous


def test_passive_child_accepts_declared_future_without_replacing_its_outcome(
    tmp_path: Path,
) -> None:
    clock = SystemClock()
    with actual_core(tmp_path, clock) as (settings, store, writer):
        before = core_census(writer)
        owner = ProductionExecutionBootstrap(settings, store)

        async def scenario() -> None:
            loop = asyncio.get_running_loop()
            token = object()
            future: asyncio.Future[object] = loop.create_future()
            future.set_result(token)  # Awaitable is deliberately not a Coroutine.
            try:
                observed = await owner._await_paper_passive(
                    clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                    lambda _within: future,
                )
                assert observed is token
                assert not future.cancelled()
                assert owner._paper_passive_wait is None
                _assert_paper_never_admitted(owner, store)
            finally:
                await _retire_startup_witness(
                    owner, observer=None, closing=None, primary=sys.exception()
                )
            assert owner.workers_retired

        run_async(scenario())
        assert core_census(writer) == before


def test_passive_child_admission_keeps_original_deadline_across_scheduling(
    tmp_path: Path,
) -> None:
    """ManualClock controls this negative schedule, not a native financial proof."""
    clock = ManualClock(1_800_000_000_000_000_000)
    with _core(tmp_path, clock) as (settings, store):
        writer = store.startup_call(lambda actual, _writer: actual)
        before = core_census(writer)
        owner = ProductionExecutionBootstrap(settings, store)

        async def scenario() -> None:
            async with BinanceMarketWiring.production().runtime(clock) as market:
                source = market.hub._store._source_operations._sink
                assert type(source) is BinanceMarketSource
                _retain_actual_unstarted_graph(owner, source)
                observer = None
                try:
                    with _expire_before_passive_child(owner, clock) as (advanced, calls):
                        observer = asyncio.create_task(owner.start_paper())
                        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                            assert await observer is None
                        deadline = owner._paper_deadline
                        assert deadline is not None
                        assert advanced == [deadline + 1]
                        assert calls == []
                        assert owner._paper_startup is not None
                        assert owner._paper_startup.done()
                        assert owner._paper_startup.result() is None
                        assert owner._paper_deadline == deadline
                        assert owner._paper_passive_wait is None
                        _assert_paper_never_admitted(owner, store)
                        assert not owner.closed_now()
                finally:
                    await _retire_startup_witness(
                        owner, observer=observer, closing=None, primary=sys.exception()
                    )
                assert owner.workers_retired

        run_async(scenario())
        assert core_census(writer) == before


@contextmanager
def _declared_peer_inputs(
    owner: ProductionExecutionBootstrap,
    rig: LoopbackRig,
    streams: peer.LoopbackStreams,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[None]:
    """Change only external origins/plaintext DATA; use both original factories."""
    original_http = create_transport
    original_stream = create_stream_transport
    original_read_settings = type(owner._read).transport_settings
    read = owner._read
    data = {name: getattr(read, name) for name in type(read).model_fields}
    data.update(
        futures_origin=rig.futures.origin,
        spot_origin=None,
        coin_m_origin=rig.coin_m.origin,
    )
    owner._read = type(read).model_validate(data, strict=True)
    owner._public = BinanceMarketWiring(
        owner._config,
        owner._read,
        stream_origins=streams.origins,
        allow_plaintext_loopback=True,
    )

    def http(
        kind: TransportKind,
        settings: TransportSettings,
        clock: Clock,
        scrubber: Scrubber | None = None,
    ) -> HttpTransport:
        raw = {name: getattr(settings, name) for name in type(settings).model_fields}
        raw["allow_plaintext_loopback"] = True
        return original_http(
            kind, TransportSettings.model_validate(raw, strict=True), clock, scrubber
        )

    def stream(
        settings: StreamSettings,
        clock: Clock,
        scrubber: Scrubber | None = None,
    ) -> StreamTransport:
        raw = {name: getattr(settings, name) for name in type(settings).model_fields}
        raw["allow_plaintext_loopback"] = True
        return original_stream(StreamSettings.model_validate(raw, strict=True), clock, scrubber)

    def read_transport_settings(
        actual: BinanceReadSettings,
        *,
        trust_anchor_file: Path | None = None,
        allow_plaintext_loopback: bool = False,
    ) -> TransportSettings:
        assert actual is owner._read
        assert type(allow_plaintext_loopback) is bool
        return original_read_settings(
            actual, trust_anchor_file=trust_anchor_file, allow_plaintext_loopback=True
        )

    def declared_stream_settings(
        *,
        allowed_origins: frozenset[str],
        allow_plaintext_loopback: bool,
        compression: bool,
    ) -> StreamSettings:
        assert allowed_origins == frozenset(streams.origins.values())
        assert allow_plaintext_loopback is False
        return StreamSettings(
            allowed_origins=allowed_origins,
            allow_plaintext_loopback=True,
            compression=compression,
        )

    with monkeypatch.context() as patch:
        patch.setattr(bootstrap_module, "create_transport", http)
        patch.setattr(type(owner._read), "transport_settings", read_transport_settings)
        patch.setattr(bootstrap_module, "StreamSettings", declared_stream_settings)
        patch.setattr(bootstrap_module, "create_stream_transport", stream)
        patch.setattr(bootstrap_module, "PRODUCTION_STREAM_ORIGINS", streams.origins)
        yield


@contextmanager
def _first_actual_service_start() -> Iterator[list[str]]:
    """Observe original ctor; stop only original start before financial work."""
    calls: list[str] = []
    constructor, start = NativePaperService.__init__.__code__, NativePaperService.start.__code__
    monitor = sys.monitoring
    previous = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, value in enumerate(previous) if value is None)

    def entered(code: CodeType, _offset: int) -> None:
        assert code in (constructor, start)
        calls.append(code.co_name)
        if code is start:
            raise asyncio.CancelledError

    monitor.use_tool_id(tool, "default-paper-first-original-service")
    monitor.register_callback(tool, monitor.events.PY_START, entered)
    for code in (constructor, start):
        monitor.set_local_events(tool, code, monitor.events.PY_START)
    try:
        yield calls
    finally:
        for code in (constructor, start):
            monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == previous


def _retirement_observation(owner: ProductionExecutionBootstrap) -> dict[str, object]:
    """Failure-only metadata from retained original Tasks; no financial/root payload."""
    result: dict[str, object] = {}
    for name, task in (
        ("paper_close", owner._paper_close),
        ("paper_startup", owner._paper_startup),
        ("paper_public_read", owner._paper_public_read),
        ("reaping", owner._reaping),
    ):
        if task is None:
            result[name] = "ABSENT"
        elif not task.done():
            result[name] = "PENDING"
        elif task.cancelled():
            result[name] = "CANCELLED"
        else:
            failure = task.exception()
            result[name] = "SUCCEEDED" if failure is None else type(failure).__name__
    result.update(
        service_original=type(owner._paper_service) is NativePaperService,
        read_release_ready=owner._read_opener.release_ready,
        stream_release_ready=owner._stream_opener.release_ready,
        profile_release_ready=owner._profile.release_ready,
        workers_retired=owner.workers_retired,
        disposal_ready=owner.disposal_ready,
    )
    return result


@contextmanager
def _cancel_reaper_after_original_close(
    owner: ProductionExecutionBootstrap,
) -> Iterator[list[bool]]:
    """Cancel only the retained reaper after its actual Service.close returns."""
    fired: list[bool] = []
    code = NativePaperService.close.__code__
    monitor = sys.monitoring
    previous = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, value in enumerate(previous) if value is None)

    def returned(actual: CodeType, _offset: int, _result: object) -> None:
        assert actual is code
        if asyncio.current_task() is owner._paper_close and not fired:
            reaping = owner._reaping
            assert reaping is not None
            assert not reaping.done()
            fired.append(True)
            asyncio.get_running_loop().call_soon(reaping.cancel)

    monitor.use_tool_id(tool, "default-paper-physical-reaper-cancellation")
    monitor.register_callback(tool, monitor.events.PY_RETURN, returned)
    monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
    try:
        yield fired
    finally:
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == previous


async def _retire_failed_test_graph(owner: ProductionExecutionBootstrap) -> None:
    """Teardown after the negative witness, without resetting its canceled Task."""
    assert owner._paper_close is not None
    assert owner._paper_close.done()
    assert not owner._paper_close.cancelled()
    assert owner._paper_close.exception() is None
    assert owner._paper_startup is not None
    assert owner._paper_startup.cancelled()
    assert owner._paper_public_read is not None
    assert owner._paper_public_read.done()
    assert not owner._paper_public_read.cancelled()
    assert owner._paper_public_read.exception() is None
    await owner.quiesce_reconciliation()
    await owner._guard_facts.close()
    await owner.streams.reap()
    for registry in owner._registries.values():
        await registry.close()
    for channel in (
        owner._stream_opener,
        owner._read_opener,
        owner._status_opener,
        owner._charter_opener,
        owner._ceilings_opener,
    ):
        await channel.close()
    await owner._profile.close()
    for job in (owner._inputs_job, owner._restore, owner._preflight_job):
        if job is not None:
            await job.reap()
    assert owner.workers_retired
    hub, streams, http = owner._hub, owner._streams, owner._http
    assert hub is not None
    assert streams is not None
    assert http is not None
    await hub.stop()
    await streams.aclose()
    await http.aclose()
    assert owner._reaping is not None
    assert owner._reaping.cancelled()
    assert not owner.disposal_ready


async def _observe_original_runtime_exit(
    owner: ProductionExecutionBootstrap,
    context: AbstractAsyncContextManager[MarketRuntime],
    clock: Clock,
    cancel_reaper: bool,
) -> None:
    try:
        signal: AbstractContextManager[list[bool]] = (
            _cancel_reaper_after_original_close(owner) if cancel_reaper else nullcontext([])
        )
        with signal as fired:
            if cancel_reaper:
                with pytest.raises(asyncio.CancelledError):
                    await context.__aexit__(None, None, None)
                assert fired == [True]
                assert not owner.workers_retired
                assert not owner._read_opener.release_ready
                assert not owner._stream_opener.release_ready
                assert not owner._profile.release_ready
                assert owner._http is not None
                assert _original_paper_funding_transport_state(owner._http) == (clock, False)
            else:
                with pytest.raises(BaseExceptionGroup) as failure:
                    await context.__aexit__(None, None, None)
                assert failure.value.subgroup(asyncio.CancelledError)
    except BaseException as error:
        raise AssertionError(
            "DEFAULT_PAPER_RETIREMENT_OBSERVATION "
            + json.dumps(_retirement_observation(owner), sort_keys=True)
        ) from error
    finally:
        if cancel_reaper:
            await _retire_failed_test_graph(owner)


@pytest.mark.parametrize("cancel_reaper", [False, True], ids=["startup_cancel", "reaper_cancel"])
def test_actual_default_runtime_reaches_one_original_paper_constructor_without_live_root(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    cancel_reaper: bool,
) -> None:
    """Actual default runtime/HTTP/Hub initialization, explicitly BEFORE GR1/ENTRY."""
    with loopback_rig() as rig, peer.LoopbackStreams() as streams:
        assert type(rig.clock) is SystemClock
        peer.serve_rest(rig)
        with actual_core(tmp_path, rig.clock) as (settings, store, writer):
            before = core_census(writer)
            owner = ProductionExecutionBootstrap(settings, store)

            async def scenario() -> None:
                context = owner.runtime(rig.clock)
                with _declared_peer_inputs(owner, rig, streams, monkeypatch):
                    cut_seen = False
                    try:
                        public = await context.__aenter__()
                        assert owner._native_bundle is None
                        assert owner.inputs is None
                        assert owner._paper_public_source is not None
                        assert owner._paper_public_parts is not None
                        assert owner._paper_budgets is not None
                        assert owner._paper_public_read is not None
                        assert owner._paper_public_read.done()
                        assert owner._paper_public_read.exception() is None
                        await public.hub.start()
                        with (
                            _first_actual_service_start() as calls,
                            pytest.raises(asyncio.CancelledError),
                        ):
                            await owner.start_paper()
                        cut_seen = calls == ["__init__", "start"]
                        assert calls == ["__init__", "start"]
                        actual = owner._paper_service
                        assert type(actual) is NativePaperService
                        listing = public.hub.listing(ContractVenue.USD_M)
                        assert listing is not None
                        assert actual._inputs.keys == _paper_keys(listing)
                        assert actual.runtime is None
                        assert vars(store)["_paper"] is None
                    finally:
                        # The deliberate original-start cancellation remains an
                        # actual retirement failure, never a false READY result.
                        if cut_seen:
                            await _observe_original_runtime_exit(
                                owner, context, rig.clock, cancel_reaper
                            )
                        else:
                            await context.__aexit__(None, None, None)
                    assert owner.workers_retired
                    assert owner.disposal_ready is (not cancel_reaper)

            if cancel_reaper:
                with _transport_diagnostics(watch := _TransportWatch()):
                    run_async(scenario())
                sys.stdout.write(
                    "DEFAULT_REAPER_TRANSPORT_DIAG "
                    + json.dumps(watch.report, sort_keys=True)
                    + "\n"
                )
            else:
                run_async(scenario())
            assert core_census(writer) == before


_COLD_HUB_READS = r"""
import asyncio
from pathlib import Path
import sys
sys.path[:0]=[sys.argv[1],str(Path(sys.argv[1])/'src')]
from tests.unit.service.test_native_paper_financial_source import (
    actual_core,actual_unstarted_public_source)
from trader.sys.service.execution_bootstrap import (
    ProductionExecutionBootstrap)
from trader.marketdata.session import _require_native_paper_hub_reads
from trader_domain.clock import SystemClock
from trader_domain.contract_family import ContractVenue
clock=SystemClock()
with actual_core(Path(sys.argv[2]),clock) as (settings,store,writer):
    async def healthy():
        async with actual_unstarted_public_source(clock) as source:
            actual=ProductionExecutionBootstrap(settings,store)
            try:
                hub=source._hub
                reads=_require_native_paper_hub_reads(hub)
                assert reads.tracker is hub._tracker and reads.clock is clock
                assert reads.listing(hub,ContractVenue.USD_M) is None
                assert actual.inputs is None and actual._paper_service is None
                assert vars(store)['_paper'] is None
            finally:
                await actual.reap()
    asyncio.run(healthy())
"""


def test_actual_hub_reads_serve_the_paper_startup_from_a_cold_interpreter(
    tmp_path: Path,
) -> None:
    result = run_bounded(
        [
            sys.executable,
            "-I",
            "-X",
            "utf8",
            "-W",
            "error",
            "-c",
            _COLD_HUB_READS,
            str(PROJECT_ROOT),
            str(tmp_path / "hub-reads"),
        ],
        cwd=PROJECT_ROOT,
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
