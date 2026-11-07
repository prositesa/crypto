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
    NativePaperRiskRepository,
    NativePaperWork,
    PaperDecisionCalculation,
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
        self._closed, self._retired = False, False
        self._starting = False
        self._retirement: asyncio.Task[None] | None = None
        self._failure: BaseException | None = None
        self._timer: asyncio.TimerHandle | None = self._loop.call_later(1.0, self._retain)

    def _retain(self) -> None:
        # Loop custody only: never retry work, alter a deadline, close a borrowed
        # Writer or turn uncertainty into successful retirement. Loop shutdown
        # is not proof that the native work or its resources retired.
        self._timer = None
        if not self._retired or self._failure is not None:
            self._timer = self._loop.call_later(1.0, self._retain)

    def _current(self) -> None:
        if (
            asyncio.get_running_loop() is not self._loop
            or self._closed
            or self._paper.owner is not self._writer
            or self._writer.closed
            or self._writer.clock is not self._clock
            or self._settings.values is not self._values
            or self._settings.versions is not self._versions
        ):
            raise RuntimeError("PAPER_RUNTIME_LIFETIME_CHANGED")

    async def start(self) -> NativePaperRiskRepository:
        self._current()
        if self._starting:
            raise RuntimeError("PAPER_RUNTIME_STARTS_ONCE")
        self._starting = True

        def restore() -> NativePaperRiskRepository:
            self._paper.initialize_native_risk()
            backend = self._paper.native_binding()
            repository = NativePaperRiskRepository(backend, clock_config=self._clock_config)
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

        result = await self._observe(restore, wait_ms=self._report_wait)
        self._current()
        if type(result) is not NativePaperRiskRepository or result is not self.repository:
            raise RuntimeError("PAPER_RUNTIME_ORIGINAL_RESTORE_REQUIRED")
        return result

    async def _observe(
        self, operation: Callable[[], object], *, wait_ms: int, work: NativePaperWork | None = None
    ) -> object:
        self._current()
        if self._job.uncollected:
            raise RuntimeError("PAPER_RUNTIME_PREVIOUS_WORK_UNCONFIRMED")
        # Capture ONCE before submitting/awaiting. No clock/horizon renewal.
        deadline = self._clock.monotonic_ns() + wait_ms * 1_000_000
        if work is not None:
            if work._deadline_ns is not None:  # noqa: SLF001 -- Exact original native owner/work custody.
                raise RuntimeError("PAPER_RUNTIME_OPERATION_HORIZON_ALREADY_CAPTURED")
            work._deadline_ns = deadline  # noqa: SLF001 -- Exact original native owner/work custody.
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

    async def _publish(self, work: NativePaperWork) -> PaperDecisionCalculation:
        self._current()
        backend = self._backend
        if type(backend) is not NativePaperBackend or work._owner is not self.repository:  # noqa: SLF001 -- Exact original native owner/work custody.
            raise RuntimeError("PAPER_RUNTIME_ORIGINAL_PUBLICATION_REQUIRED")
        work.check(caller=True)
        result = await self._observe(
            lambda: backend.publish(work), wait_ms=self._report_wait, work=work
        )
        work.check(caller=True)
        if type(result) is not PaperDecisionCalculation:
            raise RuntimeError("PAPER_RUNTIME_ACTUAL_FULL_RESULT_REQUIRED")
        return result

    async def _capture(self, work: NativePaperWork) -> NativePaperSourceV2:
        self._current()
        backend = self._backend
        if type(backend) is not NativePaperBackend or work._owner is not self.repository:  # noqa: SLF001 -- Exact original native owner/work custody.
            raise RuntimeError("PAPER_RUNTIME_ORIGINAL_SOURCE_REQUIRED")
        work.check(caller=True)
        result = await self._observe(
            lambda: backend._capture(work),  # noqa: SLF001 -- Original retained owner/Clock.
            wait_ms=self._read_wait,
            work=work,
        )
        work.check(caller=True)
        if type(result) is not NativePaperSourceV2:
            raise RuntimeError("PAPER_RUNTIME_ORIGINAL_SOURCE_RESULT_REQUIRED")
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

    @staticmethod
    def _observed_retirement(task: asyncio.Task[None]) -> None:
        if not task.cancelled():
            task.exception()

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
