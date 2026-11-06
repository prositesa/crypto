"""Consumed service lifetime for existing-only native execution inputs.

Public transport creation uses the existing closed Binance composition helpers.
It does not make a credentialed adapter. Other venues require their actual MV21
sources; a Binance public hub never stands in for another venue or active account.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from trader.adapters.base.sbox_verbs import SboxGateReader, StreamHub
from trader.adapters.base.transport import (
    HttpTransport,
    PatternScrubber,
    StreamSettings,
    TransportKind,
    create_stream_transport,
    create_transport,
)
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.adapters.binance.stream_names import BinanceStreamCatalog
from trader.admin.ctl.clock_service import (
    BinanceClockBundle,
    DurableBinanceClockBundle,
    NativeFinancialUnavailableError,
)
from trader.admin.ctl.market_real_wiring import (
    PRODUCTION_STREAM_ORIGINS,
    AsyncioWaiter,
    BinanceMarketWiring,
    BudgetRateSink,
    SystemJitter,
    rest_pool_probe,
)
from trader.admin.ctl.market_source import build_binance_market_source
from trader.admin.ctl.market_wiring import MarketConfig, MarketRuntime
from trader.admin.ctl.public_settings import production_read_settings
from trader.config.keys import REGISTERED_KEYS
from trader.config.settings import Settings
from trader.marketdata.session import HubConfig, HubParts, MarketHub
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.oms_runtime import ExecutionFactory, ExecutionInputs
from trader.sys.service.retained_job import RetainedJob
from trader.sys.service.runtime_inputs import RuntimeInputs, RuntimeInputsUnavailableError
from trader.sys.service.sbox_channel import NativeImageChannelProfile, NativeReadOpener

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from trader_domain.clock import Clock
    from trader_domain.market_models import StreamHost
    from trader_domain.stream_seam import StreamTransport


def _startup_wait(settings: Settings) -> int:
    keys = tuple(key for key in REGISTERED_KEYS if key.name == "exec.report_wait_ms")
    if len(keys) != 1:
        raise RuntimeInputsUnavailableError("REGISTERED_EXECUTION_STARTUP_WAIT_REQUIRED")
    value = settings.get(keys[0])
    if type(value) is not int or value <= 0:
        raise RuntimeInputsUnavailableError("REGISTERED_EXECUTION_STARTUP_WAIT_REFUSED")
    return value


def _observe_close(task: asyncio.Task[None]) -> None:
    if not task.cancelled():
        task.exception()


class ProductionExecutionBootstrap:
    """Actual default factory and market owner; absence stays explicitly unavailable.

    Construction does no Store/network I/O. The service opens Store first and enters
    this public market lifetime before invoking the real ExecutionFactory. Original
    retained jobs keep borrowed Store/transports until actual worker completion.
    """

    def __init__(self, settings: Settings, store: ExecutionStoreRuntime) -> None:
        if type(settings) is not Settings or type(store) is not ExecutionStoreRuntime:
            raise TypeError("NATIVE_EXECUTION_BOOTSTRAP_OWNERS_REQUIRED")
        self._settings, self._store, self._clock = settings, store, store.clock
        self._public = BinanceMarketWiring.production(settings)
        self._config = self._public.market_settings()
        self._read = production_read_settings(settings)
        self.factory = ExecutionFactory(self.open_inputs)
        # Only the fixed protected IMAGE publication supplies expected-peer DATA.
        # Missing/unsafe publication refuses before socket I/O; it is not a slot.
        self._profile = NativeImageChannelProfile(settings, store.clock)
        self._read_opener = NativeReadOpener(
            store.clock, profile_source=self._profile, purpose="gate.read"
        )
        self._stream_opener = NativeReadOpener(
            store.clock, profile_source=self._profile, purpose="stream.attach"
        )
        self.reads = SboxGateReader(self._read_opener, store.clock)
        self.streams = StreamHub(self._stream_opener, store.clock)
        self._restore: RetainedJob[DurableBinanceClockBundle | None] | None = None
        self._inputs_job: RetainedJob[RuntimeInputs] | None = None
        self.inputs: RuntimeInputs | None = None
        self._reaping: asyncio.Task[None] | None = None
        self._closed = False
        self._entered = False
        self._market_closed = False
        self._market_error: BaseException | None = None
        self._http: HttpTransport | None = None
        self._streams: StreamTransport | None = None
        self._hub: MarketHub | None = None

    def closed_now(self) -> bool:
        return self._closed

    @property
    def observation_wait_ms(self) -> int:
        return _startup_wait(self._settings)

    def market_settings(self) -> MarketConfig:
        return self._config

    @asynccontextmanager
    async def runtime(  # noqa: C901, PLR0912, PLR0915 -- One native worker/transport lifetime, independent cleanup.
        self, clock: Clock, *, coinm_host: StreamHost | None = None
    ) -> AsyncIterator[MarketRuntime]:
        if self._closed or self._entered or clock is not self._clock:
            raise RuntimeInputsUnavailableError("NATIVE_MARKET_LIFETIME_CHANGED")
        self._entered = True
        config = self._config if coinm_host is None else self._config.with_coinm_host(coinm_host)
        scrubber = PatternScrubber()
        http = None
        streams = None
        hub = None
        try:
            http = create_transport(
                TransportKind.HTTPX2,
                self._read.transport_settings(allow_plaintext_loopback=False),
                clock,
                scrubber,
            )
            self._http = http
            streams = create_stream_transport(
                StreamSettings(
                    allowed_origins=frozenset(PRODUCTION_STREAM_ORIGINS.values()),
                    allow_plaintext_loopback=False,
                    compression=config.settings.compression,
                ),
                clock,
                scrubber,
            )
            self._streams = streams
            budgets = default_budgets(self._read, clock)
            wait = _startup_wait(self._settings)
            deadline = clock.monotonic_ns() + wait * 1_000_000
            job = RetainedJob[DurableBinanceClockBundle | None](clock, wait_ms=wait)
            self._restore = job

            def restore() -> DurableBinanceClockBundle | None:
                try:
                    return DurableBinanceClockBundle(
                        settings=self._read,
                        transport=http,
                        clock=clock,
                        budgets=budgets,
                        store=self._store,
                    )
                except NativeFinancialUnavailableError:
                    # Typed original absence only: corruption/foreign Store errors propagate.
                    return None

            job.start(restore, deadline_ns=deadline)
            native = await job.quiesce()
            if self.closed_now():
                raise RuntimeInputsUnavailableError("NATIVE_STARTUP_REVOKED")
            bundle = (
                native
                if native is not None
                else BinanceClockBundle(
                    settings=self._read,
                    transport=http,
                    clock=clock,
                    budgets=budgets,
                    states=(),
                    ledgers=(),
                )
            )
            source = build_binance_market_source(bundle)
            pool = budgets[HostKind.FUTURES]
            waiter = AsyncioWaiter(clock)
            hub = MarketHub(
                HubParts(
                    transport=streams,
                    catalog=BinanceStreamCatalog(),
                    decoder=BinanceStreamDecoder(),
                    rest=bundle.metered_rest,
                    clock_service=bundle.service,
                    source_writer=source.writer,
                    clock=clock,
                    waiter=waiter,
                    jitter=SystemJitter(),
                    rate_sink=BudgetRateSink(pool),
                    rest_pool=rest_pool_probe(pool, clock),
                ),
                HubConfig(
                    settings=config.settings,
                    policy=config.policy,
                    origins=PRODUCTION_STREAM_ORIGINS,
                    history=config.history,
                ),
            )
            self._hub = hub
            source.bind(hub)
            if native is not None:
                inputs_job = RetainedJob[RuntimeInputs](clock, wait_ms=wait)
                self._inputs_job = inputs_job
                actual_hub = hub
                inputs_job.start(
                    lambda: RuntimeInputs(self._settings, self._store, native, source, actual_hub),
                    deadline_ns=clock.monotonic_ns() + wait * 1_000_000,
                )
                actual_inputs = await inputs_job.quiesce()
                if type(actual_inputs) is not RuntimeInputs:
                    raise RuntimeInputsUnavailableError("NATIVE_STARTUP_RESULT_MISSING")
                self.inputs = actual_inputs
                if self.closed_now():
                    actual_inputs.revoke()
                    raise RuntimeInputsUnavailableError("NATIVE_STARTUP_REVOKED")
            yield MarketRuntime(
                hub=hub, rest=bundle.market, clock=clock, waiter=waiter, policy=config.policy
            )
        finally:
            # No transport can be released while its native constructor still borrows it.
            failures: list[BaseException] = []
            try:
                await self.reap()
            except BaseException as error:
                if not self.workers_retired:
                    raise
                failures.append(error)
            market_failures: list[BaseException] = []
            if hub is not None:
                try:
                    await hub.stop()
                except BaseException as error:  # noqa: BLE001 -- Preserve failures and attempt independent retirement.
                    market_failures.append(error)
            if streams is not None:
                try:
                    await streams.aclose()
                except BaseException as error:  # noqa: BLE001 -- Preserve failures and attempt independent retirement.
                    market_failures.append(error)
            if http is not None:
                try:
                    await http.aclose()
                except BaseException as error:  # noqa: BLE001 -- Preserve failures and attempt independent retirement.
                    market_failures.append(error)
            if market_failures:
                self._market_error = BaseExceptionGroup(
                    "NATIVE_MARKET_RETIREMENT_UNCONFIRMED", market_failures
                )
                failures.append(self._market_error)
            else:
                self._market_closed = True
                self._http = self._streams = self._hub = None
            if failures:
                raise BaseExceptionGroup("NATIVE_INPUT_LIFETIME_FAILURE", failures)

    def open_inputs(self, settings: Settings, store: ExecutionStoreRuntime) -> ExecutionInputs:
        if self._closed or settings is not self._settings or store is not self._store:
            raise RuntimeInputsUnavailableError("EXECUTION_INPUT_OWNER_CHANGED")
        inputs = self.inputs
        if inputs is None:
            raise RuntimeInputsUnavailableError("EXISTING_NATIVE_FINANCIAL_INPUTS_REQUIRED")
        return inputs.execution_inputs()

    def revoke(self) -> None:
        self._closed = True
        if self.inputs is not None:
            self.inputs.revoke()

    async def _reap(self) -> None:
        self.revoke()
        failures: list[BaseException] = []
        self.streams.close()
        for channel in (self._stream_opener, self._read_opener):
            try:
                await channel.close()
            except BaseException as error:  # noqa: BLE001 -- Retain each actual channel debt.
                failures.append(error)
        try:
            await self._profile.close()
        except BaseException as error:  # noqa: BLE001 -- Native policy FD/pool debt is retained.
            failures.append(error)
        for job in (self._inputs_job, self._restore):
            if job is not None:
                try:
                    await job.reap()
                except BaseException as error:  # noqa: BLE001 -- Preserve failures and attempt independent retirement.
                    failures.append(error)
        if failures:
            raise BaseExceptionGroup("NATIVE_INPUT_WORKER_RETIREMENT_UNCONFIRMED", failures)

    async def reap(self) -> None:
        if self._reaping is None:
            self._reaping = asyncio.create_task(self._reap())
            self._reaping.add_done_callback(_observe_close)
        await asyncio.shield(self._reaping)

    @property
    def workers_retired(self) -> bool:
        return (
            all(job is None or job.physical_reaped for job in (self._restore, self._inputs_job))
            and self._read_opener.release_ready
            and self._stream_opener.release_ready
            and self._profile.release_ready
        )

    @property
    def disposal_ready(self) -> bool:
        return (
            self.workers_retired
            and self._market_error is None
            and (not self._entered or self._market_closed)
        )

    def non_flat(self) -> bool | None:
        # The real Recon protection source has not yet published this observation.
        return None

    def last_protect_verified_ns(self) -> int | None:
        return None
