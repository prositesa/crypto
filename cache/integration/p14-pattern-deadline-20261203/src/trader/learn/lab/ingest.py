"""Read actual sealed worker outputs and commit one complete registered grid.

The reader owns no database handle and imports no satellite. A missing output
is still pending, never a synthetic failure or an empty successful experiment.
Failed/aborted workers are supplied from Core's durable lifecycle receipts.
"""

import os
import stat
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from trader.learn.lab.jobs import LabCoordinator
from trader.store.repos.lab import IngestResult, RegisteredBatch
from trader_domain.lab_bundle import decode_bundle
from trader_domain.lab_ledger import FailedTrial, TrialDelivery, TrialOutcome
from trader_domain.lab_spec import JobSpec


class BatchReceipts(Protocol):
    def batch(self, batch_id: str) -> RegisteredBatch: ...

    def failures(self, batch_id: str) -> tuple[FailedTrial, ...]: ...


class PendingLabOutputsError(Exception):
    """Some registered jobs have neither a durable failure nor a sealed output."""

    def __init__(self, jobs: tuple[str, ...]) -> None:
        super().__init__("registered lab jobs have no completed output")
        self.jobs = jobs


def _read_output(root_fd: int, batch_id: str, job: JobSpec, max_bytes: int) -> bytes:
    batch_fd = os.open(
        batch_id, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=root_fd
    )
    try:
        name = job.digest()
        output_fd = os.open(
            name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=batch_fd
        )
        try:
            descriptor = os.open(
                name + ".bundle",
                os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK,
                dir_fd=output_fd,
            )
            try:
                observed = os.fstat(descriptor)
                if not stat.S_ISREG(observed.st_mode) or observed.st_size > max_bytes:
                    raise ValueError("worker output must be a bounded regular bundle")
                with os.fdopen(descriptor, "rb", closefd=False) as stream:
                    data = stream.read(max_bytes + 1)
                if len(data) != observed.st_size or len(data) > max_bytes:
                    raise ValueError("worker output changed while being read")
                return data
            finally:
                os.close(descriptor)
        finally:
            os.close(output_fd)
    finally:
        os.close(batch_fd)


class LabBundleIngest:
    def __init__(
        self,
        receipts: BatchReceipts,
        coordinator: LabCoordinator,
        output_root: Path,
        *,
        max_bundle_bytes: int,
        max_records: int,
        check_budget: Callable[[], None],
    ) -> None:
        if type(max_bundle_bytes) is not int or max_bundle_bytes <= 0:
            raise ValueError("bundle byte allocation must be explicitly positive")
        if type(max_records) is not int or max_records < 0:
            raise ValueError("bundle record allocation must be explicitly nonnegative")
        self.receipts = receipts
        self.coordinator = coordinator
        self.output_root = output_root
        self.max_bundle_bytes = max_bundle_bytes
        self.max_records = max_records
        self.check_budget = check_budget

    def _failures(self, batch: RegisteredBatch) -> dict[str, FailedTrial]:
        failures: dict[str, FailedTrial] = {}
        registered = {job.digest(): job for job in batch.jobs}
        for outcome in self.receipts.failures(batch.batch_id):
            name = outcome.job.digest()
            if name in failures or registered.get(name) != outcome.job:
                raise ValueError("failure receipt must address one exact registered job")
            failures[name] = outcome
        return failures

    def _outcome(
        self, root_fd: int | None, batch_id: str, job: JobSpec, failure: FailedTrial | None
    ) -> TrialOutcome | None:
        if root_fd is None:
            return failure
        try:
            data = _read_output(root_fd, batch_id, job, self.max_bundle_bytes)
        except FileNotFoundError:
            return failure
        if failure is not None:
            raise ValueError("a registered job has both a failure and a completed bundle")
        bundle = decode_bundle(data, max_bytes=self.max_bundle_bytes, max_records=self.max_records)
        if bundle.job != job:
            raise ValueError("worker bundle belongs to a different registered job")
        return TrialDelivery(
            job=bundle.job, manifest=bundle.manifest, records=bundle.records, seal=bundle.seal
        )

    def outcomes(self, batch_id: str) -> tuple[TrialOutcome, ...]:
        batch = self.receipts.batch(batch_id)
        if batch.batch_id != batch_id:
            raise ValueError("ready receipt does not match the addressed batch")
        failures = self._failures(batch)
        completed: list[TrialOutcome] = []
        missing: list[str] = []
        try:
            root_fd: int | None = os.open(
                self.output_root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
            )
        except FileNotFoundError:
            root_fd = None
        try:
            for job in batch.jobs:
                self.check_budget()
                outcome = self._outcome(root_fd, batch_id, job, failures.get(job.digest()))
                if outcome is None:
                    missing.append(job.digest())
                else:
                    completed.append(outcome)
            self.check_budget()
        finally:
            if root_fd is not None:
                os.close(root_fd)
        if missing:
            raise PendingLabOutputsError(tuple(missing))
        return tuple(completed)

    def finish(
        self, batch_id: str, *, after_commit: Callable[[], None] | None = None
    ) -> IngestResult:
        progress = self.coordinator.repository.get(batch_id)
        if progress.result is not None:
            # Committed output survives retirement of the ephemeral transport.
            # start() reuses the existing registration and finishes cleanup only.
            self.coordinator.start(progress.batch)
            return progress.result
        outcomes = self.outcomes(batch_id)
        self.check_budget()
        return self.coordinator.finish(batch_id, outcomes, after_commit=after_commit)


def _retirement_directory(parent_fd: int, name: str) -> int | None:
    try:
        return os.open(
            name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent_fd
        )
    except FileNotFoundError:
        # A previous rmdir may have completed before its durability barrier failed.
        os.fsync(parent_fd)
        return None


def retire_bundle_outputs(
    output_root: Path,
    batch: RegisteredBatch,
    *,
    max_bundle_bytes: int,
    max_records: int,
) -> None:
    """Retire only completed, registered outputs after Core committed their result.

    The supervisor has already waited for its workers. A foreign file, nested
    directory or symlink is preserved; any resulting cleanup error stays visible.
    Missing owned outputs are normal on a post-commit recovery retry.
    """
    try:
        root_fd = os.open(output_root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except FileNotFoundError:
        return
    try:
        batch_fd = _retirement_directory(root_fd, batch.batch_id)
        if batch_fd is None:
            return
        try:
            for job in batch.jobs:
                name = job.digest()
                job_fd = _retirement_directory(batch_fd, name)
                if job_fd is None:
                    continue
                try:
                    try:
                        data = _read_output(root_fd, batch.batch_id, job, max_bundle_bytes)
                    except FileNotFoundError:
                        pass
                    else:
                        bundle = decode_bundle(
                            data, max_bytes=max_bundle_bytes, max_records=max_records
                        )
                        if bundle.job != job:
                            raise ValueError("cannot retire a different worker's bundle")
                        os.unlink(name + ".bundle", dir_fd=job_fd)
                        os.fsync(job_fd)
                finally:
                    os.close(job_fd)
                os.rmdir(name, dir_fd=batch_fd)
                os.fsync(batch_fd)
        finally:
            os.close(batch_fd)
        os.rmdir(batch.batch_id, dir_fd=root_fd)
        os.fsync(root_fd)
    finally:
        os.close(root_fd)
