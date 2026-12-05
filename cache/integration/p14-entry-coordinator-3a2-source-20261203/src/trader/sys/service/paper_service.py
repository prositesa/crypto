"""Owned, keyless PAPER startup; successful construction grants no entry.

The service borrows the original public graph and Store.  It retains those
references while its original startup workers, native clock and PAPER market
are alive.  The production caller must retire this owner before disposing its
borrowed public context or Store.  No test owner, callback or ready flag enters
this interface.
"""

from __future__ import annotations

import asyncio
from contextlib import AsyncExitStack
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

from trader.adapters.base.transport.httpx2_transport import Httpx2Transport
from trader.admin.ctl.clock_service import BinanceNativeClockParts
from trader.admin.ctl.market_real_wiring import BinanceMarketWiring
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.config.keys import EXEC_REPORT_WAIT_MS, RUNTIME_DB_BUSY_TIMEOUT_MS
from trader.config.settings import Settings
from trader.risk.native_paper import NativePaperRiskRepository, _native_market_quotes
from trader.risk.paper_config import NativePaperConfigurationOwner
from trader.store.migrate import paper_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import (
    paper_clock,
    paper_execution,
    paper_financial_source,
    paper_recovery,
    paper_runtime,
)
from trader.sys.service.management_execution import NativePaperManagementExecution
from trader.sys.service.management_runtime import (
    NativeManagementJournalOwner,
    NativeManagementRuntime,
)
from trader.sys.service.management_settings import management_settings
from trader.sys.service.paper_financial_source import (
    NativePaperFinancialSource,
    NativePaperFinancialUnavailableError,
)
from trader.sys.service.paper_inputs import (
    NativePaperInputParts,
    NativePaperInputs,
    construct_native_paper_inputs,
    require_native_paper_inputs,
)
from trader.sys.service.paper_processing_waits import paper_processing_wait_ms
from trader.sys.service.retained_job import RetainedJob
from trader_domain.ai_health import UnknownAiHealth
from trader_domain.clock import NS_PER_MS, SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.paper_config import PaperConfigAvailability
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import InstrumentKey, require_binance_segment

if TYPE_CHECKING:
    from typing import Protocol

    from trader.adapters.base.transport import HttpTransport
    from trader.admin.ctl.market_wiring import MarketRuntime
    from trader.execution.engine import ExecutionReport
    from trader.execution.intake import IntakeResult
    from trader.execution.settings_writes import SettingsOutcome
    from trader.risk.clock_source import OwnedClockConfig
    from trader.risk.inputs import AuthoritySource
    from trader.risk.native_paper import NativeQuoteInputs
    from trader.store.repos.paper_entry_used import EntryUsedSourcePage
    from trader.sys.service.paper_clock import NativePaperClockBundle
    from trader.sys.service.paper_entry_recovery import NativePaperEntryUsed
    from trader.sys.service.paper_entry_used import (
        EntryUsedCoreProgressPort,
        EntryUsedGenerationSnapshot,
        EntryUsedReceiver,
        EntryUsedRecoveryCut,
        EntryUsedReplayNeeded,
    )
    from trader.sys.service.paper_execution import NativePaperExecution
    from trader.sys.service.paper_runtime import NativePaperRuntime
    from trader.sys.service.tool_intake import ToolSubmission
    from trader_domain.ai_health import AiHealthPort
    from trader_domain.plan_records import PendingPlanFire
    from trader_domain.risk_intent import TradeIntent

    class _ChildParent(Protocol):
        _paper_service: NativePaperService | None
        _paper_constructing: bool


class NativePaperServiceUnavailableError(ValueError):
    """A real startup dependency or current owner is unavailable."""


class NativePaperServiceRecoveryHeldError(NativePaperServiceUnavailableError):
    """Original persisted obligations keep startup private and unavailable."""


@dataclass(frozen=True, slots=True, eq=False)
class _Inputs:
    settings: Settings
    store: ExecutionStoreRuntime
    public_source: BinanceMarketSource
    public_parts: BinanceNativeClockParts
    wiring: BinanceMarketWiring
    keys: tuple[InstrumentKey, ...]
    clock: SystemClock
    loop: asyncio.AbstractEventLoop
    ai_health: AiHealthPort
    authorities: AuthoritySource | None
    entry_used_receiver: EntryUsedReceiver[object] | None = None
    entry_used: NativePaperEntryUsed | None = None


def _transport_current(transport: HttpTransport, clock: SystemClock) -> None:
    if (
        type(transport) is not Httpx2Transport
        or transport._clock is not clock  # noqa: SLF001 -- Actual borrowed transport clock.
        or transport._closed  # noqa: SLF001 -- A closed public HTTP resource cannot be borrowed.
    ):
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_PUBLIC_TRANSPORT_CHANGED")


def _borrowed_configuration(inputs: _Inputs) -> OwnedClockConfig:
    """Check the public graph and rate-limit budgets once, at construction."""
    parts = inputs.public_parts
    bundle = inputs.public_source._bundle  # noqa: SLF001 -- The borrowed public-source graph.
    hub = inputs.public_source._hub  # noqa: SLF001
    if (
        hub is None
        or inputs.store.clock is not inputs.clock
        or parts._clock is not inputs.clock  # noqa: SLF001
        or bundle._clock is not inputs.clock  # noqa: SLF001
        or hub._clock is not inputs.clock  # noqa: SLF001
        or parts._transport is not bundle._transport  # noqa: SLF001
        or parts._settings != bundle._settings  # noqa: SLF001
        or inputs.wiring._read != bundle._settings  # noqa: SLF001
    ):
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_PUBLIC_GRAPH_CHANGED")
    left, right = parts._budgets, bundle._budgets  # noqa: SLF001 -- Shared budgets prevent exchange ban/rate-limit drift.
    if left.keys() != right.keys() or any(left[host] is not right[host] for host in left):
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_PUBLIC_BUDGETS_CHANGED")
    _transport_current(parts._transport, inputs.clock)  # noqa: SLF001
    return parts.clock_config


_PRISTINE_HOLDS = frozenset(
    {
        "PAPER_FINANCIAL_ENTRY_RESTORE_ADAPTER_UNAVAILABLE",
        "PAPER_FINANCIAL_PRISTINE_GENESIS_REQUIRED",
        "PAPER_FINANCIAL_EXISTING_OBLIGATIONS_REQUIRE_ORIGINAL_ADAPTER",
        "PAPER_INITIAL_STATE_PRISTINE_CURRENT_DAY_REQUIRED",
    }
)


def _observed[T](task: asyncio.Task[T]) -> None:
    if not task.cancelled():
        task.exception()


class NativePaperService:
    """One service lifetime over real producers, with retained startup and close."""

    def __init__(  # noqa: PLR0913 -- Same PAPER owner graph with optional health and authority sources.
        self,
        settings: Settings,
        store: ExecutionStoreRuntime,
        *,
        public_source: BinanceMarketSource,
        public_parts: BinanceNativeClockParts,
        wiring: BinanceMarketWiring,
        keys: tuple[InstrumentKey, ...],
        ai_health: AiHealthPort | None = None,
        authorities: AuthoritySource | None = None,
        entry_used_receiver: EntryUsedReceiver[object] | None = None,
        entry_used: NativePaperEntryUsed | None = None,
    ) -> None:
        if (
            type(settings) is not Settings
            or type(store) is not ExecutionStoreRuntime
            or type(public_source) is not BinanceMarketSource
            or type(public_parts) is not BinanceNativeClockParts
            or type(wiring) is not BinanceMarketWiring
            or type(keys) is not tuple
            or not keys
            or any(type(key) is not InstrumentKey for key in keys)
            or len(set(keys)) != len(keys)
        ):
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_INPUTS_REQUIRED")
        try:
            _ = (*(require_binance_segment(key.segment) for key in keys),)
        except ValueError:
            raise NativePaperServiceUnavailableError(
                "PAPER_SERVICE_ORIGINAL_INPUTS_REQUIRED"
            ) from None
        if any(key.segment is not ContractVenue.USD_M for key in keys):
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_INPUTS_REQUIRED")
        clock = store.clock
        if type(clock) is not SystemClock:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_INPUTS_REQUIRED")
        if entry_used is not None:
            if entry_used_receiver is not None:
                raise NativePaperServiceUnavailableError(
                    "PAPER_SERVICE_ONE_ENTRY_USED_RECEIVER_REQUIRED"
                )
            if entry_used.core is not store._core_owner():  # noqa: SLF001 -- Pure SAME opened Core Writer metadata, never the blocking core_writer getter.
                raise NativePaperServiceUnavailableError(
                    "PAPER_SERVICE_SAME_ENTRY_USED_CORE_REQUIRED"
                )
            entry_used_receiver = entry_used.receiver
        self._inputs = _Inputs(
            settings,
            store,
            public_source,
            public_parts,
            wiring,
            keys,
            clock,
            asyncio.get_running_loop(),
            UnknownAiHealth() if ai_health is None else ai_health,
            authorities,
            entry_used_receiver,
            entry_used,
        )
        self._configuration = _borrowed_configuration(self._inputs)
        self._report_wait = settings.get(EXEC_REPORT_WAIT_MS)
        if type(self._report_wait) is not int or self._report_wait <= 0:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_REGISTERED_WAIT_REQUIRED")
        self._processing_wait = paper_processing_wait_ms(self._report_wait)
        self._preparation: RetainedJob[NativePaperFinancialSource] = RetainedJob(
            self._inputs.clock, wait_ms=self._processing_wait
        )
        self._financial: NativePaperFinancialSource | None = None
        self._runtime: NativePaperRuntime | None = None
        self._clock: NativePaperClockBundle | None = None
        self._market: MarketRuntime | None = None
        self._quote_inputs: NativeQuoteInputs | None = None
        self._preview_inputs: NativePaperInputs | None = None
        self._execution: NativePaperExecution | None = None
        self._management: NativeManagementRuntime | None = None
        self._staged_market: MarketRuntime | None = None
        self._staged_inputs: (
            tuple[NativeQuoteInputs, NativePaperInputs, NativePaperExecution] | None
        ) = None
        self._contexts = AsyncExitStack()
        self._startup: asyncio.Task[NativePaperRuntime | None] | None = None
        self._retirement: asyncio.Task[None] | None = None
        self._closed = False
        self._preparation_deadline: int | None = None
        self._entry_used_deadline: int | None = None
        self._runtime_job: object | None = None

    def _current(self) -> _Inputs:
        inputs = self._inputs
        if self._closed or asyncio.get_running_loop() is not inputs.loop:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_LIFETIME_CHANGED")
        _transport_current(inputs.public_parts._transport, inputs.clock)  # noqa: SLF001 -- The public HTTP loan must remain open.
        return inputs

    def _prepare(self) -> NativePaperFinancialSource:
        """The original same Store opens paper.db before its once-only repository."""
        inputs = self._inputs
        if self._closed:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_STARTUP_REVOKED")
        _transport_current(inputs.public_parts._transport, inputs.clock)  # noqa: SLF001 -- Off-loop preparation retains the same HTTP loan.
        inputs.store.open_paper(
            paper_database_settings(
                inputs.settings.bootstrap.data_path(),
                busy_timeout_ms=inputs.settings.get(RUNTIME_DB_BUSY_TIMEOUT_MS),
            )
        )
        if self._closed:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_STARTUP_REVOKED")
        deadline = self._preparation_deadline
        if deadline is None:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_DEADLINE_REQUIRED")
        return paper_financial_source.load_native_flat_financial_source(
            inputs.settings,
            inputs.store,
            inputs.public_source,
            inputs.keys,
            deadline_ns=deadline,
            authorities=inputs.authorities,
        )

    async def _stage_inputs(
        self,
        inputs: _Inputs,
        runtime: NativePaperRuntime,
        repository: NativePaperRiskRepository,
    ) -> None:
        """Construct the same private consumers before recovery, without publication."""
        if self._staged_inputs is not None:
            return
        if self._clock is None:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_CLOCK_REQUIRED")
        self._staged_market = await self._contexts.enter_async_context(
            inputs.wiring.paper_runtime(self._clock)
        )
        self._current()
        _quote_source = _market_source(self._staged_market)
        runtime.bind_native_protection(clock_bundle=self._clock, market=_quote_source)
        self._current()
        # The native PAPER repository is distinct from the earlier public/Core
        # controller. Publish its own original filters before native collection.
        await _quote_source._bundle.market.fetch_instrument_risk(  # noqa: SLF001 -- This native source's public client.
            ContractVenue.USD_M
        )
        self._current()
        # Starting/watching the actual native Hub belongs to the production
        # caller's original public-data ordering, not an invented readiness loop.
        _service_quote_inputs(self, repository, _quote_source, runtime)
        staged = _staged_service_inputs(self)
        if staged is None:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_STAGED_INPUTS_REQUIRED")
        await staged[2].recover_before_s9()

    async def _start(self) -> NativePaperRuntime | None:
        inputs = self._current()
        if self._financial is None:
            if not self._preparation.uncollected:
                self._preparation_deadline = (
                    inputs.clock.monotonic_ns() + self._processing_wait * NS_PER_MS
                )
                self._preparation.start(
                    self._prepare,
                    deadline_ns=self._preparation_deadline,
                )
            financial = await self._preparation.quiesce()
            if type(financial) is not NativePaperFinancialSource:
                raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_SOURCE_REQUIRED")
            self._financial = financial
        self._current()
        if self._runtime is None:
            self._runtime = paper_runtime.NativePaperRuntime(
                inputs.settings,
                inputs.store,
                self._configuration,
                financial_policy=self._financial.policy,
                financial_source=self._financial,
            )
            self._runtime_job = self._runtime._job  # noqa: SLF001 -- Retain the real physical job through retirement.
        runtime = self._runtime
        repository = await runtime.start()
        self._current()
        if repository is None:
            return None
        if type(repository) is not NativePaperRiskRepository:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_REPOSITORY_REQUIRED")
        if self._clock is None:
            self._clock = paper_clock.NativePaperClockBundle(
                parts=inputs.public_parts, runtime=runtime
            )
            await self._clock.service.calibrate_adapter()
        self._current()
        await self._stage_inputs(inputs, runtime, repository)
        self._current()
        await runtime.record_restart_results()
        self._current()
        try:
            deadline = inputs.clock.monotonic_ns() + self._processing_wait * NS_PER_MS
            await runtime.restore_startup_risk(deadline_ns=deadline)
        except (
            NativePaperFinancialUnavailableError,
            paper_recovery.NativePaperRecoveryHeldError,
        ) as failure:
            if (
                isinstance(failure, NativePaperFinancialUnavailableError)
                and str(failure) not in _PRISTINE_HOLDS
            ):
                raise
            # Preserve the original refusal and stored history. No alternate
            # restore, GENESIS, reset, synthetic facts or old approval is issued.
            raise NativePaperServiceRecoveryHeldError(str(failure)) from failure
        self._current()
        configuration = repository.paper_configuration(RiskBook.PAPER)
        if type(configuration) is not NativePaperConfigurationOwner:
            raise NativePaperServiceUnavailableError(
                "PAPER_SERVICE_ORIGINAL_CONFIGURATION_REQUIRED"
            )
        activated = await configuration.activate_initial_async()
        self._current()
        if activated.availability is not PaperConfigAvailability.ACTIVE:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_CONFIGURATION_HELD")
        await _recover_entry_used(self)
        self._current()
        _publish_service_inputs(self)
        return runtime

    async def start(self, *, deadline_ns: int | None = None) -> NativePaperRuntime | None:
        """Observe one retained owner; None never means READY or another constructor."""
        self._current()
        task = self._startup
        observe_pending = (
            task is not None
            and task.done()
            and not task.cancelled()
            and task.exception() is None
            and task.result() is None
        )
        if task is None or observe_pending:
            if self._inputs.entry_used is not None and self._entry_used_deadline is None:
                now = self._inputs.clock.monotonic_ns()
                if type(deadline_ns) is not int or deadline_ns <= now:
                    raise NativePaperServiceUnavailableError(
                        "PAPER_SERVICE_ENTRY_USED_ORIGINAL_H_REQUIRED"
                    )
                self._entry_used_deadline = deadline_ns
            task = asyncio.create_task(self._start())
            task.add_done_callback(_observed)
            self._startup = task
        try:
            async with asyncio.timeout(self._processing_wait * NS_PER_MS / 1_000_000_000):
                return await asyncio.shield(task)
        except TimeoutError:
            if task.done():
                return task.result()
            return None

    @property
    def runtime(self) -> NativePaperRuntime | None:
        self._current()
        if self._market is None:
            return None  # Keep the actual pending constructor retained, without exposing it.
        runtime = self._runtime
        if runtime is not None:
            runtime.require_current_metadata()
        return runtime

    @property
    def clock_bundle(self) -> NativePaperClockBundle | None:
        self._current()
        if self._market is None:
            return None
        clock = self._clock
        if clock is not None:
            clock.require_current_metadata()
        return clock

    @property
    def market_runtime(self) -> MarketRuntime | None:
        self._current()
        if self._clock is not None:
            self._clock.require_current_metadata()
        return self._market

    @property
    def quote_inputs(self) -> NativeQuoteInputs | None:
        """The original native quote DATA owner; its existence grants no readiness."""
        self._current()
        return self._quote_inputs

    @property
    def preview_inputs(self) -> NativePaperInputs | None:
        """The real native preview composition, with unknown facts kept unknown."""
        self._current()
        preview = self._preview_inputs
        if preview is not None:
            require_native_paper_inputs(preview, self._runtime, self._quote_inputs)
        return preview

    @property
    def execution(self) -> tuple[bool, int] | None:
        """Detached state of the private owner, never an executable owner reference."""
        owner = _service_execution_owner(self)
        if owner is None:
            return None
        return owner.state()

    @property
    def entry_used_replay_needed(self) -> EntryUsedReplayNeeded | None:
        """SAME active actor's recovery DATA; absence/disablement is no Core FULL proof."""
        return _required_service_execution(self).entry_used_replay_needed

    def entry_used_generation_snapshot(self) -> EntryUsedGenerationSnapshot:
        return _required_service_execution(self).entry_used_generation_snapshot()

    def clear_entry_used_replay(
        self,
        snapshot: EntryUsedGenerationSnapshot,
        *,
        page: EntryUsedSourcePage,
        progress: EntryUsedCoreProgressPort | None,
        paper_ack: tuple[int, int] | None,
    ) -> EntryUsedRecoveryCut:
        return _required_service_execution(self).clear_entry_used_replay(
            snapshot, page=page, progress=progress, paper_ack=paper_ack
        )

    async def start_execution(self) -> None:
        """Start the SAME native Hub and actual paired MARKET before admission."""
        owner = _required_service_execution(self)
        await owner.start()

    async def submit(
        self,
        intent: TradeIntent,
        *,
        deadline_ns: int,
        pending_plan_fire: PendingPlanFire | None = None,
    ) -> ExecutionReport:
        """Run one retained original PRIMARY request through this service's actors."""
        owner = _required_service_execution(self)
        if pending_plan_fire is not None:
            return await owner.submit(
                intent, deadline_ns=deadline_ns, pending_plan_fire=pending_plan_fire
            )
        return await owner.submit(intent, deadline_ns=deadline_ns)

    async def submit_tool(self, intent: TradeIntent, *, deadline_ns: int) -> ToolSubmission:
        owner = _required_service_execution(self)
        return await owner.submit_tool(intent, deadline_ns=deadline_ns)

    async def evaluate(self, intent: TradeIntent, *, deadline_ns: int) -> IntakeResult:
        """Collect through the owned intake after an actual paired MARKET observation."""
        owner = _required_service_execution(self)
        return await owner.evaluate(intent, deadline_ns=deadline_ns)

    async def prepare_settings(self, intent: TradeIntent, *, deadline_ns: int) -> SettingsOutcome:
        """Prepare settings with the original records and the SAME retained parent."""
        owner = _required_service_execution(self)
        return await owner.prepare_settings(intent, deadline_ns=deadline_ns)

    async def _close_runtime(self, errors: list[BaseException]) -> None:
        runtime = self._runtime
        if runtime is None:
            if self._financial is not None:
                self._financial.close()
            return
        try:
            await runtime.close()
        except BaseException as failure:  # noqa: BLE001 -- Preserve actual retirement failure while checking physical reap before releasing borrowers.
            errors.append(failure)
        if type(self._runtime_job) is not RetainedJob or not self._runtime_job.physical_reaped:
            errors.append(RuntimeError("PAPER_SERVICE_PHYSICAL_WORKER_UNRETIRED"))
            raise BaseExceptionGroup("PAPER service worker retirement unconfirmed", errors)

    async def _close(self) -> None:
        errors: list[BaseException] = []
        task = self._startup
        if task is not None:
            try:
                await asyncio.shield(task)
            except BaseException as failure:  # noqa: BLE001 -- Startup failure remains observable while its physical preparation is drained.
                errors.append(failure)
        try:
            financial = await self._preparation.quiesce()
            if financial is not None and self._financial is None:
                self._financial = financial
        except BaseException as failure:  # noqa: BLE001 -- Retire the real preparation even when its result failed.
            errors.append(failure)
        await self._preparation.reap()
        await _quiesce_entry_used(self, errors)
        await _close_service_execution(self, errors)
        quotes = await _quiesce_service_preview_inputs(self)
        if self._financial is not None:
            # The Source owns retained work before Runtime._job exists too.
            # A failed drain keeps all borrowed clocks, contexts and HTTP alive.
            await self._financial.quiesce_economic()
        try:
            if quotes is not None:
                await quotes.quiesce()
            # This context owns Hub/streams and borrows the native Clock/Runtime.
            # Retire those consumers before their borrowed providers.
            await self._contexts.aclose()
        except BaseException as failure:
            errors.append(failure)
            raise BaseExceptionGroup(
                "PAPER service market retirement unconfirmed", errors
            ) from failure
        if self._clock is not None:
            try:
                await self._clock.quiesce()
            except BaseException as failure:
                errors.append(failure)
                # An unretired clock loan still borrows Runtime/HTTP. Keeping
                # this failed retirement and its references is physical debt.
                raise BaseExceptionGroup(
                    "PAPER service clock retirement unconfirmed", errors
                ) from failure
        # A failure never permits premature release of borrowed Store/HTTP. The
        # native Runtime.close itself retains and joins its actual physical job.
        await self._close_runtime(errors)
        if len(errors) == 1:
            raise errors[0]
        if errors:
            raise BaseExceptionGroup("PAPER service retirement failures", errors)

    async def close(self) -> None:
        """Retain actual retirement when its observer is cancelled."""
        inputs = self._inputs
        if asyncio.get_running_loop() is not inputs.loop:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_LOOP_CHANGED")
        self._closed = True
        if inputs.entry_used is not None:
            inputs.entry_used.stop()
        if self._retirement is None:
            self._retirement = asyncio.create_task(self._close())
            self._retirement.add_done_callback(_observed)
        await asyncio.shield(self._retirement)


async def _recover_entry_used(owner: NativePaperService) -> None:
    pipeline = owner._inputs.entry_used  # noqa: SLF001 -- Original startup owns its configured metadata borrower.
    if pipeline is None:
        return
    deadline = owner._entry_used_deadline  # noqa: SLF001 -- The caller's SAME immutable operation H.
    if deadline is None:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ENTRY_USED_ORIGINAL_H_REQUIRED")
    try:
        await pipeline.recover(deadline_ns=deadline)
    except Exception as failure:  # noqa: BLE001 -- Auxiliary debt never changes the financial result.
        pipeline.record_error(failure)


async def _quiesce_entry_used(owner: NativePaperService, errors: list[BaseException]) -> None:
    pipeline = owner._inputs.entry_used  # noqa: SLF001 -- Retire before original actor/Source/Store borrowers.
    if pipeline is None:
        return
    try:
        await pipeline.quiesce()
    except BaseException as failure:
        errors.append(failure)
        raise BaseExceptionGroup("PAPER ENTRY recovery retirement unconfirmed", errors) from failure


async def _quiesce_service_preview_inputs(owner: NativePaperService) -> NativeQuoteInputs | None:
    preview = owner._preview_inputs  # noqa: SLF001 -- Retire published or still-private staged borrowers.
    if preview is None and owner._staged_inputs is not None:  # noqa: SLF001
        preview = owner._staged_inputs[1]  # noqa: SLF001
    if preview is None:
        return None
    quotes = preview.parts.quotes
    await preview.quiesce()
    return quotes


def _market_source(market: MarketRuntime) -> BinanceMarketSource:
    source = market.native_source
    if source is None:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_EXECUTION_MARKET_REQUIRED")
    return source


def _service_quote_inputs(
    owner: NativePaperService,
    repository: NativePaperRiskRepository,
    source: BinanceMarketSource,
    runtime: NativePaperRuntime,
) -> NativePaperRuntime:
    inputs = owner._current()  # noqa: SLF001 -- One actual service lifetime.
    financial, market, clock = owner._financial, owner._staged_market, owner._clock  # noqa: SLF001
    if financial is None or market is None or clock is None or _market_source(market) is not source:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_EXECUTION_MARKET_REQUIRED")
    quotes = _native_market_quotes(source, None, repository, inputs.clock)
    preview = construct_native_paper_inputs(
        NativePaperInputParts(
            inputs.settings,
            runtime,
            source,
            quotes,
            inputs.keys,
            inputs.clock,
            financial.policy,
            inputs.ai_health,
            local_execution=lambda: _local_paper_execution(owner),
        )
    )
    require_native_paper_inputs(preview, runtime, quotes)
    from trader.sys.service.brain import _CoreContextIdentityReader  # noqa: PLC0415 -- Construct the existing native reader after the service graph is live.

    journal = NativeManagementJournalOwner(
        inputs.settings, inputs.store, identity=_CoreContextIdentityReader()
    )
    management_execution = NativePaperManagementExecution(
        core=journal, protection=runtime.require_native_protection(), risk=preview.risk
    )
    management = NativeManagementRuntime(
        journal_owner=journal,
        clock=clock.exchange_time,
        risk=preview.risk,
        execution=management_execution,
        stop_interval_ns=management_settings(inputs.settings).stop_interval_ns,
    )
    management_execution.bind_runtime(management)
    # Own the resource before the next constructor can fail during staging.
    owner._management = management  # noqa: SLF001 -- One service lifetime owns this same runtime.
    execution = paper_execution.NativePaperExecution(
        runtime,
        preview,
        clock,
        financial,
        market.hub,
        authorities=inputs.authorities,
        management=management,
        entry_used_receiver=inputs.entry_used_receiver,
    )
    owner._staged_inputs = (quotes, preview, execution)  # noqa: SLF001 -- Private until S9 and activation finish.
    if inputs.entry_used is not None:
        paper = runtime._paper  # noqa: SLF001 -- SAME original runtime owns paper.db; no new repository/Writer.
        if paper is None:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ENTRY_USED_SOURCE_REQUIRED")
        inputs.entry_used.bind(execution, paper)
    return runtime


def _local_paper_execution(owner: NativePaperService) -> NativePaperExecution | None:
    """Read the actual local write owner, including the same graph staged during startup."""
    owner._current()  # noqa: SLF001 -- The service owns this resource lifetime.
    execution = owner._execution  # noqa: SLF001
    if execution is None and owner._staged_inputs is not None:  # noqa: SLF001
        execution = owner._staged_inputs[2]  # noqa: SLF001
    return execution


def _staged_service_inputs(
    owner: NativePaperService, *, retiring: bool = False
) -> tuple[NativeQuoteInputs, NativePaperInputs, NativePaperExecution] | None:
    staged = owner._staged_inputs  # noqa: SLF001 -- Only this service constructs its staged consumers.
    if staged is not None:
        staged[2]._current(retiring=retiring)  # noqa: SLF001 -- Actual execution lifetime.
    return staged


def _publish_service_inputs(owner: NativePaperService) -> None:
    staged = _staged_service_inputs(owner)
    if staged is None:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_STAGED_INPUTS_REQUIRED")
    owner._market = owner._staged_market  # noqa: SLF001 -- Publish the same staged graph after S9.
    owner._quote_inputs, owner._preview_inputs, owner._execution = staged  # noqa: SLF001
    owner._staged_inputs = None  # noqa: SLF001
    owner._staged_market = None  # noqa: SLF001


def _service_execution_owner(owner: NativePaperService) -> NativePaperExecution | None:
    owner._current()  # noqa: SLF001 -- Actual service lifetime.
    return owner._execution  # noqa: SLF001


def _required_service_execution(owner: NativePaperService) -> NativePaperExecution:
    execution = _service_execution_owner(owner)
    if execution is None:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_EXECUTION_REQUIRED")
    return execution


async def _close_service_execution(owner: NativePaperService, errors: list[BaseException]) -> None:
    staged = _staged_service_inputs(owner, retiring=True)
    execution = owner._execution if staged is None else staged[2]  # noqa: SLF001
    if execution is not None:
        try:
            errors.extend(await execution.drain())
        except BaseException as failure:
            errors.append(failure)
            raise BaseExceptionGroup("PAPER execution retirement unconfirmed", errors) from failure
    management = owner._management  # noqa: SLF001 -- Keep Core alive until original PAPER callers finish.
    if management is not None:
        try:
            await management.close()
        except BaseException as failure:
            errors.append(failure)
            raise BaseExceptionGroup("PAPER management retirement unconfirmed", errors) from failure
        if not management.release_ready:
            retirement_error = NativePaperServiceUnavailableError(
                "PAPER_MANAGEMENT_RETIREMENT_UNCONFIRMED"
            )
            errors.append(retirement_error)
            raise BaseExceptionGroup(
                "PAPER management retirement unconfirmed", errors
            ) from retirement_error
        owner._management = None  # noqa: SLF001 -- Closed before borrowed clock/Store resources.


def _construct_service_child(  # noqa: PLR0913 -- The existing parent owns one child with explicit public inputs.
    parent: object,
    settings: Settings,
    store: ExecutionStoreRuntime,
    *,
    public_source: BinanceMarketSource,
    public_parts: BinanceNativeClockParts,
    wiring: BinanceMarketWiring,
    keys: tuple[InstrumentKey, ...],
    ai_health: AiHealthPort | None = None,
    authorities: AuthoritySource | None = None,
) -> NativePaperService:
    if getattr(parent, "_paper_constructing", False):
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_CHILD_CONSTRUCTION_PENDING")
    if _service_child(parent) is not None:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_CHILD_CONSTRUCTION_ONCE")
    state = cast("_ChildParent", parent)
    state._paper_constructing = True  # noqa: SLF001 -- This helper owns the parent's child lifecycle.
    try:
        service = NativePaperService(
            settings,
            store,
            public_source=public_source,
            public_parts=public_parts,
            wiring=wiring,
            keys=keys,
            ai_health=ai_health,
            authorities=authorities,
        )
        state._paper_service = service  # noqa: SLF001
        return service
    finally:
        state._paper_constructing = False  # noqa: SLF001


def _service_child(parent: object) -> NativePaperService | None:
    if getattr(parent, "_paper_constructing", False):
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_CHILD_CONSTRUCTION_PENDING")
    return cast("NativePaperService | None", getattr(parent, "_paper_service", None))
