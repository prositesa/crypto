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
from typing import TYPE_CHECKING, cast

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
from trader.admin.ctl.clock_service import BinanceClockBundle
from trader.admin.ctl.market_real_wiring import AsyncioWaiter, BinanceMarketWiring
from trader.marketdata.session import MarketHub
from trader.sys.service import execution_bootstrap as bootstrap_module
from trader.sys.service.execution_bootstrap import (
    ProductionExecutionBootstrap,
    _paper_keys,
    _paper_service_operations,
)
from trader.sys.service.paper_service import NativePaperService
from trader.sys.service.runtime_inputs import RuntimeInputsUnavailableError
from trader_domain.clock import SystemClock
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
    from trader.admin.ctl.market_source import BinanceMarketSource
    from trader.admin.ctl.market_wiring import MarketRuntime
    from trader.marketdata.universe import UniverseTracker
    from trader_domain.clock import Clock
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
    operations = _paper_service_operations()
    parts = operations.construct_parts(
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
                        await closing
                        assert owner.workers_retired
                        assert owner._paper_startup is retained
                        assert retained.done()
                        assert retained.result() is None
                        assert _original_paper_funding_transport_state(bundle._transport) == (
                            clock,
                            False,
                        )  # Borrowed graph stays with its owner.
                        assert len(calls) == 1
                    finally:
                        if observer is not None and not observer.done():
                            observer.cancel()
                            with pytest.raises(asyncio.CancelledError):
                                await observer
                        if closing is None:
                            closing = asyncio.create_task(owner.reap())
                        await closing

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
    owner.streams.close()
    for registry in owner._registries.values():
        await registry.close()
    for channel in (owner._stream_opener, owner._read_opener):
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


@pytest.mark.parametrize("damage", ["hub", "tracker", "clock"])
def test_actual_read_ops_refuse_foreign_receiver_or_clock_before_any_donated_getter(
    tmp_path: Path,
    damage: str,
) -> None:
    clock = SystemClock()
    with actual_core(tmp_path, clock) as (settings, store, _writer):
        owner = ProductionExecutionBootstrap(settings, store)
        called: list[str] = []

        class Foreign:
            def __getattribute__(self, name: str) -> object:
                called.append(name)
                raise AssertionError("a foreign receiver getter executed")

        async def scenario() -> None:
            async with actual_unstarted_public_source(clock) as source:
                _retain_actual_unstarted_graph(owner, source)
                hub = source._hub
                assert type(hub) is MarketHub
                reads = _paper_service_operations().hub_reads(hub)
                offered = Foreign()
                try:
                    if damage == "clock":
                        owner._clock = cast("Clock", offered)
                        with pytest.raises(
                            RuntimeInputsUnavailableError,
                            match=r"^PAPER_ORIGINAL_PHYSICAL_CLOCK_REQUIRED$",
                        ):
                            owner._paper_listing(hub)
                    elif damage == "hub":
                        with pytest.raises(
                            RuntimeError, match=r"^PAPER_HUB_ORIGINAL_READS_REQUIRED$"
                        ):
                            reads.listing(cast("MarketHub", offered), ContractVenue.USD_M)
                    else:
                        now = clock.monotonic_ns()
                        with pytest.raises(
                            RuntimeError, match=r"^PAPER_HUB_ORIGINAL_READS_REQUIRED$"
                        ):
                            reads.listing_age_ns(
                                cast("UniverseTracker", offered), ContractVenue.USD_M, now
                            )
                    assert called == []
                    owner._clock = clock
                    assert reads.clock is clock
                    assert reads.listing(hub, ContractVenue.USD_M) is None
                    assert owner._paper_listing(hub) is None
                finally:
                    owner._clock = clock
                    await owner.reap()

        run_async(scenario())


_COLD_CONSUMER = r"""
import asyncio
import inspect
from pathlib import Path
import sys
sys.path[:0] = [sys.argv[1],str(Path(sys.argv[1])/'src')]
from tests.support.native_paper_cold import (
    actual_core,actual_unstarted_public_source)
from trader.sys.service import paper_service
from trader.admin.ctl import paper_clock_binding
from trader.marketdata.session import MarketHub
from trader.sys.service.paper_service import NativePaperService
from trader.marketdata.universe import UniverseTracker
from trader_domain.clock import SystemClock
from trader_domain.contract_family import ContractVenue

assert 'trader.sys.service.execution_bootstrap' not in sys.modules
called=[]
damage=sys.argv[3]
clock=SystemClock()

def donor(*args,**kwargs):
    _UID_DONOR.append(True)
    raise AssertionError('donated consumer callback executed')

async def async_donor(*args,**kwargs):
    _UID_DONOR.append(True)
    raise AssertionError('donated async consumer callback executed')

with actual_core(Path(sys.argv[2]),clock) as (settings,store,writer):
    async def scenario():
        async with actual_unstarted_public_source(clock) as source:
            hub=source._hub
            assert type(hub) is MarketHub
            kind=paper_service.NativePaperService
            code_case=damage.endswith('_code')
            expected=None
            if damage=='ctor_code':
                owner,name=kind,'__init__'
            elif damage=='start_code':
                owner,name=kind,'start'
            elif damage=='close_code':
                owner,name=kind,'close'
            elif damage in ('runtime_getter','clock_getter','market_getter'):
                owner=kind
                name={'runtime_getter':'runtime','clock_getter':'clock_bundle','market_getter':'market_runtime'}[damage]
            elif damage=='bridge_alias':
                owner,name=paper_clock_binding,'_require_paper_service_completion'
            elif damage=='require_alias':
                owner,name=paper_service,'_require_native_paper_service'
            elif damage=='hub_listing_code':
                owner,name=MarketHub,'listing'
                expected='PAPER_HUB_ORIGINAL_READS_REQUIRED'
            elif damage=='hub_wait_code':
                owner,name=MarketHub,'wait_until_ready'
                expected='PAPER_HUB_ORIGINAL_READS_REQUIRED'
            elif damage=='md16_age_code':
                owner,name=UniverseTracker,'listing_age_ns'
                expected='PAPER_UNIVERSE_ORIGINAL_READS_REQUIRED'
            else:
                owner,name=UniverseTracker,'listing_max_age_ns'
                expected='PAPER_UNIVERSE_ORIGINAL_READS_REQUIRED'
            original=vars(owner)[name]
            if code_case:
                target=original
                assert target.__closure__ is None
                before=target.__code__
                target.__globals__['_UID_DONOR']=called
                replacement=async_donor if inspect.iscoroutinefunction(target) else donor
                target.__code__=replacement.__code__
            elif damage=='md16_getter':
                original.fget.__globals__['_UID_DONOR']=called
                before=original.fget.__code__
                original.fget.__code__=donor.__code__
            else:
                donor.__globals__['_UID_DONOR']=called
                setattr(owner,name,property(donor) if damage.endswith('_getter') else donor)
            consumer=None
            actual=None
            try:
                try:
                    import trader.sys.service.execution_bootstrap as consumer
                    actual=consumer.ProductionExecutionBootstrap(settings,store)
                    consumer._paper_service_operations().hub_reads(hub)
                except (ValueError,RuntimeError) as failure:
                    if expected is not None:
                        assert str(failure)==expected,(type(failure).__name__,str(failure))
                else:
                    raise AssertionError('changed defining consumer was adopted')
                assert called==[]
                assert vars(store)['_paper'] is None
            finally:
                if code_case:
                    target.__code__=before
                    del target.__globals__['_UID_DONOR']
                elif damage=='md16_getter':
                    original.fget.__code__=before
                    del original.fget.__globals__['_UID_DONOR']
                else:
                    setattr(owner,name,original)
                    del donor.__globals__['_UID_DONOR']
                if actual is not None:
                    await actual.reap()
            assert consumer is not None
            healthy=consumer.ProductionExecutionBootstrap(settings,store)
            try:
                reads=consumer._paper_service_operations().hub_reads(hub)
                assert reads.tracker is hub._tracker
                assert reads.listing(hub,ContractVenue.USD_M) is None
                assert healthy._paper_service is None
                assert healthy.inputs is None
                assert called==[]
            finally:
                await healthy.reap()
    asyncio.run(scenario())
"""


@pytest.mark.parametrize(
    "damage",
    [
        "ctor_code",
        "start_code",
        "close_code",
        "runtime_getter",
        "clock_getter",
        "market_getter",
        "bridge_alias",
        "require_alias",
        "hub_listing_code",
        "hub_wait_code",
        "md16_age_code",
        "md16_getter",
    ],
)
def test_cold_default_consumer_refuses_donated_definitions_before_callback_and_restores(
    tmp_path: Path,
    damage: str,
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
            _COLD_CONSUMER,
            str(PROJECT_ROOT),
            str(tmp_path / "child"),
            damage,
        ],
        cwd=PROJECT_ROOT,
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)


_COLD_READ_ORIGIN = r"""
import asyncio
import importlib
from pathlib import Path
import sys
sys.path[:0]=[sys.argv[1],str(Path(sys.argv[1])/'src')]
from trader import marketdata
from trader.marketdata import universe
edge,damage=sys.argv[3:5]
if edge=='hub':
    from trader.marketdata import session
    owner=session
    target='trader.sys.service.paper_service'
    require_name='_require_native_paper_hub_reads'
    completion_name='_NATIVE_PAPER_HUB_READ_COMPLETION'
    holder=session.NativePaperHubReads
    member='tracker'
else:
    owner=universe
    target='trader.marketdata.session'
    require_name='_require_native_paper_universe_reads'
    completion_name='_NATIVE_PAPER_UNIVERSE_READ_COMPLETION'
    holder=universe._NativePaperUniverseReads
    member='kind'
assert target not in sys.modules
called=[]
def donor(*args,**kwargs):
    _UID_ORIGIN_DONOR.append(True)
    raise AssertionError('donated defining origin executed')
donor.__globals__['_UID_ORIGIN_DONOR']=called
name=require_name
if damage.startswith('parent_'):
    owner=marketdata
    name=('_require_native_paper_hub_read_origin' if edge=='hub'
          else '_require_native_paper_universe_read_origin')
elif damage=='completion':
    name=completion_name
elif damage=='holder':
    owner,name=holder,member
original=vars(owner)[name]
code_case=damage.endswith('code')
if code_case:
    # Preserve the original closure arity; only local test Code is substituted.
    count=len(original.__closure__ or ())
    captures=[f'v{i}' for i in range(count)]
    statements=['def build():']+[f'    {n}=None' for n in captures]
    statements+=['    def replacement(*args,**kwargs):']
    if captures:
        statements+=['        ('+','.join(captures)+',)']
    statements+=["        _UID_ORIGIN_DONOR.append(True)",
                 "        raise AssertionError('donated original Code executed')",
                 '    return replacement']
    local={'_UID_ORIGIN_DONOR':called}
    exec(compile('\n'.join(statements),'<fixed-origin-control>','exec'),local)
    replacement=local['build']()
    before=original.__code__
    original.__globals__['_UID_ORIGIN_DONOR']=called
    original.__code__=replacement.__code__
else:
    setattr(owner,name,object() if damage=='completion' else
            property(donor) if damage=='holder' else donor)
try:
    try:
        importlib.import_module(target)
    except RuntimeError as failure:
        assert str(failure)=='PAPER_READ_DEFINING_ORIGIN_REQUIRED',str(failure)
    else:
        raise AssertionError('unproven first-import original was adopted')
    assert called==[]
finally:
    if code_case:
        original.__code__=before
        del original.__globals__['_UID_ORIGIN_DONOR']
    else:
        setattr(owner,name,original)
    donor.__globals__.pop('_UID_ORIGIN_DONOR',None)
importlib.import_module(target)
from tests.unit.service.test_native_paper_financial_source import (
    actual_core,actual_unstarted_public_source)
from trader.sys.service.execution_bootstrap import (
    ProductionExecutionBootstrap,_paper_service_operations)
from trader_domain.clock import SystemClock
from trader_domain.contract_family import ContractVenue
clock=SystemClock()
with actual_core(Path(sys.argv[2]),clock) as (settings,store,writer):
    async def healthy():
        async with actual_unstarted_public_source(clock) as source:
            actual=ProductionExecutionBootstrap(settings,store)
            try:
                hub=source._hub
                reads=_paper_service_operations().hub_reads(hub)
                assert reads.tracker is hub._tracker
                assert reads.clock is clock
                assert reads.listing(hub,ContractVenue.USD_M) is None
                assert actual.inputs is None and actual._paper_service is None
                assert vars(store)['_paper'] is None
                assert called==[]
            finally:
                await actual.reap()
    asyncio.run(healthy())
"""


@pytest.mark.parametrize("edge", ["universe", "hub"])
@pytest.mark.parametrize(
    "damage", ["alias", "code", "parent_alias", "parent_code", "completion", "holder"]
)
def test_defining_read_origins_refuse_before_first_downstream_import_and_restore_actual_graph(
    tmp_path: Path, edge: str, damage: str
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
            _COLD_READ_ORIGIN,
            str(PROJECT_ROOT),
            str(tmp_path / "origin"),
            edge,
            damage,
        ],
        cwd=PROJECT_ROOT,
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)


_MODULE_CONSUMER = r"""
import asyncio
from pathlib import Path
import sys
from types import ModuleType
sys.path[:0]=[sys.argv[1],str(Path(sys.argv[1])/'src')]
from tests.support.native_paper_cold import actual_core
from trader.sys.service import paper_service
from trader.admin.ctl import paper_clock_binding
from trader.store import runtime
from trader_domain.clock import SystemClock
assert 'trader.sys.service.execution_bootstrap' not in sys.modules
called=[]
class Donated(ModuleType):
    @property
    def _PAPER_SERVICE_BRIDGE_ORIGINALS(self):
        called.append(True)
        raise AssertionError('module descriptor executed')
    @property
    def _PaperServiceProviderDeclaration(self):
        called.append(True)
        raise AssertionError('module descriptor executed')
offered=paper_clock_binding if sys.argv[3]=='binding' else runtime
clock=SystemClock()
with actual_core(Path(sys.argv[2]),clock) as (settings,store,writer):
    offered.__class__=Donated
    try:
        from trader.sys.service import execution_bootstrap as consumer
        try:
            consumer.ProductionExecutionBootstrap(settings,store)
        except consumer.RuntimeInputsUnavailableError as failure:
            assert str(failure)=='PAPER_SERVICE_BRIDGE_ORIGINALS_REQUIRED'
        else:
            raise AssertionError('foreign module class was consumed')
        assert called==[]
        assert vars(store)['_paper'] is None
    finally:
        offered.__class__=ModuleType
    healthy=consumer.ProductionExecutionBootstrap(settings,store)
    asyncio.run(healthy.reap())
    assert healthy.workers_retired and healthy.disposal_ready
    assert called==[]
"""


@pytest.mark.parametrize("module_name", ["binding", "store"])
def test_actual_consumer_module_type_is_checked_before_descriptor_and_restores(
    tmp_path: Path, module_name: str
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
            _MODULE_CONSUMER,
            str(PROJECT_ROOT),
            str(tmp_path / "module"),
            module_name,
        ],
        cwd=PROJECT_ROOT,
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)


_CLOSED_DECLARATIONS = r"""
import asyncio
from pathlib import Path
import sys
sys.path[:0]=[sys.argv[1],str(Path(sys.argv[1])/'src')]
from trader import marketdata
def refused(operation):
    try:
        operation()
    except RuntimeError as failure:
        assert str(failure)=='PAPER_READ_DEFINING_ORIGIN_REQUIRED'
    else:
        raise AssertionError('incomplete or repeated declaration accepted')
assert 'trader.marketdata.universe' not in sys.modules
assert 'trader.marketdata.session' not in sys.modules
refused(marketdata._declare_native_paper_universe_read_origin)
refused(marketdata._declare_native_paper_hub_read_origin)
from trader.marketdata import universe
refused(marketdata._declare_native_paper_universe_read_origin)
from trader.marketdata import session
refused(marketdata._declare_native_paper_hub_read_origin)
from tests.unit.service.test_native_paper_financial_source import (
    actual_core,actual_unstarted_public_source)
from trader.sys.service.execution_bootstrap import (
    ProductionExecutionBootstrap,_paper_service_operations)
from trader_domain.clock import SystemClock
from trader_domain.contract_family import ContractVenue
clock=SystemClock()
with actual_core(Path(sys.argv[2]),clock) as (settings,store,writer):
    async def healthy():
        async with actual_unstarted_public_source(clock) as source:
            actual=ProductionExecutionBootstrap(settings,store)
            try:
                hub=source._hub
                reads=_paper_service_operations().hub_reads(hub)
                assert reads.tracker is hub._tracker and reads.clock is clock
                assert reads.listing(hub,ContractVenue.USD_M) is None
                assert actual.inputs is None and actual._paper_service is None
                assert vars(store)['_paper'] is None
            finally:
                await actual.reap()
    asyncio.run(healthy())
"""


def test_only_two_completed_defining_origins_can_be_declared_once_and_actual_reads_continue(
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
            _CLOSED_DECLARATIONS,
            str(PROJECT_ROOT),
            str(tmp_path / "declarations"),
        ],
        cwd=PROJECT_ROOT,
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
