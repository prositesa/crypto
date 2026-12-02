"""FN24/FN25 power start under kill -9: every start that reached the log is counted, and the next
start reads the last acknowledged heartbeat.

Each iteration is one Core run in a child process in its own session (the ``run_bounded`` pattern
of tests/unit/scaffold/test_hypothesis.py and test_alive_kill.py: own session, the whole session
killed, bounded reap, pipes closed on every path). The child runs the real ``PowerStart`` on the
real ``alive.json`` and ``crashes.json`` writers in one private directory: begin, two heartbeats,
clean stop. It acknowledges each completed step on a pipe and parks at one chosen step boundary,
where the parent kills its session, so every kill point is exact and no test depends on a real
clock. The boundaries are before and after the read, before and after the start record, after
the count, after each heartbeat, between the loop stop and the clean-stop record, after it, and
the end of the run.

The parent keeps a model of the acknowledged state: the starts the log took (with the credit
rule of ``crash_log.py``), the clean stops and the last heartbeat. Every child's start reports
what it read and what it counted, and must agree with the model: the previous heartbeat is
still seen and every recorded start is counted. After every kill both files must equal the model.
Boots change every second run, so both PROCESS_RESTART and HOST_REBOOT starts, credits, and
starts whose ``alive.json`` still holds an earlier run's heartbeat (the r4a hazard) all occur.
The same loop on the credit-dropping mutant is RED.
"""

import contextlib
import itertools
import os
import random
import selectors
import signal
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.sys.power.test_power_start import write_mutant
from trader.sys.power import power_start as subject
from trader.sys.power.alive import POWER_ALIVE_VERSION, PowerAlive, read_power_alive
from trader.sys.power.crash_log import (
    HOUR_NS,
    MAX_CRASH_ENTRIES,
    CrashEntry,
    CrashLog,
    CrashLogRecorder,
    append_start,
    crashes_in_hour,
    mark_clean_stop,
    read_crash_log,
)
from trader_domain.clock import NS_PER_MS, NS_PER_S

linux_only = pytest.mark.skipif(
    sys.platform != "linux", reason="POSIX sessions, SIGKILL and directory descriptors"
)

POINTS = (
    "read.pre",
    "read.post",
    "record.pre",
    "record.post",
    "begun",
    "beat.1",
    "beat.2",
    "clean.pre",
    "clean.post",
    "DONE",
)
"""Every step boundary of one run; DONE is the end of a complete run."""
PREFIX = ("DONE", "DONE", "DONE", "begun", "DONE")
"""Fixed first runs, so each case occurs whatever the seed: a first start (boot 0), a
PROCESS_RESTART (boot 0), a HOST_REBOOT with a credit (boot 1), a start killed before its first
heartbeat (boot 1), and a new boot that finds that boot's earlier run's heartbeat (boot 2)."""
BEATS = 2
SEED = 20261113
EXTRA_POINTS = 6
MIN_ITERATIONS = 2 * len(POINTS)
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
REAP_TIMEOUT_S = 30
REAL_SUBJECT = "-"
T0 = 1_800_000_000_000_000_000
S = NS_PER_S
GAP_NS = 100 * S
"""Real time between two runs; a run's heartbeats come one and two seconds after its start."""
BOOT_MONO_NS = 30 * S
PRECISION_S = 10
BOOTS = tuple(f"5e1f0000-0000-4000-8000-{index:012x}" for index in range(32))

CHILD = r"""
import asyncio
import importlib.util
import os
import signal
import sys
from pathlib import Path

source, directory, boot = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
utc, mono, target = int(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
beats, precision = int(sys.argv[7]), int(sys.argv[8])
if source == "-":
    from trader.sys.power import power_start as subject
else:
    spec = importlib.util.spec_from_file_location("power_start_under_kill", source)
    subject = importlib.util.module_from_spec(spec)
    sys.modules["power_start_under_kill"] = subject
    spec.loader.exec_module(subject)
from trader.sys.power.alive import AliveRecorder, read_power_alive
from trader.sys.power.crash_log import CrashLogRecorder

STEP = 1_000_000_000


def say(text):
    os.write(1, (text + "\n").encode("ascii"))


def park(text):
    say(text)
    while True:
        signal.pause()


def point(name):
    if name == target:
        park("AT " + name)


class Clock:
    def __init__(self):
        self.utc = utc
        self.mono = mono

    def read_utc(self):
        value, self.utc = self.utc, self.utc + STEP
        return value

    def read_mono(self):
        value, self.mono = self.mono, self.mono + STEP
        return value


def read(path, *, owner_uid):
    point("read.pre")
    record = read_power_alive(path, owner_uid=owner_uid)
    if record is None:
        say("READ -")
    else:
        say(f"READ {record.boot_id} {record.ts_utc_ns} {record.ts_mono_ns}")
    point("read.post")
    return record


class Recorder:
    def __init__(self):
        self.real = CrashLogRecorder(directory)

    def record_start(self, **stamps):
        point("record.pre")
        log = self.real.record_start(**stamps)
        say("RECORDED")
        point("record.post")
        return log

    def record_clean_stop(self, **stamps):
        point("clean.pre")
        log = self.real.record_clean_stop(**stamps)
        say("CLEAN")
        point("clean.post")
        return log


clock = Clock()
start = subject.PowerStart(
    alive=subject.AliveSource(directory=directory, owner_uid=os.geteuid(), reader=read),
    recorder=Recorder(),
    boot_id=boot,
    clock=subject.PowerClock(utc_ns=clock.read_utc, mono_ns=clock.read_mono),
    precision_s=precision,
)
evidence = start.begin()
restart = evidence.restart
fields = (
    "-" if restart.boot_class is None else restart.boot_class.value,
    "-" if restart.window is None else str(restart.window.start_ms),
    "-" if restart.window is None else str(restart.window.end_ms),
    "-" if evidence.crashes_in_hour is None else str(evidence.crashes_in_hour),
    ",".join(evidence.unknown) or "-",
)
say("BEGUN " + " ".join(fields))
point("begun")
writer = AliveRecorder(directory)
written = 0


async def main():
    enough = asyncio.Event()

    def write(record):
        global written
        writer.write(record)
        written += 1
        say(f"BEAT {record.ts_utc_ns} {record.ts_mono_ns}")
        point(f"beat.{written}")
        if written >= beats:
            enough.set()

    async def sleep(seconds):
        await asyncio.sleep(0.001)

    loop = start.alive_loop(write=write, sleep=sleep)
    running = asyncio.ensure_future(loop.run())
    waiting = asyncio.ensure_future(enough.wait())
    await asyncio.wait((running, waiting), return_when=asyncio.FIRST_COMPLETED)
    if running.done():
        running.result()
    stop = start.clean_stop()
    say(f"STOPPED {stop.unknown}")
    await running
    waiting.cancel()


asyncio.run(main())
park("DONE")
"""


def kill_plan(seed: int) -> list[str]:
    """The fixed prefix, then every step boundary twice and seeded repeats in a seeded order."""
    rng = random.Random(seed)  # noqa: S311 - a fixed order for a test, not a secret
    points = [*POINTS, *POINTS]
    points += [rng.choice(POINTS) for _ in range(EXTRA_POINTS)]
    rng.shuffle(points)
    return [*PREFIX, *points]


@dataclass(frozen=True)
class Run:
    """One run's boot and start stamps: a new boot every second run, its clock in step with UTC."""

    boot: str
    utc: int
    mono: int


def run_of(index: int) -> Run:
    return Run(BOOTS[index // 2], T0 + index * GAP_NS, BOOT_MONO_NS + (index % 2) * GAP_NS)


class Model:
    """The acknowledged state: the log's starts, their clean stops and credits, the last heartbeat.

    The credit rule is the one ``crash_log.py`` documents, written out here independently: when a
    start opens a new boot, a last heartbeat of the newest entry's boot, stamped at or after that
    entry's start, is stored on that entry; one stamped before that start is an earlier run's
    (``stale``) and stores nothing. Every start of a run lies within the hour of the newest (at
    most 32 boots of at most 102 s of monotonic time each), so the count is the number of entries
    after the first whose predecessor did not stop cleanly.
    """

    def __init__(self) -> None:
        self.entries: list[CrashEntry] = []
        self.beat: PowerAlive | None = None
        self.stale = 0

    def append(self, run: Run) -> None:
        if self.entries and self.beat is not None:
            newest = self.entries[-1]
            if self.beat.boot_id == newest.boot_id and run.boot != newest.boot_id:
                if self.beat.ts_mono_ns < newest.start_mono_ns:
                    self.stale += 1
                else:
                    self.entries[-1] = CrashEntry(
                        boot_id=newest.boot_id,
                        start_utc_ns=newest.start_utc_ns,
                        start_mono_ns=newest.start_mono_ns,
                        clean_stop=newest.clean_stop,
                        last_alive_mono_ns=self.beat.ts_mono_ns,
                    )
        self.entries.append(
            CrashEntry(
                boot_id=run.boot,
                start_utc_ns=run.utc,
                start_mono_ns=run.mono,
                clean_stop=False,
                last_alive_mono_ns=None,
            )
        )
        assert len(self.entries) < MAX_CRASH_ENTRIES

    def stopped_cleanly(self) -> None:
        newest = self.entries[-1]
        self.entries[-1] = CrashEntry(
            boot_id=newest.boot_id,
            start_utc_ns=newest.start_utc_ns,
            start_mono_ns=newest.start_mono_ns,
            clean_stop=True,
            last_alive_mono_ns=newest.last_alive_mono_ns,
        )

    def count(self) -> int:
        return sum(not before.clean_stop for before in self.entries[:-1])

    def read_line(self) -> str:
        if self.beat is None:
            return "-"
        return f"{self.beat.boot_id} {self.beat.ts_utc_ns} {self.beat.ts_mono_ns}"

    def begun_line(self, run: Run) -> str:
        """What the start of ``run`` must report, read right after its start is in the model."""
        if self.beat is None:
            restart = "- - -"
        else:
            kind = "PROCESS_RESTART" if self.beat.boot_id == run.boot else "HOST_REBOOT"
            restart = f"{kind} {self.beat.ts_utc_ns // NS_PER_MS} {run.utc // NS_PER_MS}"
        return f"{restart} {self.count()} -"


def describe(evidence: subject.PowerStartEvidence) -> str:
    """The child's BEGUN fields, for a start the parent makes itself."""
    restart = evidence.restart
    fields = (
        "-" if restart.boot_class is None else restart.boot_class.value,
        "-" if restart.window is None else str(restart.window.start_ms),
        "-" if restart.window is None else str(restart.window.end_ms),
        "-" if evidence.crashes_in_hour is None else str(evidence.crashes_in_hour),
        ",".join(evidence.unknown) or "-",
    )
    return " ".join(fields)


@dataclass(frozen=True)
class Killed:
    """What the child acknowledged before it parked, and where it parked."""

    lines: tuple[str, ...]
    stopped: str


def _environment() -> dict[str, str]:
    environment = dict(os.environ)
    source_root = str(Path(subject.__file__).resolve().parents[3])
    inherited = environment.get("PYTHONPATH", "")
    environment["PYTHONPATH"] = os.pathsep.join(part for part in (source_root, inherited) if part)
    return environment


def _follow(descriptor: int) -> Killed:
    """Read the child's lines until it parks; a silent or ended child fails the test."""
    lines: list[str] = []
    pending = b""
    with selectors.DefaultSelector() as selector:
        selector.register(descriptor, selectors.EVENT_READ)
        while True:
            assert selector.select(WAIT_S), "the run child made no progress"
            chunk = os.read(descriptor, 4096)
            assert chunk, "the run child ended before its kill point"
            pending += chunk
            while b"\n" in pending:
                line, _, pending = pending.partition(b"\n")
                text = line.decode("ascii")
                if text == "DONE" or text.startswith("AT "):
                    return Killed(tuple(lines), text.removeprefix("AT "))
                lines.append(text)


def kill_once(directory: Path, scratch: Path, *, source: str, run: Run, target: str) -> Killed:
    """Run one Core run in a child to its kill point and kill its whole session there."""
    command = [
        sys.executable, "-c", CHILD, source, str(directory), run.boot,
        str(run.utc), str(run.mono), target, str(BEATS), str(PRECISION_S),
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


def check_run(model: Model, run: Run, killed: Killed) -> set[str]:
    """Apply one run's acknowledged lines to the model, checking each report; the classes seen."""
    classes: set[str] = set()
    for line in killed.lines:
        kind, _, rest = line.partition(" ")
        if kind == "READ":
            assert rest == model.read_line(), f"the start did not read the last heartbeat: {line}"
        elif kind == "RECORDED":
            model.append(run)
        elif kind == "BEGUN":
            assert rest == model.begun_line(run), f"the start reported {line}"
            classes.add(rest.split()[0])
        elif kind == "BEAT":
            utc, mono = (int(part) for part in rest.split())
            model.beat = PowerAlive(
                v=POWER_ALIVE_VERSION, boot_id=run.boot, ts_utc_ns=utc, ts_mono_ns=mono
            )
        elif kind == "CLEAN":
            model.stopped_cleanly()
        elif kind == "STOPPED":
            assert rest == "None", line
        else:
            raise AssertionError(f"unknown child line {line!r}")
    return classes


def check_files(model: Model, directory: Path) -> None:
    """Both files hold exactly the acknowledged state after a kill."""
    log = read_crash_log(directory, owner_uid=os.geteuid())
    stored = () if log is None else log.entries
    assert stored == tuple(model.entries), "the crash log differs from the acknowledged starts"
    assert read_power_alive(directory, owner_uid=os.geteuid()) == model.beat, (
        "alive.json differs from the last acknowledged heartbeat"
    )


@dataclass(frozen=True)
class LoopReport:
    iterations: int
    stopped_at: frozenset[str]
    classes: frozenset[str]
    credited: int
    stale: int
    clean: int


def kill_loop(source: str, home: Path) -> tuple[Model, LoopReport]:
    """Kill one run at each step boundary of the plan; each next start agrees with the model."""
    directory = home / "data"
    directory.mkdir(mode=0o700)
    scratch = home / "scratch"
    scratch.mkdir()
    model = Model()
    stopped_at: set[str] = set()
    classes: set[str] = set()
    plan = kill_plan(SEED)
    for index, target in enumerate(plan):
        run = run_of(index)
        killed = kill_once(directory, scratch, source=source, run=run, target=target)
        assert killed.stopped == target, killed
        stopped_at.add(killed.stopped)
        classes |= check_run(model, run, killed)
        check_files(model, directory)
    credited = sum(item.last_alive_mono_ns is not None for item in model.entries)
    clean = sum(item.clean_stop for item in model.entries)
    report = LoopReport(
        len(plan), frozenset(stopped_at), frozenset(classes), credited, model.stale, clean
    )
    return model, report


def test_the_kill_plan_covers_every_boundary_twice_in_a_seeded_order() -> None:
    plan = kill_plan(SEED)
    assert len(plan) == len(PREFIX) + MIN_ITERATIONS + EXTRA_POINTS
    assert plan[: len(PREFIX)] == list(PREFIX)
    shuffled = plan[len(PREFIX) :]
    assert all(shuffled.count(point) >= 2 for point in POINTS)
    assert set(shuffled) == set(POINTS)
    assert plan == kill_plan(SEED)
    assert plan != kill_plan(SEED + 1)
    runs = [run_of(index) for index in range(len(plan) + 1)]
    assert len(runs) <= len(BOOTS)
    assert len({run.boot for run in runs}) == (len(runs) + 1) // 2
    assert all(later.utc > earlier.utc for earlier, later in itertools.pairwise(runs))
    assert len(BOOTS) * (GAP_NS + BEATS * S) < HOUR_NS, "a start of the plan could leave the hour"
    compile(CHILD, "<run child>", "exec")


RUN_SHAPES: tuple[tuple[int, bool] | None, ...] = (
    None,
    *((beats, clean) for beats in (0, 1) for clean in (False, True)),
)
"""A run killed before its start was recorded, or recorded with 0 or 1 heartbeat, clean or not."""


def test_the_model_agrees_with_the_crash_log_on_every_short_history() -> None:
    """The oracle is qualified against the real pure functions on any host, before any kill.

    Every history of four runs (boots 0, 0, 1, 1) of every shape: after each start and each clean
    stop the model's entries and count equal ``append_start`` and ``crashes_in_hour`` given the
    same heartbeat. The credit and the earlier run's heartbeat both occur among them.
    """
    credited = stale = 0
    for history in itertools.product(RUN_SHAPES, repeat=4):
        model = Model()
        log: CrashLog | None = None
        for index, shape in enumerate(history):
            if shape is None:
                continue
            run = run_of(index)
            beat = model.beat
            log = append_start(
                log,
                boot_id=run.boot,
                start_utc_ns=run.utc,
                start_mono_ns=run.mono,
                alive_boot_id=None if beat is None else beat.boot_id,
                alive_mono_ns=None if beat is None else beat.ts_mono_ns,
            )
            model.append(run)
            assert log.entries == tuple(model.entries), history
            count = crashes_in_hour(log, boot_id=run.boot, now_utc_ns=run.utc, now_mono_ns=run.mono)
            assert count == model.count(), history
            beats, clean = shape
            for written in range(1, beats + 1):
                model.beat = PowerAlive(
                    v=POWER_ALIVE_VERSION,
                    boot_id=run.boot,
                    ts_utc_ns=run.utc + written * S,
                    ts_mono_ns=run.mono + written * S,
                )
            if clean:
                log = mark_clean_stop(log, boot_id=run.boot)
                model.stopped_cleanly()
                assert log.entries == tuple(model.entries), history
        credited += any(item.last_alive_mono_ns is not None for item in model.entries)
        stale += model.stale
    assert credited > 0
    assert stale > 0


@linux_only
def test_a_run_killed_at_any_step_never_loses_a_recorded_start_or_a_heartbeat(
    tmp_path: Path,
) -> None:
    model, report = kill_loop(REAL_SUBJECT, tmp_path)
    assert report.iterations >= MIN_ITERATIONS
    assert report.stopped_at == frozenset(POINTS)
    assert report.classes == {"-", "PROCESS_RESTART", "HOST_REBOOT"}
    assert report.credited > 0, "no boot change followed a heartbeat: the credit path was not run"
    assert report.stale > 0, "no start found an earlier run's heartbeat: the r4a path was not run"
    assert report.clean > 0
    directory = tmp_path / "data"
    run = run_of(report.iterations)
    recorder = CrashLogRecorder(directory)
    start = subject.PowerStart(
        alive=subject.AliveSource(directory=directory, owner_uid=os.geteuid()),
        recorder=recorder,
        boot_id=run.boot,
        clock=subject.PowerClock(utc_ns=lambda: run.utc, mono_ns=lambda: run.mono),
        precision_s=PRECISION_S,
    )
    evidence = start.begin()
    recorder.close()
    previous = model.read_line()
    model.append(run)
    assert describe(evidence) == model.begun_line(run), previous
    check_files(model, directory)


@linux_only
def test_mutant_dropping_the_credit_turns_the_kill_loop_red(tmp_path: Path) -> None:
    mutants = tmp_path / "mutants"
    mutants.mkdir()
    source = write_mutant("credit_dropped", mutants)
    with pytest.raises(AssertionError, match="crash log differs"):
        kill_loop(str(source), tmp_path)
