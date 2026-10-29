"""attestd's owned-pipe drainer for one call's stdout and stderr (P78-2 R8; brain plan 5.2).

Owner documents: .cache/si-design/PLAN.md 4.7 (SI6A: attestd reads the answer only from its
own pipe) and the P78-2 runtime design (R8). The IMAGE helper hands attestd the read ends of the
child's stdout and stderr pipes; this module owns them from then on and always closes both.

Both pipes are read CONCURRENTLY on the event loop, so a CLI that writes a lot to stderr before
its answer never blocks on a full pipe (brain plan B6: "10 MB on stderr causes no deadlock").
The caps of brain plan 5.2 hold: stdout 4 MiB, stderr 256 KiB. One byte over either cap stops
the drain at once with ``OUTPUT_LIMIT``; the bytes kept are exactly the first ``cap`` bytes and
the owner then cancels the child through its IMAGE control connection.

The live watch of the call (``live_watch.watch_for``: the profile's pinned sign-in prompts, the
claude stream-json lockdown) reads the same bytes as they arrive, inside the caps, and also
stops the drain at once: ``SIGN_IN_PROMPT`` (the L0 ``RunnerStop``), or a lockdown breach, for
which the kept standard output ends exactly with the breaching line (``Drained.lockdown``; B5
has no RunnerStop for it, L0 ``classify`` reads the breach from those bytes first). The first
stop wins; the owner then cancels the child the same way. No raw output is ever logged or echoed
in an error; no clock is read (the owner enforces the deadline by cancelling this coroutine,
which closes both pipes).
"""

import asyncio
import fcntl
import os
import stat
from dataclasses import dataclass
from typing import Final

from trader_safebox.attestd.live_watch import LiveScan, LiveWatch
from trader_safebox.attestd.reply import STDOUT_CAP_BYTES, OutputStop
from trader_safebox.attestd.spawn_profile import (
    STDERR_CAP_BYTES,
    LaunchProfile,
    ProfileHeldError,
    ProfileTable,
)

READ_CHUNK_BYTES: Final = 64 * 1024
DRAIN_STOPS: Final = frozenset({OutputStop.OUTPUT_LIMIT, OutputStop.SIGN_IN_PROMPT})
"""The stops a drain takes itself; every other stop is the owner's."""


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
    """The bytes attestd read itself, at most the caps, and its own stop (None: both EOF).

    ``lockdown`` is the live lockdown stop: ``stdout`` then ends with the breaching line and
    ``stop`` is None (no RunnerStop exists for it).
    """

    stdout: bytes
    stderr: bytes
    stop: OutputStop | None
    lockdown: bool = False

    def __post_init__(self) -> None:
        if type(self.stdout) is not bytes or type(self.stderr) is not bytes:
            raise DrainError("drained output must be bytes")
        if len(self.stdout) > STDOUT_CAP_BYTES or len(self.stderr) > STDERR_CAP_BYTES:
            raise DrainError("drained output exceeds its cap")
        if self.stop is not None and (
            type(self.stop) is not OutputStop or self.stop not in DRAIN_STOPS
        ):
            raise DrainError("a drain stops only on its own cap or live watch")
        flag: object = self.lockdown
        if type(flag) is not bool or (flag and (self.stop is not None or not self.stdout)):
            raise DrainError("a lockdown stop keeps its breaching line and no other stop")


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


def _take(descriptors: tuple[int, int], limits: DrainLimits, watch: LiveWatch) -> LiveScan:
    """Validate the transferred read ends; on any refusal both are closed (owned from here)."""
    try:
        _check_limits(limits)
        scan = LiveScan(watch)
        for descriptor in descriptors:
            _validate(descriptor)
    except DrainError:
        _close_both(descriptors)
        raise
    except (OSError, AttributeError, TypeError, ValueError):
        _close_both(descriptors)
        raise DrainError("owned output descriptors, limits or watch are unusable") from None
    return scan


class _PipePair:
    """Event-loop reader callbacks for the two owned pipes; the first cap breach or live stop
    wins (the live watch reads only the bytes inside the cap, before the cap is judged)."""

    def __init__(
        self,
        loop: asyncio.AbstractEventLoop,
        descriptors: tuple[int, int],
        limits: DrainLimits,
        scan: LiveScan,
    ) -> None:
        self.loop = loop
        self.finished: asyncio.Future[None] = loop.create_future()
        self.stdout_fd, self.stderr_fd = descriptors
        self.buffers = {descriptor: bytearray() for descriptor in descriptors}
        self.caps = dict(zip(descriptors, (limits.stdout_cap, limits.stderr_cap), strict=True))
        self.chunk = limits.read_chunk
        self.open_ends = set(descriptors)
        self.scan = scan
        self.stop: OutputStop | None = None
        self.breach_end: int | None = None

    def _live(self, descriptor: int, *, eof: bool) -> bool:
        buffer = self.buffers[descriptor]
        end = min(len(buffer), self.caps[descriptor])
        if descriptor == self.stdout_fd:
            self.breach_end = self.scan.breach(buffer, end, eof=eof)
            return self.breach_end is not None
        if self.scan.prompt(buffer, end, eof=eof):
            self.stop = OutputStop.SIGN_IN_PROMPT
            return True
        return False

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
            if self._live(descriptor, eof=True) or not self.open_ends:
                self.finished.set_result(None)
            return
        buffer += data
        if self._live(descriptor, eof=False):
            self.finished.set_result(None)
        elif len(buffer) > self.caps[descriptor]:
            self.stop = OutputStop.OUTPUT_LIMIT
            self.finished.set_result(None)

    def drained(self) -> Drained:
        """The kept bytes: at most the caps; stdout up to the breaching line after a lockdown."""
        breach = self.breach_end
        stdout_end = self.caps[self.stdout_fd] if breach is None else breach
        return Drained(
            bytes(self.buffers[self.stdout_fd][:stdout_end]),
            bytes(self.buffers[self.stderr_fd][: self.caps[self.stderr_fd]]),
            self.stop,
            breach is not None,
        )


async def drain_owned_pipes(
    stdout_fd: int, stderr_fd: int, *, limits: DrainLimits, watch: LiveWatch
) -> Drained:
    """Read both transferred pipes to EOF, to the first cap breach or to the first live stop of
    ``watch`` (``live_watch.watch_for`` of the bound call); always close both."""
    descriptors = (stdout_fd, stderr_fd)
    if any(type(value) is not int or value < 0 for value in descriptors) or stdout_fd == stderr_fd:
        raise DrainError("invalid transferred descriptors")
    scan = _take(descriptors, limits, watch)
    loop = asyncio.get_running_loop()
    pair = _PipePair(loop, descriptors, limits, scan)
    try:
        for descriptor in descriptors:
            loop.add_reader(descriptor, pair.ready, descriptor)
        await pair.finished
    finally:
        for descriptor in descriptors:
            loop.remove_reader(descriptor)
        _close_both(descriptors)
        if not pair.finished.done():
            pair.finished.cancel()
    return pair.drained()
