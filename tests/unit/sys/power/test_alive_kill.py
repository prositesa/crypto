"""FN24 ``alive.json`` under kill -9: a killed writer never costs an acknowledged record.

A child process in its own session (the ``run_bounded`` pattern of
tests/unit/scaffold/test_hypothesis.py: own session, the whole session killed, bounded reap,
pipes closed on every path) writes records and acknowledges each completed write on a pipe. It
parks at one chosen operating-system call of the writer (before or after it) and the parent
kills the session there, so every kill point is exact and no test depends on a real clock. After
each kill the reader must return a valid record that is not older than the last acknowledged
write. The same loop run on the in-place mutant of the writer (no temporary file, no replace)
is RED.
"""

import contextlib
import os
import random
import re
import selectors
import signal
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.sys.power.test_alive import BOOT, names, write_mutant
from trader.sys.power import alive
from trader.sys.power.alive import ALIVE_JSON_NAME, AliveRecorder, PowerAliveError

linux_only = pytest.mark.skipif(
    sys.platform != "linux", reason="POSIX sessions, SIGKILL and directory descriptors"
)

WRITES = 4
SEED = 20261112
EXTRA_POINTS = 16
MIN_ITERATIONS = 50
PHASES = ("pre", "post")
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
REAP_TIMEOUT_S = 30
REAL_SUBJECT = "-"
_TEMP_NAME = re.compile(r"\.alive\.json\.[0-9]+\.[0-9]+")

CHILD = r"""
import importlib.util
import os
import signal
import sys
from pathlib import Path

source, directory, boot = sys.argv[1], Path(sys.argv[2]), sys.argv[7]
base, writes, target, phase = int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
if source == "-":
    from trader.sys.power import alive
else:
    spec = importlib.util.spec_from_file_location("alive_under_kill", source)
    alive = importlib.util.module_from_spec(spec)
    sys.modules["alive_under_kill"] = alive
    spec.loader.exec_module(alive)


def say(text):
    os.write(1, (text + "\n").encode("ascii"))


def park(text):
    say(text)
    while True:
        signal.pause()


class CountedOs:
    wrapped = frozenset({"open", "fchmod", "write", "fsync", "replace", "unlink"})

    def __init__(self):
        self.count = 0
        self.armed = False

    def __getattr__(self, name):
        real = getattr(os, name)
        if name not in self.wrapped or not self.armed:
            return real

        def call(*args, **kwargs):
            self.count += 1
            here = self.count == target
            if here and phase == "pre":
                park(f"AT {self.count} pre {name}")
            result = real(*args, **kwargs)
            if here and phase == "post":
                park(f"AT {self.count} post {name}")
            return result

        return call


counted = CountedOs()
alive.os = counted
recorder = alive.AliveRecorder(directory)
for index in range(writes):
    stamp = base + index
    record = alive.PowerAlive(v=1, boot_id=boot, ts_utc_ns=stamp, ts_mono_ns=stamp)
    counted.armed = True
    recorder.write(record)
    counted.armed = False
    say(f"ACK {stamp}")
park(f"DONE {counted.count}")
"""


@dataclass(frozen=True)
class Killed:
    """What the child reported before the parent killed its session."""

    acked: int | None
    stopped: str


def kill_points(operations: int, seed: int) -> list[tuple[int, str]]:
    """Every (call, phase) once, one point past the last call, seeded repeats; seeded order."""
    rng = random.Random(seed)  # noqa: S311 - a fixed order for a test, not a secret
    points = [(call, phase) for call in range(1, operations + 1) for phase in PHASES]
    points.append((operations + 1, PHASES[0]))
    points += [(rng.randrange(1, operations + 1), rng.choice(PHASES)) for _ in range(EXTRA_POINTS)]
    rng.shuffle(points)
    return points


def _environment() -> dict[str, str]:
    environment = dict(os.environ)
    source_root = str(Path(alive.__file__).resolve().parents[3])
    inherited = environment.get("PYTHONPATH", "")
    environment["PYTHONPATH"] = os.pathsep.join(part for part in (source_root, inherited) if part)
    return environment


def _follow(descriptor: int) -> Killed:
    """Read the child's lines until it parks; a silent or ended child fails the test."""
    acked: int | None = None
    pending = b""
    with selectors.DefaultSelector() as selector:
        selector.register(descriptor, selectors.EVENT_READ)
        while True:
            assert selector.select(WAIT_S), "the writer child made no progress"
            chunk = os.read(descriptor, 4096)
            assert chunk, "the writer child ended before its kill point"
            pending += chunk
            while b"\n" in pending:
                line, _, pending = pending.partition(b"\n")
                text = line.decode("ascii")
                if not text.startswith("ACK "):
                    return Killed(acked, text)
                acked = int(text.removeprefix("ACK "))


def kill_once(
    directory: Path, scratch: Path, *, source: str, base: int, target: int, phase: str
) -> Killed:
    """Run one writer child to its kill point and kill its whole session there."""
    command = [
        sys.executable, "-c", CHILD, source, str(directory),
        str(base), str(WRITES), str(target), phase, BOOT,
    ]  # fmt: skip
    errors_path = scratch / "child.err"
    with errors_path.open("wb") as errors:
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=errors,
            bufsize=0,
            cwd=scratch,
            env=_environment(),
            start_new_session=True,
        )
        stream = process.stdout
        assert stream is not None
        try:
            try:
                killed = _follow(stream.fileno())
            except AssertionError as error:
                errors.flush()
                detail = errors_path.read_bytes()[-4000:].decode("utf-8", "replace")
                raise AssertionError(f"{error}\n{detail}") from error
            os.killpg(process.pid, signal.SIGKILL)
            assert process.wait(timeout=REAP_TIMEOUT_S) == -signal.SIGKILL
        finally:
            if process.poll() is None:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=REAP_TIMEOUT_S)
            stream.close()
    return killed


def survivor(directory: Path, floor: int | None, killed: Killed, ceiling: int) -> int | None:
    """The record after a kill: valid, and never older than the last acknowledged write."""
    record = alive.read_power_alive(directory, owner_uid=os.geteuid())
    least = killed.acked if killed.acked is not None else floor
    if record is None:
        assert least is None, f"the record is gone after {killed}"
        return None
    assert record.boot_id == BOOT
    assert record.ts_mono_ns == record.ts_utc_ns
    assert record.ts_utc_ns <= ceiling, (record, killed)
    if least is not None:
        assert record.ts_utc_ns >= least, (record, killed)
    return record.ts_utc_ns


@dataclass(frozen=True)
class LoopReport:
    iterations: int
    leftovers: int
    stopped_at: frozenset[str]


def kill_loop(source: str, home: Path) -> LoopReport:
    """Kill a writer at every call of its writes; the reader holds after each kill."""
    directory = home / "data"
    directory.mkdir(mode=0o700)
    scratch = home / "scratch"
    scratch.mkdir()
    base = 1000
    complete = kill_once(directory, scratch, source=source, base=base, target=0, phase="pre")
    assert complete.acked == base + WRITES - 1, complete
    assert complete.stopped.startswith("DONE "), complete
    operations = int(complete.stopped.removeprefix("DONE "))
    assert operations >= WRITES, complete
    assert operations % WRITES == 0, complete
    floor = survivor(directory, None, complete, base + WRITES - 1)
    assert floor == base + WRITES - 1
    leftovers = 0
    stopped_at: set[str] = set()
    points = kill_points(operations, SEED)
    for target, phase in points:
        base += 1000
        killed = kill_once(directory, scratch, source=source, base=base, target=target, phase=phase)
        floor = survivor(directory, floor, killed, base + WRITES - 1)
        leftovers += sum(_TEMP_NAME.fullmatch(name) is not None for name in names(directory))
        stopped_at.add(killed.stopped.split()[-1] if killed.stopped.startswith("AT ") else "DONE")
    return LoopReport(len(points), leftovers, frozenset(stopped_at))


def test_the_kill_points_cover_every_call_twice_in_a_seeded_order() -> None:
    points = kill_points(24, SEED)
    assert len(points) == 24 * 2 + 1 + EXTRA_POINTS
    assert (25, "pre") in points
    assert len(points) >= MIN_ITERATIONS
    assert {(call, phase) for call in range(1, 25) for phase in PHASES} <= set(points)
    assert points == kill_points(24, SEED)
    assert points != sorted(points)
    assert points != kill_points(24, SEED + 1)
    compile(CHILD, "<writer child>", "exec")


@linux_only
def test_a_writer_killed_at_any_call_never_loses_an_acknowledged_record(tmp_path: Path) -> None:
    report = kill_loop(REAL_SUBJECT, tmp_path)
    assert report.iterations >= MIN_ITERATIONS
    assert report.stopped_at >= {"open", "fchmod", "write", "fsync", "replace", "DONE"}
    assert report.leftovers > 0, "no kill left a temporary file: the leftover path was not run"
    directory = tmp_path / "data"
    AliveRecorder(directory).close()
    assert names(directory) == [ALIVE_JSON_NAME]
    assert alive.read_power_alive(directory, owner_uid=os.geteuid()) is not None


@linux_only
def test_mutant_in_place_writer_turns_the_kill_loop_red(tmp_path: Path) -> None:
    mutants = tmp_path / "mutants"
    mutants.mkdir()
    source = write_mutant("writer_in_place", mutants)
    with pytest.raises(PowerAliveError, match="not one strict versioned record"):
        kill_loop(str(source), tmp_path)
    assert (tmp_path / "data" / ALIVE_JSON_NAME).read_bytes() == b""
