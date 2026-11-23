"""A fresh actual Core/public graph, never an already opened PAPER fixture.

The external HTTP/WS peer supplies DATA. Only the real Store, original loader,
Runtime, clock, S9 and activation may build the native owner. These functional
waits do not qualify the product's default performance or ENTRY composition.
"""

from __future__ import annotations

# The tests inspect their actual owners, not a structural substitute.
import asyncio
import gc
import json
import sys
import threading
import weakref
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.marketdata.support import run_async
from tests.unit.service import test_native_paper_inputs as input_cases
from tests.unit.service import test_native_paper_operating_recovery as operating_cases
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service.test_native_paper_financial_source import (
    actual_core,
    actual_unstarted_public_source,
    core_census,
)
from tests.unit.service.test_native_paper_fresh_bootstrap import (
    _note_original_funding_pair_failure,
)
from tests.unit.service.test_native_paper_initial_state import (
    initial_inputs,
    observe_original_setup_failure,
    physical_census,
)
from trader.adapters.base.transport.httpx2_transport import (
    _original_paper_funding_transport_state,
)
from trader.adapters.binance.adapter import default_budgets
from trader.admin.ctl.clock_service import BinanceNativeClockParts
from trader.admin.ctl.market_real_wiring import BinanceMarketWiring, production_market_config
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.admin.ctl.paper_clock_binding import native_paper_market_bundle_values
from trader.config.keys import DATA_MAX_AGE_MARK_MS
from trader.marketdata.session import MarketHub
from trader.risk.native_paper import (
    NativeMarketQuotes,
    NativePaperRiskRepository,
    encode_paper_root,
)
from trader.risk.paper_config import NativePaperConfigurationOwner, PaperConfigurationUnavailable
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.repos.paper import PaperRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import paper_financial_source, paper_service
from trader.sys.service.paper_clock import NativePaperClockBundle
from trader.sys.service.paper_funding import NativePaperFunding, PaperFundingUnavailableError
from trader.sys.service.paper_inputs import NativePaperInputs
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader.sys.service.paper_service import (
    NativePaperService,
    NativePaperServiceUnavailableError,
)
from trader_domain.clock import NS_PER_MS, NS_PER_S, SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.paper_config import PaperConfigAvailability
from trader_domain.paper_financial import encode_financial
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_state import StateStatus
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator
    from pathlib import Path
    from types import CodeType

    from tests.unit.service.test_native_paper_initial_state import InitialInputs


BTC = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
FUNCTIONAL_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
_SERVICE_HOLDER_DONOR: list[object] = []
_BIRTH_RETURN_CALLS: list[bool] = []

__all__ = ["initial_inputs"]


def _parts(source: BinanceMarketSource) -> BinanceNativeClockParts:
    bundle = source._bundle
    return BinanceNativeClockParts(
        settings=bundle._settings,
        transport=bundle._transport,
        clock=bundle._clock,
        budgets=bundle._budgets,
    )


@asynccontextmanager
async def _public(
    rig: object, streams: peer.LoopbackStreams, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[BinanceMarketSource, BinanceNativeClockParts, BinanceMarketWiring]]:
    """Real unsigned owners; the only changed callable is the external peer."""
    from tests.unit.binance_read.rig import LoopbackRig  # noqa: PLC0415

    assert type(rig) is LoopbackRig
    peer.serve_rest(rig)
    anchor = rig.clock.now_utc_ns() // NS_PER_MS - 60_000
    period = peer.HOUR_MS  # Explicit synthetic settlement period, not a product default.
    rig.futures.respond(
        "/fapi/v1/fundingRate",
        [
            {
                "symbol": BTC.symbol,
                "fundingTime": anchor - period,
                "fundingRate": "0.0003000",
                "rateType": "Regular",
            },
            {
                "symbol": BTC.symbol,
                "fundingTime": anchor,
                "fundingRate": "-0.0002500",
                "rateType": "Regular",
            },
        ],
    )
    original = peer.synthetic_frame

    def external_frame(name: str, now_ms: int, counter: int) -> str | None:
        raw = original(name, now_ms, counter)
        if raw is None or name != "!markPrice@arr@1s":
            return raw
        document = json.loads(raw)
        for mark in document["data"]:
            mark["T"], mark["r"] = anchor + period, "0.00010000"
        return json.dumps(document)

    with monkeypatch.context() as patch:
        patch.setattr(peer, "synthetic_frame", external_frame)
        wiring = BinanceMarketWiring(
            production_market_config(),
            rig.settings(),
            stream_origins=streams.origins,
            allow_plaintext_loopback=True,
        )
        async with wiring.runtime(rig.clock) as public:
            source = public.hub._store._source_operations._sink
            assert type(source) is BinanceMarketSource
            assert (await source._bundle.service.calibrate_adapter()).usable_for_signing
            # Preserve the original strict risk-listing Root CAS.
            await source._bundle.market.fetch_instrument_risk(ContractVenue.USD_M)
            await public.hub.start()
            deadline = rig.clock.monotonic_ns() + FUNCTIONAL_NS
            while public.hub.listing(ContractVenue.USD_M) is None:
                assert rig.clock.monotonic_ns() < deadline, "original listing unavailable"
                await asyncio.sleep(0.02)
            watched = public.hub.watch((BTC.symbol,))
            assert BTC.symbol in (*watched.added, *watched.already)
            assert not watched.unknown
            assert not watched.not_trading
            assert not watched.over_limit
            await source._bundle.metered_rest.fetch_server_time()
            warm = NativePaperFunding(source, (BTC,))
            try:
                while True:
                    try:
                        await warm.refresh(BTC, deadline_ns=deadline, max_age_ns=3 * NS_PER_S)
                    except PaperFundingUnavailableError:
                        if rig.clock.monotonic_ns() >= deadline:
                            raise
                        await asyncio.sleep(0.02)
                    else:
                        break
                yield source, _parts(source), wiring
            finally:
                warm.close()


@dataclass
class _Calls:
    rows: list[tuple[str, int]] = field(default_factory=list)
    loaded: threading.Event = field(default_factory=threading.Event)

    def enter(self, code: CodeType, _offset: int) -> None:
        self.rows.append((code.co_name, threading.get_ident()))
        if code is paper_financial_source.load_native_flat_financial_source.__code__:
            self.loaded.set()
        assert len(self.rows) <= 16, "unexpected lifecycle constructor repetitions"


@contextmanager
def _original_starts(calls: _Calls, *, closing: bool = False) -> Iterator[None]:
    codes = (
        (
            paper_financial_source.NativePaperFinancialSource.quiesce_economic.__code__,
            MarketHub.stop.__code__,
            NativePaperClockBundle.quiesce.__code__,
            NativePaperRuntime.close.__code__,
        )
        if closing
        else (
            ExecutionStoreRuntime.open_paper.__code__,
            paper_financial_source.load_native_flat_financial_source.__code__,
            NativePaperRuntime.__init__.__code__,
        )
    )
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, owner in enumerate(before) if owner is None)
    monitor.use_tool_id(tool, "paper-service-original-starts")
    monitor.register_callback(tool, monitor.events.PY_START, calls.enter)
    for code in codes:
        monitor.set_local_events(tool, code, monitor.events.PY_START)
    try:
        yield
    finally:
        for code in codes:
            monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == before


@contextmanager
def _quote_construction_returns() -> Iterator[list[tuple[CodeType, object]]]:
    getter = paper_service._source_operation("_native_quote_operation")
    constructor = getter("_native_market_quotes")
    helper = vars(paper_service)["_service_quote_inputs"]
    _store, _parts, wiring = paper_service._providers()
    codes = (
        wiring.operations["native_source"].__code__,
        NativePaperRuntime.bind_native_protection.__code__,
        constructor.__code__,
        helper.__code__,
    )
    rows: list[tuple[CodeType, object]] = []
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, owner in enumerate(before) if owner is None)
    monitor.use_tool_id(tool, "original-paper-quote-construction")
    previous_global = monitor.get_events(tool)
    previous_local = tuple(monitor.get_local_events(tool, code) for code in codes)

    def returned(code: CodeType, _offset: int, value: object) -> None:
        rows.append((code, value))

    previous_callback = monitor.register_callback(tool, monitor.events.PY_RETURN, returned)
    try:
        for code in codes:
            monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
        yield rows
    finally:
        for code, events in zip(codes, previous_local, strict=True):
            monitor.set_local_events(tool, code, events)
        monitor.register_callback(tool, monitor.events.PY_RETURN, previous_callback)
        monitor.set_events(tool, previous_global)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == before


def _assert_quote_construction_returns(
    rows: list[tuple[CodeType, object]],
    service: NativePaperService,
    runtime: NativePaperRuntime,
    repository: NativePaperRiskRepository,
) -> None:
    getter = paper_service._source_operation("_native_quote_operation")
    constructor = getter("_native_market_quotes")
    helper = vars(paper_service)["_service_quote_inputs"]
    _store, _parts, wiring = paper_service._providers()
    native_source = wiring.operations["native_source"].__code__
    # R22: the helper re-reads the staged market's native source before the
    # execution is built (paper_service _service_quote_inputs), and each
    # staged-inputs read re-checks it again (_staged_service_inputs).
    assert [code for code, _value in rows] == [
        native_source,
        NativePaperRuntime.bind_native_protection.__code__,
        constructor.__code__,
        native_source,
        helper.__code__,
        native_source,
        native_source,
    ]
    market = service.market_runtime
    assert market is not None
    assert rows[0][1] is market.native_source
    assert rows[2][1] is service.quote_inputs
    assert rows[3][1] is market.native_source
    assert rows[4][1] is runtime
    assert rows[5][1] is market.native_source
    assert rows[6][1] is market.native_source
    # Wrong runtime is rejected before another constructor; no nominated
    # adapter/expected metadata pair can make the helper return another owner.
    with pytest.raises(
        NativePaperServiceUnavailableError, match=r"^PAPER_SERVICE_ORIGINAL_RUNTIME_REQUIRED$"
    ):
        helper(service, repository, market.native_source, object())
    assert service.quote_inputs is rows[2][1]


def test_genuine_fresh_core_opens_paper_once_before_loader_and_returns_original_active_graph(  # noqa: PLR0915 -- One fresh Core/public/actual native startup, persisted GENESIS/S9/config and physical retirement lifecycle.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with loopback_rig() as rig, peer.LoopbackStreams() as streams:
        assert type(rig.clock) is SystemClock
        with actual_core(tmp_path, rig.clock) as (settings, store, core):
            before = core_census(core)
            home = settings.bootstrap.data_path()
            assert not (home / "paper.db").exists()
            assert vars(store)["_paper"] is None
            calls = _Calls()
            retirement = _Calls()

            async def scenario() -> None:  # noqa: PLR0915 -- Keep startup result and unconditional original retirement together.
                async with _public(rig, streams, monkeypatch) as (source, parts, wiring):
                    transport = source._bundle._transport
                    service = NativePaperService(
                        settings,
                        store,
                        public_source=source,
                        public_parts=parts,
                        wiring=wiring,
                        keys=(BTC,),
                    )
                    initial_runtime, initial_clock = service.runtime, service.clock_bundle
                    assert initial_runtime is None
                    assert initial_clock is None
                    assert vars(store)["_paper"] is None
                    try:
                        with (
                            _original_starts(calls),
                            _quote_construction_returns() as quote_returns,
                        ):
                            with (
                                _note_original_funding_pair_failure(),
                                observe_original_setup_failure(),
                            ):
                                runtime = await service.start()
                            assert type(runtime) is NativePaperRuntime
                            assert await service.start() is runtime
                        assert service.runtime is runtime
                        repository = runtime.require_started_repository()
                        assert type(repository) is NativePaperRiskRepository
                        paper = runtime._paper
                        assert type(paper) is PaperRepository
                        assert paper.owner is store._paper
                        history = await paper.native_flat_history()
                        assert len(history.latest) == 1
                        saved = history.latest[0]
                        assert saved is not None
                        assert saved.transition.operation == "GENESIS"
                        assert saved.revision == 1
                        snapshot = repository.read(RiskBook.PAPER)
                        assert snapshot is not None
                        assert all(
                            state.status is StateStatus.RESTORED for state in snapshot.states
                        )
                        current_read = await repository.capture_source_async(snapshot.stamp)
                        assert current_read.reservation_ledger == snapshot.ledger
                        configuration = repository.paper_configuration(RiskBook.PAPER)
                        assert type(configuration) is NativePaperConfigurationOwner
                        assert (
                            configuration.capture().availability is PaperConfigAvailability.ACTIVE
                        )
                        clock = service.clock_bundle
                        assert clock is not None
                        assert clock.repository is repository
                        values = native_paper_market_bundle_values(clock)
                        assert values["_clock"] is rig.clock
                        assert values["_transport"] is transport
                        market = service.market_runtime
                        assert market is not None
                        assert market.clock is rig.clock
                        quotes = service.quote_inputs
                        assert quotes is not None
                        assert type(quotes) is NativeMarketQuotes
                        assert quotes._source is market.native_source
                        assert quotes._hub is market.hub
                        assert quotes._repository is repository
                        assert quotes._clock is rig.clock
                        assert quotes._cache == {}
                        preview = service.preview_inputs
                        assert type(preview) is NativePaperInputs
                        assert preview.parts.runtime is runtime
                        assert preview.parts.quotes is quotes
                        assert preview.parts.market is market.native_source
                        assert preview.parts.settings is settings
                        assert preview.parts.clock is rig.clock
                        assert preview.parts.keys == (BTC,)
                        assert preview.risk._repository is repository
                        assert preview.risk._source is preview
                        assert preview.collector._repository is repository
                        assert service.preview_inputs is preview
                        _assert_quote_construction_returns(
                            quote_returns, service, runtime, repository
                        )
                        # DATA construction grants no market read, account or readiness.
                        assert quotes.quote(BTC) is None
                        assert quotes._cache == {}
                        # Consumer must perform its original listing/watch order.
                        assert not market.hub.running
                        census = await paper.owner.run(
                            lambda writer: (
                                AuditLog(writer, rig.clock).verify(),
                                writer.query("SELECT kind FROM event_outbox ORDER BY seq"),
                                writer.query("SELECT * FROM paper_order"),
                                writer.query("SELECT * FROM paper_fill"),
                            )
                        )
                        assert census[1].count(("PAPER_TRANSITION_V1",)) == 1
                        assert not census[2]
                        assert not census[3]
                    finally:
                        with _original_starts(retirement, closing=True):
                            await service.close()
                    assert runtime._job.physical_reaped
                    assert quotes._closed
                    assert preview._closed
                    assert preview._pending == {}
                    assert quotes._cache == {}
                    # Borrowed graph remains in its original owner's lifetime.
                    assert _original_paper_funding_transport_state(transport) == (rig.clock, False)
                    assert source._hub is not None
                    assert source._hub.running
                    with pytest.raises(
                        NativePaperServiceUnavailableError,
                        match=r"^PAPER_SERVICE_LIFETIME_CHANGED$",
                    ):
                        await service.start()

            run_async(scenario())
            assert [name for name, _thread in calls.rows] == ["open_paper", "load", "__init__"]
            assert calls.rows[0][1] != calls.rows[2][1]
            assert [name for name, _thread in retirement.rows] == [
                "quiesce_economic",
                "stop",
                "quiesce",
                "close",
            ]
            assert core_census(core) == before


@contextmanager
def _original_recovery_modes(calls: _Calls) -> Iterator[None]:
    codes = (
        paper_financial_source.NativePaperFinancialSource.restore_initial_state.__code__,
        paper_financial_source.NativePaperFinancialSource.restore_operating_state.__code__,
    )
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, owner in enumerate(before) if owner is None)
    monitor.use_tool_id(tool, "paper-service-original-recovery")
    monitor.register_callback(tool, monitor.events.PY_START, calls.enter)
    for code in codes:
        monitor.set_local_events(tool, code, monitor.events.PY_START)
    try:
        yield
    finally:
        for code in codes:
            monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == before


async def _completed_service_predecessor(
    inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> operating_cases._CompletedNotSent:
    async with (
        read_cases._active_case(inputs, monkeypatch) as active,
        actor_cases._controlled_manual_chain(
            active, inputs, observe_cost=False, bind_economic=True
        ) as chain,
    ):
        await operating_cases._complete_actual_not_sent(chain)
        case = active.case
        history = await case.paper.native_flat_history()
        saved = history.latest[0]
        assert saved is not None
        assert history.financial is not None
        census = await physical_census(case)
        root = case.owner._capture_root()
        return operating_cases._CompletedNotSent(
            saved,
            encode_financial(history.financial),
            encode_paper_root(root),
            case.owner.machine_snapshot(),
            root.books[RiskBook.PAPER].states,
            tuple(str(row[2]) for row in census[1]),
        )


@contextmanager
def _slow_risk_initialisation(seconds: float) -> Iterator[list[float]]:
    """FRESH-FACTS-AT-RESTORE-20261121 control: the original restart risk initialisation
    returns ``seconds`` later (longer than the funding age limit), measured by the actual
    restore. Nothing is replaced: at its return on the startup worker this waits on the loop,
    which stays free to receive the exchange's pushes."""
    code = PaperRepository.initialize_native_risk.__code__
    loop = asyncio.get_running_loop()
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(i) for i in range(6))
    tool = next(i for i in range(6) if before[i] is None)
    delays: list[float] = []

    def returned(actual: CodeType, _offset: int, _value: object) -> None:
        assert actual is code
        asyncio.run_coroutine_threadsafe(asyncio.sleep(seconds), loop).result()
        delays.append(seconds)

    monitor.use_tool_id(tool, "slow-restart-risk-initialisation")
    try:
        assert monitor.register_callback(tool, monitor.events.PY_RETURN, returned) is None
        monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
        yield delays
    finally:
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.free_tool_id(tool)
        assert PaperRepository.initialize_native_risk.__code__ is code
        assert tuple(monitor.get_tool(i) for i in range(6)) == before


def test_default_service_restores_actual_completed_not_sent_from_same_physical_database(  # noqa: PLR0915 -- One genuine original completion, physical Store reopen, default Service recovery and unconditional retirement.
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    completed = asyncio.run(_completed_service_predecessor(initial_inputs, monkeypatch))
    rig, streams, settings, old_store = initial_inputs
    old_store.close()
    store = ExecutionStoreRuntime(rig.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        store.open_writer(
            core_database_settings(
                settings.bootstrap.data_path(), busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
            ),
            wait_for_dead_holder=True,
        )
        assert vars(store)["_paper"] is None

        async def scenario() -> None:
            async with _public(rig, streams, monkeypatch) as (source, parts, wiring):
                service = NativePaperService(
                    settings,
                    store,
                    public_source=source,
                    public_parts=parts,
                    wiring=wiring,
                    keys=(BTC,),
                )
                calls = _Calls()
                try:
                    # Longer than the 4000 ms funding age limit (DATA_MAX_AGE_MARK_MS): the
                    # restore cut alone would be refused; the fresh restore cut is not.
                    limit_s = settings.get(DATA_MAX_AGE_MARK_MS) / 1000
                    with (
                        _original_recovery_modes(calls),
                        _slow_risk_initialisation(limit_s + 0.5) as delays,
                    ):
                        runtime = await service.start()
                    assert delays == [limit_s + 0.5]
                    assert type(runtime) is NativePaperRuntime
                    assert service.runtime is runtime
                    assert [name for name, _thread in calls.rows] == ["restore_operating_state"]
                    repository = runtime.require_started_repository()
                    paper = runtime._paper
                    assert type(paper) is PaperRepository
                    assert paper.owner is store._paper
                    history = await paper.native_flat_history()
                    assert history.latest == (completed.saved,)
                    assert history.financial is not None
                    assert encode_financial(history.financial) == completed.financial
                    machine = repository.machine_snapshot()
                    assert machine.orders == completed.machine.orders
                    assert machine.dispatches == completed.machine.dispatches
                    assert machine.dispatch_states == completed.machine.dispatch_states
                    assert machine.publication_id != completed.machine.publication_id
                    snapshot = repository.read(RiskBook.PAPER)
                    assert snapshot is not None
                    assert all(state.status is StateStatus.RESTORED for state in snapshot.states)
                    configuration = repository.paper_configuration(RiskBook.PAPER)
                    assert type(configuration) is NativePaperConfigurationOwner
                    # ACTIVE is supplied only to a task that read (measured DIAG-CONFIG-23b5b313-B:
                    # record installed, the restart's own task read it, this task had not): the
                    # production READ first, in this task, within its own horizon.
                    read = await repository.capture_source_async(
                        snapshot.stamp, deadline_ns=paper.owner.clock.monotonic_ns() + FUNCTIONAL_NS
                    )
                    assert read.risk_publication_id == repository.machine_snapshot().publication_id
                    assert configuration.capture().availability is PaperConfigAvailability.ACTIVE
                    event_ids = await paper.owner.run(
                        lambda writer: tuple(
                            row[0]
                            for row in writer.query(
                                "SELECT event_id FROM event_outbox ORDER BY seq"
                            )
                        )
                    )
                    assert event_ids[:-1] == completed.event_ids
                    assert len(event_ids) == len(completed.event_ids) + 1
                    financial = service._financial
                    assert type(financial) is paper_financial_source.NativePaperFinancialSource
                    assert not financial._origin.bound[0].operating_pending
                    assert not repository._works
                    assert not paper._native_commits
                    assert await service.start() is runtime
                finally:
                    await service.close()
                assert runtime._job.physical_reaped

        asyncio.run(scenario())
    finally:
        store.close()


def test_cancelled_observer_retains_actual_core_wait_and_close_joins_before_borrower_release(
    tmp_path: Path,
) -> None:
    clock = SystemClock()
    with actual_core(tmp_path, clock) as (settings, store, owner):
        entered, release = threading.Event(), threading.Event()

        def held(_writer: object) -> None:
            entered.set()
            assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

        async def scenario() -> None:
            async with actual_unstarted_public_source(clock) as source:
                wiring = BinanceMarketWiring.production()
                service = NativePaperService(
                    settings,
                    store,
                    public_source=source,
                    public_parts=_parts(source),
                    wiring=wiring,
                    keys=(BTC,),
                )
                blocker = asyncio.create_task(asyncio.to_thread(owner.call, held))
                observer = None
                closing = None
                calls = _Calls()
                try:
                    assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    with _original_starts(calls):
                        observer = asyncio.create_task(service.start())
                        assert await asyncio.to_thread(
                            calls.loaded.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                        )
                        observer.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await observer
                    closing = asyncio.create_task(service.close())
                    await asyncio.sleep(0)
                    assert not closing.done()
                    assert _original_paper_funding_transport_state(source._bundle._transport) == (
                        clock,
                        False,
                    )
                finally:
                    release.set()
                    await blocker
                    if observer is not None and not observer.done():
                        await observer
                    # The actual unstarted Source must refuse absent instrument DATA.
                    # Close preserves that failure after joining the retained work.
                    if closing is None:
                        closing = asyncio.create_task(service.close())
                    with pytest.raises(
                        PaperConfigurationUnavailable,
                        match=r"^PAPER_PROFILE_FUNDED_USDM_FILTERS_UNAVAILABLE$",
                    ):
                        await closing
                assert service._preparation.physical_reaped
                assert _original_paper_funding_transport_state(source._bundle._transport) == (
                    clock,
                    False,
                )

        run_async(scenario())


@pytest.mark.parametrize("damage", ["foreign_clock", "budgets", "closed_http"])
def test_real_borrowed_graph_changes_refuse_before_paper_open(tmp_path: Path, damage: str) -> None:
    clock = SystemClock()
    with actual_core(tmp_path, clock) as (settings, store, owner):
        before = core_census(owner)

        async def scenario() -> None:
            async with actual_unstarted_public_source(clock) as source:
                parts = _parts(source)
                if damage == "foreign_clock":
                    parts = BinanceNativeClockParts(
                        settings=source._bundle._settings,
                        transport=source._bundle._transport,
                        clock=SystemClock(),
                        budgets=source._bundle._budgets,
                    )
                elif damage == "budgets":
                    parts = BinanceNativeClockParts(
                        settings=source._bundle._settings,
                        transport=source._bundle._transport,
                        clock=clock,
                        budgets=default_budgets(source._bundle._settings, clock),
                    )
                else:
                    await source._bundle._transport.aclose()
                expected = "PAPER_SERVICE_PUBLIC_GRAPH_CHANGED"
                if damage == "budgets":
                    expected = "PAPER_SERVICE_PUBLIC_BUDGETS_CHANGED"
                if damage == "closed_http":
                    expected = "PAPER_SERVICE_PUBLIC_TRANSPORT_CHANGED"
                with pytest.raises(NativePaperServiceUnavailableError, match="^" + expected + "$"):
                    NativePaperService(
                        settings,
                        store,
                        public_source=source,
                        public_parts=parts,
                        wiring=BinanceMarketWiring.production(),
                        keys=(BTC,),
                    )

        run_async(scenario())
        assert core_census(owner) == before
        assert vars(store)["_paper"] is None


class _BirthParent:
    """A parent retains its single child for its own lifetime."""


def test_original_service_birth_is_once_per_native_identity_and_survives_close(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        clock = SystemClock()
        async with (
            input_cases._offloop_actual_core(tmp_path, clock) as (settings, store, _core),
            actual_unstarted_public_source(clock) as source,
        ):
            parent, other = _BirthParent(), _BirthParent()
            wiring = BinanceMarketWiring.production()
            parts = _parts(source)
            assert paper_service._service_child(parent) is None
            service = paper_service._construct_service_child(
                parent,
                settings,
                store,
                public_source=source,
                public_parts=parts,
                wiring=wiring,
                keys=(BTC,),
            )
            assert paper_service._service_child(parent) is service
            assert paper_service._service_child(other) is None
            before = await asyncio.to_thread(core_census, _core)
            try:
                with pytest.raises(
                    NativePaperServiceUnavailableError,
                    match="PAPER_SERVICE_CHILD_CONSTRUCTION_ONCE",
                ):
                    paper_service._construct_service_child(
                        parent,
                        settings,
                        store,
                        public_source=source,
                        public_parts=parts,
                        wiring=wiring,
                        keys=(BTC,),
                    )
                await service.close()
                assert paper_service._service_child(parent) is service
                with pytest.raises(
                    NativePaperServiceUnavailableError,
                    match="PAPER_SERVICE_CHILD_CONSTRUCTION_ONCE",
                ):
                    paper_service._construct_service_child(
                        parent,
                        settings,
                        store,
                        public_source=source,
                        public_parts=parts,
                        wiring=wiring,
                        keys=(BTC,),
                    )
                second = paper_service._construct_service_child(
                    other,
                    settings,
                    store,
                    public_source=source,
                    public_parts=parts,
                    wiring=wiring,
                    keys=(BTC,),
                )
                assert second is not service
                assert paper_service._service_child(other) is second
                await second.close()
                assert await asyncio.to_thread(core_census, _core) == before
            finally:
                await service.close()

    run_async(scenario())


def test_original_service_pending_birth_refuses_reentry_before_constructor_returns(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        clock = SystemClock()
        async with (
            input_cases._offloop_actual_core(tmp_path, clock) as (settings, store, _core),
            actual_unstarted_public_source(clock) as source,
        ):
            parent = _BirthParent()
            parts, wiring = _parts(source), BinanceMarketWiring.production()
            code = NativePaperService.__init__.__code__
            monitoring = sys.monitoring
            tool = next(index for index in range(6) if monitoring.get_tool(index) is None)
            events: list[str] = []

            def entered(actual: object, _offset: int) -> None:
                if actual is not code:
                    return
                with pytest.raises(
                    NativePaperServiceUnavailableError,
                    match="PAPER_SERVICE_CHILD_CONSTRUCTION_PENDING",
                ):
                    paper_service._construct_service_child(
                        parent,
                        settings,
                        store,
                        public_source=source,
                        public_parts=parts,
                        wiring=wiring,
                        keys=(BTC,),
                    )
                with pytest.raises(
                    NativePaperServiceUnavailableError,
                    match="PAPER_SERVICE_CHILD_CONSTRUCTION_PENDING",
                ):
                    paper_service._service_child(parent)
                events.append("refused")

            monitoring.use_tool_id(tool, "paper-child-reentry")
            previous = monitoring.register_callback(tool, monitoring.events.PY_START, entered)
            local = monitoring.get_local_events(tool, code)
            try:
                monitoring.set_local_events(tool, code, monitoring.events.PY_START)
                service = paper_service._construct_service_child(
                    parent,
                    settings,
                    store,
                    public_source=source,
                    public_parts=parts,
                    wiring=wiring,
                    keys=(BTC,),
                )
            finally:
                monitoring.set_local_events(tool, code, local)
                monitoring.register_callback(tool, monitoring.events.PY_START, previous)
                monitoring.free_tool_id(tool)
            try:
                assert events == ["refused"]
                assert paper_service._service_child(parent) is service
            finally:
                await service.close()

    run_async(scenario())


def test_original_service_birth_releases_only_its_row_when_parent_dies(tmp_path: Path) -> None:
    async def scenario() -> None:
        clock = SystemClock()
        async with (
            input_cases._offloop_actual_core(tmp_path, clock) as (settings, store, _core),
            actual_unstarted_public_source(clock) as source,
        ):
            parent, other = _BirthParent(), _BirthParent()
            parts, wiring = _parts(source), BinanceMarketWiring.production()
            service = paper_service._construct_service_child(
                parent,
                settings,
                store,
                public_source=source,
                public_parts=parts,
                wiring=wiring,
                keys=(BTC,),
            )
            second = paper_service._construct_service_child(
                other,
                settings,
                store,
                public_source=source,
                public_parts=parts,
                wiring=wiring,
                keys=(BTC,),
            )
            await service.close()
            reference = weakref.ref(service)
            del service
            assert reference() is not None  # Retained by the live parent's child slot.
            del parent
            gc.collect()
            assert reference() is None
            assert paper_service._service_child(other) is second
            await second.close()

    run_async(scenario())
