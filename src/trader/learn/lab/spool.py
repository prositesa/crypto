"""Core-owned immutable job inputs and durable retirement, outside the lab output writer.

The coordinator commits registration before calling ``stage``. Only the ready marker makes
the staged input set available. The supervisor borrows one checked read-only job descriptor;
the lab never needs access to the Core-private directory or the registration record.
"""

from __future__ import annotations

import hashlib
import os
import stat
from contextlib import contextmanager, suppress
from typing import TYPE_CHECKING

from trader.store.repos.lab import RegisteredBatch
from trader_domain.lab_ledger import MAX_GRID_POINTS, FailedTrial
from trader_domain.lab_study_measurements import (
    StudyMeasurementSpec,
    decode_study_measurement_input,
    decode_study_measurement_spec,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

_DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_READ = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
_TEMPORARY = os.O_RDWR | os.O_TMPFILE | os.O_NOFOLLOW | os.O_CLOEXEC
_DIRECTORY_MODE = 0o700
_FILE_MODE = 0o600
_DIGEST_LENGTH = 64
_READ_CHUNK = 64 * 1024
_READY = "batch.ready"
_STUDY_SUBJECT = "study.subject"
_STUDY_RECIPE = "study.recipe"


class LabSpoolError(RuntimeError):
    """A refused input, ownership conflict or incomplete spool remains visible to Core."""


def _digest(value: str) -> None:
    if (
        type(value) is not str
        or len(value) != _DIGEST_LENGTH
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ValueError("LAB_SPOOL_DIGEST_REQUIRED")


def _private_directory(descriptor: int) -> None:
    info = os.fstat(descriptor)
    if (
        not stat.S_ISDIR(info.st_mode)
        or stat.S_IMODE(info.st_mode) != _DIRECTORY_MODE
        or info.st_uid != os.geteuid()
    ):
        raise LabSpoolError("LAB_SPOOL_PRIVATE_DIRECTORY_REQUIRED")


def _recipe_allocation(maximum: int) -> None:
    if type(maximum) is not int or maximum <= 0:
        raise ValueError("LAB_SPOOL_RECIPE_ALLOCATION_REQUIRED")


def _recipe_content(data: bytes, expected_sha256: str, maximum: int) -> None:
    if type(data) is not bytes:
        raise ValueError("LAB_SPOOL_RECIPE_BYTES_REQUIRED")
    if len(data) > maximum:
        raise LabSpoolError("LAB_SPOOL_RECIPE_LIMIT")
    if hashlib.sha256(data).hexdigest() != expected_sha256:
        raise LabSpoolError("LAB_SPOOL_RECIPE_BINDING_REQUIRED")


def _recipe_metadata(descriptor: int) -> None:
    """Check only an owned retirement leaf; allocate and read no recipe content."""
    info = os.fstat(descriptor)
    if (
        not stat.S_ISREG(info.st_mode)
        or stat.S_IMODE(info.st_mode) != _FILE_MODE
        or info.st_uid != os.geteuid()
        or info.st_nlink != 1
        or info.st_size < 0
    ):
        raise LabSpoolError("LAB_SPOOL_PRIVATE_REGULAR_INPUT_REQUIRED")


def _read(descriptor: int, maximum: int) -> bytes:
    info = os.fstat(descriptor)
    if (
        not stat.S_ISREG(info.st_mode)
        or stat.S_IMODE(info.st_mode) != _FILE_MODE
        or info.st_uid != os.geteuid()
        or info.st_nlink != 1
    ):
        raise LabSpoolError("LAB_SPOOL_PRIVATE_REGULAR_INPUT_REQUIRED")
    if info.st_size > maximum:
        raise LabSpoolError("LAB_SPOOL_INPUT_LIMIT")
    content = bytearray()
    while len(content) <= maximum:
        part = os.read(descriptor, min(_READ_CHUNK, maximum + 1 - len(content)))
        if not part:
            return bytes(content)
        content.extend(part)
    raise LabSpoolError("LAB_SPOOL_INPUT_LIMIT")


def _read_at(directory: int, name: str, maximum: int) -> bytes:
    descriptor = os.open(name, _READ, dir_fd=directory)
    try:
        return _read(descriptor, maximum)
    finally:
        os.close(descriptor)


def _publish(directory: int, name: str, content: bytes, maximum: int) -> None:
    """An anonymous partial inode disappears on crash; linking cannot replace a final file."""
    try:
        prior = _read_at(directory, name, maximum)
    except FileNotFoundError:
        pass
    else:
        if prior != content:
            raise LabSpoolError("LAB_SPOOL_INPUT_CONFLICT")
        os.fsync(directory)
        return
    descriptor = os.open(".", _TEMPORARY, _FILE_MODE, dir_fd=directory)
    try:
        os.fchmod(descriptor, _FILE_MODE)
        view = memoryview(content)
        written = 0
        while written < len(view):
            size = os.write(descriptor, view[written:])
            if size <= 0:
                raise OSError("LAB_SPOOL_WRITE_STALLED")
            written += size
        os.fsync(descriptor)
        try:
            os.link(
                f"/proc/self/fd/{descriptor}",
                name,
                dst_dir_fd=directory,
                follow_symlinks=True,
            )
        except FileExistsError:
            if _read_at(directory, name, maximum) != content:
                raise LabSpoolError("LAB_SPOOL_INPUT_CONFLICT") from None
        os.fsync(directory)
    finally:
        os.close(descriptor)


def _names(directory: int, expected: set[str]) -> set[str]:
    found: set[str] = set()
    with os.scandir(directory) as entries:
        for entry in entries:
            if entry.name not in expected:
                raise LabSpoolError("LAB_SPOOL_FOREIGN_ENTRY")
            found.add(entry.name)
    return found


class FileLabSpool:
    """Core input port; result cleanup is an explicit idempotent supervisor-owned callback.

    The caller creates the private root. ``max_batch_bytes`` bounds the sum of the ready
    record and all canonical job files, and ``max_job_bytes`` also bounds each job read.
    Failure receipts have a separate explicit byte allocation and at most one slot per job.
    No clock, database, process launcher or result writer lives in this object.
    """

    def __init__(
        self,
        directory: Path,
        *,
        max_batch_bytes: int,
        max_job_bytes: int,
        max_failure_bytes: int,
        retire_results: Callable[[RegisteredBatch], None],
        max_study_subject_bytes: int | None = None,
        max_study_recipe_bytes: int | None = None,
    ) -> None:
        if not directory.is_absolute() or ".." in directory.parts:
            raise ValueError("LAB_SPOOL_ABSOLUTE_DIRECTORY_REQUIRED")
        if (
            type(max_batch_bytes) is not int
            or type(max_job_bytes) is not int
            or type(max_failure_bytes) is not int
            or max_batch_bytes <= 0
            or max_job_bytes <= 0
            or max_failure_bytes <= 0
        ):
            raise ValueError("LAB_SPOOL_POSITIVE_ALLOCATIONS_REQUIRED")
        self.directory = directory
        self.max_batch_bytes, self.max_job_bytes = max_batch_bytes, max_job_bytes
        self.max_failure_bytes = max_failure_bytes
        self.retire_results = retire_results
        for allocation in (max_study_subject_bytes, max_study_recipe_bytes):
            if allocation is not None:
                _recipe_allocation(allocation)
        self.max_study_subject_bytes = max_study_subject_bytes
        self.max_study_recipe_bytes = max_study_recipe_bytes

    @contextmanager
    def _root(self) -> Iterator[int]:
        descriptor = os.open(self.directory.anchor, _DIRECTORY)
        try:
            for part in self.directory.parts[1:]:
                prior = descriptor
                descriptor = os.open(part, _DIRECTORY, dir_fd=prior)
                os.close(prior)
            _private_directory(descriptor)
            yield descriptor
        finally:
            os.close(descriptor)

    @contextmanager
    def _batch_directory(self, root: int, batch_id: str) -> Iterator[int]:
        descriptor = os.open(batch_id, _DIRECTORY, dir_fd=root)
        try:
            _private_directory(descriptor)
            yield descriptor
        finally:
            os.close(descriptor)

    def _payloads(self, batch: RegisteredBatch) -> tuple[bytes, tuple[tuple[str, bytes], ...]]:
        content = batch.canonical_bytes()
        if len(content) > self.max_batch_bytes:
            raise LabSpoolError("LAB_SPOOL_BATCH_LIMIT")
        total = len(content)
        jobs: list[tuple[str, bytes]] = []
        for job in batch.jobs:
            data = job.canonical_bytes()
            if len(data) > self.max_job_bytes:
                raise LabSpoolError("LAB_SPOOL_JOB_LIMIT")
            total += len(data)
            if total > self.max_batch_bytes:
                raise LabSpoolError("LAB_SPOOL_BATCH_LIMIT")
            jobs.append((job.digest() + ".job", data))
        return content, tuple(jobs)

    def _registered_batch(self, directory: int, batch_id: str) -> RegisteredBatch:
        content = _read_at(directory, _READY, self.max_batch_bytes)
        batch = RegisteredBatch.from_bytes(content)
        canonical, _ = self._payloads(batch)
        if batch.batch_id != batch_id or canonical != content:
            raise LabSpoolError("LAB_SPOOL_BATCH_BINDING_REQUIRED")
        return batch

    def stage(self, batch: RegisteredBatch) -> None:
        batch = RegisteredBatch.model_validate(batch)
        content, jobs = self._payloads(batch)
        with self._root() as root:
            with suppress(FileExistsError):
                os.mkdir(batch.batch_id, _DIRECTORY_MODE, dir_fd=root)
            os.fsync(root)
            with self._batch_directory(root, batch.batch_id) as directory:
                _names(directory, self._expected(batch))
                for name, data in jobs:
                    _publish(directory, name, data, self.max_job_bytes)
                _publish(directory, _READY, content, self.max_batch_bytes)

    def batch(self, batch_id: str) -> RegisteredBatch:
        """Read the exact ready registration without exposing it to the lab process."""
        _digest(batch_id)
        with self._root() as root, self._batch_directory(root, batch_id) as directory:
            return self._registered_batch(directory, batch_id)

    @staticmethod
    def _expected(batch: RegisteredBatch) -> set[str]:
        return {
            _READY,
            _STUDY_SUBJECT,
            _STUDY_RECIPE,
            *(
                job.digest() + suffix
                for job in batch.jobs
                for suffix in (".job", ".failed", ".recipe")
            ),
        }

    @staticmethod
    def _failure(batch: RegisteredBatch, data: bytes) -> FailedTrial:
        failure = FailedTrial.from_bytes(data)
        if failure.job not in batch.jobs or failure.canonical_bytes() != data:
            raise LabSpoolError("LAB_SPOOL_FAILURE_BINDING_REQUIRED")
        return failure

    def record_failure(self, batch_id: str, failure: FailedTrial) -> None:
        """Persist an actual terminal Core outcome before the whole grid can be ingested."""
        _digest(batch_id)
        failure = FailedTrial.model_validate(failure)
        data = failure.canonical_bytes()
        if len(data) > self.max_failure_bytes:
            raise LabSpoolError("LAB_SPOOL_FAILURE_LIMIT")
        with self._root() as root, self._batch_directory(root, batch_id) as directory:
            batch = self._registered_batch(directory, batch_id)
            self._failure(batch, data)
            _publish(directory, failure.job.digest() + ".failed", data, self.max_failure_bytes)

    def failures(self, batch_id: str) -> tuple[FailedTrial, ...]:
        """Recover only registered canonical receipts, in the original trial order."""
        _digest(batch_id)
        with self._root() as root, self._batch_directory(root, batch_id) as directory:
            batch = self._registered_batch(directory, batch_id)
            found = _names(directory, self._expected(batch))
            failures: list[FailedTrial] = []
            for job in batch.jobs:
                name = job.digest() + ".failed"
                if name in found:
                    failure = self._failure(
                        batch, _read_at(directory, name, self.max_failure_bytes)
                    )
                    if failure.job != job:
                        raise LabSpoolError("LAB_SPOOL_FAILURE_BINDING_REQUIRED")
                    failures.append(failure)
            return tuple(failures)

    @contextmanager
    def open_job(self, batch_id: str, job_sha256: str) -> Iterator[int]:
        """Borrow an exact registered input at offset zero; the context always closes its fd."""
        _digest(batch_id)
        _digest(job_sha256)
        descriptor: int | None = None
        try:
            with self._root() as root, self._batch_directory(root, batch_id) as directory:
                batch = self._registered_batch(directory, batch_id)
                job = next((item for item in batch.jobs if item.digest() == job_sha256), None)
                if job is None:
                    raise LabSpoolError("LAB_SPOOL_JOB_NOT_REGISTERED")
                descriptor = os.open(job_sha256 + ".job", _READ, dir_fd=directory)
                if _read(descriptor, self.max_job_bytes) != job.canonical_bytes():
                    raise LabSpoolError("LAB_SPOOL_JOB_BINDING_REQUIRED")
                os.lseek(descriptor, 0, os.SEEK_SET)
            yield descriptor
        finally:
            if descriptor is not None:
                os.close(descriptor)

    def publish_recipe(
        self,
        batch_id: str,
        job_sha256: str,
        data: bytes,
        *,
        expected_sha256: str,
        max_recipe_bytes: int,
    ) -> None:
        """Durably publish original bytes before Core claims worker admission.

        The expected digest and independent allocation come from the original
        producer/caller. A ready registration names the job; its recipe is never
        regenerated here. An identical retry repeats the directory barrier.
        """
        _digest(batch_id)
        _digest(job_sha256)
        _digest(expected_sha256)
        _recipe_allocation(max_recipe_bytes)
        _recipe_content(data, expected_sha256, max_recipe_bytes)
        with self._root() as root, self._batch_directory(root, batch_id) as directory:
            batch = self._registered_batch(directory, batch_id)
            if not any(job.digest() == job_sha256 for job in batch.jobs):
                raise LabSpoolError("LAB_SPOOL_JOB_NOT_REGISTERED")
            _publish(directory, job_sha256 + ".recipe", data, max_recipe_bytes)

    @contextmanager
    def open_recipe(
        self,
        batch_id: str,
        job_sha256: str,
        *,
        expected_sha256: str,
        max_recipe_bytes: int,
    ) -> Iterator[int]:
        """Borrow checked original recipe bytes at offset zero on a read-only fd.

        Core may copy these exact persisted bytes into the existing sealed
        immutable_recipe transport before admission. A missing or changed file
        is an explicit failure, never a request to recapture current facts.
        """
        _digest(batch_id)
        _digest(job_sha256)
        _digest(expected_sha256)
        _recipe_allocation(max_recipe_bytes)
        descriptor: int | None = None
        try:
            with self._root() as root, self._batch_directory(root, batch_id) as directory:
                batch = self._registered_batch(directory, batch_id)
                if not any(job.digest() == job_sha256 for job in batch.jobs):
                    raise LabSpoolError("LAB_SPOOL_JOB_NOT_REGISTERED")
                descriptor = os.open(job_sha256 + ".recipe", _READ, dir_fd=directory)
                _recipe_content(
                    _read(descriptor, max_recipe_bytes), expected_sha256, max_recipe_bytes
                )
                os.lseek(descriptor, 0, os.SEEK_SET)
            yield descriptor
        finally:
            if descriptor is not None:
                os.close(descriptor)

    def _study_allocations(self) -> tuple[int, int]:
        subject, recipe = self.max_study_subject_bytes, self.max_study_recipe_bytes
        if subject is None or recipe is None:
            raise LabSpoolError("LAB_SPOOL_STUDY_ALLOCATIONS_UNAVAILABLE")
        return subject, recipe

    def publish_study_subject(self, spec: StudyMeasurementSpec) -> None:
        """Publish one immutable purpose of the actual already-ready registered batch."""
        maximum, _ = self._study_allocations()
        with self._root() as root, self._batch_directory(root, spec.batch.batch_id) as directory:
            batch = self._registered_batch(directory, spec.batch.batch_id)
            if spec.batch != batch:
                raise LabSpoolError("LAB_SPOOL_STUDY_BATCH_BINDING_REQUIRED")
            _publish(directory, _STUDY_SUBJECT, spec.canonical_bytes(), maximum)

    @contextmanager
    def open_study_subject(
        self, batch_id: str, subject_sha256: str
    ) -> Iterator[tuple[StudyMeasurementSpec, int]]:
        """Borrow the actual bounded subject fd; no synthetic JobSpec is created."""
        _digest(batch_id)
        _digest(subject_sha256)
        maximum, _ = self._study_allocations()
        descriptor: int | None = None
        try:
            with self._root() as root, self._batch_directory(root, batch_id) as directory:
                batch = self._registered_batch(directory, batch_id)
                descriptor = os.open(_STUDY_SUBJECT, _READ, dir_fd=directory)
                spec = decode_study_measurement_spec(
                    _read(descriptor, maximum),
                    expected_sha256=subject_sha256,
                    max_bytes=maximum,
                    max_jobs=MAX_GRID_POINTS,
                )
                if spec.batch != batch:
                    raise LabSpoolError("LAB_SPOOL_STUDY_BATCH_BINDING_REQUIRED")
                os.lseek(descriptor, 0, os.SEEK_SET)
            yield spec, descriptor
        finally:
            if descriptor is not None:
                os.close(descriptor)

    def publish_study_recipe(
        self,
        batch_id: str,
        subject_sha256: str,
        data: bytes,
        *,
        expected_sha256: str,
        checkpoint: Callable[[], None],
    ) -> None:
        """Persist actual full-roster bytes; a duplicate never recaptures current facts."""
        _, maximum = self._study_allocations()
        _digest(expected_sha256)
        _recipe_content(data, expected_sha256, maximum)
        checkpoint()
        with self.open_study_subject(batch_id, subject_sha256) as (spec, _):
            decode_study_measurement_input(
                data,
                spec=spec,
                expected_sha256=expected_sha256,
                max_bytes=maximum,
                checkpoint=checkpoint,
            )
        with self._root() as root, self._batch_directory(root, batch_id) as directory:
            checkpoint()
            _publish(directory, _STUDY_RECIPE, data, maximum)

    @contextmanager
    def open_study_recipe(
        self,
        batch_id: str,
        subject_sha256: str,
        *,
        expected_sha256: str,
        checkpoint: Callable[[], None],
    ) -> Iterator[int]:
        """Read the original stored input, including during read-only recovery."""
        _, maximum = self._study_allocations()
        _digest(expected_sha256)
        descriptor: int | None = None
        try:
            with self.open_study_subject(batch_id, subject_sha256) as (spec, _):
                with self._root() as root, self._batch_directory(root, batch_id) as directory:
                    checkpoint()
                    descriptor = os.open(_STUDY_RECIPE, _READ, dir_fd=directory)
                    data = _read(descriptor, maximum)
                    decode_study_measurement_input(
                        data,
                        spec=spec,
                        expected_sha256=expected_sha256,
                        max_bytes=maximum,
                        checkpoint=checkpoint,
                    )
                    os.lseek(descriptor, 0, os.SEEK_SET)
                yield descriptor
        finally:
            if descriptor is not None:
                os.close(descriptor)

    def _retire_study_inputs(
        self, directory: int, batch: RegisteredBatch, remaining: set[str]
    ) -> None:
        if not remaining.intersection({_STUDY_SUBJECT, _STUDY_RECIPE}):
            return
        subject_max, recipe_max = self._study_allocations()
        if _STUDY_SUBJECT not in remaining:
            raise LabSpoolError("LAB_SPOOL_STUDY_SUBJECT_REQUIRED")
        data = _read_at(directory, _STUDY_SUBJECT, subject_max)
        # Retirement validates a known private leaf, not source authority. The
        # public open operation independently compares the admitted subject hash.
        spec = decode_study_measurement_spec(
            data,
            expected_sha256=hashlib.sha256(data).hexdigest(),
            max_bytes=subject_max,
            max_jobs=MAX_GRID_POINTS,
        )
        if spec.batch != batch:
            raise LabSpoolError("LAB_SPOOL_STUDY_BATCH_BINDING_REQUIRED")
        if _STUDY_RECIPE in remaining:
            data = _read_at(directory, _STUDY_RECIPE, recipe_max)
            decode_study_measurement_input(
                data,
                spec=spec,
                expected_sha256=hashlib.sha256(data).hexdigest(),
                max_bytes=recipe_max,
                checkpoint=lambda: None,
            )

    def retire(self, batch_id: str) -> None:
        """Retire results first, then only this registration's exact known input files."""
        _digest(batch_id)
        with self._root() as root:
            try:
                descriptor = os.open(batch_id, _DIRECTORY, dir_fd=root)
            except FileNotFoundError:
                os.fsync(root)
                return
            try:
                _private_directory(descriptor)
                self._retire_inputs(descriptor, batch_id)
            finally:
                os.close(descriptor)
            os.rmdir(batch_id, dir_fd=root)
            os.fsync(root)

    def _retire_inputs(self, directory: int, batch_id: str) -> None:
        try:
            batch = self._registered_batch(directory, batch_id)
        except FileNotFoundError:
            with os.scandir(directory) as entries:
                if next(entries, None) is not None:
                    raise LabSpoolError("LAB_SPOOL_NOT_READY") from None
            return
        _, jobs = self._payloads(batch)
        remaining = _names(directory, self._expected(batch))
        for name, data in jobs:
            if name in remaining and _read_at(directory, name, self.max_job_bytes) != data:
                raise LabSpoolError("LAB_SPOOL_JOB_BINDING_REQUIRED")
        for job in batch.jobs:
            name = job.digest() + ".failed"
            if name in remaining:
                failure = self._failure(batch, _read_at(directory, name, self.max_failure_bytes))
                if failure.job != job:
                    raise LabSpoolError("LAB_SPOOL_FAILURE_BINDING_REQUIRED")
            recipe = job.digest() + ".recipe"
            if recipe in remaining:
                descriptor = os.open(recipe, _READ, dir_fd=directory)
                try:
                    _recipe_metadata(descriptor)
                finally:
                    os.close(descriptor)
        self._retire_study_inputs(directory, batch, remaining)
        self.retire_results(batch)
        for name in sorted(remaining - {_READY}):
            with suppress(FileNotFoundError):
                os.unlink(name, dir_fd=directory)
        os.fsync(directory)
        _names(directory, {_READY})
        os.unlink(_READY, dir_fd=directory)
        os.fsync(directory)
