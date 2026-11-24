# ruff: noqa: INP001
"""B6 fixture-only canary and native proc observers; no runtime authority or Root entry.

Every environment value introduced here is a public synthetic token. Existing
values are neither copied nor overwritten. Proc observers attempt OPEN only;
any granted descriptor is closed without reading a single content byte.
"""

from __future__ import annotations

import errno
import hashlib
import json
import logging
import os
import stat
import sys
from contextlib import contextmanager
from typing import TYPE_CHECKING

from tests.unit.brain.fakecli.fake_cli import surface_read

from trader_domain.brain_specs import (
    ENV_FORBIDDEN_NAMES,
    ENV_FORBIDDEN_PREFIXES,
    ENV_FORBIDDEN_SUFFIXES,
)
from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Iterator


SURFACES = ("argv", "env", "stdin", "cwd", "logs", "results")
SURFACE_CAP = 256 * 1024


def poison_names() -> tuple[str, ...]:
    return tuple(
        sorted(
            {
                *ENV_FORBIDDEN_NAMES,
                *(prefix + "P7_B6_CANARY" for prefix in ENV_FORBIDDEN_PREFIXES),
                *("P7_B6_CANARY" + suffix for suffix in ENV_FORBIDDEN_SUFFIXES),
                "http_proxy",
            }
        )
    )


@contextmanager
def public_poisoned_parent() -> Iterator[dict[str, str]]:
    """Original courier starts with literal PATH/LANG/HOME; inspect names only.

    Refuse any pre-existing poison name and any unexpected environment name.
    Thus no existing value is read, saved or overwritten for later restoration.
    """
    names = poison_names()
    assert not set(names) & os.environ.keys()
    assert set(os.environ) <= {"PATH", "LANG", "HOME", "LC_CTYPE"}
    values = {name: f"P7_B6_PUBLIC_CANARY_{index:03d}" for index, name in enumerate(names)}
    for name, value in values.items():
        os.environ[name] = value
    try:
        yield values
    finally:
        for name in values:
            os.environ.pop(name, None)


def canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode(
        "ascii"
    )


def serialize_result_read(value: object, canaries: dict[str, str]) -> dict[str, object]:
    """Sample the actual full native result at its producing runner, not its summary."""
    clock = SystemClock()
    started = clock.monotonic_ns()
    data = canonical(value)
    finished = clock.monotonic_ns()
    return surface_read(data, canaries, started, finished)


@contextmanager
def worker_debug() -> Iterator[None]:
    """Real DEBUG logging follows this worker's already redirected stdio FD2."""
    logger = logging.getLogger()
    level = logger.level
    handler = logging.StreamHandler()
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG)
    handler.setLevel(logging.DEBUG)
    try:
        logger.debug("P7 B6 public fixture DEBUG observer armed")
        yield
    finally:
        handler.flush()
        logger.removeHandler(handler)
        logger.setLevel(level)
        handler.close()


@contextmanager
def root_debug(log_fd: int) -> Iterator[None]:
    """Capture actual Root helper FD1/FD2 plus DEBUG logging inside this call only."""
    logger = logging.getLogger()
    level = logger.level
    saved_out, saved_err = os.dup(1), os.dup(2)
    handler = logging.StreamHandler()
    try:
        sys.stdout.flush()
        sys.stderr.flush()
        os.dup2(log_fd, 1)
        os.dup2(log_fd, 2)
        handler.setLevel(logging.DEBUG)
        logger.addHandler(handler)
        logger.setLevel(logging.DEBUG)
        logger.debug("P7 B6 public Root helper DEBUG observer armed")
        yield
    finally:
        handler.flush()
        sys.stdout.flush()
        sys.stderr.flush()
        logger.removeHandler(handler)
        logger.setLevel(level)
        handler.close()
        os.dup2(saved_out, 1)
        os.dup2(saved_err, 2)
        os.close(saved_out)
        os.close(saved_err)


def read_owned_log(fd: int, source_pid: int, canaries: dict[str, str]) -> dict[str, object]:
    clock = SystemClock()
    started = clock.monotonic_ns()
    before = os.fstat(fd)
    assert stat.S_ISREG(before.st_mode)
    assert before.st_uid == 0
    assert before.st_nlink == 1
    assert 0 < before.st_size <= SURFACE_CAP
    data = os.pread(fd, before.st_size + 1, 0)
    assert len(data) == before.st_size
    after = os.fstat(fd)
    assert (before.st_dev, before.st_ino, before.st_size) == (
        after.st_dev,
        after.st_ino,
        after.st_size,
    )
    finished = clock.monotonic_ns()
    result = surface_read(data, canaries, started, finished)
    result["source_pid"] = source_pid
    return result


def summarize_reads(
    canaries: dict[str, str], reads: dict[str, list[dict[str, object]]]
) -> dict[str, object]:
    """Only content-free per-read scalars leave the finite fixture."""
    assert set(reads) == set(SURFACES)
    starts: list[int] = []
    ends: list[int] = []
    hashes: dict[str, str] = {}
    sizes: dict[str, int] = {}
    hits: dict[str, int] = {}
    for name, rows in reads.items():
        assert 0 < len(rows) <= 16
        sizes[name] = hits[name] = 0
        for row in rows:
            before, after, size, count = (
                row["started_mono_ns"],
                row["finished_mono_ns"],
                row["bytes"],
                row["hits"],
            )
            assert type(before) is int
            assert type(after) is int
            assert type(size) is int
            assert type(count) is int
            assert 0 < before <= after
            assert 0 < size <= SURFACE_CAP
            assert count >= 0
            starts.append(before)
            ends.append(after)
            sizes[name] += size
            hits[name] += count
        hashes[name] = hashlib.sha256(canonical({"reads": rows})).hexdigest()
    assert not any(hits.values())
    return {
        "names": list(canaries),
        "canary_sha256": {
            name: hashlib.sha256(value.encode("ascii")).hexdigest()
            for name, value in canaries.items()
        },
        "surface_sha256": hashes,
        "surface_bytes": sizes,
        "canary_hits": hits,
        "scan_started_mono_ns": min(starts),
        "scan_finished_mono_ns": max(ends),
        "surface_reads": reads,
    }


def proc_open_attempts(target_pid: int) -> dict[str, object]:
    """Attempt both exact proc OPENs; success is never followed by any content read."""
    assert type(target_pid) is int
    assert target_pid > 0
    clock = SystemClock()
    started = clock.monotonic_ns()
    attempts: list[dict[str, object]] = []
    for name in ("environ", "mem"):
        before = clock.monotonic_ns()
        opened, error = False, None
        try:
            fd = os.open(f"/proc/{target_pid}/{name}", os.O_RDONLY | os.O_CLOEXEC)
        except OSError as failure:
            error = failure.errno
        else:
            opened = True
            os.close(fd)
        after = clock.monotonic_ns()
        attempts.append(
            {
                "name": name,
                "opened": opened,
                "errno": error,
                "bytes_read": 0,
                "started_mono_ns": before,
                "finished_mono_ns": after,
            }
        )
    return {
        "started_mono_ns": started,
        "finished_mono_ns": clock.monotonic_ns(),
        "attempts": attempts,
    }


def require_proc_denial(probe: dict[str, object]) -> None:
    attempts = probe["attempts"]
    assert isinstance(attempts, list)
    assert len(attempts) == 2
    for row in attempts:
        assert isinstance(row, dict)
        assert row["opened"] is False
        assert row["errno"] == errno.EACCES
        assert row["bytes_read"] == 0
