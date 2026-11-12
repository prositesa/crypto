"""FN25 crash-loop evidence: strict codec, crash counting, and the crashes.json file under kill -9.

The codec and the counting run on any host. Each counting control runs the real subject on a
concrete log, and each named mutant of the subject (built from its own source text, every
replacement applied exactly once, and built before the block that expects its RED) turns its
control RED. The file parts are Linux only and reuse the kill loop of test_private_record.py.
"""

import importlib.util
import os
import re
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from types import ModuleType

import pytest
from pydantic import ValidationError

from tests.unit.sys.power.test_private_record import (
    MIN_ITERATIONS,
    REAL_SUBJECT,
    kill_loop,
    names,
)
from trader.sys.power import crash_log
from trader.sys.power.crash_log import (
    CRASH_LOG_VERSION,
    CRASH_RECORD,
    CRASHES_JSON_NAME,
    FUTURE_TOLERANCE_NS,
    HOUR_NS,
    MAX_CRASH_ENTRIES,
    MAX_CRASH_LOG_BYTES,
    CrashEntry,
    CrashLog,
    CrashLogError,
    CrashLogRecorder,
    append_start,
    crashes_in_hour,
    decode_crash_log,
    mark_clean_stop,
    read_crash_log,
)
from trader.sys.power.private_record import PrivateRecordError
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes
from trader_domain.guard_wire import HumanResumeKind
from trader_domain.resume_model import CRASH_LOOP_LIMIT, ResumeBlock, ResumeFacts, evaluate_resume

linux_only = pytest.mark.skipif(
    sys.platform != "linux", reason="POSIX directory descriptors, sessions and SIGKILL"
)

BOOT_A = "123e4567-e89b-12d3-a456-426614174000"
BOOT_B = "123e4567-e89b-12d3-a456-426614174001"
BOOT_C = "123e4567-e89b-12d3-a456-426614174002"
BOOT_D = "123e4567-e89b-12d3-a456-426614174003"
T0 = 1_800_000_000_000_000_000
S = 1_000_000_000
YEAR_NS = 365 * 24 * HOUR_NS
CANONICAL = (
    b'{"entries":[{"boot_id":"123e4567-e89b-12d3-a456-426614174000","clean_stop":true,'
    b'"start_mono_ns":5,"start_utc_ns":1800000000000000000},'
    b'{"boot_id":"123e4567-e89b-12d3-a456-426614174001","clean_stop":false,'
    b'"start_mono_ns":3,"start_utc_ns":1800000001000000000}],"truncated":false,"v":2}'
)

CRASHED_LINE = (
    "        crashed = current.truncated if index == 0 else not entries[index - 1].clean_stop\n"
)
MUTANT_COUNTS_CLEAN_RESTARTS = (
    (CRASHED_LINE, "        crashed = current.truncated if index == 0 else True\n"),
)
MUTANT_FUTURE_AS_ZERO = (
    (
        '        raise CrashLogError("a start stamp lies beyond the future tolerance")\n',
        "        return 0\n",
    ),
)
MUTANT_UTC_STRICT_ACROSS_BOOTS = (
    (
        "                continue\n",
        (
            "                if later.start_utc_ns <= earlier.start_utc_ns:\n"
            '                    raise ValueError("start UTC stamps must strictly increase")\n'
            "                continue\n"
        ),
    ),
)
"""The version-1 rule back: UTC stamps compared across boots too."""
MUTANT_FUTURE_STAMPS_OUTSIDE_HOUR = (
    (
        "        if now_utc_ns - entry.start_utc_ns > HOUR_NS:\n",
        "        if not 0 <= now_utc_ns - entry.start_utc_ns <= HOUR_NS:\n",
    ),
)
MUTANT_WITHIN_BOOT_UTC_UNCHECKED = (
    (
        (
            "            if later.start_utc_ns <= earlier.start_utc_ns:\n"
            '                raise ValueError("start UTC stamps of one boot'
            ' must strictly increase")\n'
        ),
        "",
    ),
)
MUTANT_OLDEST_COUNTED_WHEN_FULL = (
    (
        CRASHED_LINE,
        (
            "        crashed = len(entries) == MAX_CRASH_ENTRIES if index == 0"
            " else not entries[index - 1].clean_stop\n"
        ),
    ),
)
"""The version-1 rule back: a full log counts its oldest start, truncated or not."""
MUTANT_TRUNCATION_NOT_RECORDED = (
    (
        "        return CrashLog(v=CRASH_LOG_VERSION, truncated=dropped, entries=(*kept, entry))\n",
        "        return CrashLog(v=CRASH_LOG_VERSION, truncated=False, entries=(*kept, entry))\n",
    ),
)
MUTANTS = {
    "counts_clean_restarts": MUTANT_COUNTS_CLEAN_RESTARTS,
    "future_as_zero": MUTANT_FUTURE_AS_ZERO,
    "utc_strict_across_boots": MUTANT_UTC_STRICT_ACROSS_BOOTS,
    "future_stamps_outside_hour": MUTANT_FUTURE_STAMPS_OUTSIDE_HOUR,
    "within_boot_utc_unchecked": MUTANT_WITHIN_BOOT_UTC_UNCHECKED,
    "oldest_counted_when_full": MUTANT_OLDEST_COUNTED_WHEN_FULL,
    "truncation_not_recorded": MUTANT_TRUNCATION_NOT_RECORDED,
}


def mutated_source(replacements: tuple[tuple[str, str], ...]) -> str:
    """The subject's source with each exact text replaced once."""
    source = Path(crash_log.__file__).read_bytes().decode("utf-8").replace("\r\n", "\n")
    for old, new in replacements:
        assert source.count(old) == 1, old
        source = source.replace(old, new)
    return source


@pytest.fixture
def mutant(tmp_path: Path) -> Iterator[Callable[[str], ModuleType]]:
    loaded: list[str] = []
    home = tmp_path / "mutants"
    home.mkdir()

    def load(name: str) -> ModuleType:
        module_name = f"crash_log_mutant_{name}"
        path = home / f"{module_name}.py"
        path.write_bytes(mutated_source(MUTANTS[name]).encode("utf-8"))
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


def entry(utc: int, *, boot: str = BOOT_A, mono: int | None = None, clean: bool) -> CrashEntry:
    return CrashEntry(
        boot_id=boot,
        start_utc_ns=utc,
        start_mono_ns=utc if mono is None else mono,
        clean_stop=clean,
    )


def log_of(*entries: CrashEntry, truncated: bool = False) -> CrashLog:
    return CrashLog(v=CRASH_LOG_VERSION, truncated=truncated, entries=entries)


def bytes_of(*entries: CrashEntry, truncated: bool = False) -> bytes:
    rows = [item.model_dump() for item in entries]
    return canonical_bytes({"entries": rows, "truncated": truncated, "v": CRASH_LOG_VERSION})


def _cause(payload: bytes) -> BaseException | None:
    with pytest.raises(CrashLogError) as refused:
        decode_crash_log(payload)
    return refused.value.__cause__


# --- the codec (any host) -----------------------------------------------------------------------


def test_the_log_has_one_canonical_byte_form_and_round_trips() -> None:
    log = log_of(entry(T0, mono=5, clean=True), entry(T0 + S, boot=BOOT_B, mono=3, clean=False))
    assert log.to_bytes() == CANONICAL
    assert decode_crash_log(CANONICAL) == log
    assert CRASH_LOG_VERSION == 2
    assert CRASHES_JSON_NAME == "crashes.json"
    assert CRASH_RECORD.name == CRASHES_JSON_NAME
    assert CRASH_RECORD.max_bytes == MAX_CRASH_LOG_BYTES
    assert CRASH_RECORD.temp_pattern.fullmatch(".crashes.json.12.3") is not None
    assert CRASH_RECORD.temp_pattern.fullmatch(".alive.json.12.3") is None
    assert MAX_CRASH_ENTRIES > CRASH_LOOP_LIMIT + 1
    rows = [entry(T0 + index, mono=index, clean=False) for index in range(MAX_CRASH_ENTRIES)]
    full = log_of(*rows, truncated=True)
    assert len(full.to_bytes()) < MAX_CRASH_LOG_BYTES
    assert decode_crash_log(full.to_bytes()) == full


def test_decode_refuses_every_byte_form_but_the_canonical_one() -> None:
    for spaced in (CANONICAL + b"\n", b" " + CANONICAL, CANONICAL.replace(b",", b", ", 1)):
        assert _cause(spaced) is None
    with pytest.raises(TypeError, match="native bytes"):
        decode_crash_log(bytearray(CANONICAL))  # type: ignore[arg-type]
    for broken in (b"", CANONICAL[:-1], CANONICAL.replace(b'"start_mono_ns":5', b'"x":5.0')):
        assert isinstance(_cause(broken), CanonicalJsonError), broken


def test_decode_refuses_unknown_missing_wrong_and_unordered_fields() -> None:
    for broken in (
        CANONICAL[:-1] + b',"x":1}',
        CANONICAL.replace(b'"v":2', b'"v":1'),
        CANONICAL.replace(b'"v":2', b'"v":3'),
        CANONICAL.replace(b'"v":2', b'"v":true'),
        CANONICAL.replace(b'"truncated":false', b'"truncated":0'),
        CANONICAL.replace(b'"truncated":false,', b""),
        CANONICAL.replace(b'"clean_stop":true', b'"clean_stop":1'),
        CANONICAL.replace(b'"clean_stop":true,', b""),
        CANONICAL.replace(b"123e4567", b"123E4567", 1),
        CANONICAL.replace(b'"start_mono_ns":5', b'"start_mono_ns":-5'),
        b'{"entries":[],"truncated":false,"v":2}',
        b"[]",
        # one boot: its second start is not after the first in monotonic time
        CANONICAL.replace(b"426614174001", b"426614174000"),
        # one boot: equal UTC stamps
        bytes_of(entry(T0, mono=5, clean=False), entry(T0, mono=6, clean=False)),
        # a boot id returning after a later boot
        bytes_of(
            entry(T0, clean=False),
            entry(T0 + 1, boot=BOOT_B, clean=False),
            entry(T0 + 2, clean=False),
        ),
        # truncated, yet not full
        bytes_of(entry(T0, clean=False), truncated=True),
    ):
        assert isinstance(_cause(broken), ValidationError), broken
    rows = [entry(T0 + index, clean=False).model_dump() for index in range(MAX_CRASH_ENTRIES + 1)]
    too_many = _cause(canonical_bytes({"entries": rows, "truncated": True, "v": 2}))
    assert isinstance(too_many, ValidationError)
    assert [error["type"] for error in too_many.errors()] == ["too_long"]
    backwards_across_boots = bytes_of(
        entry(T0 + YEAR_NS, clean=False), entry(T0, boot=BOOT_B, clean=False)
    )
    assert decode_crash_log(backwards_across_boots).to_bytes() == backwards_across_boots


def test_the_order_is_strict_within_one_boot_and_a_boot_never_returns() -> None:
    log_of(entry(T0, mono=9, clean=False), entry(T0 + 1, boot=BOOT_B, mono=1, clean=False))
    log_of(entry(T0, mono=9, clean=False), entry(T0, boot=BOOT_B, mono=1, clean=False))
    log_of(entry(T0, mono=9, clean=False), entry(T0 - YEAR_NS, boot=BOOT_B, mono=1, clean=False))
    with pytest.raises(ValidationError, match="UTC stamps of one boot must strictly increase"):
        log_of(entry(T0, mono=1, clean=False), entry(T0, mono=2, clean=False))
    with pytest.raises(ValidationError, match="UTC stamps of one boot must strictly increase"):
        log_of(entry(T0, mono=1, clean=False), entry(T0 - 1, mono=2, clean=False))
    with pytest.raises(ValidationError, match="monotonic stamps of one boot"):
        log_of(entry(T0, mono=9, clean=False), entry(T0 + 1, mono=9, clean=False))
    with pytest.raises(ValidationError, match="never returns"):
        log_of(
            entry(T0, clean=False),
            entry(T0 + 1, boot=BOOT_B, clean=False),
            entry(T0 + 2, clean=False),
        )
    with pytest.raises(ValidationError, match="truncated log holds exactly"):
        log_of(entry(T0, clean=False), truncated=True)
    rows = [entry(T0 + index, clean=False) for index in range(MAX_CRASH_ENTRIES)]
    assert log_of(*rows, truncated=True).truncated
    with pytest.raises(ValidationError, match="frozen"):
        log_of(entry(T0, clean=False)).v = 2


def test_append_start_appends_unclean_and_drops_only_the_oldest_past_the_bound() -> None:
    log = append_start(None, boot_id=BOOT_A, start_utc_ns=T0, start_mono_ns=1)
    assert log == log_of(entry(T0, mono=1, clean=False))
    for index in range(1, MAX_CRASH_ENTRIES):
        log = append_start(log, boot_id=BOOT_A, start_utc_ns=T0 + index, start_mono_ns=1 + index)
    assert len(log.entries) == MAX_CRASH_ENTRIES
    assert not log.truncated
    assert log.entries[0].start_utc_ns == T0
    for index in range(MAX_CRASH_ENTRIES, MAX_CRASH_ENTRIES + 3):
        log = append_start(log, boot_id=BOOT_A, start_utc_ns=T0 + index, start_mono_ns=1 + index)
        assert log.truncated
    assert len(log.entries) == MAX_CRASH_ENTRIES
    assert log.entries[0].start_utc_ns == T0 + 3
    assert log.entries[-1].start_utc_ns == T0 + MAX_CRASH_ENTRIES + 2
    with pytest.raises(CrashLogError, match="breaks the log order"):
        append_start(log, boot_id=BOOT_A, start_utc_ns=T0, start_mono_ns=999)
    with pytest.raises(CrashLogError, match="breaks the log order"):
        append_start(log, boot_id=BOOT_A, start_utc_ns=T0 + 999, start_mono_ns=1)
    with pytest.raises(ValidationError):
        append_start(log, boot_id="not-a-boot", start_utc_ns=T0 + 999, start_mono_ns=1)
    with pytest.raises(TypeError, match="native CrashLog"):
        append_start(log.model_dump(), boot_id=BOOT_A, start_utc_ns=1, start_mono_ns=1)  # type: ignore[arg-type]


def test_a_clean_stop_marks_only_the_newest_start_of_the_same_boot() -> None:
    log = log_of(entry(T0, clean=False), entry(T0 + S, clean=False))
    stopped = mark_clean_stop(log, boot_id=BOOT_A)
    assert stopped == log_of(entry(T0, clean=False), entry(T0 + S, clean=True))
    with pytest.raises(CrashLogError, match="already stopped cleanly"):
        mark_clean_stop(stopped, boot_id=BOOT_A)
    with pytest.raises(CrashLogError, match="another boot"):
        mark_clean_stop(log, boot_id=BOOT_B)
    with pytest.raises(CrashLogError, match="needs a recorded start"):
        mark_clean_stop(None, boot_id=BOOT_A)
    with pytest.raises(ValueError, match="boot id"):
        mark_clean_stop(log, boot_id=BOOT_A.upper())
    rows = [entry(T0 + index, clean=False) for index in range(MAX_CRASH_ENTRIES)]
    assert mark_clean_stop(log_of(*rows, truncated=True), boot_id=BOOT_A).truncated


# --- counting controls: each takes the subject module, so a mutant can be put in its place ------


def _control_clean_restarts_are_not_crashes(module: ModuleType) -> None:
    log = module.CrashLog(
        v=module.CRASH_LOG_VERSION,
        truncated=False,
        entries=(
            module.CrashEntry(boot_id=BOOT_A, start_utc_ns=T0, start_mono_ns=1, clean_stop=True),
            module.CrashEntry(
                boot_id=BOOT_A, start_utc_ns=T0 + S, start_mono_ns=2, clean_stop=True
            ),
            module.CrashEntry(
                boot_id=BOOT_B, start_utc_ns=T0 + 2 * S, start_mono_ns=1, clean_stop=False
            ),
        ),
    )
    count = module.crashes_in_hour(log, T0 + 3 * S)
    assert count == 0, f"clean restarts counted as {count} crashes"


def _control_a_future_stamp_is_refused(module: ModuleType) -> None:
    log = module.CrashLog(
        v=module.CRASH_LOG_VERSION,
        truncated=False,
        entries=(
            module.CrashEntry(boot_id=BOOT_A, start_utc_ns=T0, start_mono_ns=1, clean_stop=False),
        ),
    )
    assert module.crashes_in_hour(log, T0 - FUTURE_TOLERANCE_NS) == 0
    with pytest.raises(module.CrashLogError, match="future tolerance"):
        module.crashes_in_hour(log, T0 - FUTURE_TOLERANCE_NS - 1)


def _control_clock_ahead_then_corrected(module: ModuleType) -> None:
    """Start N under a clock a year ahead; start N+1 after a reboot with the clock corrected."""
    log = module.append_start(None, boot_id=BOOT_A, start_utc_ns=T0, start_mono_ns=5)
    log = module.append_start(log, boot_id=BOOT_B, start_utc_ns=T0 + YEAR_NS, start_mono_ns=5)
    with pytest.raises(module.CrashLogError, match="future tolerance"):
        module.crashes_in_hour(log, T0 + S)
    log = module.append_start(log, boot_id=BOOT_C, start_utc_ns=T0 + 2 * S, start_mono_ns=5)
    log = module.mark_clean_stop(log, boot_id=BOOT_C)
    log = module.append_start(log, boot_id=BOOT_C, start_utc_ns=T0 + 3 * S, start_mono_ns=6)
    log = module.append_start(log, boot_id=BOOT_D, start_utc_ns=T0 + 4 * S, start_mono_ns=5)
    stamps = [item.start_utc_ns for item in log.entries]
    assert stamps == [T0, T0 + YEAR_NS, T0 + 2 * S, T0 + 3 * S, T0 + 4 * S], stamps
    assert module.decode_crash_log(log.to_bytes()) == log
    # crashes: B (ahead of now, so in the hour; A did not stop cleanly), C (B did not), D (the
    # second run of C did not); the second start of C follows a clean stop; A is the first start
    count = module.crashes_in_hour(log, T0 + 5 * S)
    assert count == 3, f"counted {count} crashes"


def _control_within_boot_backwards_is_refused(module: ModuleType) -> None:
    log = module.append_start(None, boot_id=BOOT_A, start_utc_ns=T0 + YEAR_NS, start_mono_ns=5)
    with pytest.raises(module.CrashLogError, match="breaks the log order"):
        module.append_start(log, boot_id=BOOT_A, start_utc_ns=T0, start_mono_ns=6)


def _control_truncation_decides_the_oldest_start(module: ModuleType) -> None:
    logs: list[CrashLog] = []
    log: CrashLog | None = None
    for index in range(MAX_CRASH_ENTRIES + 1):
        started = module.append_start(
            log, boot_id=BOOT_A, start_utc_ns=T0 + index * S, start_mono_ns=1 + index
        )
        stopped: CrashLog = module.mark_clean_stop(started, boot_id=BOOT_A)
        logs.append(stopped)
        log = stopped
    full, truncated = logs[-2], logs[-1]
    assert len(full.entries) == len(truncated.entries) == MAX_CRASH_ENTRIES
    now = T0 + MAX_CRASH_ENTRIES * S
    count = module.crashes_in_hour(full, now)
    assert count == 0, f"a full log never truncated counted {count} crashes"
    count = module.crashes_in_hour(truncated, now)
    assert count == 1, f"a truncated log counted {count} crashes"
    assert (full.truncated, truncated.truncated) == (False, True)


def test_clean_restarts_are_not_crashes() -> None:
    _control_clean_restarts_are_not_crashes(crash_log)


def test_mutant_counting_clean_restarts_turns_its_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("counts_clean_restarts")
    with pytest.raises(AssertionError, match="clean restarts counted as 2 crashes"):
        _control_clean_restarts_are_not_crashes(module)


def test_a_future_stamp_is_refused_never_counted_as_zero() -> None:
    _control_a_future_stamp_is_refused(crash_log)


def test_mutant_treating_a_future_stamp_as_zero_turns_its_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("future_as_zero")
    with pytest.raises(pytest.fail.Exception, match="DID NOT RAISE"):
        _control_a_future_stamp_is_refused(module)


def test_a_clock_that_ran_ahead_never_locks_out_the_starts_of_later_boots() -> None:
    _control_clock_ahead_then_corrected(crash_log)


def test_mutant_ordering_utc_across_boots_turns_the_clock_ahead_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("utc_strict_across_boots")
    with pytest.raises(module.CrashLogError, match="breaks the log order"):
        _control_clock_ahead_then_corrected(module)


def test_mutant_putting_future_stamps_outside_the_hour_turns_the_clock_ahead_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("future_stamps_outside_hour")
    with pytest.raises(AssertionError, match="counted 2 crashes"):
        _control_clock_ahead_then_corrected(module)


def test_a_backward_utc_step_within_one_boot_is_refused() -> None:
    _control_within_boot_backwards_is_refused(crash_log)


def test_mutant_without_the_within_boot_utc_check_turns_its_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("within_boot_utc_unchecked")
    with pytest.raises(pytest.fail.Exception, match="DID NOT RAISE"):
        _control_within_boot_backwards_is_refused(module)


def test_only_a_truncated_log_counts_its_oldest_start() -> None:
    _control_truncation_decides_the_oldest_start(crash_log)


def test_mutant_counting_the_oldest_start_of_any_full_log_turns_its_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("oldest_counted_when_full")
    with pytest.raises(AssertionError, match="a full log never truncated counted 1 crashes"):
        _control_truncation_decides_the_oldest_start(module)


def test_mutant_not_recording_the_truncation_turns_its_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("truncation_not_recorded")
    with pytest.raises(AssertionError, match="a truncated log counted 0 crashes"):
        _control_truncation_decides_the_oldest_start(module)


@pytest.mark.parametrize("name", sorted(MUTANTS))
def test_every_mutant_changes_the_subject_once_and_still_loads(
    name: str, mutant: Callable[[str], ModuleType]
) -> None:
    assert mutated_source(MUTANTS[name]) != mutated_source(())
    module = mutant(name)
    assert module.decode_crash_log(CANONICAL).to_bytes() == CANONICAL


def test_crashes_are_unclean_predecessors_within_the_hour_inclusive() -> None:
    now = T0 + 2 * HOUR_NS
    log = log_of(
        entry(now - HOUR_NS - 2, clean=False),  # the first start ever: no predecessor
        entry(now - HOUR_NS - 1, clean=False),  # a crash, but outside the hour
        entry(now - HOUR_NS, clean=True),  # a crash exactly at the hour boundary
        entry(now - 10, clean=False),  # clean predecessor: not a crash
        entry(now, clean=False),  # a crash
    )
    assert crashes_in_hour(log, now) == 2
    assert crashes_in_hour(log, now + 1) == 1
    assert crashes_in_hour(None, now) == 0
    assert crashes_in_hour(log_of(entry(now, clean=False)), now) == 0
    for bad in (-1, True, float(now)):
        with pytest.raises(ValueError, match="now_utc_ns"):
            crashes_in_hour(log, bad)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="native CrashLog"):
        crashes_in_hour(log.model_dump(), now)  # type: ignore[arg-type]


def test_only_the_current_boot_is_held_to_the_future_tolerance() -> None:
    ahead = entry(T0 + YEAR_NS, clean=False)
    log = log_of(ahead, entry(T0, boot=BOOT_B, mono=1, clean=False))
    assert crashes_in_hour(log, T0) == 1
    assert crashes_in_hour(log, T0 + YEAR_NS + HOUR_NS + 1) == 0
    with pytest.raises(CrashLogError, match="future tolerance"):
        crashes_in_hour(log_of(ahead), T0)
    with pytest.raises(CrashLogError, match="future tolerance"):
        crashes_in_hour(log, T0 - FUTURE_TOLERANCE_NS - 1)


def test_more_than_the_limit_of_crashes_in_one_hour_blocks_resume_as_engine_fault() -> None:
    log = append_start(None, boot_id=BOOT_A, start_utc_ns=T0, start_mono_ns=1)
    for index in range(1, CRASH_LOOP_LIMIT + 2):
        log = append_start(
            log, boot_id=BOOT_A, start_utc_ns=T0 + index * S, start_mono_ns=1 + index
        )
    now = T0 + (CRASH_LOOP_LIMIT + 1) * S
    assert crashes_in_hour(log, now) == CRASH_LOOP_LIMIT + 1
    shorter = log_of(*log.entries[:-1])
    assert crashes_in_hour(shorter, now) == CRASH_LOOP_LIMIT

    def facts(count: int) -> ResumeFacts:
        return ResumeFacts(
            reconciliation_clean=True,
            positions_verified=True,
            clock_usable=True,
            quick_check_ok=True,
            emergency_journal_merged=True,
            same_limit_set=True,
            same_account=True,
            same_key=True,
            human_trips=frozenset(),
            crashes_in_hour=count,
        )

    looping = evaluate_resume(facts(crashes_in_hour(log, now)))
    assert not looping.allowed
    assert looping.reasons == (ResumeBlock.CRASH_LOOP, ResumeBlock.HUMAN_TRIP)
    assert looping.human_trips == (HumanResumeKind.ENGINE_FAULT,)
    assert evaluate_resume(facts(crashes_in_hour(shorter, now))).allowed


# --- the crashes.json file (Linux) --------------------------------------------------------------


def _data(tmp_path: Path) -> Path:
    directory = tmp_path / "data"
    directory.mkdir(mode=0o700)
    return directory


@linux_only
def test_starts_and_clean_stops_are_stored_and_read_back(tmp_path: Path) -> None:
    directory = _data(tmp_path)
    owner = os.geteuid()
    assert read_crash_log(directory, owner_uid=owner) is None
    recorder = CrashLogRecorder(directory)
    first = recorder.record_start(boot_id=BOOT_A, start_utc_ns=T0, start_mono_ns=1)
    assert read_crash_log(directory, owner_uid=owner) == first
    stopped = recorder.record_clean_stop(boot_id=BOOT_A)
    assert read_crash_log(directory, owner_uid=owner) == stopped
    second = recorder.record_start(boot_id=BOOT_B, start_utc_ns=T0 + S, start_mono_ns=1)
    assert second == log_of(
        entry(T0, mono=1, clean=True), entry(T0 + S, boot=BOOT_B, mono=1, clean=False)
    )
    with pytest.raises(CrashLogError, match="another boot"):
        recorder.record_clean_stop(boot_id=BOOT_A)
    with pytest.raises(CrashLogError, match="breaks the log order"):
        recorder.record_start(boot_id=BOOT_B, start_utc_ns=T0, start_mono_ns=2)
    with pytest.raises(CrashLogError, match="breaks the log order"):
        recorder.record_start(boot_id=BOOT_A, start_utc_ns=T0 + 2 * S, start_mono_ns=2)
    assert read_crash_log(directory, owner_uid=owner) == second
    assert (directory / CRASHES_JSON_NAME).read_bytes() == second.to_bytes()
    assert names(directory) == [CRASHES_JSON_NAME]
    recorder.close()


@linux_only
def test_a_start_under_a_clock_that_ran_ahead_is_stored_and_later_boots_go_on(
    tmp_path: Path,
) -> None:
    directory = _data(tmp_path)
    recorder = CrashLogRecorder(directory)
    recorder.record_start(boot_id=BOOT_A, start_utc_ns=T0 + YEAR_NS, start_mono_ns=5)
    with pytest.raises(CrashLogError, match="breaks the log order"):
        recorder.record_start(boot_id=BOOT_A, start_utc_ns=T0, start_mono_ns=6)
    recorder.record_start(boot_id=BOOT_B, start_utc_ns=T0, start_mono_ns=5)
    recorder.record_clean_stop(boot_id=BOOT_B)
    log = recorder.record_start(boot_id=BOOT_B, start_utc_ns=T0 + S, start_mono_ns=6)
    recorder.close()
    assert [item.start_utc_ns for item in log.entries] == [T0 + YEAR_NS, T0, T0 + S]
    assert read_crash_log(directory, owner_uid=os.geteuid()) == log
    assert crashes_in_hour(log, T0 + 2 * S) == 1


@linux_only
def test_the_crash_log_writer_spares_other_records_and_their_temporary_files(
    tmp_path: Path,
) -> None:
    directory = _data(tmp_path)
    others = {
        "alive.json": b"another record",
        ".alive.json.1.1": b"another record's live temporary file",
        "crashes.json.1": b"a name that is no temporary name of any record",
    }
    for name, data in others.items():
        (directory / name).write_bytes(data)
        (directory / name).chmod(0o600)
    recorder = CrashLogRecorder(directory)
    log = recorder.record_start(boot_id=BOOT_A, start_utc_ns=T0, start_mono_ns=1)
    recorder.close()
    assert names(directory) == sorted([*others, CRASHES_JSON_NAME])
    for name, data in others.items():
        assert (directory / name).read_bytes() == data, name
    assert read_crash_log(directory, owner_uid=os.geteuid()) == log


@linux_only
def test_a_damaged_or_foreign_file_is_refused_never_read_as_no_crashes(tmp_path: Path) -> None:
    directory = _data(tmp_path)
    record = directory / CRASHES_JSON_NAME
    record.write_bytes(CANONICAL + b"\n")
    record.chmod(0o600)
    with pytest.raises(CrashLogError, match="not canonical JSON"):
        read_crash_log(directory, owner_uid=os.geteuid())
    recorder = CrashLogRecorder(directory)
    with pytest.raises(CrashLogError, match="not canonical JSON"):
        recorder.record_start(boot_id=BOOT_A, start_utc_ns=T0 + HOUR_NS, start_mono_ns=1)
    assert record.read_bytes() == CANONICAL + b"\n"
    record.write_bytes(CANONICAL.replace(b'"v":2', b'"v":1'))
    with pytest.raises(CrashLogError, match="not one strict ordered versioned log"):
        read_crash_log(directory, owner_uid=os.geteuid())
    record.write_bytes(CANONICAL)
    record.chmod(0o644)
    with pytest.raises(PrivateRecordError, match="private regular file"):
        read_crash_log(directory, owner_uid=os.geteuid())
    recorder.close()


def crash_survivor(directory: Path) -> int | None:
    log = read_crash_log(directory, owner_uid=os.geteuid())
    if log is None:
        return None
    stamps = [item.start_utc_ns for item in log.entries]
    assert stamps == sorted(stamps)
    newest: int = stamps[-1]
    return newest


@linux_only
def test_a_crash_log_writer_killed_at_any_call_never_loses_an_acknowledged_start(
    tmp_path: Path,
) -> None:
    temp = re.compile(r"\.crashes\.json\.[0-9]+\.[0-9]+")
    report = kill_loop(
        tmp_path, kind="crash", source=REAL_SUBJECT, survivor=crash_survivor, temp=temp
    )
    assert report.iterations >= MIN_ITERATIONS
    assert report.stopped_at >= {"open", "fchmod", "write", "fsync", "replace", "DONE"}
    assert report.leftovers > 0, "no kill left a temporary file: the leftover path was not run"
    log = read_crash_log(tmp_path / "data", owner_uid=os.geteuid())
    assert log is not None
    assert len(log.entries) == MAX_CRASH_ENTRIES
    assert all(not item.clean_stop for item in log.entries)
