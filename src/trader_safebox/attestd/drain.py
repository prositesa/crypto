"""attestd's owned-pipe drainer for one call's stdout and stderr (P78-2 R8; brain plan 5.2).

Owner documents: .cache/si-design/PLAN.md 4.7 (SI6A: attestd reads the answer only from its
own pipe) and the P78-2 runtime design (R8). The IMAGE helper hands attestd the read ends of the
child's stdout and stderr pipes; this module owns them from then on and always closes both.

Both pipes are read CONCURRENTLY on the event loop, so a CLI that writes a lot to stderr before
its answer never blocks on a full pipe (brain plan B6: "10 MB on stderr causes no deadlock").
The caps of brain plan 5.2 hold: stdout 4 MiB, stderr 256 KiB. One byte over either cap stops
the drain at once with ``OUTPUT_LIMIT``; the bytes kept are exactly the first ``cap`` bytes and
the owner then cancels the child through its IMAGE control connection. No raw output is ever
logged, echoed in an error or parsed here; no clock is read (the owner enforces the deadline by
cancelling this coroutine, which closes both pipes).
"""

import asyncio
import fcntl
import os
import stat
from dataclasses import dataclass
from typing import Final

from trader_safebox.attestd.reply import STDOUT_CAP_BYTES, OutputStop
from trader_safebox.attestd.spawn_profile import (
    STDERR_CAP_BYTES,
    LaunchProfile,
    ProfileHeldError,
    ProfileTable,
)

READ_CHUNK_BYTES: Final = 64 * 1024


class DrainError(ValueError):
    """The pipes could not be validated or read; never echoes output bytes."""


@dataclass(frozen=True, slots=True)
class DrainLimits:
    """The caps of one drain; never wider than the pinned 5.2 values."""

    stdout_cap: int
    stderr_cap: int
    read_chunk: int = READ_CHUNK_BYTES

    def __post_init__(self) -> None:
        for value, ceiling in (
            (self.stdout_cap, STDOUT_CAP_BYTES),
            (self.stderr_cap, STDERR_CAP_BYTES),
            (self.read_chunk, READ_CHUNK_BYTES),
        ):
            if type(value) is not int or not 0 < value <= ceiling:
                raise DrainError("invalid drain limits")


def limits_for(profiles: ProfileTable, profile: LaunchProfile) -> DrainLimits:
    """The pinned caps of a profile: stdout from the AMEND6 table, stderr from its R3 row."""
    if type(profiles) is not ProfileTable or type(profile) is not LaunchProfile:
        raise DrainError("invalid drain profile")
    profile.require_ready()
    if profile.stderr_cap_bytes is None:
        raise ProfileHeldError("stderr cap is not pinned")
    return DrainLimits(dict(profiles.limits)["raw_output_cap_bytes"], profile.stderr_cap_bytes)


@dataclass(frozen=True, slots=True)
class Drained:
    """The bytes attestd read itself, at most the caps, and its own stop (None: both EOF)."""

    stdout: bytes
    stderr: bytes
    stop: OutputStop | None

    def __post_init__(self) -> None:
        if type(self.stdout) is not bytes or type(self.stderr) is not bytes:
            raise DrainError("drained output must be bytes")
        if len(self.stdout) > STDOUT_CAP_BYTES or len(self.stderr) > STDERR_CAP_BYTES:
            raise DrainError("drained output exceeds its cap")
        if self.stop is not None and self.stop is not OutputStop.OUTPUT_LIMIT:
            raise DrainError("a drain stops only on its own output cap")


def _validate(descriptor: int) -> None:
    if not stat.S_ISFIFO(os.fstat(descriptor).st_mode):
        raise DrainError("owned output is not a pipe")
    if fcntl.fcntl(descriptor, fcntl.F_GETFL) & os.O_ACCMODE != os.O_RDONLY:
        raise DrainError("owned output is not a read pipe")
    os.set_blocking(descriptor, False)


def _close_both(descriptors: tuple[int, int]) -> None:
    for descriptor in descriptors:
        try:
            os.close(descriptor)
        except OSError:
            continue


def _check_limits(limits: object) -> None:
    if type(limits) is not DrainLimits:
        raise DrainError("invalid drain limits")
    limits.__post_init__()


def _take(descriptors: tuple[int, int], limits: DrainLimits) -> None:
    """Validate the transferred read ends; on any refusal both are closed (owned from here)."""
    try:
        _check_limits(limits)
        for descriptor in descriptors:
            _validate(descriptor)
    except DrainError:
        _close_both(descriptors)
        raise
    except (OSError, AttributeError, TypeError):
        _close_both(descriptors)
        raise DrainError("owned output descriptors or limits are unusable") from None


class _PipePair:
    """Event-loop reader callbacks for the two owned pipes; the first cap breach wins."""

    def __init__(
        self, loop: asyncio.AbstractEventLoop, descriptors: tuple[int, int], limits: DrainLimits
    ) -> None:
        self.loop = loop
        self.finished: asyncio.Future[OutputStop | None] = loop.create_future()
        self.buffers = {descriptor: bytearray() for descriptor in descriptors}
        self.caps = dict(zip(descriptors, (limits.stdout_cap, limits.stderr_cap), strict=True))
        self.chunk = limits.read_chunk
        self.open_ends = set(descriptors)

    def ready(self, descriptor: int) -> None:
        if self.finished.done():
            return
        buffer = self.buffers[descriptor]
        try:
            data = os.read(descriptor, min(self.chunk, self.caps[descriptor] + 1 - len(buffer)))
        except BlockingIOError:
            return
        except OSError:
            self.finished.set_exception(DrainError("owned output read failed"))
            return
        if not data:
            self.loop.remove_reader(descriptor)
            self.open_ends.discard(descriptor)
            if not self.open_ends:
                self.finished.set_result(None)
            return
        buffer += data
        if len(buffer) > self.caps[descriptor]:
            self.finished.set_result(OutputStop.OUTPUT_LIMIT)

    def kept(self, descriptor: int) -> bytes:
        return bytes(self.buffers[descriptor][: self.caps[descriptor]])


async def drain_owned_pipes(stdout_fd: int, stderr_fd: int, *, limits: DrainLimits) -> Drained:
    """Read both transferred pipes to EOF or to the first cap breach; always close both."""
    descriptors = (stdout_fd, stderr_fd)
    if any(type(value) is not int or value < 0 for value in descriptors) or stdout_fd == stderr_fd:
        raise DrainError("invalid transferred descriptors")
    _take(descriptors, limits)
    loop = asyncio.get_running_loop()
    pair = _PipePair(loop, descriptors, limits)
    try:
        for descriptor in descriptors:
            loop.add_reader(descriptor, pair.ready, descriptor)
        stop = await pair.finished
    finally:
        for descriptor in descriptors:
            loop.remove_reader(descriptor)
        _close_both(descriptors)
        if not pair.finished.done():
            pair.finished.cancel()
    return Drained(pair.kept(stdout_fd), pair.kept(stderr_fd), stop)
