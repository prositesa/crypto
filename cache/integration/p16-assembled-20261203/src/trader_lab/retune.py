"""Run the registered P15 grid through the original P12 recorded worker.

The privileged P12 launcher retains descriptor ownership, process isolation and
delivery. This bounded, sequential worker loop starts no process, opens no file
and writes no database. Actual worker observations survive failure/cancellation.
P12 currently returns incomplete kernel evidence, so every such execution remains
a FailedTrial; no seal, metric, successful trial or activation is manufactured.
"""

from asyncio import CancelledError
from collections.abc import Callable
from dataclasses import dataclass

from trader_domain.clock import Clock
from trader_domain.lab_ledger import FailedTrial, Registration, TrialOutcome
from trader_domain.lab_retune_grid import RETUNE_GRID_POLICY
from trader_domain.lab_spec import JobSpec
from trader_domain.lab_vocab import INT64_MAX
from trader_lab.worker import WorkerOutput, WorkerRequest, run_worker


@dataclass(frozen=True, slots=True)
class RetuneExecution:
    outcomes: tuple[TrialOutcome, ...]
    worker_outputs: tuple[WorkerOutput, ...]


class RetuneCancelledError(CancelledError):
    """Cancellation retains all completed observations and the terminal roster."""

    def __init__(self, result: RetuneExecution) -> None:
        super().__init__("retune execution cancelled")
        self.result = result


class RetuneInterruptedError(KeyboardInterrupt):
    """A process interruption retains completed observations for its caller."""

    def __init__(self, result: RetuneExecution) -> None:
        super().__init__("retune execution interrupted")
        self.result = result


class RetuneExecutionError(RuntimeError):
    """An unexpected worker/cancellation-source error remains visible with results."""

    def __init__(self, result: RetuneExecution) -> None:
        super().__init__("retune execution failed before the registered grid finished")
        self.result = result


def _deadline(value: int) -> None:
    if type(value) is not int or not 0 <= value <= INT64_MAX:
        raise ValueError("retune deadlines are explicit immutable nanosecond integers")


def _failed(job: JobSpec, output: WorkerOutput) -> FailedTrial:
    if output.status == "CANCELLED":
        return FailedTrial(job=job, outcome="ABORTED", reason="P12_WORKER_CANCELLED")
    if output.status == "TIMED_OUT":
        return FailedTrial(job=job, outcome="ABORTED", reason="P12_WORKER_TIMED_OUT")
    reason = "P12_WORKER_INCOMPLETE" if output.status == "INCOMPLETE" else "P12_WORKER_ERROR"
    return FailedTrial(job=job, outcome="FAILED", reason=reason)


class RetuneStudy:
    """One single-use registered grid, using the caller's original absolute budgets."""

    def __init__(
        self,
        registration: Registration,
        jobs: tuple[JobSpec, ...],
        clock: Clock,
        *,
        deadline_utc_ns: int,
        deadline_mono_ns: int,
    ) -> None:
        if type(registration) is not Registration or type(jobs) is not tuple:
            raise TypeError("retune execution requires the original registration and jobs")
        if not 0 < len(jobs) <= RETUNE_GRID_POLICY.max_candidates:
            raise ValueError("retune execution has a bounded nonempty candidate roster")
        if any(type(job) is not JobSpec for job in jobs):
            raise TypeError("retune execution uses the existing JobSpec records")
        registration.require_jobs(jobs)
        _deadline(deadline_utc_ns)
        _deadline(deadline_mono_ns)
        self.registration = registration
        self.jobs = tuple(sorted(jobs, key=lambda job: job.trial_ref))
        self.clock = clock
        self._deadline_utc_ns = deadline_utc_ns
        self._deadline_mono_ns = deadline_mono_ns
        self._used = False

    @property
    def deadline_utc_ns(self) -> int:
        return self._deadline_utc_ns

    @property
    def deadline_mono_ns(self) -> int:
        return self._deadline_mono_ns

    def _requests(self, requests: tuple[WorkerRequest, ...]) -> None:
        if type(requests) is not tuple or len(requests) != len(self.jobs):
            raise ValueError("worker requests cover the exact registered candidate roster")
        for job, request in zip(self.jobs, requests, strict=True):
            if type(request) is not WorkerRequest:
                raise TypeError("retune execution uses original P12 WorkerRequest records")
            if request.job_sha256 != job.digest():
                raise ValueError("worker request retains the independently registered JobSpec hash")
            if (
                request.deadline_utc_ns > self.deadline_utc_ns
                or request.deadline_mono_ns > self.deadline_mono_ns
            ):
                raise ValueError("a candidate cannot extend the original study processing deadline")

    def _aborted(
        self,
        outcomes: list[TrialOutcome],
        outputs: list[WorkerOutput],
        reason: str,
    ) -> RetuneExecution:
        remaining = tuple(
            FailedTrial(job=job, outcome="ABORTED", reason=reason)
            for job in self.jobs[len(outcomes) :]
        )
        return RetuneExecution((*outcomes, *remaining), tuple(outputs))

    def run(
        self,
        requests: tuple[WorkerRequest, ...],
        *,
        cancelled: Callable[[], bool],
    ) -> RetuneExecution:
        """Execute real immutable recipes; borrowed descriptors remain caller-owned."""
        if self._used:
            raise ValueError("one retune study is one single-use worker execution")
        self._requests(requests)
        self._used = True
        outcomes: list[TrialOutcome] = []
        outputs: list[WorkerOutput] = []
        try:
            for job, request in zip(self.jobs, requests, strict=True):
                if cancelled():
                    return self._aborted(outcomes, outputs, "RETUNE_CANCELLED")
                if (
                    self.clock.now_utc_ns() >= self.deadline_utc_ns
                    or self.clock.monotonic_ns() >= self.deadline_mono_ns
                ):
                    return self._aborted(outcomes, outputs, "RETUNE_DEADLINE")
                output = run_worker(request, self.clock, cancelled)
                outputs.append(output)
                outcomes.append(_failed(job, output))
                if output.status == "CANCELLED":
                    return self._aborted(outcomes, outputs, "RETUNE_CANCELLED")
        except CancelledError as error:
            raise RetuneCancelledError(
                self._aborted(outcomes, outputs, "RETUNE_CANCELLED")
            ) from error
        except KeyboardInterrupt as error:
            raise RetuneInterruptedError(
                self._aborted(outcomes, outputs, "RETUNE_INTERRUPTED")
            ) from error
        except Exception as error:
            raise RetuneExecutionError(
                self._aborted(outcomes, outputs, "RETUNE_EXECUTION_ERROR")
            ) from error
        return RetuneExecution(tuple(outcomes), tuple(outputs))
