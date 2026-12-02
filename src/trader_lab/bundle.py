"""Bounded canonical job deliveries; the lab's only filesystem writer (BT8).

The producer seals its actual rows once. The core decoder checks that seal at
the OS boundary. Publishing is durable and exclusive; an existing delivery is
never silently replaced, including after a crash.
"""

import fcntl
import os
import select
import stat
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_S, Clock
from trader_domain.lab_records import LabRecord, RunSeal, parse_record
from trader_domain.lab_spec import JobSpec, RunManifest

BUNDLE_ENVELOPE_LINES = 3


@dataclass(frozen=True, slots=True)
class JobBundle:
    job: JobSpec
    manifest: RunManifest
    records: tuple[LabRecord, ...]
    seal: RunSeal

    @classmethod
    def build(cls, job: JobSpec, records: Iterable[LabRecord]) -> "JobBundle":
        rows = tuple(records)
        manifest = RunManifest.for_job(job)
        return cls(job, manifest, rows, RunSeal.build(job, manifest, rows))

    def lines(self) -> Iterable[bytes]:
        yield self.job.canonical_bytes() + b"\n"
        yield self.manifest.canonical_bytes() + b"\n"
        for row in self.records:
            yield row.canonical_bytes() + b"\n"
        yield self.seal.canonical_bytes() + b"\n"


def decode_bundle(data: bytes, *, max_bytes: int, max_records: int) -> JobBundle:
    if (
        type(data) is not bytes
        or type(max_bytes) is not int
        or type(max_records) is not int
        or max_bytes <= 0
        or max_records < 0
        or not data
        or len(data) > max_bytes
        or not data.endswith(b"\n")
    ):
        raise ValueError("bundle must be a bounded complete canonical delivery")
    lines = data.splitlines(keepends=True)
    if not BUNDLE_ENVELOPE_LINES <= len(lines) <= max_records + BUNDLE_ENVELOPE_LINES:
        raise ValueError("bundle record count exceeds its admitted bound")
    job = JobSpec.from_bytes(lines[0][:-1])
    manifest = RunManifest.from_bytes(lines[1][:-1])
    rows = tuple(parse_record(line[:-1]) for line in lines[2:-1])
    seal = RunSeal.from_bytes(lines[-1][:-1])
    result = JobBundle(job, manifest, rows, seal)
    if b"".join(result.lines()) != data:
        raise ValueError("bundle must use the exact canonical UTF-8 line encoding")
    if not seal.verify(job, manifest, rows):
        raise ValueError("bundle seal does not match its actual job and ordered rows")
    return result


def write_bundle(directory: Path, bundle: JobBundle, *, max_bytes: int) -> Path:
    if type(max_bytes) is not int or max_bytes <= 0:
        raise ValueError("bundle output allocation must be explicitly positive")
    name = bundle.job.digest() + ".bundle"
    pending = name + ".pending"
    parent = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    created = False
    try:
        descriptor = os.open(
            pending,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
            dir_fd=parent,
        )
        created = True
        with os.fdopen(descriptor, "wb") as stream:
            written = 0
            for line in bundle.lines():
                written += len(line)
                if written > max_bytes:
                    raise ValueError("bundle output exceeded its admitted allocation")
                stream.write(line)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(pending, name, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False)
        os.fsync(parent)
    finally:
        try:
            if created:
                os.unlink(pending, dir_fd=parent)
                os.fsync(parent)
        finally:
            os.close(parent)
    return directory / name


def emit_worker_output(
    descriptor: int,
    data: bytes,
    *,
    max_bytes: int,
    deadline_mono_ns: int,
    clock: Clock,
) -> None:
    """Send one canonical diagnostic to an admitted nonblocking FIFO, never a file.

    The launcher separately admits this absolute delivery deadline. It is not a new
    processing budget after timeout/cancellation. The caller owns the descriptor; a
    closed/full pipe or expired delivery remains an error, never a completed backtest.
    """
    if (
        type(max_bytes) is not int
        or max_bytes <= 0
        or type(data) is not bytes
        or not data
        or len(data) > max_bytes
        or not data.endswith(b"\n")
    ):
        raise ValueError("worker output is a bounded complete canonical JSON line")
    if canonical_bytes(loads_strict(data[:-1])) + b"\n" != data:
        raise ValueError("worker diagnostic output uses its exact canonical encoding")
    if type(deadline_mono_ns) is not int or deadline_mono_ns < 0:
        raise ValueError("worker delivery deadline is an admitted absolute monotonic integer")
    observed = os.fstat(descriptor)
    flags = fcntl.fcntl(descriptor, fcntl.F_GETFL)
    if (
        not stat.S_ISFIFO(observed.st_mode)
        or flags & os.O_ACCMODE != os.O_WRONLY
        or not flags & os.O_NONBLOCK
    ):
        raise ValueError("worker diagnostic output requires a real nonblocking write-only pipe")
    offset = 0
    while offset < len(data):
        remaining = deadline_mono_ns - clock.monotonic_ns()
        if remaining <= 0:
            raise TimeoutError("worker diagnostic delivery deadline reached")
        try:
            written = os.write(descriptor, memoryview(data)[offset:])
        except BlockingIOError:
            _, ready, _ = select.select([], [descriptor], [], remaining / NS_PER_S)
            if not ready:
                raise TimeoutError(
                    "worker diagnostic pipe stayed full until its delivery deadline"
                ) from None
            continue
        except InterruptedError:
            continue
        if written <= 0:
            raise BrokenPipeError("worker diagnostic pipe made no delivery progress")
        offset += written
