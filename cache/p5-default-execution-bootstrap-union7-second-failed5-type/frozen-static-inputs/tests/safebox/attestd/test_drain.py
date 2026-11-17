"""P78-2 R8 / brain plan B6: the owned-pipe drainer on real Linux pipes and writer threads."""

import asyncio
import os
import tempfile
import threading
from dataclasses import dataclass, field, replace
from typing import Final

import pytest

from tests.safebox.attestd.test_slots import DATA, profiles
from trader_safebox.attestd.drain import (
    Drained,
    DrainError,
    DrainLimits,
    drain_owned_pipes,
    limits_for,
)
from trader_safebox.attestd.live_watch import LiveWatch
from trader_safebox.attestd.reply import STDOUT_CAP_BYTES, OutputStop
from trader_safebox.attestd.spawn_profile import STDERR_CAP_BYTES, ProfileHeldError, load_profiles

LIMITS: Final = DrainLimits(STDOUT_CAP_BYTES, STDERR_CAP_BYTES)
QUIET: Final = LiveWatch((), lockdown=False)
DEADLINE_S: Final = 20.0


@dataclass
class Child:
    """A writer thread standing in for the CLI: it owns the write ends and closes them."""

    stdout: bytes = b""
    stderr: bytes = b""
    stderr_first: bool = True
    hold_open: threading.Event | None = None
    broken: list[str] = field(default_factory=list)
    thread: threading.Thread | None = None

    def start(self) -> tuple[int, int]:
        out_read, out_write = os.pipe()
        err_read, err_write = os.pipe()

        def run() -> None:
            order = (
                ((err_write, self.stderr), (out_write, self.stdout))
                if self.stderr_first
                else ((out_write, self.stdout), (err_write, self.stderr))
            )
            try:
                for descriptor, data in order:
                    view = memoryview(data)
                    while view:
                        view = view[os.write(descriptor, view[: 1 << 16]) :]
                if self.hold_open is not None:
                    self.hold_open.wait(DEADLINE_S)
            except BrokenPipeError:
                self.broken.append("EPIPE")
            except OSError as error:  # pragma: no cover - recorded, asserted empty by tests
                self.broken.append(type(error).__name__)
            finally:
                os.close(out_write)
                os.close(err_write)

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()
        return out_read, err_read

    def join(self) -> None:
        assert self.thread is not None
        self.thread.join(DEADLINE_S)
        assert not self.thread.is_alive(), "the writer stayed blocked"


def closed(descriptor: int) -> bool:
    try:
        os.fstat(descriptor)
    except OSError:
        return True
    return False


def drain(
    child: Child, limits: DrainLimits = LIMITS, watch: LiveWatch = QUIET
) -> tuple[Drained, tuple[int, int]]:
    descriptors = child.start()

    async def run() -> Drained:
        return await asyncio.wait_for(
            drain_owned_pipes(*descriptors, limits=limits, watch=watch), timeout=DEADLINE_S
        )

    try:
        return asyncio.run(run()), descriptors
    finally:
        if child.hold_open is not None:
            child.hold_open.set()
        child.join()


def test_stderr_written_first_beyond_a_pipe_buffer_does_not_deadlock_the_answer() -> None:
    # A sequential stdout-first reader would wait forever: the child blocks on a full stderr.
    child = Child(stdout=b'{"type":"result"}\n', stderr=b"w" * (200 * 1024))
    result, descriptors = drain(child)
    assert result == Drained(child.stdout, child.stderr, None)
    assert all(closed(descriptor) for descriptor in descriptors)
    assert child.broken == []


def test_ten_megabytes_of_stderr_stop_at_the_cap_without_a_deadlock() -> None:
    child = Child(stdout=b"answer", stderr=b"e" * (10 * 1024 * 1024))
    result, descriptors = drain(child)
    assert result.stop is OutputStop.OUTPUT_LIMIT
    assert result.stderr == b"e" * STDERR_CAP_BYTES
    assert result.stdout == b""
    assert all(closed(descriptor) for descriptor in descriptors)
    assert child.broken == ["EPIPE"]


@pytest.mark.parametrize(
    ("size", "stop"),
    [(STDOUT_CAP_BYTES, None), (STDOUT_CAP_BYTES + 1, OutputStop.OUTPUT_LIMIT)],
    ids=["exactly-4MiB", "4MiB-plus-one"],
)
def test_the_stdout_cap_is_inclusive_and_keeps_exactly_the_cap(
    size: int, stop: OutputStop | None
) -> None:
    child = Child(stdout=b"o" * size, stderr=b"", stderr_first=False)
    result, _ = drain(child)
    assert result.stop is stop
    assert result.stdout == b"o" * min(size, STDOUT_CAP_BYTES)


@pytest.mark.parametrize(
    ("size", "stop"),
    [(STDERR_CAP_BYTES, None), (STDERR_CAP_BYTES + 1, OutputStop.OUTPUT_LIMIT)],
    ids=["exactly-256KiB", "256KiB-plus-one"],
)
def test_the_stderr_cap_is_inclusive(size: int, stop: OutputStop | None) -> None:
    result, _ = drain(Child(stdout=b"x", stderr=b"e" * size))
    assert result.stop is stop
    assert len(result.stderr) == min(size, STDERR_CAP_BYTES)


def test_a_breach_stops_at_once_while_the_other_pipe_is_still_open() -> None:
    child = Child(stdout=b"o" * 70_000, stderr=b"", stderr_first=False)
    child.hold_open = threading.Event()
    small = DrainLimits(65_536, STDERR_CAP_BYTES, 4096)
    result, _ = drain(child, small)
    assert result.stop is OutputStop.OUTPUT_LIMIT
    assert result.stdout == b"o" * 65_536


def test_empty_output_is_two_clean_eofs() -> None:
    result, _ = drain(Child())
    assert result == Drained(b"", b"", None)


def test_cancellation_closes_both_owned_pipes() -> None:
    child = Child(stdout=b"partial", stderr=b"")
    child.hold_open = threading.Event()
    descriptors = child.start()

    async def run() -> None:
        task = asyncio.create_task(drain_owned_pipes(*descriptors, limits=LIMITS, watch=QUIET))
        await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    try:
        asyncio.run(run())
        assert all(closed(descriptor) for descriptor in descriptors)
    finally:
        child.hold_open.set()
        child.join()


def test_a_non_pipe_or_write_end_is_refused_and_both_ends_are_closed() -> None:
    with tempfile.TemporaryFile() as handle:
        regular = os.dup(handle.fileno())
    read_end, write_end = os.pipe()
    with pytest.raises(DrainError):
        asyncio.run(drain_owned_pipes(regular, read_end, limits=LIMITS, watch=QUIET))
    assert closed(regular)
    assert closed(read_end)
    os.close(write_end)
    read_end, write_end = os.pipe()
    other_read, other_write = os.pipe()
    with pytest.raises(DrainError, match="read pipe"):
        asyncio.run(drain_owned_pipes(other_read, write_end, limits=LIMITS, watch=QUIET))
    assert closed(write_end)
    assert closed(other_read)
    os.close(read_end)
    os.close(other_write)


@pytest.mark.parametrize(
    "limits",
    [
        DrainLimits.__new__(DrainLimits),
        "limits",
    ],
    ids=["uninitialised", "not-limits"],
)
def test_invalid_limits_refuse_and_close_both_ends(limits: object) -> None:
    out_read, out_write = os.pipe()
    err_read, err_write = os.pipe()
    with pytest.raises(DrainError):
        asyncio.run(drain_owned_pipes(out_read, err_read, limits=limits, watch=QUIET))  # type: ignore[arg-type]
    assert closed(out_read)
    assert closed(err_read)
    os.close(out_write)
    os.close(err_write)


@pytest.mark.parametrize(
    ("stdout_cap", "stderr_cap", "chunk"),
    [
        (STDOUT_CAP_BYTES + 1, STDERR_CAP_BYTES, 4096),
        (STDOUT_CAP_BYTES, STDERR_CAP_BYTES + 1, 4096),
        (0, STDERR_CAP_BYTES, 4096),
        (True, STDERR_CAP_BYTES, 4096),
        (STDOUT_CAP_BYTES, STDERR_CAP_BYTES, 0),
        (STDOUT_CAP_BYTES, STDERR_CAP_BYTES, 1 << 20),
    ],
)
def test_limits_are_never_wider_than_the_pinned_caps(
    stdout_cap: int, stderr_cap: int, chunk: int
) -> None:
    with pytest.raises(DrainError):
        DrainLimits(stdout_cap, stderr_cap, chunk)


def test_the_same_or_negative_descriptors_are_refused_before_ownership() -> None:
    read_end, write_end = os.pipe()
    try:
        with pytest.raises(DrainError, match="transferred"):
            asyncio.run(drain_owned_pipes(read_end, read_end, limits=LIMITS, watch=QUIET))
        with pytest.raises(DrainError, match="transferred"):
            asyncio.run(drain_owned_pipes(read_end, -1, limits=LIMITS, watch=QUIET))
        assert not closed(read_end)
    finally:
        os.close(read_end)
        os.close(write_end)


def test_profile_limits_come_from_the_pinned_table_and_a_missing_cap_holds() -> None:
    table = profiles()
    for row in table.profiles:
        assert limits_for(table, row) == DrainLimits(4 * 1024 * 1024, 256 * 1024)
    without = replace(table.profiles[0], stderr_cap_bytes=None)
    with pytest.raises(ProfileHeldError, match="stderr cap"):
        limits_for(table, without)
    held = load_profiles(DATA.read_bytes())
    with pytest.raises(ProfileHeldError):
        limits_for(held, held.profiles[0])


@pytest.mark.parametrize(
    "fields",
    [
        (b"x" * (STDOUT_CAP_BYTES + 1), b"", None),
        (b"", b"x" * (STDERR_CAP_BYTES + 1), None),
        (b"", b"", OutputStop.TIMEOUT),
        ("text", b"", None),
    ],
    ids=["stdout-over", "stderr-over", "foreign-stop", "text"],
)
def test_a_drained_record_holds_only_capped_bytes_and_its_own_stop(
    fields: tuple[object, object, object],
) -> None:
    with pytest.raises(DrainError):
        Drained(*fields)  # type: ignore[arg-type]
