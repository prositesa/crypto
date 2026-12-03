"""Retained original paper.db worker lifetime, independent of LIVE/vault custody.

This owner does not manufacture policy, financial data, S9 restoration or entry
ports. Its caller supplies the actual existing PaperRepository and native Clock
configuration; unknown/late publication stays held until physical retirement.
"""

from __future__ import annotations

import asyncio
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from threading import Event, Thread
from typing import TYPE_CHECKING, cast

from trader.config.keys import EXEC_REPORT_WAIT_MS, PHASE_5_JOURNAL_KEYS
from trader.config.settings import Settings
from trader.risk.clock_source import OwnedClockConfig
from trader.risk.inputs import RepositoryClock
from trader.risk.native_paper import (
    NativePaperBackend,
    NativePaperPublicationCalculation,
    NativePaperRiskRepository,
    NativePaperWork,
    NativePaperWorkKind,
    PaperDecisionCalculation,
    PaperEntryCalculation,
    PaperExpiryCalculation,
    PaperJournalCalculation,
    PaperObservedCalculation,
    PaperStateCalculation,
    PaperSystemCalculation,
    _bind_system_execution,
    _check_native_paper_journal,
    _check_native_paper_system,
    _enter_system_execution,
    _issue_native_paper_publisher,
    _leave_system_execution,
)
from trader.risk.paper_config import NativePaperConfigurationResult, NativePaperConfigurationWork
from trader.store.repos.paper import PaperRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.power.boot import read_boot_id, valid_boot_id
from trader.sys.service.paper_processing_waits import paper_processing_wait_ms
from trader.sys.service.retained_job import RetainedJob
from trader_domain.paper_financial import PaperFinancialPolicy, PaperFinancialSource
from trader_domain.risk_inputs import NativePaperSourceV2

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.admin.ctl.market_source import BinanceMarketSource
    from trader.store.writer_thread import WriterThread
    from trader.sys.service.paper_clock import NativePaperClockBundle
    from trader.sys.service.paper_configuration import NativePaperConfiguration
    from trader.sys.service.paper_financial_source import NativePaperFinancialSource
    from trader.sys.service.paper_protection import NativePaperProtection
    from trader_domain.risk_state import RiskState


# P5-CONFIG-ACTIVATION-WAIT-20261127: measured native publication exceeded500ms.
# This is the initial configuration operation, with one deadline captured by _observe.
_CONFIGURATION_ACTIVATION_WAIT_MS = 2_000


@dataclass(frozen=True, slots=True)
class _Outcome:
    """Physical callback result, including an unchanged original interrupt object."""

    value: object = None
    error: BaseException | None = None


class NativePaperRuntime:
    """ONE original retained worker; successful observation is not S9 approval."""

    def __init__(
        self,
        settings: Settings,
        paper: PaperRepository | ExecutionStoreRuntime,
        clock_config: OwnedClockConfig,
        *,
        financial_policy: PaperFinancialPolicy | None = None,
        financial_source: PaperFinancialSource | None = None,
    ) -> None:
        if (
            type(settings) is not Settings
            or type(paper) not in (PaperRepository, ExecutionStoreRuntime)
            or type(clock_config) is not OwnedClockConfig
        ):
            raise TypeError("PAPER_RUNTIME_ORIGINAL_OWNERS_REQUIRED")
        self._store: ExecutionStoreRuntime | None = None
        self._paper: PaperRepository | None
        self._writer: WriterThread | None
        self._opened_paper: PaperRepository | None = None
        self._configuration_load: NativePaperConfiguration | None = None
        if isinstance(paper, ExecutionStoreRuntime):
            if (
                type(financial_policy) is not PaperFinancialPolicy
                or financial_source is None
                or clock_config.clock is not paper.clock
            ):
                raise TypeError("PAPER_RUNTIME_ORIGINAL_STORE_OPEN_REQUIRED")
            self._store, self._paper, self._writer = paper, None, None
            self._clock = paper.clock
        else:
            if (
                clock_config.clock is not paper.owner.clock
                or financial_policy is not None
                or financial_source is not None
            ):
                raise TypeError("PAPER_RUNTIME_ORIGINAL_OWNERS_REQUIRED")
            self._paper, self._writer, self._clock = paper, paper.owner, paper.owner.clock
        self._open_policy, self._open_source = financial_policy, financial_source
        from trader.sys.service.paper_financial_source import NativePaperFinancialSource  # noqa: PLC0415 -- Select the native startup variant after this module is defined.

        self._native_source = (
            financial_source if isinstance(financial_source, NativePaperFinancialSource) else None
        )
        reads = tuple(
            key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms"
        )
        if len(reads) != 1:
            raise ValueError("PAPER_RUNTIME_REGISTERED_READ_WAIT_REQUIRED")
        read_wait, report_wait = settings.get(reads[0]), settings.get(EXEC_REPORT_WAIT_MS)
        if (
            type(read_wait) is not int
            or read_wait <= 0
            or type(report_wait) is not int
            or report_wait <= 0
        ):
            raise ValueError("PAPER_RUNTIME_REGISTERED_WAITS_REQUIRED")
        from trader.risk.paper_prepared import _RuntimeMetadata  # noqa: PLC0415 -- Compose the actual already-selected Key without a Risk-to-config dependency.

        self._preparation_metadata = _RuntimeMetadata(reads[0])
        self._settings = settings
        self._clock_config = clock_config
        self._read_wait, self._report_wait = read_wait, report_wait
        self._processing_read_wait = paper_processing_wait_ms(read_wait)
        self._processing_startup_wait = paper_processing_wait_ms(report_wait)
        self._boot_id = valid_boot_id(read_boot_id())
        self._loop = asyncio.get_running_loop()
        self._job: RetainedJob[object] = RetainedJob(
            self._clock,
            wait_ms=max(
                read_wait,
                report_wait,
                self._processing_read_wait,
                self._processing_startup_wait,
                _CONFIGURATION_ACTIVATION_WAIT_MS,
            ),
        )
        self._backend: NativePaperBackend | None = None
        self.repository: NativePaperRiskRepository | None = None
        self._startup_result: NativePaperRiskRepository | None = None
        self._protection: object | None = None
        self._closed, self._retired = False, False
        self._starting = False
        self._start_lock = asyncio.Lock()
        self._retirement: asyncio.Task[None] | None = None
        self._failure: BaseException | None = None
        self._timer: asyncio.TimerHandle | None = self._loop.call_later(1.0, self._retain)

    def native_primary_boot(self) -> str:
        self.require_current_metadata()
        return self._boot_id

    async def _retire_primary_failure(self) -> None:
        self._revoke_exposure()
        await asyncio.shield(self._begin_retirement())

    def _primary_physical_reaped(self) -> bool:
        return (
            self._retired
            and self._job.physical_reaped
            and not (
                self.repository is not None and self.repository._works  # noqa: SLF001 -- Original Runtime owns physical retirement observation.
            )
        )

    def _retain(self) -> None:
        # Loop custody only: never retry work, alter a deadline, close a borrowed
        # Writer or turn uncertainty into successful retirement. Loop shutdown
        # is not proof that the native work or its resources retired.
        self._timer = None
        if (
            not self._retired
            or self._failure is not None
            or (
                self.repository is not None
                and (self.repository._works or self.repository.pending_configuration_work())  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            )
        ):
            self._timer = self._loop.call_later(1.0, self._retain)

    def require_current_metadata(self) -> None:
        """Thread-safe resource lifetime checks; no Writer wait or readiness grant."""
        if (
            self._closed
            or (self._writer is not None and self._writer.closed)
            or (self.repository is not None and self.repository._closed)  # noqa: SLF001 -- Actual native repository lifetime.
        ):
            raise RuntimeError("PAPER_RUNTIME_LIFETIME_CHANGED")
        if self._store is None and self._paper is None:
            raise RuntimeError("PAPER_RUNTIME_LIFETIME_CHANGED")
        if self._backend is not None:
            self._backend.check_metadata()

    def _financial_source(self) -> NativePaperFinancialSource:
        if self._native_source is None:
            raise RuntimeError("PAPER_RUNTIME_ORIGINAL_INITIAL_SOURCE_REQUIRED")
        return self._native_source

    def bind_native_protection(
        self, *, clock_bundle: NativePaperClockBundle, market: BinanceMarketSource
    ) -> NativePaperProtection:
        self._current()
        if self._protection is not None:
            raise RuntimeError("PAPER_PROTECTION_ONCE_RUNTIME_BINDING_REQUIRED")
        self.require_configuration_store()
        self._protection = self._financial_source().construct_protection(self, clock_bundle, market)
        return self.require_native_protection()

    def require_native_protection(self) -> NativePaperProtection:
        self._current()
        self.require_configuration_store()
        return cast(
            "NativePaperProtection",
            self._financial_source().require_protection_producer(self, self._protection),
        )

    def require_started_repository(self) -> NativePaperRiskRepository:
        """The SAME observed startup result, never a donor repository or ready bool."""
        self.require_current_metadata()
        result = self._startup_result
        if type(result) is not NativePaperRiskRepository or result is not self.repository:
            raise RuntimeError("PAPER_RUNTIME_ORIGINAL_STARTUP_NOT_OBSERVED")
        return result

    def require_configuration_store(self) -> ExecutionStoreRuntime:
        """The actual Store which returned this SAME observed native PAPER root."""
        repository = self.require_started_repository()
        store, paper = self.require_opened_configuration_store(), self._opened_paper
        if (
            type(store) is not ExecutionStoreRuntime
            or type(paper) is not PaperRepository
            or paper is not self._paper
            or repository._store._source is not paper  # noqa: SLF001 -- Actual registered native backend origin.
        ):
            raise RuntimeError("PAPER_RUNTIME_ORIGINAL_STORE_RESULT_REQUIRED")
        return store

    def require_opened_configuration_store(self) -> ExecutionStoreRuntime:
        """Actual completed Store constructor origin, not observed startup/ACTIVE."""
        self.require_current_metadata()
        if self._store is None or self._opened_paper is None:
            raise RuntimeError("PAPER_RUNTIME_ORIGINAL_STORE_RESULT_REQUIRED")
        return self._store

    def _current(self) -> None:
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("PAPER_RUNTIME_LIFETIME_CHANGED")
        self.require_current_metadata()

    async def start(self) -> NativePaperRiskRepository | None:  # noqa: C901, PLR0915, PLR0912 -- One original constructor/work observation and actual retirement boundary.
        """Observe the SAME startup job; None is pending, never entry authority."""
        try:
            async with self._start_lock:
                self._current()
                if self._startup_result is not None:
                    return self.require_started_repository()
                if not self._starting:
                    self._starting = True

                    def restore() -> NativePaperRiskRepository:
                        bootstrap_backend: NativePaperBackend | None = None
                        paper = self._paper
                        if paper is None:
                            if self._store is None or self._opened_paper is not None:
                                raise RuntimeError("PAPER_RUNTIME_STORE_OPEN_ALREADY_ISSUED")
                            paper = self._store.open_paper_repository(
                                financial_policy=self._open_policy,
                                financial_source=self._open_source,
                            )
                            # Publish one immutable origin AFTER the actual public
                            # constructor returns. Before it, metadata is pending;
                            # only observing this job may establish started state.
                            self._paper, self._writer = paper, paper.owner
                            self._opened_paper = paper
                            if self._closed:
                                raise RuntimeError("PAPER_RUNTIME_STORE_OPEN_REVOKED")
                            self.require_current_metadata()
                            from trader.sys.service.paper_configuration import (  # noqa: PLC0415 -- This actual Runtime class must be loaded before its native startup supplier.
                                _CONSTRUCT_CONFIGURATION,
                            )

                            self._configuration_load = _CONSTRUCT_CONFIGURATION(self)
                            self.require_current_metadata()
                            # Native-flat only: physical GENESIS belongs to the
                            # original Venue/Repository before original Risk init.
                            # This is the existing retained off-loop worker; it
                            # never waits from Core/PaperWriter or creates a loop.
                            if self._native_source is not None:
                                source = self._native_source
                                source.prepare_runtime(self, paper, self._configuration_load)
                                bootstrap_backend = paper.native_binding()
                                bootstrap_backend.check_metadata()
                                physical = asyncio.run_coroutine_threadsafe(
                                    source.bootstrap(), self._loop
                                )
                                # A disappearing observer never cancels this physical coroutine.
                                physical.result()
                                self.require_current_metadata()
                        paper.initialize_native_risk()
                        paper.result_baseline()
                        backend = paper.native_binding()
                        if bootstrap_backend is not None and backend is not bootstrap_backend:
                            raise RuntimeError("PAPER_RUNTIME_ORIGINAL_BOOTSTRAP_BACKEND_REQUIRED")
                        repository = NativePaperRiskRepository(
                            backend, clock_config=self._clock_config
                        )
                        if bootstrap_backend is not None:
                            self._financial_source().check_restored_runtime(self, repository)
                        self._backend, self.repository = backend, repository
                        repository.bind_publisher(
                            _issue_native_paper_publisher(
                                self._publish,
                                self._capture,
                                self.close,
                                repository,
                                backend,
                                configuration=self._publish_configuration,
                            )
                        )
                        return repository

                    # Only the observation is finite. The original worker/Writer call
                    # reaches actual completion; subsequent observations never restart it.
                    deadline = (
                        self._clock.monotonic_ns() + self._processing_startup_wait * 1_000_000
                    )
                    self._job.start(lambda: self._run(restore), deadline_ns=deadline)
                elif not self._job.uncollected:
                    return self.require_started_repository()
                deadline = self._clock.monotonic_ns() + self._processing_startup_wait * 1_000_000
                try:
                    outcome = await self._job.collect(deadline_ns=deadline)
                except TimeoutError:
                    if self._job.last_error is not None or not self._job.uncollected:
                        self._revoke_exposure()
                        self._begin_retirement()
                        raise
                    self._current()
                    return None
                except BaseException:
                    self._revoke_exposure()
                    self._begin_retirement()
                    raise
                self._current()
                if outcome is None and not self._job.uncollected:
                    # Another genuine observer consumed this same terminal startup.
                    return self.require_started_repository()
                if type(outcome) is not _Outcome:
                    self._revoke_exposure()
                    self._begin_retirement()
                    raise RuntimeError("PAPER_RUNTIME_ORIGINAL_STARTUP_OUTCOME_REQUIRED")
                if outcome.error is not None:
                    self._failure = outcome.error
                    self._revoke_exposure()
                    await asyncio.shield(self._begin_retirement())
                    raise outcome.error
                result = outcome.value
                if type(result) is not NativePaperRiskRepository or result is not self.repository:
                    self._revoke_exposure()
                    self._begin_retirement()
                    raise RuntimeError("PAPER_RUNTIME_ORIGINAL_RESTORE_REQUIRED")
                self._startup_result = result
                if self._configuration_load is not None:
                    try:
                        result.bind_configuration(self._configuration_load)
                    except BaseException:
                        self._startup_result = None
                        self._revoke_exposure()
                        self._begin_retirement()
                        raise
                return result
        except asyncio.CancelledError:
            self._revoke_exposure()
            self._begin_retirement()
            raise

    async def restore_initial_risk(self) -> tuple[RiskState, ...]:
        self._current()
        self.require_started_repository()
        result = await self._financial_source().restore_initial_state(self)
        self._current()
        return result

    async def record_restart_results(self) -> None:
        """Before READY, retain one metadata-only FULL through the actual job owner."""
        self._current()
        repository = self.require_started_repository()
        self.require_configuration_store()
        paper = self._paper
        if paper is None:
            raise RuntimeError("PAPER_RESULT_ORIGINAL_REPOSITORY_REQUIRED")
        resumed = RepositoryClock(repository).now_utc_ns()
        if resumed is None:
            raise RuntimeError("PAPER_RESULT_CORRECTED_RESTART_TIME_REQUIRED")
        deadline = self._clock.monotonic_ns() + self._processing_startup_wait * 1_000_000
        await self._observe(
            lambda: paper.record_restart_results(resumed, deadline_ns=deadline),
            wait_ms=self._processing_startup_wait,
        )
        self._current()

    async def restore_startup_risk(self, *, deadline_ns: int) -> tuple[RiskState, ...]:
        self._current()
        self.require_configuration_store()
        result = await self._financial_source().restore_startup_state(self, deadline_ns=deadline_ns)
        self._current()
        return result

    async def restore_operating_risk(self, *, deadline_ns: int) -> tuple[RiskState, ...]:
        self._current()
        self.require_configuration_store()
        result = await self._financial_source().restore_operating_state(
            self, deadline_ns=deadline_ns
        )
        self._current()
        return result

    async def _observe(  # noqa: C901, PLR0912, PLR0915 -- Keep original retained-job capture and its single physical failure boundary; SYSTEM adds one typed horizon.
        self,
        operation: Callable[[], object],
        *,
        wait_ms: int,
        work: NativePaperWork | NativePaperConfigurationWork | None = None,
    ) -> object:
        self._current()
        if self._job.uncollected:
            raise RuntimeError("PAPER_RUNTIME_PREVIOUS_WORK_UNCONFIRMED")
        # Capture ONCE before submitting/awaiting. No clock/horizon renewal.
        deadline = self._clock.monotonic_ns() + wait_ms * 1_000_000
        if type(work) is NativePaperWork and work._kind is NativePaperWorkKind.ENTRY:  # noqa: SLF001 -- Original entry loan horizon, never renewed by this observation.
            deadline = min(deadline, work.entry(caller=True).deadline_ns)
        elif type(work) is NativePaperWork and work._kind is NativePaperWorkKind.JOURNAL:  # noqa: SLF001 -- Actual registered native operation kind.
            captured = _check_native_paper_journal(work._capture.journal, caller=True)  # noqa: SLF001 -- Original actor-issued work, not a donated numeric horizon.
            deadline = min(
                deadline, deadline if captured.deadline_ns is None else captured.deadline_ns
            )
        elif type(work) is NativePaperWork and work._kind is NativePaperWorkKind.SYSTEM:  # noqa: SLF001 -- Distinct actual no-order SYSTEM capture.
            system = _check_native_paper_system(work._capture.system, caller=True)  # noqa: SLF001 -- Authentic original actor capture, not a donated horizon.
            deadline = min(deadline, system.deadline_ns)
        elif type(work) is NativePaperWork and work._kind is NativePaperWorkKind.READ:  # noqa: SLF001 -- Restrictive bound captured in actual registered READ work before queue.
            bound = work._capture.read_deadline_ns  # noqa: SLF001
            if bound is not None:
                deadline = min(deadline, bound)
        elif (
            type(work) is NativePaperWork
            and work._kind is NativePaperWorkKind.STATE  # noqa: SLF001 -- Same original INITIAL work, carrying only its restrictive caller horizon.
            and work._capture.initial_state is not None  # noqa: SLF001
        ):
            bound = work._capture.initial_deadline_ns  # noqa: SLF001 -- Captured once by the original Source before publication.
            if bound is not None:
                deadline = min(deadline, bound)
        elif (
            type(work) is NativePaperWork
            and work._kind is NativePaperWorkKind.STATE  # noqa: SLF001 -- Same registered report window.
            and work._capture.operating_state is not None  # noqa: SLF001
        ):
            bound = work._capture.operating_deadline_ns  # noqa: SLF001
            if type(bound) is not int:
                raise RuntimeError("PAPER_OPERATING_STATE_ISSUED_HORIZON_REQUIRED")
            deadline = min(deadline, bound)
        if work is not None:
            repository = self.repository
            if repository is None or repository._publisher is None:  # noqa: SLF001 -- Original issued work/Store receipt custody.
                raise RuntimeError("PAPER_RUNTIME_ORIGINAL_PUBLISHER_REQUIRED")
            work.arm(repository._publisher, deadline)  # noqa: SLF001 -- Original issued work/Store receipt custody.
        if type(work) is NativePaperWork and work._kind is NativePaperWorkKind.SYSTEM:  # noqa: SLF001
            gate = Event()
            self._job.start(lambda: self._run_system(work, operation, gate), deadline_ns=deadline)
            try:
                _bind_system_execution(work, self)
            except BaseException:
                self._revoke_exposure()
                self._begin_retirement()
                raise
            finally:
                gate.set()
        elif (
            type(work) is NativePaperWork
            and work._kind is NativePaperWorkKind.STATE  # noqa: SLF001 -- Distinct original registered STATE, never a SYSTEM execution loan.
            and work._capture.operating_state is not None  # noqa: SLF001
        ):
            gate = Event()
            self._job.start(
                lambda: self._run_operating(work, operation, gate), deadline_ns=deadline
            )
            try:
                NativePaperWork._bind_operating_execution(work, self)  # noqa: SLF001 -- Caller-only binding of this actual pending job.
            except BaseException:
                self._revoke_exposure()
                self._begin_retirement()
                raise
            finally:
                gate.set()
        else:
            self._job.start(lambda: self._run(operation), deadline_ns=deadline)
        try:
            outcome = await self._job.collect(deadline_ns=deadline)
            self._current()
            if type(outcome) is not _Outcome:
                raise RuntimeError("PAPER_RUNTIME_PHYSICAL_OUTCOME_REQUIRED")  # noqa: TRY301 -- Keep original exception and owned failure/retirement boundary.
            if outcome.error is not None:
                self._failure = outcome.error
                self._revoke_exposure()
                # This callback is terminal: join its exact publisher pool before
                # delivering the original error on its original observing Task.
                # Full retirement also joins Protection children. A failed child
                # must first receive this error and return through its own finally.
                await self._job.reap()
                raise outcome.error  # noqa: TRY301 -- Keep original exception and owned failure/retirement boundary.
        except BaseException:
            self._revoke_exposure()
            self._begin_retirement()
            raise
        else:
            return outcome.value

    def _capture_system_execution(self) -> tuple[object, ...]:
        self._current()
        job = self._job
        writer = self._writer
        if type(job) is not RetainedJob or writer is None:
            raise RuntimeError("PAPER_SYSTEM_ORIGINAL_JOB_AND_WRITER_REQUIRED")
        pool, future = job._pool, job._native  # noqa: SLF001 -- Actual queued retained work.
        writer_pool = writer._executor  # noqa: SLF001 -- Actual Store Writer executor.
        if (
            type(pool) is not ThreadPoolExecutor
            or type(writer_pool) is not ThreadPoolExecutor
            or type(future) is not Future
        ):
            raise RuntimeError("PAPER_SYSTEM_ORIGINAL_POOL_AND_FUTURE_REQUIRED")
        retained = tuple(pool._threads)  # noqa: SLF001 -- Pending executor owns these real worker threads.
        writer_threads = tuple(writer_pool._threads)  # noqa: SLF001 -- Actual Writer thread, not a caller id.
        if len(retained) != 1 or len(writer_threads) != 1 or future.done():
            raise RuntimeError("PAPER_SYSTEM_PENDING_SINGLE_WORKER_REQUIRED")
        retained_thread, writer_thread = retained[0], writer_threads[0]
        if type(retained_thread) is not Thread or type(writer_thread) is not Thread:
            raise RuntimeError("PAPER_SYSTEM_ORIGINAL_THREAD_REQUIRED")
        retained_id = retained_thread.ident
        writer_id = writer_thread.ident
        if type(retained_id) is not int or type(writer_id) is not int:
            raise RuntimeError("PAPER_SYSTEM_ORIGINAL_NATIVE_THREAD_ID_REQUIRED")
        return (
            self,
            job,
            future,
            pool,
            retained_thread,
            writer_pool,
            writer_thread,
            retained_id,
            writer_id,
        )

    @staticmethod
    def _run_system(
        work: NativePaperWork, operation: Callable[[], object], gate: Event
    ) -> _Outcome:
        gate.wait()
        try:
            token = _enter_system_execution(work)
            try:
                return NativePaperRuntime._run(operation)
            finally:
                _leave_system_execution(token)
        except BaseException as failure:  # noqa: BLE001 -- Original physical error transported to its actual observer.
            return _Outcome(error=failure)

    @staticmethod
    def _run_operating(
        work: NativePaperWork, operation: Callable[[], object], gate: Event
    ) -> _Outcome:
        gate.wait()
        try:
            NativePaperWork._operating_execution_current(work)  # noqa: SLF001 -- No copied Context or SYSTEM grant; actual retained STATE worker only.
            return NativePaperRuntime._run(operation)
        except BaseException as failure:  # noqa: BLE001 -- Preserve the actual physical exception for its original observer.
            return _Outcome(error=failure)

    @staticmethod
    def _run(operation: Callable[[], object]) -> _Outcome:
        try:
            return _Outcome(value=operation())
        except BaseException as failure:  # noqa: BLE001 -- Keep original exception and owned failure/retirement boundary.
            # Never raise SystemExit/KeyboardInterrupt in a separate asyncio
            # retirement Task. Preserve the actual object for its caller.
            return _Outcome(error=failure)

    async def _publish(self, work: NativePaperWork) -> NativePaperPublicationCalculation:
        if type(work) is not NativePaperWork:
            raise RuntimeError("PAPER_RUNTIME_ISSUED_NATIVE_WORK_REQUIRED")
        try:
            self._current()
            backend = self._backend
            if type(backend) is not NativePaperBackend or work._owner is not self.repository:  # noqa: SLF001 -- Exact original native owner/work custody.
                raise RuntimeError("PAPER_RUNTIME_ORIGINAL_PUBLICATION_REQUIRED")  # noqa: TRY301 -- One closed original native-method/FULL retirement boundary.
            work.check(caller=True)
            result = await self._observe(
                lambda: backend.publish(work),
                wait_ms=(
                    self._processing_read_wait
                    if work._kind is NativePaperWorkKind.EXPIRY  # noqa: SLF001 -- Original issued native work custody.
                    else paper_processing_wait_ms(self._report_wait)
                ),
                work=work,
            )
            if not isinstance(
                result,
                PaperDecisionCalculation
                | PaperExpiryCalculation
                | PaperStateCalculation
                | PaperEntryCalculation
                | PaperJournalCalculation
                | PaperObservedCalculation
                | PaperSystemCalculation,
            ):
                raise RuntimeError("PAPER_RUNTIME_ACTUAL_FULL_RESULT_REQUIRED")  # noqa: TRY301, TRY004 -- One closed original native-method/FULL retirement boundary.
            NativePaperWork.check_returned(work, result, caller=True)
        except BaseException:
            self._revoke_exposure()
            self._begin_retirement()
            raise
        else:
            return result

    async def _publish_configuration(
        self, work: NativePaperConfigurationWork
    ) -> NativePaperConfigurationResult:
        if type(work) is not NativePaperConfigurationWork:
            raise RuntimeError("PAPER_RUNTIME_ISSUED_CONFIGURATION_WORK_REQUIRED")
        try:
            self._current()
            backend = self._backend
            if type(backend) is not NativePaperBackend or work._owner is not self.repository:  # noqa: SLF001 -- Exact original native owner/work custody.
                raise RuntimeError("PAPER_RUNTIME_ORIGINAL_CONFIGURATION_REQUIRED")  # noqa: TRY301 -- Concrete original owner/closed work boundary; original algorithms retained.
            work.check(caller=True)
            result = await self._observe(
                lambda: backend.publish(work),
                wait_ms=max(self._read_wait, _CONFIGURATION_ACTIVATION_WAIT_MS),
                work=work,
            )
            work.check(caller=True)
            if type(result) is not NativePaperConfigurationResult:
                raise RuntimeError("PAPER_RUNTIME_ACTUAL_CONFIGURATION_RESULT_REQUIRED")  # noqa: TRY301 -- Concrete original owner/closed work boundary; original algorithms retained.
        except BaseException:
            self._revoke_exposure()
            self._begin_retirement()
            raise
        else:
            return result

    async def _capture(self, work: NativePaperWork) -> NativePaperSourceV2:
        if type(work) is not NativePaperWork:
            raise RuntimeError("PAPER_RUNTIME_ISSUED_NATIVE_WORK_REQUIRED")
        try:
            self._current()
            backend = self._backend
            if type(backend) is not NativePaperBackend or work._owner is not self.repository:  # noqa: SLF001 -- Exact original native owner/work custody.
                raise RuntimeError("PAPER_RUNTIME_ORIGINAL_SOURCE_REQUIRED")  # noqa: TRY301 -- One closed original native-method/FULL retirement boundary.
            work.check(caller=True)
            result = await self._observe(
                lambda: backend._capture(work),  # noqa: SLF001 -- Original retained owner/Clock.
                wait_ms=self._processing_read_wait,
                work=work,
            )
            work.check(caller=True)
            if type(result) is not NativePaperSourceV2:
                raise RuntimeError("PAPER_RUNTIME_ORIGINAL_SOURCE_RESULT_REQUIRED")  # noqa: TRY301 -- One closed original native-method/FULL retirement boundary.
        except BaseException:
            self._revoke_exposure()
            self._begin_retirement()
            raise
        else:
            return result

    def _revoke_exposure(self) -> None:
        self._closed = True
        configuration = self._configuration_load
        if configuration is not None:
            configuration.close()
        repository = self.repository
        if repository is not None:
            repository.close()

    def _begin_retirement(self) -> asyncio.Task[None]:
        if self._retirement is None:
            self._retirement = asyncio.create_task(self._retire())
            self._retirement.add_done_callback(self._observed_retirement)
        return self._retirement

    def _observed_retirement(self, task: asyncio.Task[None]) -> None:
        if task.cancelled():
            if self._failure is None:
                self._failure = RuntimeError("PAPER_RUNTIME_RETIREMENT_CANCELLED")
        else:
            failure = task.exception()
            if failure is not None and self._failure is None:
                self._failure = failure
        if self._failure is not None and self._timer is None and not self._loop.is_closed():
            self._timer = self._loop.call_later(1.0, self._retain)

    async def _retire(self) -> None:
        try:
            outcome = await self._job.quiesce()
            if type(outcome) is _Outcome and outcome.error is not None:
                self._failure = outcome.error
            await self._job.reap()
        finally:
            # Late successful constructors are captured before their worker
            # returns. Restrict them even when the original observer vanished.
            self._revoke_exposure()
        # A canceled observer may have left a retained protection child after
        # the last publisher job. Its actual finally must finish before Runtime
        # can release its Store/Source lifetime.
        if self._protection is not None:
            try:
                await cast("NativePaperProtection", self._protection).close()
            except BaseException as cleanup:
                if self._failure is not None:
                    raise BaseExceptionGroup(
                        "PAPER runtime protection retirement held", [self._failure, cleanup]
                    ) from None
                raise
        self._retired = self._job.physical_reaped
        repository = self.repository
        if self._retired and repository is not None:
            repository._retire_accounted_work()  # noqa: SLF001 -- Original issued work/Store receipt custody.
            if repository._works and self._failure is None:  # noqa: SLF001 -- Original registered work/physical Store proof.
                self._failure = RuntimeError("PAPER_RUNTIME_WORK_RETIREMENT_UNCONFIRMED")
            if repository.pending_configuration_work() and self._failure is None:
                self._failure = RuntimeError("PAPER_RUNTIME_CONFIGURATION_RETIREMENT_UNCONFIRMED")
        if self._retired and self._failure is None and self._timer is not None:
            self._timer.cancel()
            self._timer = None
        if self._retired and self._native_source is not None:
            self._native_source.close()

    async def close(self) -> None:
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("PAPER_RUNTIME_LOOP_CHANGED")
        self._revoke_exposure()
        await asyncio.shield(self._begin_retirement())
        if self._failure is not None:
            raise self._failure
