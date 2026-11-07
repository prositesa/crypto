"""Retained original paper.db worker lifetime, independent of LIVE/vault custody.

This owner does not manufacture policy, financial data, S9 restoration or entry
ports. Its caller supplies the actual existing PaperRepository and native Clock
configuration; unknown/late publication stays held until physical retirement.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.config.keys import EXEC_REPORT_WAIT_MS, PHASE_5_JOURNAL_KEYS
from trader.config.settings import Settings
from trader.risk.clock_source import OwnedClockConfig
from trader.risk.native_paper import (
    NativePaperBackend,
    NativePaperCalculation,
    NativePaperRiskRepository,
    NativePaperWork,
    NativePaperWorkKind,
    PaperDecisionCalculation,
    PaperExpiryCalculation,
    _issue_native_paper_publisher,
)
from trader.store.repos.paper import PaperRepository
from trader.sys.service.retained_job import RetainedJob
from trader_domain.risk_inputs import NativePaperSourceV2

if TYPE_CHECKING:
    from collections.abc import Callable


@dataclass(frozen=True, slots=True)
class _Outcome:
    """Physical callback result, including an unchanged original interrupt object."""

    value: object = None
    error: BaseException | None = None


class NativePaperRuntime:
    """ONE original retained worker; successful observation is not S9 approval."""

    def __init__(
        self, settings: Settings, paper: PaperRepository, clock_config: OwnedClockConfig
    ) -> None:
        if (
            type(settings) is not Settings
            or type(paper) is not PaperRepository
            or type(clock_config) is not OwnedClockConfig
            or clock_config.clock is not paper.owner.clock
        ):
            raise TypeError("PAPER_RUNTIME_ORIGINAL_OWNERS_REQUIRED")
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
        self._settings, self._values, self._versions = settings, settings.values, settings.versions
        self._paper, self._writer, self._clock = paper, paper.owner, paper.owner.clock
        self._clock_config = clock_config
        self._read_wait, self._report_wait = read_wait, report_wait
        self._loop = asyncio.get_running_loop()
        self._job: RetainedJob[object] = RetainedJob(
            self._clock, wait_ms=max(read_wait, report_wait)
        )
        self._backend: NativePaperBackend | None = None
        self.repository: NativePaperRiskRepository | None = None
        self._startup_result: NativePaperRiskRepository | None = None
        self._closed, self._retired = False, False
        self._starting = False
        self._start_lock = asyncio.Lock()
        self._retirement: asyncio.Task[None] | None = None
        self._failure: BaseException | None = None
        self._timer: asyncio.TimerHandle | None = self._loop.call_later(1.0, self._retain)

    def _retain(self) -> None:
        # Loop custody only: never retry work, alter a deadline, close a borrowed
        # Writer or turn uncertainty into successful retirement. Loop shutdown
        # is not proof that the native work or its resources retired.
        self._timer = None
        if (
            not self._retired
            or self._failure is not None
            or (self.repository is not None and self.repository._works)  # noqa: SLF001 -- Same actual captured native owner.
        ):
            self._timer = self._loop.call_later(1.0, self._retain)

    def require_current_metadata(self) -> None:
        """Thread-safe original lifetime DATA; no Writer wait or readiness grant."""
        if (
            self._closed
            or self._paper.owner is not self._writer
            or self._writer.closed
            or self._writer.clock is not self._clock
            or (self.repository is not None and self.repository._closed)  # noqa: SLF001 -- One original constructor/work observation and actual retirement boundary.
            or self._settings.values is not self._values
            or self._settings.versions is not self._versions
        ):
            raise RuntimeError("PAPER_RUNTIME_LIFETIME_CHANGED")
        backend = self._backend
        if backend is not None:
            backend.check_metadata()

    def require_started_repository(self) -> NativePaperRiskRepository:
        """The SAME observed startup result, never a donor repository or ready bool."""
        self.require_current_metadata()
        result = self._startup_result
        if type(result) is not NativePaperRiskRepository or result is not self.repository:
            raise RuntimeError("PAPER_RUNTIME_ORIGINAL_STARTUP_NOT_OBSERVED")
        return result

    def _current(self) -> None:
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("PAPER_RUNTIME_LIFETIME_CHANGED")
        self.require_current_metadata()

    async def start(self) -> NativePaperRiskRepository | None:  # noqa: C901, PLR0915 -- One original constructor/work observation and actual retirement boundary.
        """Observe the SAME startup job; None is pending, never entry authority."""
        try:
            async with self._start_lock:
                self._current()
                if self._startup_result is not None:
                    return self.require_started_repository()
                if not self._starting:
                    self._starting = True

                    def restore() -> NativePaperRiskRepository:
                        self._paper.initialize_native_risk()
                        backend = self._paper.native_binding()
                        repository = NativePaperRiskRepository(
                            backend, clock_config=self._clock_config
                        )
                        self._backend, self.repository = backend, repository
                        repository.bind_publisher(
                            _issue_native_paper_publisher(
                                self._publish,
                                self._capture,
                                self.close,
                                repository,
                                backend,
                            )
                        )
                        return repository

                    # Only the observation is finite. The original worker/Writer call
                    # reaches actual completion; subsequent observations never restart it.
                    deadline = self._clock.monotonic_ns() + self._report_wait * 1_000_000
                    self._job.start(lambda: self._run(restore), deadline_ns=deadline)
                elif not self._job.uncollected:
                    return self.require_started_repository()
                deadline = self._clock.monotonic_ns() + self._report_wait * 1_000_000
                try:
                    outcome = await self._job.collect(deadline_ns=deadline)
                except TimeoutError:
                    if self._job.last_error is not None or not self._job.uncollected:
                        self._withdraw()
                        self._begin_retirement()
                        raise
                    self._current()
                    return None
                except BaseException:
                    self._withdraw()
                    self._begin_retirement()
                    raise
                self._current()
                if outcome is None and not self._job.uncollected:
                    # Another genuine observer consumed this same terminal startup.
                    return self.require_started_repository()
                if type(outcome) is not _Outcome:
                    self._withdraw()
                    self._begin_retirement()
                    raise RuntimeError("PAPER_RUNTIME_ORIGINAL_STARTUP_OUTCOME_REQUIRED")
                if outcome.error is not None:
                    self._failure = outcome.error
                    self._withdraw()
                    await asyncio.shield(self._begin_retirement())
                    raise outcome.error
                result = outcome.value
                if type(result) is not NativePaperRiskRepository or result is not self.repository:
                    self._withdraw()
                    self._begin_retirement()
                    raise RuntimeError("PAPER_RUNTIME_ORIGINAL_RESTORE_REQUIRED")
                self._startup_result = result
                return result
        except asyncio.CancelledError:
            self._withdraw()
            self._begin_retirement()
            raise

    async def _observe(
        self, operation: Callable[[], object], *, wait_ms: int, work: NativePaperWork | None = None
    ) -> object:
        self._current()
        if self._job.uncollected:
            raise RuntimeError("PAPER_RUNTIME_PREVIOUS_WORK_UNCONFIRMED")
        # Capture ONCE before submitting/awaiting. No clock/horizon renewal.
        deadline = self._clock.monotonic_ns() + wait_ms * 1_000_000
        if work is not None:
            repository = self.repository
            if repository is None or repository._publisher is None:  # noqa: SLF001 -- Original issued work/Store receipt custody.
                raise RuntimeError("PAPER_RUNTIME_ORIGINAL_PUBLISHER_REQUIRED")
            work.arm(repository._publisher, deadline)  # noqa: SLF001 -- Original issued work/Store receipt custody.
        self._job.start(lambda: self._run(operation), deadline_ns=deadline)
        try:
            outcome = await self._job.collect(deadline_ns=deadline)
            self._current()
            if type(outcome) is not _Outcome:
                raise RuntimeError("PAPER_RUNTIME_PHYSICAL_OUTCOME_REQUIRED")  # noqa: TRY301 -- Keep original exception and owned failure/retirement boundary.
            if outcome.error is not None:
                self._failure = outcome.error
                self._withdraw()
                # The callback is already terminal. Reap before propagating an
                # original process interrupt on its original observing Task.
                await asyncio.shield(self._begin_retirement())
                raise outcome.error  # noqa: TRY301 -- Keep original exception and owned failure/retirement boundary.
        except BaseException:
            self._withdraw()
            self._begin_retirement()
            raise
        else:
            return outcome.value

    @staticmethod
    def _run(operation: Callable[[], object]) -> _Outcome:
        try:
            return _Outcome(value=operation())
        except BaseException as failure:  # noqa: BLE001 -- Keep original exception and owned failure/retirement boundary.
            # Never raise SystemExit/KeyboardInterrupt in a separate asyncio
            # retirement Task. Preserve the actual object for its caller.
            return _Outcome(error=failure)

    async def _publish(self, work: NativePaperWork) -> NativePaperCalculation:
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
                    self._read_wait
                    if work._kind is NativePaperWorkKind.EXPIRY  # noqa: SLF001 -- Original issued native work custody.
                    else self._report_wait
                ),
                work=work,
            )
            work.check(caller=True)
            if not isinstance(result, PaperDecisionCalculation | PaperExpiryCalculation):
                raise RuntimeError("PAPER_RUNTIME_ACTUAL_FULL_RESULT_REQUIRED")  # noqa: TRY301, TRY004 -- One closed original native-method/FULL retirement boundary.
        except BaseException:
            self._withdraw()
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
                wait_ms=self._read_wait,
                work=work,
            )
            work.check(caller=True)
            if type(result) is not NativePaperSourceV2:
                raise RuntimeError("PAPER_RUNTIME_ORIGINAL_SOURCE_RESULT_REQUIRED")  # noqa: TRY301 -- One closed original native-method/FULL retirement boundary.
        except BaseException:
            self._withdraw()
            self._begin_retirement()
            raise
        else:
            return result

    def _withdraw(self) -> None:
        self._closed = True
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
            self._withdraw()
        self._retired = self._job.physical_reaped
        repository = self.repository
        if self._retired and repository is not None:
            repository._retire_accounted_work()  # noqa: SLF001 -- Original issued work/Store receipt custody.
            if repository._works and self._failure is None:  # noqa: SLF001 -- Original registered work/physical Store proof.
                self._failure = RuntimeError("PAPER_RUNTIME_WORK_RETIREMENT_UNCONFIRMED")
        if self._retired and self._failure is None and self._timer is not None:
            self._timer.cancel()
            self._timer = None

    async def close(self) -> None:
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("PAPER_RUNTIME_LOOP_CHANGED")
        self._withdraw()
        await asyncio.shield(self._begin_retirement())
        if self._failure is not None:
            raise self._failure
