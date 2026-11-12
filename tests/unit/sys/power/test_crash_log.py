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
from typing import Any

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
    SLEW_PPM,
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
BOOTS = tuple(f"123e4567-e89b-12d3-a456-4266141742{index:02d}" for index in range(12))
"""Twelve boots of one Core start each."""
T0 = 1_800_000_000_000_000_000
S = 1_000_000_000
MINUTE_NS = 60 * S
DAY_NS = 24 * HOUR_NS
MONTH_NS = 30 * DAY_NS
YEAR_NS = 365 * DAY_NS
STEP_NS = 10 * S
"""Real time between two crash starts in the clock-error controls."""
BOOT_MONO_NS = 30 * S
"""A boot's monotonic clock when the Core starts in it."""
MAX_NS = 2**63 - 1
EDGE_NS = ((HOUR_NS + 1) * 1_000_000 - 1) // (1_000_000 - SLEW_PPM)
"""The longest monotonic distance that, scaled down by the slew, is still at most one hour."""
NO_ALIVE: dict[str, None] = {"alive_boot_id": None, "alive_mono_ns": None}
"""No heartbeat was read before the start."""
CANONICAL = (
    b'{"entries":[{"boot_id":"123e4567-e89b-12d3-a456-426614174000","clean_stop":true,'
    b'"last_alive_mono_ns":7,"start_mono_ns":5,"start_utc_ns":1800000000000000000},'
    b'{"boot_id":"123e4567-e89b-12d3-a456-426614174001","clean_stop":false,'
    b'"last_alive_mono_ns":null,"start_mono_ns":3,"start_utc_ns":1800000001000000000}],'
    b'"truncated":false,"v":3}'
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
AGE_LINE = "        if age > HOUR_NS:\n"
AGES_CALL = "    ages = _least_ages(entries, now_mono_ns)\n"
LEAST_AGES_DEF = (
    "def _least_ages(entries: tuple[CrashEntry, ...], now_mono_ns: int) -> list[int]:\n"
)
BASE_LINE = "            base = ages[-1]\n"
AGE_APPEND = "        ages.append(base + _proven(reference - entry.start_mono_ns))\n"
CREDIT_LINES = (
    "            if entry.last_alive_mono_ns is not None:\n"
    "                reference = entry.last_alive_mono_ns\n"
)
MUTANT_AHEAD_STAMPS_DROPPED = (
    (AGE_LINE, "        if age > HOUR_NS or entries[index].start_utc_ns > now_utc_ns:\n"),
)
"""A start stamped ahead of ``now`` leaves the count."""
MUTANT_UTC_AGEING = (
    (AGES_CALL, "    ages = [now_utc_ns - item.start_utc_ns for item in entries]\n"),
)
"""The r3a rule back: every start aged by its own UTC stamp, a stamp ahead of now in the hour."""
MUTANT_WITHIN_BOOT_AGED_BY_UTC = (
    (
        AGE_APPEND,
        (
            "        elif ages:\n"
            "            base = ages[-1] + later.start_utc_ns - entry.start_utc_ns\n"
            "            reference = entry.start_mono_ns\n" + AGE_APPEND
        ),
    ),
)
"""Starts of one boot aged by their UTC distance, not their monotonic distance."""
MUTANT_OLDER_BOOT_AGED_BY_ITS_STAMP = (
    (
        LEAST_AGES_DEF,
        (
            "def _least_ages(entries: tuple[CrashEntry, ...], now_mono_ns: int, now_utc_ns: int)"
            " -> list[int]:\n"
        ),
    ),
    (AGES_CALL, "    ages = _least_ages(entries, now_mono_ns, now_utc_ns)\n"),
    (BASE_LINE, "            base = max(ages[-1], now_utc_ns - entry.start_utc_ns)\n"),
)
"""The r3a review's bound: an older boot's last start at min(its stamp, the next boot's first)."""
MUTANT_OLDER_BOOT_AHEAD_COUNTS = (
    (AGE_LINE, "        if age > HOUR_NS and entries[index].start_utc_ns <= now_utc_ns:\n"),
)
"""The r3a rule for older boots back: a stamp ahead of ``now`` keeps its start in the hour."""
MUTANT_CURRENT_BOOT_UTC_AGE_ALSO_COUNTS = (
    (
        AGE_LINE,
        (
            "        if age > HOUR_NS and (\n"
            "            entries[index].boot_id != entries[-1].boot_id\n"
            "            or now_utc_ns - entries[index].start_utc_ns > HOUR_NS\n"
            "        ):\n"
        ),
    ),
)
"""The r3a review's union: a current-boot start counts when its UTC age is within the hour too."""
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
MUTANT_CREDIT_DROPPED = ((CREDIT_LINES, ""),)
"""The r3a rule back: an older boot's proven run time is never credited."""
MUTANT_UTC_CREDIT_BETWEEN_BOOTS = (
    (BASE_LINE, "            base = ages[-1] + later.start_utc_ns - entry.start_utc_ns\n"),
)
"""An invented credit: the UTC distance between two boots' starts taken as proven time."""
MUTANT_CREDIT_ANY_BOOT = (("    if alive_boot != previous.boot_id:\n        return entries\n", ""),)
"""A heartbeat credited to the newest start whatever its boot."""
STALE_HEARTBEAT_LINES = "    if alive_mono < previous.start_mono_ns:\n        return entries\n"
CREDIT_STORE_LINE = (
    '    return (*entries[:-1], previous.model_copy(update={"last_alive_mono_ns": alive_mono}))\n'
)
MUTANT_STALE_HEARTBEAT_REFUSED = (
    (
        STALE_HEARTBEAT_LINES,
        (
            "    if alive_mono < previous.start_mono_ns:\n"
            "        raise CrashLogError(\"the heartbeat of the newest start's boot lies before"
            ' that start")\n'
        ),
    ),
)
"""The r4 slice rule back: an earlier run's heartbeat of the newest start's boot is refused."""
MUTANT_STALE_HEARTBEAT_STORED = ((STALE_HEARTBEAT_LINES, ""),)
"""An earlier run's heartbeat stored as it is on the newest start of its boot."""
MUTANT_STALE_HEARTBEAT_CLAMPED = (
    (STALE_HEARTBEAT_LINES, ""),
    (
        CREDIT_STORE_LINE,
        (
            "    credit = max(alive_mono, previous.start_mono_ns)\n"
            "    return (*entries[:-1],"
            ' previous.model_copy(update={"last_alive_mono_ns": credit}))\n'
        ),
    ),
)
"""An earlier run's heartbeat stored raised to the newest start of its boot: a credit of nothing."""
MUTANT_NEWEST_OF_ANOTHER_BOOT_COUNTED = (
    (
        (
            "    if newest.boot_id != boot:\n"
            '        raise CrashLogError("the newest start is not of the current boot")\n'
        ),
        "",
    ),
)
MUTANT_NEWEST_AGED_BY_UTC = (
    (
        AGES_CALL,
        (
            "    ages = _least_ages(entries, newest.start_mono_ns"
            " + now_utc_ns - newest.start_utc_ns)\n"
        ),
    ),
)
"""The r3a rule back: the newest start aged by ``now`` minus its UTC stamp."""
MUTANT_NO_SLEW_MARGIN = (
    ("    return distance_ns * (_PPM - SLEW_PPM) // _PPM\n", "    return distance_ns\n"),
)
"""A monotonic distance taken as real time, though the clock may run fast by the slew."""
MUTANTS = {
    "counts_clean_restarts": MUTANT_COUNTS_CLEAN_RESTARTS,
    "future_as_zero": MUTANT_FUTURE_AS_ZERO,
    "utc_strict_across_boots": MUTANT_UTC_STRICT_ACROSS_BOOTS,
    "ahead_stamps_dropped": MUTANT_AHEAD_STAMPS_DROPPED,
    "utc_ageing": MUTANT_UTC_AGEING,
    "within_boot_aged_by_utc": MUTANT_WITHIN_BOOT_AGED_BY_UTC,
    "older_boot_aged_by_its_stamp": MUTANT_OLDER_BOOT_AGED_BY_ITS_STAMP,
    "older_boot_ahead_counts": MUTANT_OLDER_BOOT_AHEAD_COUNTS,
    "current_boot_utc_age_also_counts": MUTANT_CURRENT_BOOT_UTC_AGE_ALSO_COUNTS,
    "within_boot_utc_unchecked": MUTANT_WITHIN_BOOT_UTC_UNCHECKED,
    "oldest_counted_when_full": MUTANT_OLDEST_COUNTED_WHEN_FULL,
    "truncation_not_recorded": MUTANT_TRUNCATION_NOT_RECORDED,
    "credit_dropped": MUTANT_CREDIT_DROPPED,
    "utc_credit_between_boots": MUTANT_UTC_CREDIT_BETWEEN_BOOTS,
    "credit_any_boot": MUTANT_CREDIT_ANY_BOOT,
    "stale_heartbeat_refused": MUTANT_STALE_HEARTBEAT_REFUSED,
    "stale_heartbeat_stored": MUTANT_STALE_HEARTBEAT_STORED,
    "stale_heartbeat_clamped": MUTANT_STALE_HEARTBEAT_CLAMPED,
    "newest_of_another_boot_counted": MUTANT_NEWEST_OF_ANOTHER_BOOT_COUNTED,
    "newest_aged_by_utc": MUTANT_NEWEST_AGED_BY_UTC,
    "no_slew_margin": MUTANT_NO_SLEW_MARGIN,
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


def entry(
    utc: int, *, boot: str = BOOT_A, mono: int | None = None, clean: bool, alive: int | None = None
) -> CrashEntry:
    return CrashEntry(
        boot_id=boot,
        start_utc_ns=utc,
        start_mono_ns=utc if mono is None else mono,
        clean_stop=clean,
        last_alive_mono_ns=alive,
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
    log = log_of(
        entry(T0, mono=5, clean=True, alive=7), entry(T0 + S, boot=BOOT_B, mono=3, clean=False)
    )
    assert log.to_bytes() == CANONICAL
    assert decode_crash_log(CANONICAL) == log
    assert CRASH_LOG_VERSION == 3
    assert CRASHES_JSON_NAME == "crashes.json"
    assert CRASH_RECORD.name == CRASHES_JSON_NAME
    assert CRASH_RECORD.max_bytes == MAX_CRASH_LOG_BYTES
    assert CRASH_RECORD.temp_pattern.fullmatch(".crashes.json.12.3") is not None
    assert CRASH_RECORD.temp_pattern.fullmatch(".alive.json.12.3") is None
    assert MAX_CRASH_ENTRIES > CRASH_LOOP_LIMIT + 1
    assert SLEW_PPM >= 500
    assert HOUR_NS + S < EDGE_NS < HOUR_NS + 2 * S
    rows = [entry(T0 + index, mono=index, clean=False) for index in range(MAX_CRASH_ENTRIES)]
    full = log_of(*rows, truncated=True)
    assert len(full.to_bytes()) < MAX_CRASH_LOG_BYTES
    assert decode_crash_log(full.to_bytes()) == full
    # the widest log: 64 single-start boots, every number at its bound, every heartbeat stored
    widest = log_of(
        *(
            CrashEntry(
                boot_id=f"123e4567-e89b-12d3-a456-{index:012x}",
                start_utc_ns=MAX_NS,
                start_mono_ns=MAX_NS,
                clean_stop=False,
                last_alive_mono_ns=MAX_NS if index < MAX_CRASH_ENTRIES - 1 else None,
            )
            for index in range(MAX_CRASH_ENTRIES)
        ),
        truncated=True,
    )
    assert len(widest.to_bytes()) < MAX_CRASH_LOG_BYTES
    assert decode_crash_log(widest.to_bytes()) == widest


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
        # the unreleased version 2 and every other version
        CANONICAL.replace(b'"v":3', b'"v":2'),
        CANONICAL.replace(b'"v":3', b'"v":4'),
        CANONICAL.replace(b'"v":3', b'"v":true'),
        CANONICAL.replace(b'"truncated":false', b'"truncated":0'),
        CANONICAL.replace(b'"truncated":false,', b""),
        CANONICAL.replace(b'"clean_stop":true', b'"clean_stop":1'),
        CANONICAL.replace(b'"clean_stop":true,', b""),
        CANONICAL.replace(b'"last_alive_mono_ns":7,', b""),
        CANONICAL.replace(b'"last_alive_mono_ns":null,', b""),
        CANONICAL.replace(b'"last_alive_mono_ns":7', b'"last_alive_mono_ns":true'),
        CANONICAL.replace(b'"last_alive_mono_ns":7', b'"last_alive_mono_ns":-7'),
        # a boot's heartbeat before its last start
        CANONICAL.replace(b'"last_alive_mono_ns":7', b'"last_alive_mono_ns":4'),
        # the newest start carries a heartbeat
        CANONICAL.replace(b'"last_alive_mono_ns":null', b'"last_alive_mono_ns":3'),
        CANONICAL.replace(b"123e4567", b"123E4567", 1),
        CANONICAL.replace(b'"start_mono_ns":5', b'"start_mono_ns":-5'),
        b'{"entries":[],"truncated":false,"v":3}',
        b"[]",
        # one boot: its second start is not after the first in monotonic time
        CANONICAL.replace(b"426614174001", b"426614174000"),
        # one boot: equal UTC stamps
        bytes_of(entry(T0, mono=5, clean=False), entry(T0, mono=6, clean=False)),
        # one boot: a start that is not its boot's last carries a heartbeat
        bytes_of(entry(T0, mono=5, clean=False, alive=7), entry(T0 + 1, mono=6, clean=False)),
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
    too_many = _cause(canonical_bytes({"entries": rows, "truncated": True, "v": CRASH_LOG_VERSION}))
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


def test_only_the_last_start_of_a_boot_a_later_boot_followed_carries_a_heartbeat() -> None:
    credited = log_of(
        entry(T0, mono=5, clean=False),
        entry(T0 + 1, mono=6, clean=False, alive=6),
        entry(T0, boot=BOOT_B, mono=1, clean=False),
    )
    assert [item.last_alive_mono_ns for item in credited.entries] == [None, 6, None]
    with pytest.raises(ValidationError, match="never lies before its last start"):
        entry(T0, mono=5, clean=False, alive=4)
    with pytest.raises(ValidationError, match="newest start carries no heartbeat"):
        log_of(entry(T0, mono=5, clean=False, alive=5))
    with pytest.raises(ValidationError, match="newest start carries no heartbeat"):
        log_of(entry(T0, mono=5, clean=False), entry(T0, boot=BOOT_B, mono=1, clean=False, alive=1))
    with pytest.raises(ValidationError, match="only the last start of a boot"):
        log_of(
            entry(T0, mono=5, clean=False, alive=5),
            entry(T0 + 1, mono=6, clean=False),
            entry(T0, boot=BOOT_B, mono=1, clean=False),
        )


def test_append_start_appends_unclean_and_drops_only_the_oldest_past_the_bound() -> None:
    log = append_start(None, boot_id=BOOT_A, start_utc_ns=T0, start_mono_ns=1, **NO_ALIVE)
    assert log == log_of(entry(T0, mono=1, clean=False))
    for index in range(1, MAX_CRASH_ENTRIES):
        log = append_start(
            log, boot_id=BOOT_A, start_utc_ns=T0 + index, start_mono_ns=1 + index, **NO_ALIVE
        )
    assert len(log.entries) == MAX_CRASH_ENTRIES
    assert not log.truncated
    assert log.entries[0].start_utc_ns == T0
    for index in range(MAX_CRASH_ENTRIES, MAX_CRASH_ENTRIES + 3):
        log = append_start(
            log, boot_id=BOOT_A, start_utc_ns=T0 + index, start_mono_ns=1 + index, **NO_ALIVE
        )
        assert log.truncated
    assert len(log.entries) == MAX_CRASH_ENTRIES
    assert log.entries[0].start_utc_ns == T0 + 3
    assert log.entries[-1].start_utc_ns == T0 + MAX_CRASH_ENTRIES + 2
    with pytest.raises(CrashLogError, match="breaks the log order"):
        append_start(log, boot_id=BOOT_A, start_utc_ns=T0, start_mono_ns=999, **NO_ALIVE)
    with pytest.raises(CrashLogError, match="breaks the log order"):
        append_start(log, boot_id=BOOT_A, start_utc_ns=T0 + 999, start_mono_ns=1, **NO_ALIVE)
    with pytest.raises(ValidationError):
        append_start(log, boot_id="not-a-boot", start_utc_ns=T0 + 999, start_mono_ns=1, **NO_ALIVE)
    with pytest.raises(TypeError, match="native CrashLog"):
        append_start(log.model_dump(), boot_id=BOOT_A, start_utc_ns=1, start_mono_ns=1, **NO_ALIVE)  # type: ignore[arg-type]


def test_a_heartbeat_is_credited_to_the_newest_start_only_when_a_new_boot_starts() -> None:
    first = append_start(
        None,
        boot_id=BOOT_A,
        start_utc_ns=T0,
        start_mono_ns=5 * S,
        alive_boot_id=BOOT_D,
        alive_mono_ns=9 * S,
    )
    assert first == log_of(entry(T0, mono=5 * S, clean=False))
    same_boot = append_start(
        first,
        boot_id=BOOT_A,
        start_utc_ns=T0 + S,
        start_mono_ns=6 * S,
        alive_boot_id=BOOT_A,
        alive_mono_ns=5 * S,
    )
    assert same_boot == log_of(
        entry(T0, mono=5 * S, clean=False), entry(T0 + S, mono=6 * S, clean=False)
    )
    # a heartbeat of the new start's own boot, or of a third boot, proves nothing about A
    for alive_boot in (BOOT_B, BOOT_C):
        other = append_start(
            same_boot,
            boot_id=BOOT_B,
            start_utc_ns=T0,
            start_mono_ns=S,
            alive_boot_id=alive_boot,
            alive_mono_ns=HOUR_NS,
        )
        assert all(item.last_alive_mono_ns is None for item in other.entries), alive_boot
    credited = append_start(
        same_boot,
        boot_id=BOOT_B,
        start_utc_ns=T0,
        start_mono_ns=S,
        alive_boot_id=BOOT_A,
        alive_mono_ns=6 * S,
    )
    assert credited == log_of(
        entry(T0, mono=5 * S, clean=False),
        entry(T0 + S, mono=6 * S, clean=False, alive=6 * S),
        entry(T0, boot=BOOT_B, mono=S, clean=False),
    )
    assert mark_clean_stop(credited, boot_id=BOOT_B).entries[1].last_alive_mono_ns == 6 * S
    rows = [entry(T0 + index, mono=1 + index, clean=False) for index in range(MAX_CRASH_ENTRIES)]
    shifted = append_start(
        log_of(*rows),
        boot_id=BOOT_B,
        start_utc_ns=T0,
        start_mono_ns=1,
        alive_boot_id=BOOT_A,
        alive_mono_ns=HOUR_NS,
    )
    assert shifted.truncated
    assert shifted.entries[0] == rows[1]
    assert shifted.entries[-2] == entry(
        T0 + MAX_CRASH_ENTRIES - 1, mono=MAX_CRASH_ENTRIES, clean=False, alive=HOUR_NS
    )
    assert shifted.entries[-1] == entry(T0, boot=BOOT_B, mono=1, clean=False)


def test_a_heartbeat_comes_as_a_boot_id_and_a_stamp_or_not_at_all() -> None:
    log = log_of(entry(T0, mono=5, clean=False))
    with pytest.raises(ValueError, match="alive_mono_ns"):
        append_start(
            log,
            boot_id=BOOT_B,
            start_utc_ns=T0,
            start_mono_ns=1,
            alive_boot_id=BOOT_A,
            alive_mono_ns=None,
        )
    with pytest.raises(ValueError, match="boot id"):
        append_start(
            log,
            boot_id=BOOT_B,
            start_utc_ns=T0,
            start_mono_ns=1,
            alive_boot_id=None,
            alive_mono_ns=9,
        )
    with pytest.raises(ValueError, match="boot id"):
        append_start(
            log,
            boot_id=BOOT_B,
            start_utc_ns=T0,
            start_mono_ns=1,
            alive_boot_id=BOOT_A.upper(),
            alive_mono_ns=9,
        )
    for bad in (-1, True, MAX_NS + 1, float(9)):
        with pytest.raises(ValueError, match="alive_mono_ns"):
            append_start(
                log,
                boot_id=BOOT_B,
                start_utc_ns=T0,
                start_mono_ns=1,
                alive_boot_id=BOOT_A,
                alive_mono_ns=bad,  # type: ignore[arg-type]
            )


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
            module.CrashEntry(
                boot_id=BOOT_A,
                start_utc_ns=T0,
                start_mono_ns=1,
                clean_stop=True,
                last_alive_mono_ns=None,
            ),
            module.CrashEntry(
                boot_id=BOOT_A,
                start_utc_ns=T0 + S,
                start_mono_ns=2,
                clean_stop=True,
                last_alive_mono_ns=None,
            ),
            module.CrashEntry(
                boot_id=BOOT_B,
                start_utc_ns=T0 + 2 * S,
                start_mono_ns=1,
                clean_stop=False,
                last_alive_mono_ns=None,
            ),
        ),
    )
    count = module.crashes_in_hour(log, boot_id=BOOT_B, now_utc_ns=T0 + 3 * S, now_mono_ns=1 + S)
    assert count == 0, f"clean restarts counted as {count} crashes"


def _control_a_future_stamp_is_refused(module: ModuleType) -> None:
    log = module.CrashLog(
        v=module.CRASH_LOG_VERSION,
        truncated=False,
        entries=(
            module.CrashEntry(
                boot_id=BOOT_A,
                start_utc_ns=T0,
                start_mono_ns=1,
                clean_stop=False,
                last_alive_mono_ns=None,
            ),
        ),
    )
    assert (
        module.crashes_in_hour(
            log, boot_id=BOOT_A, now_utc_ns=T0 - FUTURE_TOLERANCE_NS, now_mono_ns=2
        )
        == 0
    )
    with pytest.raises(module.CrashLogError, match="future tolerance"):
        module.crashes_in_hour(
            log, boot_id=BOOT_A, now_utc_ns=T0 - FUTURE_TOLERANCE_NS - 1, now_mono_ns=2
        )


def _control_clock_ahead_then_corrected(module: ModuleType) -> None:
    """Start N under a clock a year ahead; start N+1 after a reboot with the clock corrected."""
    log = module.append_start(None, boot_id=BOOT_A, start_utc_ns=T0, start_mono_ns=5, **NO_ALIVE)
    log = module.append_start(
        log, boot_id=BOOT_B, start_utc_ns=T0 + YEAR_NS, start_mono_ns=5, **NO_ALIVE
    )
    with pytest.raises(module.CrashLogError, match="future tolerance"):
        module.crashes_in_hour(log, boot_id=BOOT_B, now_utc_ns=T0 + S, now_mono_ns=5 + S)
    log = module.append_start(
        log, boot_id=BOOT_C, start_utc_ns=T0 + 2 * S, start_mono_ns=5, **NO_ALIVE
    )
    log = module.mark_clean_stop(log, boot_id=BOOT_C)
    log = module.append_start(
        log, boot_id=BOOT_C, start_utc_ns=T0 + 3 * S, start_mono_ns=6, **NO_ALIVE
    )
    log = module.append_start(
        log, boot_id=BOOT_D, start_utc_ns=T0 + 4 * S, start_mono_ns=5, **NO_ALIVE
    )
    stamps = [item.start_utc_ns for item in log.entries]
    assert stamps == [T0, T0 + YEAR_NS, T0 + 2 * S, T0 + 3 * S, T0 + 4 * S], stamps
    assert module.decode_crash_log(log.to_bytes()) == log
    # crashes: B (A did not stop cleanly; B's stamp ahead of now proves nothing, B is at least as
    # old as C's first start), C (B did not), D (the second run of C did not); the second start
    # of C follows a clean stop; A is the first start
    count = module.crashes_in_hour(log, boot_id=BOOT_D, now_utc_ns=T0 + 5 * S, now_mono_ns=5 + S)
    assert count == 3, f"counted {count} crashes"


def _control_within_boot_backwards_is_refused(module: ModuleType) -> None:
    log = module.append_start(
        None, boot_id=BOOT_A, start_utc_ns=T0 + YEAR_NS, start_mono_ns=5, **NO_ALIVE
    )
    with pytest.raises(module.CrashLogError, match="breaks the log order"):
        module.append_start(log, boot_id=BOOT_A, start_utc_ns=T0, start_mono_ns=6, **NO_ALIVE)


def _control_slow_clock_stepped_forward_within_a_boot(module: ModuleType) -> None:
    """A dies unclean; B comes up a day behind, crashes 8 times, NTP steps it, then 4 more."""
    log = module.append_start(
        None, boot_id=BOOT_A, start_utc_ns=T0, start_mono_ns=5 * S, **NO_ALIVE
    )
    for k in range(CRASH_LOOP_LIMIT + 2):
        real = T0 + STEP_NS + k * STEP_NS
        log = module.append_start(
            log,
            boot_id=BOOT_B,
            start_utc_ns=real - DAY_NS if k < 8 else real,
            start_mono_ns=2 * STEP_NS + k * STEP_NS,
            **NO_ALIVE,
        )
    # each B start followed an unclean run (A, then the B start before it): 12 crashes, the
    # oldest 115 s old by B's monotonic clock, though eight of them are stamped a day behind
    count = module.crashes_in_hour(
        log, boot_id=BOOT_B, now_utc_ns=T0 + 125 * S, now_mono_ns=135 * S
    )
    assert count == CRASH_LOOP_LIMIT + 2, f"counted {count} crashes"


def _control_slow_clock_corrected_by_a_reboot(module: ModuleType) -> None:
    """B lives its whole run a day behind and crash-loops; C comes up with the clock right."""
    log = module.append_start(
        None, boot_id=BOOT_A, start_utc_ns=T0, start_mono_ns=5 * S, **NO_ALIVE
    )
    for k in range(6):
        real = T0 + STEP_NS + k * STEP_NS
        log = module.append_start(
            log,
            boot_id=BOOT_B,
            start_utc_ns=real - DAY_NS,
            start_mono_ns=2 * STEP_NS + k * STEP_NS,
            **NO_ALIVE,
        )
    for k in range(6):
        real = T0 + 10 * STEP_NS + k * STEP_NS
        log = module.append_start(
            log, boot_id=BOOT_C, start_utc_ns=real, start_mono_ns=15 * S + k * STEP_NS, **NO_ALIVE
        )
    # six B crashes (A, then each B start, did not stop cleanly) and six C crashes (the last B
    # start, then each C start, did not): the B starts are at least as old as C's first start
    # (55 s) plus their monotonic distance from B's last start, 105 s at most
    count = module.crashes_in_hour(log, boot_id=BOOT_C, now_utc_ns=T0 + 155 * S, now_mono_ns=70 * S)
    assert count == CRASH_LOOP_LIMIT + 2, f"counted {count} crashes"


def _control_clock_ahead_crash_loop_then_a_corrected_boot(module: ModuleType) -> None:
    """B crash-loops 11 times a year ahead; days later the human reboots into C, clock right."""
    log = module.append_start(
        None, boot_id=BOOT_A, start_utc_ns=T0, start_mono_ns=5 * S, **NO_ALIVE
    )
    for k in range(CRASH_LOOP_LIMIT + 1):
        real = T0 + STEP_NS + k * STEP_NS
        log = module.append_start(
            log,
            boot_id=BOOT_B,
            start_utc_ns=real + YEAR_NS,
            start_mono_ns=2 * STEP_NS + k * STEP_NS,
            **NO_ALIVE,
        )
    first = T0 + 3 * DAY_NS
    log = module.append_start(
        log, boot_id=BOOT_C, start_utc_ns=first, start_mono_ns=15 * S, **NO_ALIVE
    )
    # no heartbeat proves the days between B and C, so B's loop counts in C's first hour: eleven
    # B crashes (A, then each B start, did not stop cleanly) and C (the last B start did not)
    count = module.crashes_in_hour(
        log, boot_id=BOOT_C, now_utc_ns=first + 5 * S, now_mono_ns=20 * S
    )
    assert count == CRASH_LOOP_LIMIT + 2, f"at the corrected boot counted {count} crashes"
    log = module.mark_clean_stop(log, boot_id=BOOT_C)
    second = first + HOUR_NS + S
    log = module.append_start(
        log, boot_id=BOOT_C, start_utc_ns=second, start_mono_ns=15 * S + HOUR_NS + S, **NO_ALIVE
    )
    # C's first start is now more than an hour old by C's monotonic clock and B's starts are at
    # least as old; C's second start followed a clean stop
    count = module.crashes_in_hour(
        log, boot_id=BOOT_C, now_utc_ns=second + 5 * S, now_mono_ns=20 * S + HOUR_NS + S
    )
    assert count == 0, f"an hour into the corrected boot counted {count} crashes"


def _control_a_backward_step_in_a_boot_never_keeps_an_old_start(module: ModuleType) -> None:
    """The clock steps back 30 minutes inside boot A; its UTC stamps then understate an age."""
    log = module.append_start(
        None, boot_id=BOOT_A, start_utc_ns=T0, start_mono_ns=10 * S, **NO_ALIVE
    )
    log = module.append_start(
        log, boot_id=BOOT_A, start_utc_ns=T0 + S, start_mono_ns=11 * S, **NO_ALIVE
    )
    third = T0 + S + 40 * MINUTE_NS
    log = module.append_start(
        log, boot_id=BOOT_A, start_utc_ns=third, start_mono_ns=11 * S + 70 * MINUTE_NS, **NO_ALIVE
    )
    # the second start is a crash 70 minutes and 1 s old by A's monotonic clock, though its UTC
    # stamp is only 40 minutes and 1 s before now; the third start is a crash 1 s old
    count = module.crashes_in_hour(
        log, boot_id=BOOT_A, now_utc_ns=third + S, now_mono_ns=12 * S + 70 * MINUTE_NS
    )
    assert count == 1, f"counted {count} crashes"


def _control_truncation_decides_the_oldest_start(module: ModuleType) -> None:
    logs: list[CrashLog] = []
    log: CrashLog | None = None
    for index in range(MAX_CRASH_ENTRIES + 1):
        started = module.append_start(
            log, boot_id=BOOT_A, start_utc_ns=T0 + index * S, start_mono_ns=1 + index, **NO_ALIVE
        )
        stopped: CrashLog = module.mark_clean_stop(started, boot_id=BOOT_A)
        logs.append(stopped)
        log = stopped
    full, truncated = logs[-2], logs[-1]
    assert len(full.entries) == len(truncated.entries) == MAX_CRASH_ENTRIES
    now = T0 + MAX_CRASH_ENTRIES * S
    now_mono = 1 + MAX_CRASH_ENTRIES
    count = module.crashes_in_hour(full, boot_id=BOOT_A, now_utc_ns=now, now_mono_ns=now_mono)
    assert count == 0, f"a full log never truncated counted {count} crashes"
    count = module.crashes_in_hour(truncated, boot_id=BOOT_A, now_utc_ns=now, now_mono_ns=now_mono)
    assert count == 1, f"a truncated log counted {count} crashes"
    assert (full.truncated, truncated.truncated) == (False, True)


def _month_boots(module: ModuleType, *, heartbeats: bool) -> Any:
    """Twelve boots of one start each, a month of run and a minute of outage apart, all unclean.

    With ``heartbeats`` each start after the first passes the last heartbeat of the boot before
    it, written a month after that boot's start.
    """
    log: Any = None
    for index, boot in enumerate(BOOTS):
        proven = heartbeats and index > 0
        log = module.append_start(
            log,
            boot_id=boot,
            start_utc_ns=T0 + index * (MONTH_NS + MINUTE_NS),
            start_mono_ns=BOOT_MONO_NS,
            alive_boot_id=BOOTS[index - 1] if proven else None,
            alive_mono_ns=BOOT_MONO_NS + MONTH_NS if proven else None,
        )
    return log


def _count_at_the_twelfth_start(module: ModuleType, log: Any) -> Any:
    newest = log.entries[-1]
    return module.crashes_in_hour(
        log, boot_id=BOOTS[-1], now_utc_ns=newest.start_utc_ns + S, now_mono_ns=BOOT_MONO_NS + S
    )


def _control_month_apart_boots_proven_by_heartbeats(module: ModuleType) -> None:
    log = _month_boots(module, heartbeats=True)
    alive = [item.last_alive_mono_ns for item in log.entries]
    assert alive == [BOOT_MONO_NS + MONTH_NS] * (len(BOOTS) - 1) + [None], alive
    # each older boot ran a month after its start: only the twelfth start is in the hour, a crash
    # since the eleventh boot did not stop cleanly
    count = _count_at_the_twelfth_start(module, log)
    assert count == 1, f"counted {count} crashes"


def _control_month_apart_boots_without_heartbeats(module: ModuleType) -> None:
    log = _month_boots(module, heartbeats=False)
    assert all(item.last_alive_mono_ns is None for item in log.entries)
    # nothing proves any run after its start, so every start is at most as old as the twelfth:
    # the documented price, eleven crashes (each start after the first followed an unclean run)
    count = _count_at_the_twelfth_start(module, log)
    assert count == len(BOOTS) - 1, f"counted {count} crashes"


def _control_a_heartbeat_of_another_boot_is_not_credited(module: ModuleType) -> None:
    """A crash-loops six times; C starts with a heartbeat of B, a boot that recorded no start."""
    log: Any = None
    for k in range(6):
        log = module.append_start(
            log,
            boot_id=BOOT_A,
            start_utc_ns=T0 + k * STEP_NS,
            start_mono_ns=STEP_NS + k * STEP_NS,
            **NO_ALIVE,
        )
    first = T0 + 3 * DAY_NS
    log = module.append_start(
        log,
        boot_id=BOOT_C,
        start_utc_ns=first,
        start_mono_ns=15 * S,
        alive_boot_id=BOOT_B,
        alive_mono_ns=6 * STEP_NS + MONTH_NS,
    )
    # B's heartbeat proves nothing about A: A's five crashes and C (A's last run was unclean)
    count = module.crashes_in_hour(log, boot_id=BOOT_C, now_utc_ns=first + S, now_mono_ns=16 * S)
    assert count == 6, f"counted {count} crashes"
    assert all(item.last_alive_mono_ns is None for item in log.entries)


def _control_the_count_is_only_for_the_current_boot(module: ModuleType) -> None:
    log = module.append_start(
        None, boot_id=BOOT_A, start_utc_ns=T0, start_mono_ns=5 * S, **NO_ALIVE
    )
    assert module.crashes_in_hour(log, boot_id=BOOT_A, now_utc_ns=T0 + S, now_mono_ns=6 * S) == 0
    with pytest.raises(module.CrashLogError, match="not of the current boot"):
        module.crashes_in_hour(log, boot_id=BOOT_B, now_utc_ns=T0 + S, now_mono_ns=6 * S)


def _control_a_forward_step_after_the_newest_start(module: ModuleType) -> None:
    """A dies unclean; B comes up a day behind, records its start, then NTP steps the clock."""
    log = module.append_start(
        None, boot_id=BOOT_A, start_utc_ns=T0, start_mono_ns=5 * S, **NO_ALIVE
    )
    log = module.append_start(
        log, boot_id=BOOT_B, start_utc_ns=T0 + STEP_NS - DAY_NS, start_mono_ns=5 * S, **NO_ALIVE
    )
    # B is a crash 10 s old by B's monotonic clock, though now is a day and 10 s past its stamp
    count = module.crashes_in_hour(
        log, boot_id=BOOT_B, now_utc_ns=T0 + 2 * STEP_NS, now_mono_ns=5 * S + STEP_NS
    )
    assert count == 1, f"counted {count} crashes"


def _control_a_crash_an_hour_back_by_a_fast_clock(module: ModuleType) -> None:
    """A start HOUR_NS + 1 s back by a monotonic clock that may run SLEW_PPM fast."""
    log = module.append_start(
        None, boot_id=BOOT_A, start_utc_ns=T0, start_mono_ns=5 * S, **NO_ALIVE
    )
    log = module.append_start(
        log, boot_id=BOOT_A, start_utc_ns=T0 + STEP_NS, start_mono_ns=STEP_NS, **NO_ALIVE
    )
    log = module.append_start(
        log,
        boot_id=BOOT_A,
        start_utc_ns=T0 + STEP_NS + HOUR_NS,
        start_mono_ns=STEP_NS + HOUR_NS,
        **NO_ALIVE,
    )
    # the second start is a crash HOUR_NS + 1 s back, within the hour once scaled down by the slew
    # (1.8 s per hour); the third start is a crash 1 s old; the first start is no crash
    count = module.crashes_in_hour(
        log,
        boot_id=BOOT_A,
        now_utc_ns=T0 + STEP_NS + HOUR_NS + S,
        now_mono_ns=STEP_NS + HOUR_NS + S,
    )
    assert count == 2, f"counted {count} crashes"


STALE_ALIVE_MONO_NS = STEP_NS + STEP_NS // 2
"""The last heartbeat of A's first run, which starts at STEP_NS; every later run of A dies first."""


def _control_an_earlier_run_s_heartbeat_in_a_crash_loop_of_one_boot(module: ModuleType) -> None:
    """A's first run heartbeats until 15 s and dies; three more runs die before their first one.

    ``alive.json`` keeps (A, 15 s), so from the third start on it lies before the newest start.
    """
    log: Any = None
    for k in range(4):
        log = module.append_start(
            log,
            boot_id=BOOT_A,
            start_utc_ns=T0 + k * STEP_NS,
            start_mono_ns=STEP_NS + k * STEP_NS,
            alive_boot_id=None if k == 0 else BOOT_A,
            alive_mono_ns=None if k == 0 else STALE_ALIVE_MONO_NS,
        )
    starts = [item.start_mono_ns for item in log.entries]
    assert starts == [STEP_NS * (k + 1) for k in range(4)], starts
    stored = [item.last_alive_mono_ns for item in log.entries]
    assert stored == [None] * 4, f"stored a credit {stored}"
    # every start after the first followed an unclean run of A, all within the hour
    count = module.crashes_in_hour(
        log, boot_id=BOOT_A, now_utc_ns=T0 + 3 * STEP_NS + S, now_mono_ns=4 * STEP_NS + S
    )
    assert count == 3, f"counted {count} crashes"


def _control_an_earlier_run_s_heartbeat_after_a_power_cut(module: ModuleType) -> None:
    """A's first run heartbeats until 15 s and dies; its second records its start at 20 s and the
    power fails before its first heartbeat. B's first start reads (A, 15 s) from ``alive.json``.
    """
    log = module.append_start(
        None, boot_id=BOOT_A, start_utc_ns=T0, start_mono_ns=STEP_NS, **NO_ALIVE
    )
    log = module.append_start(
        log,
        boot_id=BOOT_A,
        start_utc_ns=T0 + STEP_NS,
        start_mono_ns=2 * STEP_NS,
        alive_boot_id=BOOT_A,
        alive_mono_ns=STALE_ALIVE_MONO_NS,
    )
    first = T0 + DAY_NS
    log = module.append_start(
        log,
        boot_id=BOOT_B,
        start_utc_ns=first,
        start_mono_ns=BOOT_MONO_NS,
        alive_boot_id=BOOT_A,
        alive_mono_ns=STALE_ALIVE_MONO_NS,
    )
    boots = [item.boot_id for item in log.entries]
    assert boots == [BOOT_A, BOOT_A, BOOT_B], boots
    stored = [item.last_alive_mono_ns for item in log.entries]
    assert stored == [None] * 3, f"stored a credit {stored}"
    # A's second start (A's first run was unclean) and B's start (so was A's second); nothing
    # proves A ran past its second start, so that start is at most as old as B's
    count = module.crashes_in_hour(
        log, boot_id=BOOT_B, now_utc_ns=first + S, now_mono_ns=BOOT_MONO_NS + S
    )
    assert count == 2, f"counted {count} crashes"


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


def test_mutant_dropping_starts_stamped_ahead_turns_the_clock_ahead_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("ahead_stamps_dropped")
    with pytest.raises(AssertionError, match="counted 2 crashes"):
        _control_clock_ahead_then_corrected(module)


def test_a_slow_clock_stepped_forward_within_a_boot_never_lowers_the_count() -> None:
    _control_slow_clock_stepped_forward_within_a_boot(crash_log)


def test_mutant_ageing_one_boot_by_utc_turns_the_slow_clock_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("within_boot_aged_by_utc")
    with pytest.raises(AssertionError, match="counted 4 crashes"):
        _control_slow_clock_stepped_forward_within_a_boot(module)


def test_mutant_ageing_every_start_by_its_utc_stamp_turns_the_slow_clock_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("utc_ageing")
    with pytest.raises(AssertionError, match="counted 4 crashes"):
        _control_slow_clock_stepped_forward_within_a_boot(module)


def test_a_slow_clock_corrected_by_a_reboot_never_lowers_the_count() -> None:
    _control_slow_clock_corrected_by_a_reboot(crash_log)


def test_mutant_ageing_an_older_boot_by_its_own_stamp_turns_the_reboot_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("older_boot_aged_by_its_stamp")
    with pytest.raises(AssertionError, match="counted 6 crashes"):
        _control_slow_clock_corrected_by_a_reboot(module)


def test_mutant_utc_ageing_turns_the_reboot_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("utc_ageing")
    with pytest.raises(AssertionError, match="counted 6 crashes"):
        _control_slow_clock_corrected_by_a_reboot(module)


def test_a_crash_loop_under_a_clock_ahead_leaves_the_count_an_hour_into_the_next_boot() -> None:
    _control_clock_ahead_crash_loop_then_a_corrected_boot(crash_log)


def test_mutant_keeping_an_older_boot_ahead_in_the_hour_turns_the_lockout_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("older_boot_ahead_counts")
    with pytest.raises(AssertionError, match="an hour into the corrected boot counted 11 crashes"):
        _control_clock_ahead_crash_loop_then_a_corrected_boot(module)


def test_mutant_utc_ageing_turns_the_lockout_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("utc_ageing")
    with pytest.raises(AssertionError, match="an hour into the corrected boot counted 11 crashes"):
        _control_clock_ahead_crash_loop_then_a_corrected_boot(module)


def test_mutant_dropping_starts_stamped_ahead_turns_the_lockout_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("ahead_stamps_dropped")
    with pytest.raises(AssertionError, match="at the corrected boot counted 1 crashes"):
        _control_clock_ahead_crash_loop_then_a_corrected_boot(module)


def test_a_backward_step_in_a_boot_never_keeps_a_start_its_monotonic_age_proves_old() -> None:
    _control_a_backward_step_in_a_boot_never_keeps_an_old_start(crash_log)


def test_mutant_also_counting_a_current_boot_utc_age_turns_the_backward_step_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("current_boot_utc_age_also_counts")
    with pytest.raises(AssertionError, match="counted 2 crashes"):
        _control_a_backward_step_in_a_boot_never_keeps_an_old_start(module)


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


def test_boots_a_month_apart_proven_by_heartbeats_count_only_the_newest_crash() -> None:
    _control_month_apart_boots_proven_by_heartbeats(crash_log)


def test_mutant_dropping_the_heartbeat_credit_turns_the_month_apart_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("credit_dropped")
    with pytest.raises(AssertionError, match="counted 11 crashes"):
        _control_month_apart_boots_proven_by_heartbeats(module)


def test_boots_a_month_apart_without_heartbeats_keep_the_documented_conservative_count() -> None:
    _control_month_apart_boots_without_heartbeats(crash_log)


def test_mutant_crediting_the_utc_distance_between_boots_turns_the_no_heartbeat_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("utc_credit_between_boots")
    with pytest.raises(AssertionError, match="counted 1 crashes"):
        _control_month_apart_boots_without_heartbeats(module)


def test_a_heartbeat_of_another_boot_is_never_credited() -> None:
    _control_a_heartbeat_of_another_boot_is_not_credited(crash_log)


def test_mutant_crediting_a_heartbeat_of_any_boot_turns_its_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("credit_any_boot")
    with pytest.raises(AssertionError, match="counted 1 crashes"):
        _control_a_heartbeat_of_another_boot_is_not_credited(module)


def test_a_count_whose_newest_start_is_of_another_boot_is_refused() -> None:
    _control_the_count_is_only_for_the_current_boot(crash_log)


def test_mutant_counting_a_newest_start_of_another_boot_turns_its_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("newest_of_another_boot_counted")
    with pytest.raises(pytest.fail.Exception, match="DID NOT RAISE"):
        _control_the_count_is_only_for_the_current_boot(module)


def test_a_forward_step_after_the_newest_start_never_lowers_the_count() -> None:
    _control_a_forward_step_after_the_newest_start(crash_log)


def test_mutant_ageing_the_newest_start_by_utc_turns_the_forward_step_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("newest_aged_by_utc")
    with pytest.raises(AssertionError, match="counted 0 crashes"):
        _control_a_forward_step_after_the_newest_start(module)


def test_a_crash_an_hour_back_by_a_fast_monotonic_clock_still_counts() -> None:
    _control_a_crash_an_hour_back_by_a_fast_clock(crash_log)


def test_mutant_without_the_slew_margin_turns_the_fast_clock_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("no_slew_margin")
    with pytest.raises(AssertionError, match="counted 1 crashes"):
        _control_a_crash_an_hour_back_by_a_fast_clock(module)


def test_an_earlier_run_s_heartbeat_never_stops_a_crash_loop_of_one_boot_being_recorded() -> None:
    _control_an_earlier_run_s_heartbeat_in_a_crash_loop_of_one_boot(crash_log)


def test_mutant_refusing_an_earlier_run_s_heartbeat_turns_the_one_boot_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("stale_heartbeat_refused")
    with pytest.raises(module.CrashLogError, match="lies before that start"):
        _control_an_earlier_run_s_heartbeat_in_a_crash_loop_of_one_boot(module)


def test_the_first_start_after_a_power_cut_before_a_heartbeat_is_recorded_uncredited() -> None:
    _control_an_earlier_run_s_heartbeat_after_a_power_cut(crash_log)


def test_mutant_refusing_an_earlier_run_s_heartbeat_turns_the_power_cut_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("stale_heartbeat_refused")
    with pytest.raises(module.CrashLogError, match="lies before that start"):
        _control_an_earlier_run_s_heartbeat_after_a_power_cut(module)


def test_mutant_storing_an_earlier_run_s_heartbeat_turns_the_power_cut_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("stale_heartbeat_stored")
    with pytest.raises(module.CrashLogError, match="breaks the log order"):
        _control_an_earlier_run_s_heartbeat_after_a_power_cut(module)


def test_mutant_clamping_an_earlier_run_s_heartbeat_turns_the_power_cut_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("stale_heartbeat_clamped")
    with pytest.raises(AssertionError, match="stored a credit"):
        _control_an_earlier_run_s_heartbeat_after_a_power_cut(module)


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
        entry(now - EDGE_NS - 2, clean=False),  # the first start ever: no predecessor
        entry(now - EDGE_NS - 1, clean=False),  # a crash, but outside the hour
        entry(now - EDGE_NS, clean=True),  # a crash exactly at the hour boundary
        entry(now - 10, clean=False),  # clean predecessor: not a crash
        entry(now, clean=False),  # a crash
    )
    assert crashes_in_hour(log, boot_id=BOOT_A, now_utc_ns=now, now_mono_ns=now) == 2
    assert crashes_in_hour(log, boot_id=BOOT_A, now_utc_ns=now + 1, now_mono_ns=now + 1) == 1
    single = log_of(entry(now, clean=False))
    assert crashes_in_hour(single, boot_id=BOOT_A, now_utc_ns=now, now_mono_ns=now) == 0
    with pytest.raises(CrashLogError, match="not recorded"):
        crashes_in_hour(None, boot_id=BOOT_A, now_utc_ns=now, now_mono_ns=now)
    with pytest.raises(CrashLogError, match="before the newest start"):
        crashes_in_hour(log, boot_id=BOOT_A, now_utc_ns=now, now_mono_ns=now - 1)
    for bad in (-1, True, float(now)):
        with pytest.raises(ValueError, match="now_utc_ns"):
            crashes_in_hour(log, boot_id=BOOT_A, now_utc_ns=bad, now_mono_ns=now)  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="now_mono_ns"):
            crashes_in_hour(log, boot_id=BOOT_A, now_utc_ns=now, now_mono_ns=bad)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="boot id"):
        crashes_in_hour(log, boot_id=BOOT_A.upper(), now_utc_ns=now, now_mono_ns=now)
    with pytest.raises(TypeError, match="native CrashLog"):
        crashes_in_hour(log.model_dump(), boot_id=BOOT_A, now_utc_ns=now, now_mono_ns=now)  # type: ignore[arg-type]


def test_only_the_current_boot_is_held_to_the_future_tolerance() -> None:
    ahead = entry(T0 + YEAR_NS, clean=False)
    log = log_of(ahead, entry(T0, boot=BOOT_B, mono=1, clean=False))
    assert crashes_in_hour(log, boot_id=BOOT_B, now_utc_ns=T0, now_mono_ns=1) == 1
    late = T0 + YEAR_NS + HOUR_NS + 1
    assert crashes_in_hour(log, boot_id=BOOT_B, now_utc_ns=late, now_mono_ns=2 + EDGE_NS) == 0
    with pytest.raises(CrashLogError, match="future tolerance"):
        crashes_in_hour(log_of(ahead), boot_id=BOOT_A, now_utc_ns=T0, now_mono_ns=T0 + YEAR_NS)
    with pytest.raises(CrashLogError, match="future tolerance"):
        crashes_in_hour(log, boot_id=BOOT_B, now_utc_ns=T0 - FUTURE_TOLERANCE_NS - 1, now_mono_ns=1)


def test_more_than_the_limit_of_crashes_in_one_hour_blocks_resume_as_engine_fault() -> None:
    log = append_start(None, boot_id=BOOT_A, start_utc_ns=T0, start_mono_ns=1, **NO_ALIVE)
    for index in range(1, CRASH_LOOP_LIMIT + 2):
        log = append_start(
            log, boot_id=BOOT_A, start_utc_ns=T0 + index * S, start_mono_ns=1 + index, **NO_ALIVE
        )
    now = T0 + (CRASH_LOOP_LIMIT + 1) * S
    now_mono = 1 + (CRASH_LOOP_LIMIT + 1)
    assert crashes_in_hour(log, boot_id=BOOT_A, now_utc_ns=now, now_mono_ns=now_mono) == (
        CRASH_LOOP_LIMIT + 1
    )
    shorter = log_of(*log.entries[:-1])
    assert crashes_in_hour(shorter, boot_id=BOOT_A, now_utc_ns=now, now_mono_ns=now_mono) == (
        CRASH_LOOP_LIMIT
    )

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

    looping = evaluate_resume(
        facts(crashes_in_hour(log, boot_id=BOOT_A, now_utc_ns=now, now_mono_ns=now_mono))
    )
    assert not looping.allowed
    assert looping.reasons == (ResumeBlock.CRASH_LOOP, ResumeBlock.HUMAN_TRIP)
    assert looping.human_trips == (HumanResumeKind.ENGINE_FAULT,)
    assert evaluate_resume(
        facts(crashes_in_hour(shorter, boot_id=BOOT_A, now_utc_ns=now, now_mono_ns=now_mono))
    ).allowed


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
    first = recorder.record_start(boot_id=BOOT_A, start_utc_ns=T0, start_mono_ns=1, **NO_ALIVE)
    assert read_crash_log(directory, owner_uid=owner) == first
    stopped = recorder.record_clean_stop(boot_id=BOOT_A)
    assert read_crash_log(directory, owner_uid=owner) == stopped
    second = recorder.record_start(
        boot_id=BOOT_B, start_utc_ns=T0 + S, start_mono_ns=1, alive_boot_id=BOOT_A, alive_mono_ns=9
    )
    assert second == log_of(
        entry(T0, mono=1, clean=True, alive=9), entry(T0 + S, boot=BOOT_B, mono=1, clean=False)
    )
    with pytest.raises(CrashLogError, match="another boot"):
        recorder.record_clean_stop(boot_id=BOOT_A)
    with pytest.raises(CrashLogError, match="breaks the log order"):
        recorder.record_start(boot_id=BOOT_B, start_utc_ns=T0, start_mono_ns=2, **NO_ALIVE)
    with pytest.raises(CrashLogError, match="breaks the log order"):
        recorder.record_start(boot_id=BOOT_A, start_utc_ns=T0 + 2 * S, start_mono_ns=2, **NO_ALIVE)
    assert read_crash_log(directory, owner_uid=owner) == second
    # B's run ended before its first heartbeat: alive.json still holds an older stamp of B
    third = recorder.record_start(
        boot_id=BOOT_C,
        start_utc_ns=T0 + 2 * S,
        start_mono_ns=1,
        alive_boot_id=BOOT_B,
        alive_mono_ns=0,
    )
    assert third == log_of(*second.entries, entry(T0 + 2 * S, boot=BOOT_C, mono=1, clean=False))
    assert read_crash_log(directory, owner_uid=owner) == third
    assert (directory / CRASHES_JSON_NAME).read_bytes() == third.to_bytes()
    assert names(directory) == [CRASHES_JSON_NAME]
    recorder.close()


@linux_only
def test_a_start_under_a_clock_that_ran_ahead_is_stored_and_later_boots_go_on(
    tmp_path: Path,
) -> None:
    directory = _data(tmp_path)
    recorder = CrashLogRecorder(directory)
    recorder.record_start(boot_id=BOOT_A, start_utc_ns=T0 + YEAR_NS, start_mono_ns=5, **NO_ALIVE)
    with pytest.raises(CrashLogError, match="breaks the log order"):
        recorder.record_start(boot_id=BOOT_A, start_utc_ns=T0, start_mono_ns=6, **NO_ALIVE)
    recorder.record_start(boot_id=BOOT_B, start_utc_ns=T0, start_mono_ns=5, **NO_ALIVE)
    recorder.record_clean_stop(boot_id=BOOT_B)
    log = recorder.record_start(boot_id=BOOT_B, start_utc_ns=T0 + S, start_mono_ns=6, **NO_ALIVE)
    recorder.close()
    assert [item.start_utc_ns for item in log.entries] == [T0 + YEAR_NS, T0, T0 + S]
    assert read_crash_log(directory, owner_uid=os.geteuid()) == log
    assert crashes_in_hour(log, boot_id=BOOT_B, now_utc_ns=T0 + 2 * S, now_mono_ns=7) == 1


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
    log = recorder.record_start(boot_id=BOOT_A, start_utc_ns=T0, start_mono_ns=1, **NO_ALIVE)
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
        recorder.record_start(
            boot_id=BOOT_A, start_utc_ns=T0 + HOUR_NS, start_mono_ns=1, **NO_ALIVE
        )
    assert record.read_bytes() == CANONICAL + b"\n"
    record.write_bytes(CANONICAL.replace(b'"v":3', b'"v":2'))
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
    assert log.truncated
    assert all(not item.clean_stop for item in log.entries)
