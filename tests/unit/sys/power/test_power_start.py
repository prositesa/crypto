"""FN24/FN25 power start and clean stop: the order, the UNKNOWN mapping and goldens on real files.

The controls run the real subject on concrete inputs with fake readers, clocks and loops, and a
fake recorder that applies the real pure ``append_start`` and ``mark_clean_stop``, so they run on
any host. Each named mutant of the subject (built from its own source text, each replacement
applied exactly once, and built before the block that expects its RED) turns its control RED.

The goldens are Linux only: the real ``alive.json`` and ``crashes.json`` writers and readers in a
private 0700 temporary directory owned by the test's effective uid. Some goldens also run on a
mutant, which must turn them RED.

No production clock is read: the clocks are fakes, waits are Events and one-millisecond ticks,
and the only real-clock value is the outer bound FUNCTIONAL_JOURNAL_WAIT_MS, never the subject.
Each ``drive`` is its own ``asyncio.run`` in a synchronous helper.
"""

import asyncio
import importlib.util
import os
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.sys.power import power_start as subject
from trader.sys.power.alive import (
    ALIVE_JSON_NAME,
    POWER_ALIVE_VERSION,
    AliveRecorder,
    PowerAlive,
    PowerAliveError,
    read_power_alive,
)
from trader.sys.power.crash_log import (
    CRASHES_JSON_NAME,
    HOUR_NS,
    CrashEntry,
    CrashLog,
    CrashLogError,
    CrashLogRecorder,
    append_start,
    mark_clean_stop,
    read_crash_log,
)
from trader.sys.power.power_start import (
    AliveSource,
    CleanStop,
    PowerClock,
    PowerStart,
    PowerStartError,
    PowerStartEvidence,
    PowerUnknown,
    StartStamps,
    power_clean_stop,
)
from trader.sys.power.private_record import PrivateRecordError
from trader.sys.power.restart import RESTART_UNKNOWN, RestartEvidence
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.outage_model import BootClass, OutageWindow

linux_only = pytest.mark.skipif(
    sys.platform != "linux", reason="POSIX directory descriptors and private record files"
)

BOOT_A = "123e4567-e89b-12d3-a456-426614174000"
BOOT_B = "123e4567-e89b-12d3-a456-426614174001"
T0 = 1_800_000_000_000_000_000
S = NS_PER_S
MINUTE_NS = 60 * S
PRECISION_S = 10
BOOT_MONO_NS = 30 * S
"""A boot's monotonic clock when the Core starts in it."""
BOUND_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
TICK_S = 0.001
UNUSED_DIRECTORY = Path("/nonexistent/power-start-fake")
"""The fakes never open a directory; a real reader would refuse this one."""

A1_UTC, A1_MONO = T0, 10 * S
A2_UTC, A2_MONO = T0 + 10 * S, 20 * S
A3_UTC, A3_MONO = A2_UTC + 10 * S, A2_MONO + 10 * S
RUN_NS = 2 * HOUR_NS
"""How long the second start of boot A ran before the power cut."""

MUTANT_LOOP_BEFORE_THE_READ = (
    (
        (
            "        if self._evidence is None:\n"
            "            raise PowerStartError("
            '"the alive loop is built only from a completed start")\n'
        ),
        "",
    ),
)
"""The loop may be built, and so write, before the start read the previous run's record."""
MUTANT_CREDIT_DROPPED = (
    (
        (
            "            alive_boot_id=None if previous is None else previous.boot_id,\n"
            "            alive_mono_ns=None if previous is None else previous.ts_mono_ns,\n"
        ),
        "            alive_boot_id=None,\n            alive_mono_ns=None,\n",
    ),
)
MUTANT_UNKNOWN_READ_AS_ZERO = (
    (
        (
            "        return PowerStartEvidence("
            "restart=restart, crashes_in_hour=None, unknown=reasons)\n"
        ),
        (
            "        return PowerStartEvidence(\n"
            "            restart=restart,\n"
            "            crashes_in_hour=0,\n"
            "            unknown=_reasons(alive_reason, window_reason, None),\n"
            "        )\n"
        ),
    ),
)
"""A start the log could not take is reported as zero crashes, its reason dropped."""
MUTANT_START_SKIPPED_ON_ALIVE_REFUSAL = (
    (
        "    log, record_reason = _record(recorder, start, previous)\n",
        (
            "    log, record_reason = (\n"
            "        (None, PowerUnknown.CRASH_LOG_REFUSED)\n"
            "        if alive_reason is not None\n"
            "        else _record(recorder, start, previous)\n"
            "    )\n"
        ),
    ),
)
MUTANT_ALIVE_READ_ERROR_RAISED = (
    ("    except OSError:\n        return None, PowerUnknown.ALIVE_UNREADABLE\n", ""),
)
"""An unreadable ``alive.json`` raises out of the start, so the start is never recorded."""
MUTANT_CLOCK_JUMP_AS_WINDOW_REFUSAL = (
    ("    except ClockJumpError:\n        return RESTART_UNKNOWN, PowerUnknown.CLOCK_JUMP\n", ""),
)
MUTANT_CLEAN_STOP_BEFORE_THE_LOOP_STOP = (
    (
        (
            "    _request_stop(loop)\n"
            "    return _record_clean_stop(recorder, boot_id=boot, evidence=evidence)\n"
        ),
        (
            "    stopped = _record_clean_stop(recorder, boot_id=boot, evidence=evidence)\n"
            "    _request_stop(loop)\n"
            "    return stopped\n"
        ),
    ),
)
MUTANT_CLEAN_STOP_FOR_AN_UNRECORDED_START = (
    (
        (
            "    if not evidence.start_recorded:\n"
            "        return CleanStop(unknown=PowerUnknown.START_NOT_RECORDED)\n"
        ),
        "",
    ),
)
MUTANTS = {
    "loop_before_the_read": MUTANT_LOOP_BEFORE_THE_READ,
    "credit_dropped": MUTANT_CREDIT_DROPPED,
    "unknown_read_as_zero": MUTANT_UNKNOWN_READ_AS_ZERO,
    "start_skipped_on_alive_refusal": MUTANT_START_SKIPPED_ON_ALIVE_REFUSAL,
    "alive_read_error_raised": MUTANT_ALIVE_READ_ERROR_RAISED,
    "clock_jump_as_window_refusal": MUTANT_CLOCK_JUMP_AS_WINDOW_REFUSAL,
    "clean_stop_before_the_loop_stop": MUTANT_CLEAN_STOP_BEFORE_THE_LOOP_STOP,
    "clean_stop_for_an_unrecorded_start": MUTANT_CLEAN_STOP_FOR_AN_UNRECORDED_START,
}


def mutated_source(replacements: tuple[tuple[str, str], ...]) -> str:
    """The subject's source with each exact text replaced once."""
    source = Path(subject.__file__).read_bytes().decode("utf-8").replace("\r\n", "\n")
    for old, new in replacements:
        assert source.count(old) == 1, old
        source = source.replace(old, new)
    return source


def write_mutant(name: str, directory: Path) -> Path:
    """The named mutant as a source file, for a child process to load."""
    path = directory / f"power_start_mutant_{name}.py"
    path.write_bytes(mutated_source(MUTANTS[name]).encode("utf-8"))
    return path


@pytest.fixture
def mutant(tmp_path: Path) -> Iterator[Callable[[str], ModuleType]]:
    loaded: list[str] = []
    home = tmp_path / "mutants"
    home.mkdir()

    def load(name: str) -> ModuleType:
        module_name = f"power_start_mutant_{name}"
        path = write_mutant(name, home)
        spec = importlib.util.spec_from_file_location(module_name, path)
        assert spec is not None
        assert spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        loaded.append(module_name)
        spec.loader.exec_module(module)
        return module

    yield load
    for module_name in loaded:
        del sys.modules[module_name]


Events = list[tuple[str, object]]


def kinds(events: Events) -> list[str]:
    return [kind for kind, _ in events]


def beat(boot: str, utc: int, mono: int) -> PowerAlive:
    return PowerAlive(v=POWER_ALIVE_VERSION, boot_id=boot, ts_utc_ns=utc, ts_mono_ns=mono)


def window(previous_utc: int, now_utc: int) -> OutageWindow:
    return OutageWindow(
        start_ms=previous_utc // NS_PER_MS, end_ms=now_utc // NS_PER_MS, precision_s=PRECISION_S
    )


def restarted(boot_class: BootClass, previous_utc: int, now_utc: int) -> RestartEvidence:
    return RestartEvidence(boot_class=boot_class, window=window(previous_utc, now_utc))


def entry(
    boot: str, utc: int, mono: int, *, clean: bool = False, alive: int | None = None
) -> CrashEntry:
    return CrashEntry(
        boot_id=boot,
        start_utc_ns=utc,
        start_mono_ns=mono,
        clean_stop=clean,
        last_alive_mono_ns=alive,
    )


def two_starts_of_boot_a() -> CrashLog:
    """Boot A started twice; neither run stopped cleanly, so the second start is a crash."""
    log = append_start(
        None,
        boot_id=BOOT_A,
        start_utc_ns=A1_UTC,
        start_mono_ns=A1_MONO,
        alive_boot_id=None,
        alive_mono_ns=None,
    )
    return append_start(
        log,
        boot_id=BOOT_A,
        start_utc_ns=A2_UTC,
        start_mono_ns=A2_MONO,
        alive_boot_id=None,
        alive_mono_ns=None,
    )


class FakeAlive:
    """``alive.json`` in memory: the reader returns the record or raises; ``write`` sets it."""

    def __init__(
        self, events: Events, record: PowerAlive | None, error: Exception | None = None
    ) -> None:
        self.events = events
        self.record = record
        self.error = error

    def read(self, directory: Path, *, owner_uid: int) -> PowerAlive | None:
        del directory, owner_uid
        self.events.append(("read", self.record))
        if self.error is not None:
            raise self.error
        return self.record

    def write(self, record: PowerAlive) -> None:
        self.events.append(("write", record))
        self.record = record


class MemoryRecorder:
    """The crash log in memory, kept by the real pure ``append_start`` and ``mark_clean_stop``."""

    def __init__(
        self,
        events: Events,
        log: CrashLog | None,
        *,
        start_error: Exception | None = None,
        stop_error: Exception | None = None,
    ) -> None:
        self.events = events
        self.log = log
        self.start_error = start_error
        self.stop_error = stop_error

    def record_start(
        self,
        *,
        boot_id: str,
        start_utc_ns: int,
        start_mono_ns: int,
        alive_boot_id: str | None,
        alive_mono_ns: int | None,
    ) -> CrashLog:
        stamps = (boot_id, start_utc_ns, start_mono_ns, alive_boot_id, alive_mono_ns)
        self.events.append(("record_start", stamps))
        if self.start_error is not None:
            raise self.start_error
        self.log = append_start(
            self.log,
            boot_id=boot_id,
            start_utc_ns=start_utc_ns,
            start_mono_ns=start_mono_ns,
            alive_boot_id=alive_boot_id,
            alive_mono_ns=alive_mono_ns,
        )
        return self.log

    def record_clean_stop(self, *, boot_id: str) -> CrashLog:
        self.events.append(("record_clean_stop", boot_id))
        if self.stop_error is not None:
            raise self.stop_error
        self.log = mark_clean_stop(self.log, boot_id=boot_id)
        return self.log


class FakeClock:
    """One UTC and one monotonic reading per call, each one second after the one before."""

    def __init__(self, utc_ns: int, mono_ns: int) -> None:
        self.utc_ns = utc_ns
        self.mono_ns = mono_ns

    def utc(self) -> int:
        value = self.utc_ns
        self.utc_ns += S
        return value

    def mono(self) -> int:
        value = self.mono_ns
        self.mono_ns += S
        return value

    def advance(self, elapsed_ns: int) -> None:
        self.utc_ns += elapsed_ns
        self.mono_ns += elapsed_ns


class FakeLoop:
    """A stop request that logs itself."""

    def __init__(self, events: Events) -> None:
        self.events = events

    def stop(self) -> None:
        self.events.append(("stop", None))


class StopAfterSleeps:
    """The loop's sleeper: a one-millisecond tick, and on sleep ``sleeps`` a stop of its loop."""

    def __init__(self, events: Events, sleeps: int) -> None:
        self.events = events
        self.sleeps = sleeps
        self.count = 0
        self.loop: Any = None

    async def __call__(self, seconds: int) -> None:
        self.events.append(("sleep", seconds))
        self.count += 1
        if self.count >= self.sleeps:
            self.loop.stop()
            await asyncio.Event().wait()  # never set here: only the loop's cancel ends it
        else:
            await asyncio.sleep(TICK_S)


def drive(loop: Any) -> None:
    """One ``run()`` of the loop in its own new event loop, under the outer test bound."""

    async def main() -> None:
        await asyncio.wait_for(loop.run(), BOUND_S)

    asyncio.run(main())


def build(
    module: ModuleType, alive: FakeAlive, recorder: MemoryRecorder, boot: str, clock: FakeClock
) -> Any:
    return module.PowerStart(
        alive=module.AliveSource(directory=UNUSED_DIRECTORY, owner_uid=0, reader=alive.read),
        recorder=recorder,
        boot_id=boot,
        clock=module.PowerClock(utc_ns=clock.utc, mono_ns=clock.mono),
        precision_s=PRECISION_S,
    )


@pytest.mark.parametrize("name", sorted(MUTANTS))
def test_every_mutant_changes_the_subject_once_and_still_loads(
    name: str, mutant: Callable[[str], ModuleType]
) -> None:
    assert mutated_source(MUTANTS[name]) != mutated_source(())
    module = mutant(name)
    assert module.StartStamps(boot_id=BOOT_A, utc_ns=T0, mono_ns=1).boot_id == BOOT_A


# --- controls: each takes the subject module, so a mutant can be put in its place ---------------


def _control_the_start_reads_then_records_with_that_record_as_credit(module: ModuleType) -> None:
    """A2 ran two hours after its start, then the power failed; boot B starts after it.

    Hand trace: B is a crash (A2 never stopped cleanly) of age 0. A2's credit (its heartbeat,
    two hours after its start) ages A2 by about two hours, out of the hour. A1 is the first start
    ever. Count 1. Without the credit A2 is aged 0 and counted too: 2.
    """
    events: Events = []
    previous = beat(BOOT_A, A2_UTC + RUN_NS, A2_MONO + RUN_NS)
    now_utc = previous.ts_utc_ns + 5 * MINUTE_NS
    recorder = MemoryRecorder(events, two_starts_of_boot_a())
    start = build(module, FakeAlive(events, previous), recorder, BOOT_B, FakeClock(now_utc, 30 * S))
    evidence = start.begin()
    assert evidence.crashes_in_hour == 1, "the heartbeat credit was not given to A2"
    assert events == [
        ("read", previous),
        ("record_start", (BOOT_B, now_utc, 30 * S, BOOT_A, previous.ts_mono_ns)),
    ]
    assert evidence.restart == restarted(BootClass.HOST_REBOOT, previous.ts_utc_ns, now_utc)
    assert evidence.unknown == ()
    assert evidence.start_recorded
    assert recorder.log is not None
    assert recorder.log.entries == (
        entry(BOOT_A, A1_UTC, A1_MONO),
        entry(BOOT_A, A2_UTC, A2_MONO, alive=previous.ts_mono_ns),
        entry(BOOT_B, now_utc, 30 * S),
    )
    assert start.evidence == evidence


def test_the_start_reads_first_then_records_with_that_record_as_credit() -> None:
    _control_the_start_reads_then_records_with_that_record_as_credit(subject)


def test_mutant_dropping_the_credit_turns_the_order_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("credit_dropped")
    with pytest.raises(AssertionError, match="credit was not given"):
        _control_the_start_reads_then_records_with_that_record_as_credit(module)


def _control_the_loop_is_built_only_after_the_start_read(module: ModuleType) -> None:
    """The service tries the loop before the start: it is refused, so the start reads A's record.

    Under a loop built first, its first write replaces ``alive.json`` with this run's own
    heartbeat, and the start then reads that: a one-second PROCESS_RESTART instead of A's outage.
    """
    events: Events = []
    previous = beat(BOOT_A, A2_UTC + RUN_NS, A2_MONO + RUN_NS)
    now_utc = previous.ts_utc_ns + 5 * MINUTE_NS
    alive = FakeAlive(events, previous)
    recorder = MemoryRecorder(events, two_starts_of_boot_a())
    start = build(module, alive, recorder, BOOT_B, FakeClock(now_utc, 30 * S))
    sleeper = StopAfterSleeps(events, 1)
    refusal: str | None = None
    try:
        early = start.alive_loop(write=alive.write, sleep=sleeper)
    except module.PowerStartError as error:
        refusal = str(error)
    else:
        sleeper.loop = early
        drive(early)
    evidence = start.begin()
    assert events[0] == ("read", previous), "the start read this run's own heartbeat"
    assert evidence.restart == restarted(BootClass.HOST_REBOOT, previous.ts_utc_ns, now_utc)
    assert refusal == "the alive loop is built only from a completed start"
    loop = start.alive_loop(write=alive.write, sleep=sleeper)
    sleeper.loop = loop
    drive(loop)
    assert kinds(events) == ["read", "record_start", "write", "sleep"]
    assert events[2] == ("write", beat(BOOT_B, now_utc + S, 30 * S + S)), "not the start's clock"
    assert loop.writes == 1


def test_the_loop_is_built_only_after_the_start_read_the_previous_record() -> None:
    _control_the_loop_is_built_only_after_the_start_read(subject)


def test_mutant_building_the_loop_before_the_read_turns_its_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("loop_before_the_read")
    with pytest.raises(AssertionError, match="own heartbeat"):
        _control_the_loop_is_built_only_after_the_start_read(module)


def _control_a_refused_alive_record_still_records_and_counts_the_start(module: ModuleType) -> None:
    """Boot A's third start, after two crashed runs, with ``alive.json`` refused or unreadable.

    Hand trace: A2 (after A1, unclean) and A3 (after A2, unclean) are crashes, ten seconds
    apart: count 2. The restart is UNKNOWN and no credit is passed.
    """
    cases = (
        (PowerAliveError("power record is not canonical JSON"), "ALIVE_REFUSED"),
        (FileNotFoundError(2, "no power record directory"), "ALIVE_UNREADABLE"),
    )
    for error, reason in cases:
        events: Events = []
        recorder = MemoryRecorder(events, two_starts_of_boot_a())
        alive = FakeAlive(events, None, error)
        evidence = build(module, alive, recorder, BOOT_A, FakeClock(A3_UTC, A3_MONO)).begin()
        assert events[1:] == [("record_start", (BOOT_A, A3_UTC, A3_MONO, None, None))], (
            "a refused alive read skipped the start"
        )
        assert evidence == module.PowerStartEvidence(
            restart=RESTART_UNKNOWN, crashes_in_hour=2, unknown=(module.PowerUnknown(reason),)
        )
        assert evidence.start_recorded


def test_a_refused_alive_record_still_records_and_counts_the_start() -> None:
    _control_a_refused_alive_record_still_records_and_counts_the_start(subject)


def test_mutant_skipping_the_start_on_an_alive_refusal_turns_its_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("start_skipped_on_alive_refusal")
    with pytest.raises(AssertionError, match="skipped the start"):
        _control_a_refused_alive_record_still_records_and_counts_the_start(module)


def test_mutant_raising_an_unreadable_alive_record_turns_its_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("alive_read_error_raised")
    with pytest.raises(FileNotFoundError, match="no power record directory"):
        _control_a_refused_alive_record_still_records_and_counts_the_start(module)


def _control_an_untrusted_crash_log_is_unknown_never_zero(module: ModuleType) -> None:
    """Every refusal of the crash recorder is its typed reason with no count; the restart stands."""
    previous = beat(BOOT_A, A2_UTC + 5 * S, A2_MONO + 5 * S)
    cases = (
        (CrashLogError("crash log is not canonical JSON"), "CRASH_LOG_REFUSED"),
        (
            PrivateRecordError("record must be one owned private regular file"),
            "CRASH_LOG_FILE_REFUSED",
        ),
    )
    for error, reason in cases:
        events: Events = []
        recorder = MemoryRecorder(events, two_starts_of_boot_a(), start_error=error)
        alive = FakeAlive(events, previous)
        start = build(module, alive, recorder, BOOT_A, FakeClock(A3_UTC, A3_MONO))
        evidence = start.begin()
        assert evidence.crashes_in_hour is None, "an untrusted crash log was read as a count"
        assert evidence.unknown == (module.PowerUnknown(reason),)
        assert not evidence.start_recorded
        assert evidence.restart == restarted(BootClass.PROCESS_RESTART, previous.ts_utc_ns, A3_UTC)
        assert events == [
            ("read", previous),
            ("record_start", (BOOT_A, A3_UTC, A3_MONO, BOOT_A, previous.ts_mono_ns)),
        ]
        assert recorder.log == two_starts_of_boot_a()


def test_an_untrusted_crash_log_is_unknown_never_zero() -> None:
    _control_an_untrusted_crash_log_is_unknown_never_zero(subject)


def test_mutant_reading_an_unknown_crash_count_as_zero_turns_its_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("unknown_read_as_zero")
    with pytest.raises(AssertionError, match="read as a count"):
        _control_an_untrusted_crash_log_is_unknown_never_zero(module)


def _control_a_clock_jump_is_unknown_and_the_start_still_counts(module: ModuleType) -> None:
    """Boot A's third start against a heartbeat of A that the clocks cannot honestly bridge.

    Hand traces (A1 then A2 unclean, A3 now): UTC behind the heartbeat, A3 an hour and a minute
    after A2 by the monotonic clock: A2 out of the hour, count 1. UTC an hour ahead but the
    monotonic clock a minute: A2 in the hour, count 2. UTC equal to the heartbeat: count 2.
    """
    late = beat(BOOT_A, A2_UTC + HOUR_NS, A2_MONO + HOUR_NS)
    near = beat(BOOT_A, A2_UTC + 5 * S, A2_MONO + 5 * S)
    cases = (
        (late, late.ts_utc_ns - MINUTE_NS, late.ts_mono_ns + MINUTE_NS, 1, "CLOCK_JUMP"),
        (near, near.ts_utc_ns + HOUR_NS, near.ts_mono_ns + MINUTE_NS, 2, "CLOCK_JUMP"),
        (near, near.ts_utc_ns, near.ts_mono_ns + S, 2, "OUTAGE_WINDOW_REFUSED"),
    )
    for previous, now_utc, now_mono, count, reason in cases:
        events: Events = []
        recorder = MemoryRecorder(events, two_starts_of_boot_a())
        alive = FakeAlive(events, previous)
        evidence = build(module, alive, recorder, BOOT_A, FakeClock(now_utc, now_mono)).begin()
        assert evidence.unknown == (module.PowerUnknown(reason),), "a clock jump was not told apart"
        assert evidence == module.PowerStartEvidence(
            restart=RESTART_UNKNOWN, crashes_in_hour=count, unknown=(module.PowerUnknown(reason),)
        )
        assert events == [
            ("read", previous),
            ("record_start", (BOOT_A, now_utc, now_mono, BOOT_A, previous.ts_mono_ns)),
        ]


def test_a_clock_jump_is_unknown_and_the_start_still_counts() -> None:
    _control_a_clock_jump_is_unknown_and_the_start_still_counts(subject)


def test_mutant_reading_a_clock_jump_as_a_refused_window_turns_its_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("clock_jump_as_window_refusal")
    with pytest.raises(AssertionError, match="not told apart"):
        _control_a_clock_jump_is_unknown_and_the_start_still_counts(module)


def _control_the_clean_stop_stops_the_loop_before_it_records(module: ModuleType) -> None:
    events: Events = []
    recorder = MemoryRecorder(events, two_starts_of_boot_a())
    previous = beat(BOOT_A, A2_UTC + 5 * S, A2_MONO + 5 * S)
    alive = FakeAlive(events, previous)
    evidence = build(module, alive, recorder, BOOT_A, FakeClock(A3_UTC, A3_MONO)).begin()
    stop = module.power_clean_stop(
        loop=FakeLoop(events), recorder=recorder, boot_id=BOOT_A, evidence=evidence
    )
    assert kinds(events)[2:] == ["stop", "record_clean_stop"], "recorded before the loop stop"
    assert stop == module.CleanStop(unknown=None)
    assert stop.recorded
    assert recorder.log is not None
    assert recorder.log.entries[-1] == entry(BOOT_A, A3_UTC, A3_MONO, clean=True)


def test_the_clean_stop_stops_the_loop_before_it_records() -> None:
    _control_the_clean_stop_stops_the_loop_before_it_records(subject)


def test_mutant_recording_the_clean_stop_before_the_loop_stop_turns_its_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("clean_stop_before_the_loop_stop")
    with pytest.raises(AssertionError, match="before the loop stop"):
        _control_the_clean_stop_stops_the_loop_before_it_records(module)


def _control_no_clean_stop_is_recorded_for_an_unrecorded_start(module: ModuleType) -> None:
    """A3's start failed to reach the log, whose newest start is A2's, of the same boot.

    A clean stop recorded now would mark A2 clean, hiding A2's crash; it must record nothing,
    while the run's heartbeat loop still runs and is still stopped first.
    """
    events: Events = []
    recorder = MemoryRecorder(
        events, two_starts_of_boot_a(), start_error=CrashLogError("crash log refused")
    )
    alive = FakeAlive(events, None)
    start = build(module, alive, recorder, BOOT_A, FakeClock(A3_UTC, A3_MONO))
    evidence = start.begin()
    assert not evidence.start_recorded
    sleeper = StopAfterSleeps(events, 1)
    loop = start.alive_loop(write=alive.write, sleep=sleeper)
    sleeper.loop = loop
    stop = start.clean_stop()
    assert recorder.log == two_starts_of_boot_a(), "the clean stop hid the previous run's crash"
    assert stop == module.CleanStop(unknown=module.PowerUnknown.START_NOT_RECORDED)
    assert not stop.recorded
    assert "record_clean_stop" not in kinds(events)
    drive(loop)
    assert loop.writes == 0, "the loop was not stopped by the clean stop"
    assert kinds(events) == ["read", "record_start"]


def test_no_clean_stop_is_recorded_for_an_unrecorded_start() -> None:
    _control_no_clean_stop_is_recorded_for_an_unrecorded_start(subject)


def test_mutant_recording_a_clean_stop_for_an_unrecorded_start_turns_its_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("clean_stop_for_an_unrecorded_start")
    with pytest.raises(AssertionError, match="hid the previous run's crash"):
        _control_no_clean_stop_is_recorded_for_an_unrecorded_start(module)


# --- the start object's order, refusals and closed types (any host) -----------------------------


def _fake_start(events: Events) -> tuple[Any, FakeAlive]:
    """Boot A's third start on fakes, with no previous heartbeat."""
    recorder = MemoryRecorder(events, two_starts_of_boot_a())
    alive = FakeAlive(events, None)
    return build(subject, alive, recorder, BOOT_A, FakeClock(A3_UTC, A3_MONO)), alive


def test_a_start_begins_once_builds_one_loop_and_stops_once() -> None:
    events: Events = []
    start, alive = _fake_start(events)
    sleeper = StopAfterSleeps(events, 1)
    with pytest.raises(PowerStartError, match="needs a completed start"):
        start.clean_stop()
    assert start.evidence is None
    evidence = start.begin()
    with pytest.raises(PowerStartError, match="begins once"):
        start.begin()
    loop = start.alive_loop(write=alive.write, sleep=sleeper)
    with pytest.raises(PowerStartError, match="one alive loop"):
        start.alive_loop(write=alive.write, sleep=sleeper)
    assert start.clean_stop() == CleanStop(unknown=None)
    with pytest.raises(PowerStartError, match="stops once"):
        start.clean_stop()
    with pytest.raises(PowerStartError, match="stopped start builds no alive loop"):
        start.alive_loop(write=alive.write, sleep=sleeper)
    assert start.evidence == evidence
    assert kinds(events) == ["read", "record_start", "record_clean_stop"]
    drive(loop)
    assert loop.writes == 0


def test_a_start_stopped_before_it_built_a_loop_builds_none() -> None:
    events: Events = []
    start, alive = _fake_start(events)
    start.begin()
    assert start.clean_stop().recorded
    with pytest.raises(PowerStartError, match="stopped start builds no alive loop"):
        start.alive_loop(write=alive.write, sleep=StopAfterSleeps(events, 1))


def test_a_begin_that_raised_spends_the_start() -> None:
    events: Events = []
    recorder = MemoryRecorder(events, None)
    alive = FakeAlive(events, None)
    start = PowerStart(
        alive=AliveSource(directory=UNUSED_DIRECTORY, owner_uid=0, reader=alive.read),
        recorder=recorder,
        boot_id=BOOT_A,
        clock=PowerClock(utc_ns=lambda: -1, mono_ns=lambda: 1),
        precision_s=PRECISION_S,
    )
    with pytest.raises(ValueError, match="utc_ns"):
        start.begin()
    with pytest.raises(PowerStartError, match="begins once"):
        start.begin()
    with pytest.raises(PowerStartError, match="completed start"):
        start.alive_loop(write=alive.write, sleep=StopAfterSleeps(events, 1))
    assert events == []


def test_a_first_start_with_no_records_is_unknown_restart_and_zero_crashes() -> None:
    events: Events = []
    recorder = MemoryRecorder(events, None)
    start = build(subject, FakeAlive(events, None), recorder, BOOT_A, FakeClock(T0, BOOT_MONO_NS))
    evidence = start.begin()
    assert evidence == PowerStartEvidence(restart=RESTART_UNKNOWN, crashes_in_hour=0, unknown=())
    assert events == [("read", None), ("record_start", (BOOT_A, T0, BOOT_MONO_NS, None, None))]


def test_a_recorder_that_returns_another_start_or_no_log_is_a_defect_not_evidence() -> None:
    other = append_start(
        None,
        boot_id=BOOT_B,
        start_utc_ns=T0,
        start_mono_ns=1,
        alive_boot_id=None,
        alive_mono_ns=None,
    )

    class WrongLog(MemoryRecorder):
        def record_start(
            self,
            *,
            boot_id: str,
            start_utc_ns: int,
            start_mono_ns: int,
            alive_boot_id: str | None,
            alive_mono_ns: int | None,
        ) -> CrashLog:
            del boot_id, start_utc_ns, start_mono_ns, alive_boot_id, alive_mono_ns
            return other

    class NoLog(MemoryRecorder):
        def record_clean_stop(self, *, boot_id: str) -> CrashLog:
            del boot_id
            return None  # type: ignore[return-value]

    events: Events = []
    start = build(
        subject, FakeAlive(events, None), WrongLog(events, None), BOOT_A, FakeClock(T0, 1)
    )
    with pytest.raises(PowerStartError, match="newest start is not this start"):
        start.begin()
    recorder = NoLog(events, None)
    start = build(subject, FakeAlive(events, None), recorder, BOOT_A, FakeClock(T0, 1))
    start.begin()
    with pytest.raises(PowerStartError, match="native CrashLog"):
        start.clean_stop()


def test_a_refused_clean_stop_record_is_its_typed_reason() -> None:
    cases = (
        (CrashLogError("crash log is not canonical JSON"), PowerUnknown.CRASH_LOG_REFUSED),
        (
            PrivateRecordError("record directory identity changed"),
            PowerUnknown.CRASH_LOG_FILE_REFUSED,
        ),
    )
    for error, reason in cases:
        events: Events = []
        recorder = MemoryRecorder(events, None, stop_error=error)
        alive = FakeAlive(events, None)
        evidence = build(subject, alive, recorder, BOOT_A, FakeClock(T0, 1)).begin()
        assert evidence.start_recorded
        stop = power_clean_stop(
            loop=FakeLoop(events), recorder=recorder, boot_id=BOOT_A, evidence=evidence
        )
        assert stop == CleanStop(unknown=reason)
        assert kinds(events)[2:] == ["stop", "record_clean_stop"]


def test_durable_recorder_io_failure_is_raised_unchanged() -> None:
    events: Events = []
    original = OSError(5, "durable start fsync failed")
    recorder = MemoryRecorder(events, None, start_error=original)
    start = build(subject, FakeAlive(events, None), recorder, BOOT_A, FakeClock(T0, 1))
    with pytest.raises(OSError, match="durable start fsync failed") as caught:
        start.begin()
    assert caught.value is original
    assert start.evidence is None
    assert kinds(events) == ["read", "record_start"]
    with pytest.raises(PowerStartError, match="completed start"):
        start.clean_stop()

    recorder = MemoryRecorder(events, None, stop_error=original)
    start = build(subject, FakeAlive(events, None), recorder, BOOT_A, FakeClock(T0, 1))
    start.begin()
    with pytest.raises(OSError, match="durable start fsync failed") as caught:
        start.clean_stop()
    assert caught.value is original
    with pytest.raises(PowerStartError, match="stops once"):
        start.clean_stop()


@pytest.mark.parametrize("cancel_join", [False, True])
def test_async_clean_stop_joins_sleeper_cleanup_before_the_clean_record(cancel_join: bool) -> None:
    events: Events = []
    start, _alive = _fake_start(events)
    start.begin()

    async def scenario() -> None:
        sleeping = asyncio.Event()
        cleaning = asyncio.Event()
        release = asyncio.Event()

        async def sleep(_seconds: int) -> None:
            sleeping.set()
            try:
                await asyncio.Event().wait()
            finally:
                cleaning.set()
                await release.wait()

        loop = start.alive_loop(write=lambda _record: None, sleep=sleep)
        running = asyncio.create_task(loop.run())
        await sleeping.wait()
        with pytest.raises(PowerStartError, match="active alive loop"):
            start.clean_stop()
        stopping = asyncio.create_task(start.aclean_stop())
        await cleaning.wait()
        assert "record_clean_stop" not in kinds(events)
        assert not stopping.done()
        if cancel_join:
            stopping.cancel()
        release.set()
        if cancel_join:
            with pytest.raises(asyncio.CancelledError):
                await stopping
            assert "record_clean_stop" not in kinds(events)
        else:
            assert (await stopping).recorded
            assert kinds(events)[-1] == "record_clean_stop"
        await running
        assert not loop.running

    asyncio.run(asyncio.wait_for(scenario(), BOUND_S))


def test_the_alive_source_reads_through_its_reader_and_refuses_a_foreign_result() -> None:
    record = beat(BOOT_A, T0, 1)
    seen: list[tuple[Path, int]] = []

    def reader(directory: Path, *, owner_uid: int) -> PowerAlive | None:
        seen.append((directory, owner_uid))
        return record

    assert AliveSource(directory=UNUSED_DIRECTORY, owner_uid=7, reader=reader).read() == record
    assert seen == [(UNUSED_DIRECTORY, 7)]
    assert AliveSource(directory=UNUSED_DIRECTORY, owner_uid=0).reader is read_power_alive

    def foreign(directory: Path, *, owner_uid: int) -> PowerAlive | None:
        del directory, owner_uid
        return record.model_dump()  # type: ignore[return-value]

    with pytest.raises(TypeError, match="native PowerAlive or None"):
        AliveSource(directory=UNUSED_DIRECTORY, owner_uid=0, reader=foreign).read()
    with pytest.raises(TypeError, match="Path"):
        AliveSource(directory=str(UNUSED_DIRECTORY), owner_uid=0)  # type: ignore[arg-type]
    for bad in (-1, True, 1.0):
        with pytest.raises(ValueError, match="owner_uid"):
            AliveSource(directory=UNUSED_DIRECTORY, owner_uid=bad)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="callable"):
        AliveSource(directory=UNUSED_DIRECTORY, owner_uid=0, reader=None)  # type: ignore[arg-type]


def test_the_start_stamps_and_the_clock_pair_refuse_what_the_records_cannot_hold() -> None:
    assert StartStamps(boot_id=BOOT_A, utc_ns=0, mono_ns=2**63 - 1).mono_ns == 2**63 - 1
    with pytest.raises(ValueError, match="boot id"):
        StartStamps(boot_id=BOOT_A.upper(), utc_ns=T0, mono_ns=1)
    for bad in (-1, True, 1.5, 2**63):
        with pytest.raises(ValueError, match="utc_ns"):
            StartStamps(boot_id=BOOT_A, utc_ns=bad, mono_ns=1)  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="mono_ns"):
            StartStamps(boot_id=BOOT_A, utc_ns=T0, mono_ns=bad)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="two callables"):
        PowerClock(utc_ns=lambda: T0, mono_ns=1)  # type: ignore[arg-type]


def test_the_start_object_and_the_call_refuse_wrong_collaborators() -> None:
    events: Events = []
    recorder = MemoryRecorder(events, None)
    alive = AliveSource(
        directory=UNUSED_DIRECTORY, owner_uid=0, reader=FakeAlive(events, None).read
    )
    clock = PowerClock(utc_ns=lambda: T0, mono_ns=lambda: 1)
    stamps = StartStamps(boot_id=BOOT_A, utc_ns=T0, mono_ns=1)
    good: dict[str, Any] = {
        "alive": alive,
        "recorder": recorder,
        "boot_id": BOOT_A,
        "clock": clock,
        "precision_s": PRECISION_S,
    }
    PowerStart(**good)
    refusals: tuple[tuple[str, object, type[Exception], str], ...] = (
        ("alive", UNUSED_DIRECTORY, TypeError, "AliveSource"),
        ("recorder", object(), TypeError, "record_start"),
        ("boot_id", BOOT_A.upper(), ValueError, "boot id"),
        ("clock", (lambda: T0, lambda: 1), TypeError, "PowerClock"),
        ("precision_s", 0, ValueError, "precision_s"),
        ("precision_s", True, ValueError, "precision_s"),
    )
    for name, value, error, message in refusals:
        with pytest.raises(error, match=message):
            PowerStart(**{**good, name: value})
    call: dict[str, Any] = {
        "alive": alive,
        "recorder": recorder,
        "start": stamps,
        "precision_s": PRECISION_S,
    }
    for name, value, error, message in (
        ("alive", UNUSED_DIRECTORY, TypeError, "AliveSource"),
        ("start", (BOOT_A, T0, 1), TypeError, "StartStamps"),
        ("precision_s", 1.0, ValueError, "precision_s"),
        ("recorder", object(), TypeError, "record starts"),
    ):
        with pytest.raises(error, match=message):
            subject.power_start(**{**call, name: value})
    assert events == []
    evidence = subject.power_start(**call)
    for name, value, error, message in (
        ("boot_id", "not-a-boot", ValueError, "boot id"),
        ("evidence", evidence.restart, TypeError, "PowerStartEvidence"),
        ("recorder", object(), TypeError, "record clean stops"),
        ("loop", object(), TypeError, "stop request"),
    ):
        stop_call: dict[str, Any] = {
            "loop": None,
            "recorder": recorder,
            "boot_id": BOOT_A,
            "evidence": evidence,
            name: value,
        }
        with pytest.raises(error, match=message):
            power_clean_stop(**stop_call)
    assert kinds(events) == ["read", "record_start"]


def test_the_evidence_is_closed_and_never_carries_zero_for_an_unknown_count() -> None:
    known = restarted(BootClass.PROCESS_RESTART, T0, T0 + S)
    unknown = PowerUnknown
    assert PowerStartEvidence(restart=known, crashes_in_hour=0, unknown=()).start_recorded
    assert not PowerStartEvidence(
        restart=RESTART_UNKNOWN,
        crashes_in_hour=None,
        unknown=(unknown.ALIVE_REFUSED, unknown.CRASH_LOG_FILE_REFUSED),
    ).start_recorded
    refusals: tuple[tuple[object, object, object, type[Exception], str], ...] = (
        (known, -1, (), ValueError, "non-negative"),
        (known, None, (), ValueError, "non-negative"),
        (known, True, (), ValueError, "non-negative"),
        (RESTART_UNKNOWN, 0, (unknown.CRASH_LOG_REFUSED,), ValueError, "never zero"),
        (known, 0, (unknown.CLOCK_JUMP,), ValueError, "restart UNKNOWN"),
        (known, 0, (unknown.ALIVE_UNREADABLE,), ValueError, "restart UNKNOWN"),
        (
            RESTART_UNKNOWN,
            0,
            (unknown.ALIVE_REFUSED, unknown.CLOCK_JUMP),
            ValueError,
            "no window to refuse",
        ),
        (
            RESTART_UNKNOWN,
            0,
            (unknown.ALIVE_REFUSED, unknown.ALIVE_UNREADABLE),
            ValueError,
            "at most one reason",
        ),
        (
            RESTART_UNKNOWN,
            None,
            (unknown.CRASH_LOG_FILE_REFUSED, unknown.CRASH_LOG_REFUSED),
            ValueError,
            "enum order",
        ),
        (RESTART_UNKNOWN, 0, (unknown.CLOCK_JUMP, unknown.CLOCK_JUMP), ValueError, "distinct"),
        (RESTART_UNKNOWN, None, (unknown.START_NOT_RECORDED,), ValueError, "clean-stop reason"),
        (RESTART_UNKNOWN, 0, ["CLOCK_JUMP"], TypeError, "tuple of native PowerUnknown"),
        (RESTART_UNKNOWN, 0, ("CLOCK_JUMP",), TypeError, "tuple of native PowerUnknown"),
        (None, 0, (), TypeError, "RestartEvidence"),
    )
    for restart, count, reasons, error, message in refusals:
        with pytest.raises(error, match=message):
            PowerStartEvidence(restart=restart, crashes_in_hour=count, unknown=reasons)  # type: ignore[arg-type]
    for reason in (unknown.START_NOT_RECORDED, *subject.RECORD_REASONS):
        assert not CleanStop(unknown=reason).recorded
    for foreign in (*subject.ALIVE_REASONS, *subject.WINDOW_REASONS, "START_NOT_RECORDED"):
        with pytest.raises(ValueError, match="clean-stop reason"):
            CleanStop(unknown=foreign)  # type: ignore[arg-type]


def test_the_reason_set_is_closed_and_partitioned_by_step() -> None:
    alive_reasons = frozenset({PowerUnknown.ALIVE_REFUSED, PowerUnknown.ALIVE_UNREADABLE})
    window_reasons = frozenset({PowerUnknown.CLOCK_JUMP, PowerUnknown.OUTAGE_WINDOW_REFUSED})
    stop_reasons = frozenset(
        {
            PowerUnknown.CRASH_LOG_REFUSED,
            PowerUnknown.CRASH_LOG_FILE_REFUSED,
            PowerUnknown.START_NOT_RECORDED,
        }
    )
    assert alive_reasons == subject.ALIVE_REASONS
    assert window_reasons == subject.WINDOW_REASONS
    assert stop_reasons == subject.STOP_REASONS
    assert stop_reasons - {PowerUnknown.START_NOT_RECORDED} == subject.RECORD_REASONS
    groups = (alive_reasons, window_reasons, stop_reasons)
    every = alive_reasons | window_reasons | stop_reasons
    assert every == frozenset(PowerUnknown)
    assert sum(len(group) for group in groups) == len(PowerUnknown)
    assert all(reason.value == reason.name for reason in PowerUnknown)


# --- goldens on real files (Linux) --------------------------------------------------------------


def _data(tmp_path: Path) -> Path:
    directory = tmp_path / "data"
    directory.mkdir(mode=0o700)
    return directory


def names(directory: Path) -> list[str]:
    return sorted(item.name for item in directory.iterdir())


def real_start(
    module: ModuleType,
    directory: Path,
    boot: str,
    clock: FakeClock,
    *,
    alive_dir: Path | None = None,
) -> tuple[Any, CrashLogRecorder]:
    """A start on the real readers and writers; ``alive_dir`` defaults to the crash log's."""
    recorder = CrashLogRecorder(directory)
    start = module.PowerStart(
        alive=module.AliveSource(
            directory=directory if alive_dir is None else alive_dir, owner_uid=os.geteuid()
        ),
        recorder=recorder,
        boot_id=boot,
        clock=module.PowerClock(utc_ns=clock.utc, mono_ns=clock.mono),
        precision_s=PRECISION_S,
    )
    return start, recorder


def heartbeat(start: Any, directory: Path, beats: int) -> None:
    """Run the start's alive loop on the real recorder for ``beats`` writes, then stop it."""
    writer = AliveRecorder(directory)
    sleeper = StopAfterSleeps([], beats)
    loop = start.alive_loop(write=writer.write, sleep=sleeper)
    sleeper.loop = loop
    try:
        drive(loop)
    finally:
        writer.close()
    assert loop.writes == beats


def stored(directory: Path) -> tuple[CrashEntry, ...]:
    log = read_crash_log(directory, owner_uid=os.geteuid())
    assert log is not None
    return log.entries


def alive_record(directory: Path) -> PowerAlive | None:
    return read_power_alive(directory, owner_uid=os.geteuid())


def _golden_first_start(module: ModuleType, directory: Path) -> None:
    start, recorder = real_start(module, directory, BOOT_A, FakeClock(T0, BOOT_MONO_NS))
    evidence = start.begin()
    assert evidence == module.PowerStartEvidence(
        restart=RESTART_UNKNOWN, crashes_in_hour=0, unknown=()
    )
    assert names(directory) == [CRASHES_JSON_NAME], "a heartbeat exists before the loop"
    assert stored(directory) == (entry(BOOT_A, T0, BOOT_MONO_NS),)
    heartbeat(start, directory, 2)
    assert alive_record(directory) == beat(BOOT_A, T0 + 2 * S, BOOT_MONO_NS + 2 * S)
    assert start.clean_stop().recorded
    assert stored(directory) == (entry(BOOT_A, T0, BOOT_MONO_NS, clean=True),)
    assert names(directory) == [ALIVE_JSON_NAME, CRASHES_JSON_NAME]
    recorder.close()


@linux_only
def test_golden_first_start(tmp_path: Path) -> None:
    _golden_first_start(subject, _data(tmp_path))


def _golden_process_restart(module: ModuleType, directory: Path) -> None:
    """Run 1 heartbeats twice and crashes; run 2 restarts in the same boot and stops cleanly."""
    clock = FakeClock(T0, BOOT_MONO_NS)
    first, recorder = real_start(module, directory, BOOT_A, clock)
    first.begin()
    heartbeat(first, directory, 2)
    recorder.close()
    last = beat(BOOT_A, T0 + 2 * S, BOOT_MONO_NS + 2 * S)
    second_utc, second_mono = T0 + 100 * S, BOOT_MONO_NS + 100 * S
    second, recorder = real_start(module, directory, BOOT_A, FakeClock(second_utc, second_mono))
    evidence = second.begin()
    assert evidence == module.PowerStartEvidence(
        restart=restarted(BootClass.PROCESS_RESTART, last.ts_utc_ns, second_utc),
        crashes_in_hour=1,
        unknown=(),
    )
    assert second.clean_stop().recorded
    recorder.close()
    third_utc, third_mono = T0 + 200 * S, BOOT_MONO_NS + 200 * S
    third, recorder = real_start(module, directory, BOOT_A, FakeClock(third_utc, third_mono))
    evidence = third.begin()
    assert evidence == module.PowerStartEvidence(
        restart=restarted(BootClass.PROCESS_RESTART, last.ts_utc_ns, third_utc),
        crashes_in_hour=1,
        unknown=(),
    )
    assert stored(directory) == (
        entry(BOOT_A, T0, BOOT_MONO_NS),
        entry(BOOT_A, second_utc, second_mono, clean=True),
        entry(BOOT_A, third_utc, third_mono),
    )
    recorder.close()


@linux_only
def test_golden_process_restart(tmp_path: Path) -> None:
    _golden_process_restart(subject, _data(tmp_path))


def _golden_host_reboot(module: ModuleType, directory: Path) -> None:
    """A1 crashes before a heartbeat, A2 runs two hours and loses power, boot B starts."""
    first, recorder = real_start(module, directory, BOOT_A, FakeClock(A1_UTC, A1_MONO))
    first.begin()
    recorder.close()
    clock = FakeClock(A2_UTC, A2_MONO)
    second, recorder = real_start(module, directory, BOOT_A, clock)
    assert second.begin().crashes_in_hour == 1
    clock.advance(RUN_NS)
    heartbeat(second, directory, 1)
    recorder.close()
    last = beat(BOOT_A, A2_UTC + S + RUN_NS, A2_MONO + S + RUN_NS)
    assert alive_record(directory) == last
    now_utc = last.ts_utc_ns + 5 * MINUTE_NS
    third, recorder = real_start(module, directory, BOOT_B, FakeClock(now_utc, BOOT_MONO_NS))
    evidence = third.begin()
    assert evidence.crashes_in_hour == 1, "the heartbeat credit was not stored for A2"
    assert evidence == module.PowerStartEvidence(
        restart=restarted(BootClass.HOST_REBOOT, last.ts_utc_ns, now_utc),
        crashes_in_hour=1,
        unknown=(),
    )
    assert stored(directory) == (
        entry(BOOT_A, A1_UTC, A1_MONO),
        entry(BOOT_A, A2_UTC, A2_MONO, alive=last.ts_mono_ns),
        entry(BOOT_B, now_utc, BOOT_MONO_NS),
    )
    recorder.close()


@linux_only
def test_golden_host_reboot(tmp_path: Path) -> None:
    _golden_host_reboot(subject, _data(tmp_path))


@linux_only
def test_mutant_dropping_the_credit_turns_the_host_reboot_golden_red(
    tmp_path: Path, mutant: Callable[[str], ModuleType]
) -> None:
    module = mutant("credit_dropped")
    with pytest.raises(AssertionError, match="credit was not stored"):
        _golden_host_reboot(module, _data(tmp_path))


def _golden_a_corrupt_alive_record(module: ModuleType, directory: Path) -> None:
    """A damaged or foreign ``alive.json`` is refused, and the start is still recorded."""
    uid = os.geteuid()
    first, recorder = real_start(module, directory, BOOT_A, FakeClock(T0, BOOT_MONO_NS))
    first.begin()
    heartbeat(first, directory, 1)
    recorder.close()
    record = directory / ALIVE_JSON_NAME
    record.write_bytes(b"not a power record")
    assert record.stat().st_mode & 0o777 == 0o600
    second_utc, second_mono = T0 + 100 * S, BOOT_MONO_NS + 100 * S
    second, recorder = real_start(module, directory, BOOT_A, FakeClock(second_utc, second_mono))
    evidence = second.begin()
    assert stored(directory)[-1] == entry(BOOT_A, second_utc, second_mono), (
        "a refused alive read skipped the start"
    )
    assert evidence == module.PowerStartEvidence(
        restart=RESTART_UNKNOWN,
        crashes_in_hour=1,
        unknown=(module.PowerUnknown.ALIVE_REFUSED,),
    )
    assert record.read_bytes() == b"not a power record"
    heartbeat(second, directory, 1)
    healed = beat(BOOT_A, second_utc + S, second_mono + S)
    assert alive_record(directory) == healed
    recorder.close()
    record.chmod(0o644)
    third_utc, third_mono = T0 + 200 * S, BOOT_MONO_NS + 200 * S
    third, recorder = real_start(module, directory, BOOT_A, FakeClock(third_utc, third_mono))
    assert third.begin() == module.PowerStartEvidence(
        restart=RESTART_UNKNOWN,
        crashes_in_hour=2,
        unknown=(module.PowerUnknown.ALIVE_REFUSED,),
    )
    recorder.close()
    record.chmod(0o600)
    missing = directory.parent / "no-alive-directory"
    fourth_utc, fourth_mono = T0 + 300 * S, BOOT_MONO_NS + 300 * S
    fourth, recorder = real_start(
        module, directory, BOOT_A, FakeClock(fourth_utc, fourth_mono), alive_dir=missing
    )
    assert fourth.begin() == module.PowerStartEvidence(
        restart=RESTART_UNKNOWN,
        crashes_in_hour=3,
        unknown=(module.PowerUnknown.ALIVE_UNREADABLE,),
    )
    assert len(stored(directory)) == 4
    assert read_power_alive(directory, owner_uid=uid) == healed
    recorder.close()


@linux_only
def test_golden_a_corrupt_alive_record_still_records_the_start(tmp_path: Path) -> None:
    _golden_a_corrupt_alive_record(subject, _data(tmp_path))


@linux_only
def test_mutant_skipping_the_start_turns_the_corrupt_alive_golden_red(
    tmp_path: Path, mutant: Callable[[str], ModuleType]
) -> None:
    module = mutant("start_skipped_on_alive_refusal")
    with pytest.raises(AssertionError, match="skipped the start"):
        _golden_a_corrupt_alive_record(module, _data(tmp_path))


@linux_only
def test_mutant_raising_an_unreadable_alive_directory_turns_the_corrupt_alive_golden_red(
    tmp_path: Path, mutant: Callable[[str], ModuleType]
) -> None:
    module = mutant("alive_read_error_raised")
    with pytest.raises(FileNotFoundError):
        _golden_a_corrupt_alive_record(module, _data(tmp_path))


def _golden_clock_jump(module: ModuleType, directory: Path) -> None:
    """Run 1 heartbeats twice and crashes; run 2's UTC lies behind that heartbeat."""
    first, recorder = real_start(module, directory, BOOT_A, FakeClock(T0, BOOT_MONO_NS))
    first.begin()
    heartbeat(first, directory, 2)
    recorder.close()
    behind_utc, second_mono = T0 + S, BOOT_MONO_NS + 100 * S
    second, recorder = real_start(module, directory, BOOT_A, FakeClock(behind_utc, second_mono))
    evidence = second.begin()
    assert evidence.unknown == (module.PowerUnknown.CLOCK_JUMP,), "a clock jump was not told apart"
    assert evidence == module.PowerStartEvidence(
        restart=RESTART_UNKNOWN, crashes_in_hour=1, unknown=(module.PowerUnknown.CLOCK_JUMP,)
    )
    assert stored(directory) == (
        entry(BOOT_A, T0, BOOT_MONO_NS),
        entry(BOOT_A, behind_utc, second_mono),
    )
    recorder.close()


@linux_only
def test_golden_clock_jump(tmp_path: Path) -> None:
    _golden_clock_jump(subject, _data(tmp_path))


@linux_only
def test_mutant_reading_a_clock_jump_as_a_refused_window_turns_its_golden_red(
    tmp_path: Path, mutant: Callable[[str], ModuleType]
) -> None:
    module = mutant("clock_jump_as_window_refusal")
    with pytest.raises(AssertionError, match="not told apart"):
        _golden_clock_jump(module, _data(tmp_path))


def _golden_a_corrupt_crash_log(module: ModuleType, directory: Path) -> None:
    """A non-canonical ``crashes.json`` is UNKNOWN, never zero, and is never written over."""
    first, recorder = real_start(module, directory, BOOT_A, FakeClock(T0, BOOT_MONO_NS))
    first.begin()
    recorder.close()
    log_file = directory / CRASHES_JSON_NAME
    damaged = log_file.read_bytes() + b"\n"
    log_file.write_bytes(damaged)
    second_utc, second_mono = T0 + 100 * S, BOOT_MONO_NS + 100 * S
    second, recorder = real_start(module, directory, BOOT_A, FakeClock(second_utc, second_mono))
    evidence = second.begin()
    assert evidence.crashes_in_hour is None, "an untrusted crash log was read as a count"
    assert evidence == module.PowerStartEvidence(
        restart=RESTART_UNKNOWN,
        crashes_in_hour=None,
        unknown=(module.PowerUnknown.CRASH_LOG_REFUSED,),
    )
    heartbeat(second, directory, 1)
    assert alive_record(directory) == beat(BOOT_A, second_utc + S, second_mono + S)
    assert second.clean_stop() == module.CleanStop(unknown=module.PowerUnknown.START_NOT_RECORDED)
    assert log_file.read_bytes() == damaged
    with pytest.raises(CrashLogError, match="not canonical JSON"):
        read_crash_log(directory, owner_uid=os.geteuid())
    recorder.close()


@linux_only
def test_golden_a_corrupt_crash_log_is_unknown_never_zero(tmp_path: Path) -> None:
    _golden_a_corrupt_crash_log(subject, _data(tmp_path))


@linux_only
def test_mutant_reading_an_unknown_crash_count_as_zero_turns_its_golden_red(
    tmp_path: Path, mutant: Callable[[str], ModuleType]
) -> None:
    module = mutant("unknown_read_as_zero")
    with pytest.raises(AssertionError, match="read as a count"):
        _golden_a_corrupt_crash_log(module, _data(tmp_path))
