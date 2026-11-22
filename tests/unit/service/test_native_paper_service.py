"""A fresh actual Core/public graph, never an already opened PAPER fixture.

The external HTTP/WS peer supplies DATA. Only the real Store, original loader,
Runtime, clock, S9 and activation may build the native owner. These functional
waits do not qualify the product's default performance or ENTRY composition.
"""

from __future__ import annotations

# The tests inspect their actual owners, not a structural substitute.
import asyncio
import copy
import gc
import json
import os
import sys
import threading
import weakref
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, field
from types import FunctionType
from typing import TYPE_CHECKING

import pytest

from tests.conftest import PROJECT_ROOT
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.marketdata.support import run_async
from tests.unit.scaffold.test_hypothesis import run_bounded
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



def _diag_profile() -> None:  # DIAG
    from trader import _diagt  # noqa: PLC0415
    from trader.risk import native_paper as np_  # noqa: PLC0415
    from trader.risk import paper_config as pc  # noqa: PLC0415
    from trader.store.repos import paper as pr  # noqa: PLC0415
    from trader.store.repos import paper_risk as prr  # noqa: PLC0415
    from trader.sys.service import paper_configuration as pcf  # noqa: PLC0415
    from trader.sys.service import paper_profiles as pp  # noqa: PLC0415
    from trader.sys.service import paper_service as ps  # noqa: PLC0415

    _diagt.profile(
        {
            "settings_identity": pcf._settings_value_identity.__code__,
            "check_current": pp.NativePaperProfileInputs.check_current.__code__,
            "usdm_profile": pp.native_usdm_paper_profile.__code__,
            "operating_state_unit": paper_financial_source.NativePaperFinancialSource.operating_state_unit.__code__,
            "restore_operating_async": np_.NativePaperRiskRepository._restore_operating_async.__code__,
            "activate_initial_async": pc.NativePaperConfigurationOwner.activate_initial_async.__code__,
            "check_operating": pr.PaperRepository._check_native_operating_recovery.__code__,
            "primary_effects": pr.PaperRepository._native_primary_effects.__code__,
            "protection_census": pr.PaperRepository._read_native_protection_census.__code__,
            "flat_check": pr.PaperRepository._check_native_flat_history.__code__,
            "sync": pr.PaperRepository._sync.__code__,
            "decode_root_body": np_._decode_paper_root_diag.__code__,
            "encode_root": np_.encode_paper_root.__code__,
            "root_bytes": np_.paper_root_bytes.__code__,
            "capture_source": prr.PaperRiskRepository.capture_source.__code__,
            "service_prepare": ps.NativePaperService._prepare.__code__,
        }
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
    __import__("trader._diagt").__dict__["_diagt"].track()  # DIAG
    __import__("trader._diagt").__dict__["_diagt"].mark("T.predecessor_start")  # DIAG
    completed = asyncio.run(_completed_service_predecessor(initial_inputs, monkeypatch))
    __import__("trader._diagt").__dict__["_diagt"].mark("T.predecessor_done")  # DIAG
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
            __import__("trader._diagt").__dict__["_diagt"].track()  # DIAG
            __import__("trader._diagt").__dict__["_diagt"].reset()  # DIAG
            _diag_profile()  # DIAG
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
                        from trader import _diagt as _dgt  # noqa: PLC0415 DIAG

                        _dgt.mark("T.first_start", str(runtime is None))  # DIAG
                        if runtime is None:  # DIAG second observation, measurement only
                            _dgt.census("at_first_none")  # DIAG
                            runtime = await service.start()  # DIAG
                            _dgt.mark("T.second_start", str(runtime is None))  # DIAG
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
                    __import__("trader._diagt").__dict__["_diagt"].census("before_close")  # DIAG
                    await service.close()
                    __import__("trader._diagt").__dict__["_diagt"].census("after_close")  # DIAG
                assert runtime._job.physical_reaped

        asyncio.run(scenario())
    finally:
        __import__("trader._diagt").__dict__["_diagt"].census("end")  # DIAG
        __import__("trader._diagt").__dict__["_diagt"].dump("T.end")  # DIAG
        store.close()
    raise AssertionError("DIAG: show the captured bounded diagnostic output")  # DIAG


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


@pytest.mark.parametrize("damage", ["shell", "copy"])
def test_unissued_service_cannot_start_or_close_an_actual_borrowed_graph(
    tmp_path: Path, damage: str
) -> None:
    clock = SystemClock()
    with actual_core(tmp_path, clock) as (settings, store, _owner):

        async def scenario() -> None:
            async with actual_unstarted_public_source(clock) as source:
                original = NativePaperService(
                    settings,
                    store,
                    public_source=source,
                    public_parts=_parts(source),
                    wiring=BinanceMarketWiring.production(),
                    keys=(BTC,),
                )
                try:
                    offered = (
                        object.__new__(NativePaperService)
                        if damage == "shell"
                        else copy.copy(original)
                    )
                    for method in (NativePaperService.start, NativePaperService.close):
                        with pytest.raises(
                            NativePaperServiceUnavailableError,
                            match=r"^PAPER_SERVICE_ORIGINAL_CONSTRUCTION_REQUIRED$",
                        ):
                            await method(offered)
                    assert vars(store)["_paper"] is None
                    assert _original_paper_funding_transport_state(source._bundle._transport) == (
                        clock,
                        False,
                    )
                finally:
                    await original.close()

        run_async(scenario())


@pytest.mark.parametrize("slot", ["_current", "_prepare", "_inputs"])
def test_same_owner_callback_or_field_descriptor_never_executes_and_restores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, slot: str
) -> None:
    clock = SystemClock()
    with actual_core(tmp_path, clock) as (settings, store, _owner):
        called: list[str] = []

        def donor(*_args: object, **_kwargs: object) -> None:
            called.append(slot)
            raise AssertionError("a donated service callback or field getter executed")

        async def scenario() -> None:
            async with actual_unstarted_public_source(clock) as source:
                original = NativePaperService(
                    settings,
                    store,
                    public_source=source,
                    public_parts=_parts(source),
                    wiring=BinanceMarketWiring.production(),
                    keys=(BTC,),
                )
                try:
                    with monkeypatch.context() as patch:
                        if slot == "_inputs":
                            patch.setattr(NativePaperService, slot, property(donor), raising=False)
                            expected = "PAPER_SERVICE_ORIGINAL_DEFINITION_REQUIRED"
                        else:
                            patch.setitem(vars(original), slot, donor)
                            expected = "PAPER_SERVICE_INSTANCE_METHOD_CHANGED"
                        with pytest.raises(
                            NativePaperServiceUnavailableError, match="^" + expected + "$"
                        ):
                            await original.start()
                        assert called == []
                        assert vars(store)["_paper"] is None
                    assert original.runtime is None
                finally:
                    await original.close()
                assert called == []

        run_async(scenario())


@pytest.mark.parametrize(
    "damage", ["inputs_ctor", "inputs_field", "provider_field", "inputs_code", "inputs_closure"]
)
def test_nested_holder_constructor_descriptor_and_code_refuse_before_getter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    clock = SystemClock()
    with actual_core(tmp_path, clock) as (settings, store, _owner):
        called: list[str] = []

        def donor(*_args: object, **_kwargs: object) -> None:
            called.append(damage)
            raise AssertionError("a donated nested holder executed")

        def code_donor() -> FunctionType:
            # The original frozen dataclass constructor has one object cell.
            marker = object()

            def changed(_owner: object, *_args: object, **_kwargs: object) -> None:
                _SERVICE_HOLDER_DONOR.append(True)
                if marker:
                    raise AssertionError("donated original holder Code executed")

            assert type(changed) is FunctionType
            return changed

        async def scenario() -> None:
            async with actual_unstarted_public_source(clock) as source:
                parts = _parts(source)
                wiring = BinanceMarketWiring.production()
                with monkeypatch.context() as patch:
                    if damage == "inputs_ctor":
                        patch.setattr(paper_service._Inputs, "__init__", donor)
                    elif damage == "inputs_field":
                        patch.setattr(paper_service._Inputs, "settings", property(donor))
                    elif damage == "provider_field":
                        patch.setattr(paper_service._Provider, "operations", property(donor))
                    elif damage == "inputs_code":
                        original = vars(paper_service._Inputs)["__init__"]
                        offered = code_donor()
                        assert len(original.__closure__ or ()) == len(offered.__closure__ or ())
                        patch.setitem(original.__globals__, "_SERVICE_HOLDER_DONOR", called)
                        patch.setattr(original, "__code__", offered.__code__)
                    else:
                        original = vars(paper_service._Inputs)["__init__"]
                        assert type(original) is FunctionType
                        cells = original.__closure__ or ()
                        assert len(cells) == 1

                        class DonorObject:
                            @staticmethod
                            def __setattr__(*_args: object) -> None:
                                called.append(damage)
                                raise AssertionError("donated dataclass object cell executed")

                        patch.setattr(cells[0], "cell_contents", DonorObject)
                    with pytest.raises(
                        NativePaperServiceUnavailableError,
                        match=r"^PAPER_SERVICE_ORIGINAL_HOLDER_REQUIRED$",
                    ):
                        NativePaperService(
                            settings,
                            store,
                            public_source=source,
                            public_parts=parts,
                            wiring=wiring,
                            keys=(BTC,),
                        )
                    assert called == []
                    assert vars(store)["_paper"] is None
                healthy = NativePaperService(
                    settings,
                    store,
                    public_source=source,
                    public_parts=parts,
                    wiring=wiring,
                    keys=(BTC,),
                )
                await healthy.close()
                assert called == []

        run_async(scenario())


_COLD_PROVIDER = r"""
import asyncio
import importlib
from pathlib import Path
import sys
sys.path[:0] = [sys.argv[1], str(Path(sys.argv[1]) / 'src')]
from tests.unit.service.test_native_paper_financial_source import (
    actual_core, actual_unstarted_public_source)
from trader.admin.ctl import clock_service, market_real_wiring, paper_clock_binding, market_source
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import paper_clock as native_clock
from trader_domain.clock import SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.venues import InstrumentKey

damage, phase = sys.argv[3:5]
called = []
clock = SystemClock()
assert 'trader.sys.service.paper_service' not in sys.modules
def donor(*args, **kwargs):
    called.append(True)
    raise AssertionError('donated provider ran')

with actual_core(Path(sys.argv[2]), clock) as (settings, store, owner):
    async def scenario():
        async with actual_unstarted_public_source(clock) as source:
            parts = clock_service.BinanceNativeClockParts(settings=source._bundle._settings,
                transport=source._bundle._transport, clock=clock, budgets=source._bundle._budgets)
            wiring = market_real_wiring.BinanceMarketWiring.production()
            def construct(service):
                return service.NativePaperService(settings,store,public_source=source,
                    public_parts=parts,wiring=wiring,keys=(InstrumentKey(ContractVenue.USD_M,'BTCUSDT'),))
            original_owner = None
            service = None
            if phase == 'bound':
                service = importlib.import_module('trader.sys.service.paper_service')
                original_owner = construct(service)
            if damage == 'store_open':
                kind,name = ExecutionStoreRuntime,'open_paper'
            elif damage == 'parts_property':
                kind,name = clock_service.BinanceNativeClockParts,'clock_config'
            elif damage == 'binding_ports':
                kind,name = paper_clock_binding,'_ports'
            elif damage == 'binding_canonical':
                kind,name = paper_clock_binding,'_CANONICAL'
            elif damage == 'clock_metadata':
                kind,name = native_clock.NativePaperClockBundle,'require_current_metadata'
            elif damage == 'clock_quiesce_code':
                kind,name = native_clock.NativePaperClockBundle,'quiesce'
            elif damage == 'clock_service_code':
                kind,name = native_clock.NativePaperClockBundle,'service'
            elif damage == 'source_descriptor':
                kind,name = market_source,'_NQ_SOURCE_DICT'
            else:
                kind,name = market_real_wiring.BinanceMarketWiring,'paper_runtime'
            original = vars(kind)[name]
            changed_code = damage in ('generator_code','clock_quiesce_code','clock_service_code')
            expected = 'PAPER_SERVICE_PROVIDER_DEFINITION_CHANGED'
            if changed_code:
                target = (original.__wrapped__ if damage == 'generator_code' else
                          original.fget if damage == 'clock_service_code' else original)
                assert target.__closure__ is None
                before_code = target.__code__
                namespace = target.__globals__
                namespace['_SERVICE_TEST_CALLS'] = called
                async def async_generator_donor(self,bundle):
                    _SERVICE_TEST_CALLS.append(True)
                    raise AssertionError('donated generator ran')
                    yield None
                async def coroutine_donor(self):
                    _SERVICE_TEST_CALLS.append(True)
                    raise AssertionError('donated coroutine ran')
                def getter_donor(self):
                    _SERVICE_TEST_CALLS.append(True)
                    raise AssertionError('donated getter ran')
                offered = (async_generator_donor if damage == 'generator_code' else
                           getter_donor if damage == 'clock_service_code' else coroutine_donor)
                target.__code__ = offered.__code__
                expected = 'PAPER_SERVICE_PROVIDER_OPERATION_CHANGED'
            elif damage == 'binding_ports':
                actual_ports = original()
                def ports_donor():
                    called.append(True)
                    return actual_ports
                setattr(kind,name,ports_donor)
                expected = 'PAPER_SERVICE_CLOCK_DEFINITION_CHANGED'
            elif damage == 'binding_canonical':
                setattr(kind,name,donor)
                expected = 'PAPER_SERVICE_CLOCK_DEFINITION_CHANGED'
            elif damage == 'source_descriptor':
                class DescriptorDonor:
                    @property
                    def __objclass__(self):
                        called.append(True)
                        raise AssertionError('donated descriptor attribute ran')
                setattr(kind,name,DescriptorDonor())
                expected = 'PAPER_SERVICE_ORIGINAL_PUBLIC_SOURCE_REQUIRED'
            else:
                setattr(kind,name,property(donor) if damage != 'wiring_wrapper' else donor)
                if damage == 'clock_metadata':
                    expected = 'PAPER_CLOCK_MARKET_CANONICAL_EXPORTS_REQUIRED'
            try:
                if service is None:
                    service = importlib.import_module('trader.sys.service.paper_service')
                try:
                    if original_owner is None:
                        construct(service)
                    else:
                        await original_owner.start()
                except (ValueError,RuntimeError) as failure:
                    assert str(failure) == expected, (type(failure),str(failure))
                else:
                    raise AssertionError('changed defining provider was adopted')
                assert called == []
                assert vars(store)["_paper"] is None
                assert not source._bundle._transport._closed
            finally:
                if changed_code:
                    target.__code__ = before_code
                    del namespace['_SERVICE_TEST_CALLS']
                else:
                    setattr(kind,name,original)
                if original_owner is not None:
                    await original_owner.close()
            healthy = construct(service)
            await healthy.close()
            assert vars(store)["_paper"] is None
            assert not source._bundle._transport._closed
    asyncio.run(scenario())
"""


@pytest.mark.parametrize("phase", ["cold", "bound"])
@pytest.mark.parametrize(
    "damage",
    [
        "store_open",
        "parts_property",
        "wiring_wrapper",
        "generator_code",
        "binding_ports",
        "binding_canonical",
        "clock_metadata",
        "clock_quiesce_code",
        "clock_service_code",
        "source_descriptor",
    ],
)
def test_defining_provider_changes_refuse_before_binding_and_restore_original_owner(
    tmp_path: Path, damage: str, phase: str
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
            _COLD_PROVIDER,
            str(PROJECT_ROOT),
            str(tmp_path / "child"),
            damage,
            phase,
        ],
        cwd=PROJECT_ROOT,
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)


_SERVICE_CONSUMER_ORIGIN = r"""
import asyncio
from pathlib import Path
import sys
sys.path[:0] = [sys.argv[1], str(Path(sys.argv[1]) / 'src')]
from tests.unit.service.test_native_paper_financial_source import (
    actual_core, actual_unstarted_public_source)
from trader.admin.ctl import clock_service, market_real_wiring, paper_clock_binding
from trader.sys.service import paper_service
from trader_domain.clock import SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.venues import InstrumentKey

damage = sys.argv[3]
clock = SystemClock()
called = []
def donor(*args, **kwargs):
    called.append(True)
    raise AssertionError('donated Service consumer operation ran')

with actual_core(Path(sys.argv[2]), clock) as (settings, store, owner):
    async def scenario():
        async with actual_unstarted_public_source(clock) as source:
            require = paper_service._service_bridge_operation('require')
            original_ops = require()
            kind = clock_service.BinanceNativeClockParts
            before = None
            try:
                if damage == 'parts_ctor_property':
                    before = vars(kind)['__init__']
                    setattr(kind, '__init__', property(donor))
                    expected = 'PAPER_SERVICE_PROVIDER_DEFINITION_CHANGED'
                elif damage == 'parts_ctor_code':
                    target = vars(kind)['__init__']
                    before = target.__code__
                    assert not target.__closure__
                    target.__globals__['_SERVICE_TEST_CALLS'] = called
                    def code_donor(self, **kwargs):
                        _SERVICE_TEST_CALLS.append(True)
                        raise AssertionError('donated Parts constructor Code ran')
                    target.__code__ = code_donor.__code__
                    expected = 'PAPER_SERVICE_PROVIDER_OPERATION_CHANGED'
                elif damage == 'operations_slot':
                    kind = paper_service.NativePaperServiceOperations
                    before = vars(kind)['start']
                    setattr(kind, 'start', property(donor))
                    expected = 'PAPER_SERVICE_ORIGINAL_DEFINING_OPERATION_REQUIRED'
                elif damage == 'binding_module_class':
                    from types import ModuleType
                    class DonatedModule(ModuleType):
                        _PAPER_SERVICE_BRIDGE_ORIGINALS = property(donor)
                    before = type(paper_clock_binding)
                    paper_clock_binding.__class__ = DonatedModule
                    expected = 'PAPER_SERVICE_PROVIDER_COMPLETION_REQUIRED'
                else:
                    original = paper_service._NATIVE_PAPER_SERVICE_COMPLETION
                    copied = tuple.__new__(type(original), original)
                    assert copied is not original
                    expected = 'PAPER_SERVICE_DEFINING_COMPLETION_REQUIRED'
                try:
                    if damage == 'copied_completion':
                        paper_service._require_native_paper_service(copied)
                    elif damage == 'binding_module_class':
                        paper_service._service_bridge_operation('require')()
                    else:
                        ops = require()
                        ops.construct_parts(settings=source._bundle._settings,
                            transport=source._bundle._transport, clock=clock,
                            budgets=source._bundle._budgets)
                except (ValueError, RuntimeError) as failure:
                    assert str(failure) == expected, (type(failure), str(failure))
                else:
                    raise AssertionError('foreign defining operation adopted')
                assert called == []
                assert vars(store)['_paper'] is None
            finally:
                if damage == 'parts_ctor_code':
                    target.__code__ = before
                    del target.__globals__['_SERVICE_TEST_CALLS']
                elif damage == 'binding_module_class':
                    paper_clock_binding.__class__ = before
                elif before is not None:
                    field = '__init__' if damage == 'parts_ctor_property' else 'start'
                    setattr(kind, field, before)
            ops = require()
            assert ops is original_ops
            parts = ops.construct_parts(settings=source._bundle._settings,
                transport=source._bundle._transport, clock=clock, budgets=source._bundle._budgets)
            assert type(parts) is clock_service.BinanceNativeClockParts
            assert parts._clock is clock
            assert parts._transport is source._bundle._transport
            service = ops.kind(settings,store,public_source=source,public_parts=parts,
                wiring=market_real_wiring.BinanceMarketWiring.production(),
                keys=(InstrumentKey(ContractVenue.USD_M,'BTCUSDT'),))
            assert ops.runtime(service) is None
            await ops.close(service)
            assert called == []
            assert vars(store)['_paper'] is None
            assert not source._bundle._transport._closed
    asyncio.run(scenario())
"""


@pytest.mark.parametrize(
    "damage",
    [
        "parts_ctor_property",
        "parts_ctor_code",
        "operations_slot",
        "copied_completion",
        "binding_module_class",
    ],
)
def test_closed_service_consumer_origin_refuses_before_constructor_and_restores_real_owner(
    tmp_path: Path, damage: str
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
            _SERVICE_CONSUMER_ORIGIN,
            str(PROJECT_ROOT),
            str(tmp_path / "child"),
            damage,
        ],
        cwd=PROJECT_ROOT,
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)


class _BirthParent:
    """Only native identity is used; observable Python hooks must stay untouched."""

    __slots__ = ("__weakref__",)

    def __hash__(self) -> int:
        raise AssertionError("parent hash was called")

    def __eq__(self, _other: object) -> bool:
        raise AssertionError("parent equality was called")

    def __getattribute__(self, _name: str) -> object:
        raise AssertionError("parent getter was called")


def _birth_operations() -> paper_service.NativePaperServiceOperations:
    return paper_service._require_native_paper_service(
        paper_service._NATIVE_PAPER_SERVICE_COMPLETION
    )


def test_original_service_birth_is_once_per_native_identity_and_survives_close(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        clock = SystemClock()
        async with (
            input_cases._offloop_actual_core(tmp_path, clock) as (settings, store, _core),
            actual_unstarted_public_source(clock) as source,
        ):
            operations = _birth_operations()
            parent, other = _BirthParent(), _BirthParent()
            wiring = BinanceMarketWiring.production()
            parts = _parts(source)
            assert operations.child(parent) is None
            service = operations.construct_child(
                parent,
                settings,
                store,
                public_source=source,
                public_parts=parts,
                wiring=wiring,
                keys=(BTC,),
            )
            assert operations.child(parent) is service
            assert operations.child(other) is None
            before = await asyncio.to_thread(core_census, _core)
            try:
                with pytest.raises(
                    NativePaperServiceUnavailableError,
                    match="PAPER_SERVICE_CHILD_CONSTRUCTION_ONCE",
                ):
                    operations.construct_child(
                        parent,
                        settings,
                        store,
                        public_source=source,
                        public_parts=parts,
                        wiring=wiring,
                        keys=(BTC,),
                    )
                await operations.close(service)
                assert operations.child(parent) is service
                with pytest.raises(
                    NativePaperServiceUnavailableError,
                    match="PAPER_SERVICE_CHILD_CONSTRUCTION_ONCE",
                ):
                    operations.construct_child(
                        parent,
                        settings,
                        store,
                        public_source=source,
                        public_parts=parts,
                        wiring=wiring,
                        keys=(BTC,),
                    )
                second = operations.construct_child(
                    other,
                    settings,
                    store,
                    public_source=source,
                    public_parts=parts,
                    wiring=wiring,
                    keys=(BTC,),
                )
                assert second is not service
                assert operations.child(other) is second
                await operations.close(second)
                assert await asyncio.to_thread(core_census, _core) == before
            finally:
                await operations.close(service)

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
            operations = _birth_operations()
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
                    match="PAPER_SERVICE_CHILD_CONSTRUCTION_ONCE",
                ):
                    operations.construct_child(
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
                    operations.child(parent)
                events.append("refused")

            monitoring.use_tool_id(tool, "paper-child-reentry")
            previous = monitoring.register_callback(tool, monitoring.events.PY_START, entered)
            local = monitoring.get_local_events(tool, code)
            try:
                monitoring.set_local_events(tool, code, monitoring.events.PY_START)
                service = operations.construct_child(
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
                assert operations.child(parent) is service
            finally:
                await operations.close(service)

    run_async(scenario())


def test_original_service_birth_releases_only_its_row_when_parent_dies(tmp_path: Path) -> None:
    async def scenario() -> None:
        clock = SystemClock()
        async with (
            input_cases._offloop_actual_core(tmp_path, clock) as (settings, store, _core),
            actual_unstarted_public_source(clock) as source,
        ):
            operations = _birth_operations()
            parent, other = _BirthParent(), _BirthParent()
            parts, wiring = _parts(source), BinanceMarketWiring.production()
            service = operations.construct_child(
                parent,
                settings,
                store,
                public_source=source,
                public_parts=parts,
                wiring=wiring,
                keys=(BTC,),
            )
            second = operations.construct_child(
                other,
                settings,
                store,
                public_source=source,
                public_parts=parts,
                wiring=wiring,
                keys=(BTC,),
            )
            await operations.close(service)
            reference = weakref.ref(service)
            del service
            assert reference() is not None  # Retained by the actual live parent's birth row.
            del parent
            gc.collect()
            assert reference() is None
            assert operations.child(other) is second
            await operations.close(second)

    run_async(scenario())


@pytest.mark.parametrize(
    "damage", ["allocation", "construct_alias", "select_alias", "construct_code"]
)
def test_original_service_birth_refuses_donated_operations_before_callback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    async def scenario() -> None:
        clock = SystemClock()
        async with (
            input_cases._offloop_actual_core(tmp_path, clock) as (settings, store, _core),
            actual_unstarted_public_source(clock) as source,
        ):
            operations = _birth_operations()
            parent = _BirthParent()
            parts, wiring = _parts(source), BinanceMarketWiring.production()
            called: list[bool] = []

            def donor(*_args: object, **_kwargs: object) -> None:
                called.append(True)

            original = operations.construct_child
            with monkeypatch.context() as mutation:
                if damage == "allocation":
                    mutation.setattr(NativePaperService, "__new__", staticmethod(donor))
                elif damage == "construct_alias":
                    mutation.setattr(paper_service, "_construct_service_child", donor)
                elif damage == "select_alias":
                    mutation.setattr(paper_service, "_service_child", donor)
                else:
                    mutation.setattr(
                        original,
                        "__code__",
                        original.__code__.replace(co_name="donated_original_constructor"),
                    )
                with pytest.raises(NativePaperServiceUnavailableError):
                    operations.construct_child(
                        parent,
                        settings,
                        store,
                        public_source=source,
                        public_parts=parts,
                        wiring=wiring,
                        keys=(BTC,),
                    )
                assert called == []
            assert operations.child(parent) is None
            service = operations.construct_child(
                parent,
                settings,
                store,
                public_source=source,
                public_parts=parts,
                wiring=wiring,
                keys=(BTC,),
            )
            try:
                assert operations.child(parent) is service
                assert called == []
            finally:
                await operations.close(service)

    run_async(scenario())


@pytest.mark.parametrize("primitive", ["len", "any", "zip"])
def test_original_service_child_storage_refuses_primitive_before_first_use(
    monkeypatch: pytest.MonkeyPatch, primitive: str
) -> None:
    calls: list[bool] = []

    def donor(*_args: object, **_kwargs: object) -> None:
        calls.append(True)

    with monkeypatch.context() as mutation:
        mutation.setattr(paper_service, primitive, donor, raising=False)
        with pytest.raises(
            NativePaperServiceUnavailableError,
            match="PAPER_SERVICE_ORIGINAL_DEFINING_OPERATION_REQUIRED",
        ):
            _birth_operations()
        assert calls == []
    assert _birth_operations().child(_BirthParent()) is None


def _birth_return_operation(operation: object, target: str) -> FunctionType:
    assert isinstance(operation, FunctionType)
    cells = dict(zip(operation.__code__.co_freevars, operation.__closure__ or (), strict=True))
    original = (
        paper_service._require_native_paper_service
        if target.startswith("require_")
        else cells[target].cell_contents
    )
    assert isinstance(original, FunctionType)
    return original


@pytest.mark.parametrize("target", ["child_row", "finish_child", "require_alias", "require_code"])
def test_original_service_birth_checks_return_callees_before_donated_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    async def scenario() -> None:
        clock = SystemClock()
        async with (
            input_cases._offloop_actual_core(tmp_path, clock) as (settings, store, _core),
            actual_unstarted_public_source(clock) as source,
        ):
            operations = _birth_operations()
            original = _birth_return_operation(operations.construct_child, target)
            original_code, init_code = original.__code__, NativePaperService.__init__.__code__
            calls: list[bool] = []
            hits: list[object] = []
            parent = _BirthParent()
            parts, wiring = _parts(source), BinanceMarketWiring.production()

            def donor(*_args: object, **_kwargs: object) -> None:
                _BIRTH_RETURN_CALLS.append(True)

            assert donor.__closure__ is None
            changed = donor.__code__.replace(co_freevars=original_code.co_freevars)
            monitoring = sys.monitoring
            tool = next(index for index in range(6) if monitoring.get_tool(index) is None)

            def completed(actual: object, _offset: int, result: object) -> None:
                if actual is init_code:
                    hits.append(result)
                    if target == "require_alias":
                        mutation.setattr(paper_service, "_require_native_paper_service", donor)
                    else:
                        original.__code__ = changed

            with monkeypatch.context() as mutation:
                mutation.setitem(vars(paper_service), "_BIRTH_RETURN_CALLS", calls)
                mutation.setitem(donor.__globals__, "_BIRTH_RETURN_CALLS", calls)
                monitoring.use_tool_id(tool, "paper-child-return-guard")
                previous = monitoring.register_callback(
                    tool, monitoring.events.PY_RETURN, completed
                )
                local = monitoring.get_local_events(tool, init_code)
                try:
                    monitoring.set_local_events(tool, init_code, monitoring.events.PY_RETURN)
                    with pytest.raises(
                        NativePaperServiceUnavailableError,
                        match="PAPER_SERVICE_CHILD_RETURN_OPERATION_CHANGED",
                    ):
                        operations.construct_child(
                            parent,
                            settings,
                            store,
                            public_source=source,
                            public_parts=parts,
                            wiring=wiring,
                            keys=(BTC,),
                        )
                    assert hits == [None]
                    assert calls == []
                finally:
                    original.__code__ = original_code
                    monitoring.set_local_events(tool, init_code, local)
                    monitoring.register_callback(tool, monitoring.events.PY_RETURN, previous)
                    monitoring.free_tool_id(tool)
            assert operations.child(parent) is None
            service = operations.construct_child(
                parent,
                settings,
                store,
                public_source=source,
                public_parts=parts,
                wiring=wiring,
                keys=(BTC,),
            )
            try:
                assert operations.child(parent) is service
                assert calls == []
            finally:
                await operations.close(service)

    run_async(scenario())


@pytest.mark.parametrize("primitive", ["native_any", "native_len", "native_zip"])
def test_original_service_birth_holds_return_primitive_cells(
    tmp_path: Path, primitive: str
) -> None:
    async def scenario() -> None:
        clock = SystemClock()
        async with (
            input_cases._offloop_actual_core(tmp_path, clock) as (settings, store, _core),
            actual_unstarted_public_source(clock) as source,
        ):
            operations = _birth_operations()
            operation = operations.construct_child
            assert isinstance(operation, FunctionType)
            cell = dict(
                zip(operation.__code__.co_freevars, operation.__closure__ or (), strict=True)
            )[primitive]
            original, init_code = cell.cell_contents, NativePaperService.__init__.__code__
            calls: list[bool] = []
            hits: list[object] = []
            parent = _BirthParent()
            parts, wiring = _parts(source), BinanceMarketWiring.production()

            def donor(*_args: object, **_kwargs: object) -> None:
                calls.append(True)
                raise AssertionError("Donated return primitive executed")

            def completed(actual: object, _offset: int, result: object) -> None:
                if actual is init_code:
                    hits.append(result)
                    cell.cell_contents = donor

            monitoring = sys.monitoring
            tool = next(index for index in range(6) if monitoring.get_tool(index) is None)
            monitoring.use_tool_id(tool, "paper-child-return-primitive")
            previous = monitoring.register_callback(tool, monitoring.events.PY_RETURN, completed)
            local = monitoring.get_local_events(tool, init_code)
            try:
                monitoring.set_local_events(tool, init_code, monitoring.events.PY_RETURN)
                with pytest.raises(
                    NativePaperServiceUnavailableError,
                    match="PAPER_SERVICE_CHILD_RETURN_OPERATION_CHANGED",
                ):
                    operation(
                        parent,
                        settings,
                        store,
                        public_source=source,
                        public_parts=parts,
                        wiring=wiring,
                        keys=(BTC,),
                    )
                assert hits == [None]
                assert calls == []
            finally:
                cell.cell_contents = original
                monitoring.set_local_events(tool, init_code, local)
                monitoring.register_callback(tool, monitoring.events.PY_RETURN, previous)
                monitoring.free_tool_id(tool)
            assert operations.child(parent) is None
            service = operation(
                parent,
                settings,
                store,
                public_source=source,
                public_parts=parts,
                wiring=wiring,
                keys=(BTC,),
            )
            assert service is not None
            owned_service: NativePaperService = service
            try:
                assert operations.child(parent) is service
                assert calls == []
            finally:
                await operations.close(owned_service)

    run_async(scenario())


def test_diag_close_during_start(  # DIAG close during the retained runtime start
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    from trader import _diagt as dg  # noqa: PLC0415

    asyncio.run(_completed_service_predecessor(initial_inputs, monkeypatch))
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

        async def scenario() -> None:
            dg.track()
            dg._TR.clear()
            async with _public(rig, streams, monkeypatch) as (source, parts, wiring):
                service = NativePaperService(
                    settings, store, public_source=source, public_parts=parts, wiring=wiring,
                    keys=(BTC,),
                )
                observer = asyncio.create_task(service.start())
                await asyncio.sleep(14)
                dg.census("L.pre_close")
                try:
                    await service.close()
                except BaseException as error:  # noqa: BLE001
                    dg.mark("L.close_error", type(error).__name__ + " " + str(error)[:120])
                dg.census("L.after_close")
                try:
                    await observer
                except BaseException as error:  # noqa: BLE001
                    dg.mark("L.observer", type(error).__name__)
            dg.census("L.after_public")
            me = asyncio.current_task()
            dg.mark("L.tasks", " | ".join(
                (t.get_coro().__qualname__ if t.get_coro() is not None else "?")
                for t in asyncio.all_tasks() if t is not me
            )[:1200])

        asyncio.run(scenario())
    finally:
        dg.census("L.end")
        store.close()
    raise AssertionError("DIAG: show the captured close-during-start output")
