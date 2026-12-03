"""FN15 /proc sweep: synthetic canaries in fake proc roots and in real children's /proc files.

Every canary is the synthetic text of tests/security/test_secret_sinks.py; no real secret. Fake
proc roots under tmp_path drive the parser, the byte and row caps and every error branch; a real
child started through run_bounded (own session, killed with its session at the bound) sweeps its
own /proc/<pid>/cmdline and environ and prints only indexes and labels. A second real child runs
the product guard (``process_guard.guard_process``) and waits on a bounded signal while this
test process sweeps it: its environ is PERMISSION, never absent, and its cmdline is swept. Each
check has a mutant that turns it RED (the environ not read, the NUL split skipped, an entry's cut
marked before its rows, a listing that swept nothing left clean, an empty pid list accepted, the
child left unguarded). Linux only.
"""

import ast
import contextlib
import dataclasses
import errno
import json
import os
import re
import signal
import sys
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path
from typing import Any, cast

import pytest

from tests.conftest import PROJECT_ROOT
from tests.security.test_secret_sinks import CANARIES
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.scaffold.test_hypothesis import run_bounded
from trader.obs import byte_sweep, proc_sweep
from trader.obs.byte_sweep import CanaryForm, CanaryNeedles, SweepEncoding, sweep_bytes
from trader.obs.proc_sweep import (
    PID_MAX_LIMIT,
    ProcCanaryFinding,
    ProcError,
    ProcErrorReason,
    ProcFile,
    ProcShapeFinding,
    ProcSweepResult,
    sweep_processes,
)
from trader.obs.sink_scanner import SecretKind, scan_text

TEXTS = tuple(text for _, text in CANARIES)
KINDS = tuple(kind for kind, _ in CANARIES)
NEEDLES = CanaryNeedles(TEXTS)
CMDLINE = ProcFile.CMDLINE
ENVIRON = ProcFile.ENVIRON
R = ProcErrorReason
TVK1 = KINDS.index(SecretKind.TVK1)
JWT = KINDS.index(SecretKind.JWT)
_SRC = str(PROJECT_ROOT / "src")
_SOURCE = PROJECT_ROOT / "src" / "trader" / "obs" / "proc_sweep.py"
_CHILD_TIMEOUT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
_SPEC = "spec.json"
_MIN_FRAGMENT = 20


def _encoded(index: int) -> bytes:
    return TEXTS[index].encode("utf-8")


def _fragments(text: str) -> tuple[str, ...]:
    """The canary and each of its long unbroken pieces (a PEM body line, an encoded run)."""
    pieces = re.split(r"\\n|\s+", text)
    long_pieces = [
        piece for piece in pieces if len(piece) >= _MIN_FRAGMENT and not piece.startswith("-----")
    ]
    return (text, *long_pieces)


def _root(tmp_path: Path, name: str = "proc") -> Path:
    root = tmp_path / name
    root.mkdir()
    return root


def _process(root: Path, pid: int, *, cmdline: bytes | None, environ: bytes | None) -> Path:
    """One fake /proc/<pid> directory; a file given as None is left absent."""
    directory = root / str(pid)
    directory.mkdir()
    if cmdline is not None:
        (directory / "cmdline").write_bytes(cmdline)
    if environ is not None:
        (directory / "environ").write_bytes(environ)
    return directory


def _canaries_at(result: ProcSweepResult, pid: int, file: ProcFile, entry: int) -> set[int]:
    place = (pid, file, entry)
    return {row.canary for row in result.findings if (row.pid, row.file, row.entry) == place}


def _kinds_at(result: ProcSweepResult, pid: int, file: ProcFile, entry: int) -> set[SecretKind]:
    place = (pid, file, entry)
    return {row.kind for row in result.shapes if (row.pid, row.file, row.entry) == place}


def _assert_found(
    result: ProcSweepResult, pid: int, file: ProcFile, entry: int, canary: int
) -> None:
    """A finding for canary index ``canary`` in that entry, and the canary's kind there."""
    assert canary in _canaries_at(result, pid, file, entry), f"canary {canary}: {file}[{entry}]"
    assert KINDS[canary] in _kinds_at(result, pid, file, entry), f"kind {canary}: {file}[{entry}]"


# --- fake proc roots: parsing ---------------------------------------------------------------


def test_each_entry_is_swept_with_its_own_index_in_both_files(tmp_path: Path) -> None:
    root = _root(tmp_path)
    _process(
        root,
        4242,
        cmdline=b"python3\0\0-m\0" + _encoded(TVK1) + b"\0--flag\0",
        environ=b"LANG=C.UTF-8\0HOME=/home/user\0VALUE=" + _encoded(JWT) + b"\0",
    )
    result = sweep_processes(NEEDLES, [4242], proc_root=root)
    # The empty argument is entry 1, so the canary is entry 3 of cmdline.
    _assert_found(result, 4242, CMDLINE, 3, TVK1)
    _assert_found(result, 4242, ENVIRON, 2, JWT)
    assert {(row.file, row.entry) for row in result.findings} == {(CMDLINE, 3), (ENVIRON, 2)}
    assert {(row.file, row.entry) for row in result.shapes} == {(CMDLINE, 3), (ENVIRON, 2)}
    first = next(row for row in result.findings if row.canary == TVK1)
    assert (CanaryForm.VALUE, SweepEncoding.UTF8) in first.labels
    assert result.errors == ()
    assert result.swept == (4242,)
    assert not result.truncated
    assert not result.clean


def test_a_rewritten_cmdline_without_a_final_nul_is_its_last_entry(tmp_path: Path) -> None:
    """A program that rewrote its title (setproctitle) may leave no final NUL: not an error."""
    root = _root(tmp_path)
    _process(root, 77, cmdline=b"worker: " + _encoded(TVK1), environ=b"A=1\0")
    result = sweep_processes(NEEDLES, [77], proc_root=root)
    _assert_found(result, 77, CMDLINE, 0, TVK1)
    assert result.errors == ()
    assert result.swept == (77,)


def test_an_environ_without_a_final_nul_is_malformed_and_still_swept(tmp_path: Path) -> None:
    root = _root(tmp_path)
    _process(root, 78, cmdline=b"prog\0", environ=b"A=1\0B=" + _encoded(JWT))
    result = sweep_processes(NEEDLES, [78], proc_root=root)
    assert result.errors == (ProcError(78, ENVIRON, R.MALFORMED),)
    _assert_found(result, 78, ENVIRON, 1, JWT)
    assert result.swept == ()
    assert not result.clean


def test_empty_files_have_no_entry_and_are_clean(tmp_path: Path) -> None:
    """A kernel thread or a zombie serves both files empty."""
    root = _root(tmp_path)
    _process(root, 2, cmdline=b"", environ=b"")
    result = sweep_processes(NEEDLES, [2], proc_root=root)
    assert result == ProcSweepResult((), (), (), (2,), truncated=False)
    assert result.clean


def test_a_file_over_the_byte_cap_is_too_large_and_only_its_head_is_swept(tmp_path: Path) -> None:
    root = _root(tmp_path)
    cap = 256
    cmdline = _encoded(TVK1) + b"\0" + b"." * cap + b"\0" + _encoded(JWT) + b"\0"
    environ = b"A=" + b"." * (cap - 3) + b"\0"
    assert len(environ) == cap
    _process(root, 5, cmdline=cmdline, environ=environ)
    whole = sweep_processes(NEEDLES, [5], proc_root=root)
    _assert_found(whole, 5, CMDLINE, 2, JWT)
    assert whole.errors == ()
    capped = sweep_processes(NEEDLES, [5], proc_root=root, max_file_bytes=cap)
    # An environ of exactly the cap is whole; the longer cmdline is cut after the cap.
    assert capped.errors == (ProcError(5, CMDLINE, R.TOO_LARGE),)
    _assert_found(capped, 5, CMDLINE, 0, TVK1)
    assert JWT not in {row.canary for row in capped.findings}
    assert capped.swept == ()
    assert not capped.clean
    (root / "5" / "environ").write_bytes(environ + b".")
    longer = sweep_processes(NEEDLES, [5], proc_root=root, max_file_bytes=cap)
    assert ProcError(5, ENVIRON, R.TOO_LARGE) in longer.errors


# --- fake proc roots: the listing -----------------------------------------------------------


def test_the_listing_sweeps_every_pid_name_and_nothing_else(tmp_path: Path) -> None:
    root = _root(tmp_path)
    for pid in (7, 31, 4096):
        _process(root, pid, cmdline=b"p\0", environ=b"A=1\0")
    (root / "sys").mkdir()
    (root / "1a").mkdir()
    (root / "uptime").write_bytes(b"1.00 2.00\n")
    (root / "self").symlink_to(root / "7", target_is_directory=True)
    result = sweep_processes(NEEDLES, proc_root=root)
    assert result.swept == (7, 31, 4096)
    assert result.errors == ()
    assert result.clean


def test_an_all_digit_name_that_is_no_pid_is_malformed(tmp_path: Path) -> None:
    root = _root(tmp_path)
    _process(root, 9, cmdline=b"p\0", environ=b"A=1\0")
    for name in ("0", "007", str(PID_MAX_LIMIT)):
        (root / name).mkdir()
    result = sweep_processes(NEEDLES, proc_root=root)
    assert result.errors == (ProcError(None, None, R.MALFORMED),) * 3
    assert result.swept == (9,)
    assert not result.clean


def test_a_listing_over_max_pids_is_too_large(tmp_path: Path) -> None:
    root = _root(tmp_path)
    for pid in (11, 12, 13):
        _process(root, pid, cmdline=b"p\0", environ=b"A=1\0")
    result = sweep_processes(NEEDLES, proc_root=root, max_pids=2)
    assert result.errors == (ProcError(None, None, R.TOO_LARGE),)
    assert len(result.swept) == 2
    assert set(result.swept) < {11, 12, 13}
    assert not result.clean


@pytest.mark.parametrize("shape", ["missing", "file", "empty"])
def test_a_root_that_is_no_proc_root_is_malformed_never_clean(shape: str, tmp_path: Path) -> None:
    root = tmp_path / "proc"
    if shape == "file":
        root.write_bytes(b"")
    elif shape == "empty":
        root.mkdir()
    result = sweep_processes(NEEDLES, proc_root=root)
    assert result.errors == (ProcError(None, None, R.MALFORMED),)
    assert result.swept == ()
    assert not result.clean


def _vanished_files(pids: tuple[int, ...]) -> tuple[ProcError, ...]:
    return tuple(ProcError(pid, file, R.VANISHED) for pid in pids for file in (CMDLINE, ENVIRON))


def _assert_listing_swept_nothing(result: ProcSweepResult, pids: tuple[int, ...]) -> None:
    """Every listed process VANISHED: each file is reported and the root is MALFORMED."""
    assert result.errors == (*_vanished_files(pids), ProcError(None, None, R.MALFORMED))
    assert result.vanished == pids
    assert result.swept == ()
    assert not result.clean


def _no_listing_check(_state: object, _listed: object, _swept: object) -> None:
    """Mutant of proc_sweep._listing_swept: a listing that swept nothing is not reported."""


def test_a_listing_that_swept_no_process_is_malformed_never_clean(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lesson 75: digit directories without either file read as VANISHED, which alone is clean."""
    root = _root(tmp_path)
    for pid in (5, 6):
        _process(root, pid, cmdline=None, environ=None)
    _assert_listing_swept_nothing(sweep_processes(NEEDLES, proc_root=root), (5, 6))
    # Given explicitly, the same pids stay clean and unswept: the caller checks swept.
    given = sweep_processes(NEEDLES, [5, 6], proc_root=root)
    assert given.errors == _vanished_files((5, 6))
    assert given.swept == ()
    assert given.clean
    # One process swept in the same kind of listing: no root error, VANISHED alone stays clean.
    mixed = _root(tmp_path, "mixed")
    for pid in (5, 6):
        _process(mixed, pid, cmdline=None, environ=None)
    _process(mixed, 7, cmdline=b"p\0", environ=b"A=1\0")
    partial = sweep_processes(NEEDLES, proc_root=mixed)
    assert partial.errors == _vanished_files((5, 6))
    assert partial.swept == (7,)
    assert partial.clean
    # Mutant (lesson 81): without the listing's check the empty sweep reads clean.
    monkeypatch.setattr(proc_sweep, "_listing_swept", _no_listing_check)
    mutated = sweep_processes(NEEDLES, proc_root=root)
    assert mutated.errors == _vanished_files((5, 6))
    assert mutated.clean
    with pytest.raises(AssertionError):
        _assert_listing_swept_nothing(mutated, (5, 6))


# --- fake proc roots: the closed error set --------------------------------------------------


def _assert_refused(path: Path) -> None:
    """Lesson 75: a mode-0 fixture works only for a uid that mode 0 refuses; measure that first."""
    try:
        handle = os.open(path, os.O_RDONLY)
    except PermissionError:
        return
    os.close(handle)
    pytest.fail(f"precondition: mode 0 did not refuse uid {os.geteuid()}; this fixture needs one")


def test_an_unreadable_file_directory_or_root_is_permission_never_absence(tmp_path: Path) -> None:
    root = _root(tmp_path)
    _process(root, 21, cmdline=_encoded(TVK1) + b"\0", environ=b"A=1\0")
    _process(root, 22, cmdline=b"p\0", environ=b"A=1\0")
    environ = root / "21" / "environ"
    directory = root / "22"
    environ.chmod(0)
    directory.chmod(0)
    try:
        _assert_refused(environ)
        _assert_refused(directory)
        result = sweep_processes(NEEDLES, [21, 22, 23], proc_root=root)
        root.chmod(0)
        _assert_refused(root)
        listing = sweep_processes(NEEDLES, proc_root=root)
    finally:
        root.chmod(0o700)
        directory.chmod(0o700)
        environ.chmod(0o600)
    assert result.errors == (
        ProcError(21, ENVIRON, R.PERMISSION),
        ProcError(22, None, R.PERMISSION),
        ProcError(23, None, R.VANISHED),
    )
    _assert_found(result, 21, CMDLINE, 0, TVK1)
    assert result.swept == ()
    assert not result.clean
    assert listing.errors == (ProcError(None, None, R.PERMISSION),)
    assert listing.swept == ()
    assert not listing.clean


def test_a_vanished_process_is_reported_and_alone_keeps_the_result_clean(tmp_path: Path) -> None:
    root = _root(tmp_path)
    _process(root, 31, cmdline=b"p\0", environ=b"A=1\0")
    _process(root, 32, cmdline=b"p\0", environ=None)
    result = sweep_processes(NEEDLES, [30, 31, 32], proc_root=root)
    assert result.errors == (ProcError(30, None, R.VANISHED), ProcError(32, ENVIRON, R.VANISHED))
    assert result.vanished == (30, 32)
    assert result.swept == (31,)
    assert result.clean


def test_a_wrong_type_or_a_link_is_malformed_and_never_followed(tmp_path: Path) -> None:
    root = _root(tmp_path)
    (root / "41").write_bytes(b"not a directory")
    _process(root, 42, cmdline=None, environ=b"A=1\0")
    (root / "42" / "cmdline").mkdir()
    planted = tmp_path / "planted"
    planted.write_bytes(_encoded(TVK1) + b"\0")
    _process(root, 43, cmdline=None, environ=b"A=1\0")
    (root / "43" / "cmdline").symlink_to(planted)
    _process(root, 44, cmdline=b"p\0", environ=None)
    os.mkfifo(root / "44" / "environ")
    real = tmp_path / "real"
    real.mkdir()
    (real / "cmdline").write_bytes(_encoded(TVK1) + b"\0")
    (real / "environ").write_bytes(b"A=1\0")
    (root / "45").symlink_to(real, target_is_directory=True)
    result = sweep_processes(NEEDLES, [41, 42, 43, 44, 45], proc_root=root)
    assert result.errors == (
        ProcError(41, None, R.MALFORMED),
        ProcError(42, CMDLINE, R.MALFORMED),
        ProcError(43, CMDLINE, R.MALFORMED),
        ProcError(44, ENVIRON, R.MALFORMED),
        ProcError(45, None, R.MALFORMED),
    )
    assert result.findings == ()
    assert result.swept == ()
    assert not result.clean


@pytest.mark.parametrize(
    ("code", "reason"),
    [
        (errno.EACCES, R.PERMISSION),
        (errno.EPERM, R.PERMISSION),
        (errno.ENOENT, R.VANISHED),
        (errno.ESRCH, R.VANISHED),
        (errno.EIO, R.MALFORMED),
    ],
)
def test_a_read_error_maps_to_its_closed_reason(
    code: int, reason: ProcErrorReason, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ESRCH and EPERM cannot be made on a fake file: the read itself is replaced to raise them."""
    root = _root(tmp_path)
    _process(root, 9, cmdline=b"p\0", environ=b"A=1\0")
    healthy = sweep_processes(NEEDLES, [9], proc_root=root)
    assert healthy.swept == (9,)
    assert healthy.clean

    def refuse(_handle: int, _limit: int) -> tuple[bytes, bool]:
        raise OSError(code, "injected")

    monkeypatch.setattr(proc_sweep, "_read_capped", refuse)
    result = sweep_processes(NEEDLES, [9], proc_root=root)
    assert result.errors == (ProcError(9, CMDLINE, reason), ProcError(9, ENVIRON, reason))
    assert result.swept == ()
    assert result.clean is (reason is R.VANISHED)


def test_findings_are_capped_and_a_cut_sweep_is_not_clean(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _root(tmp_path)
    _process(root, 51, cmdline=_encoded(TVK1) + b"\0" + _encoded(JWT) + b"\0", environ=b"A=1\0")
    full = sweep_processes(NEEDLES, [51], proc_root=root)
    assert not full.truncated
    assert len(full.findings) + len(full.shapes) > 1
    monkeypatch.setattr(proc_sweep, "MAX_FINDINGS", 1)
    cut = sweep_processes(NEEDLES, [51], proc_root=root)
    assert cut.truncated
    assert len(cut.findings) + len(cut.shapes) == 1
    assert not cut.clean


# One canary written this many times in one entry, against a byte-sweep cap below that count.
_REPEATS = 4
_BYTE_CAP = 2


def test_an_entry_that_cuts_its_byte_sweep_keeps_its_canary_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The entry whose own byte sweep stopped at byte_sweep.MAX_FINDINGS still names its canary."""
    root = _root(tmp_path)
    entry = b" ".join([_encoded(TVK1)] * _REPEATS)
    _process(root, 52, cmdline=b"prog\0" + entry + b"\0", environ=b"A=1\0")
    whole = sweep_processes(NEEDLES, [52], proc_root=root)
    _assert_found(whole, 52, CMDLINE, 1, TVK1)
    assert not whole.truncated
    monkeypatch.setattr(byte_sweep, "MAX_FINDINGS", _BYTE_CAP)
    # Precondition (lesson 75): this one entry reaches the patched cap, with this canary alone.
    alone = sweep_bytes(NEEDLES, entry)
    assert alone.truncated
    assert {row.canary for row in alone.findings} == {TVK1}
    cut = sweep_processes(NEEDLES, [52], proc_root=root)
    _assert_found(cut, 52, CMDLINE, 1, TVK1)
    assert cut.truncated
    assert not cut.clean
    # Mutant (lesson 81): the order before this fix marked the entry's own cut before its rows.
    real = proc_sweep._sweep_entry

    def marked_first(
        state: proc_sweep._Sweep, pid: int, file: ProcFile, index: int, content: bytes
    ) -> None:
        if sweep_bytes(state.needles, content, label=file.value).truncated:
            state.truncated = True
        real(state, pid, file, index, content)

    monkeypatch.setattr(proc_sweep, "_sweep_entry", marked_first)
    mutated = sweep_processes(NEEDLES, [52], proc_root=root)
    assert mutated.truncated
    with pytest.raises(AssertionError):
        _assert_found(mutated, 52, CMDLINE, 1, TVK1)


# --- fake proc roots: every canary, no value in any record ----------------------------------


def test_every_canary_is_found_in_both_files_and_no_record_holds_its_text(tmp_path: Path) -> None:
    root = _root(tmp_path)
    cmdline = b"".join(text.encode("utf-8") + b"\0" for text in TEXTS)
    environ = b"".join(f"K{index}={text}".encode() + b"\0" for index, text in enumerate(TEXTS))
    _process(root, 61, cmdline=cmdline, environ=environ)
    result = sweep_processes(NEEDLES, [61], proc_root=root)
    for index in range(len(TEXTS)):
        _assert_found(result, 61, CMDLINE, index, index)
        _assert_found(result, 61, ENVIRON, index, index)
    assert result.errors == ()
    shown = "\n".join(
        [repr(result), str(result), *map(repr, result.findings), *map(repr, result.shapes)]
    )
    for text in TEXTS:
        for fragment in _fragments(text):
            assert fragment not in shown
    assert [field.name for field in dataclasses.fields(ProcCanaryFinding)] == [
        "pid",
        "file",
        "entry",
        "canary",
        "labels",
    ]
    assert [field.name for field in dataclasses.fields(ProcShapeFinding)] == [
        "pid",
        "file",
        "entry",
        "kind",
    ]
    assert [field.name for field in dataclasses.fields(ProcError)] == ["pid", "file", "reason"]


# --- mutants of the sweep on a fake root (lesson 81) ----------------------------------------


def _plant_both(root: Path) -> None:
    _process(
        root,
        71,
        cmdline=b"prog\0" + _encoded(TVK1) + b"\0",
        environ=b"A=1\0B=" + _encoded(JWT) + b"\0",
    )


def _assert_both_planted(result: ProcSweepResult) -> None:
    _assert_found(result, 71, CMDLINE, 1, TVK1)
    _assert_found(result, 71, ENVIRON, 1, JWT)


@pytest.mark.parametrize("mutant", ["environ_not_read", "nul_split_skipped"])
def test_a_mutant_of_the_sweep_misses_the_fake_plants(
    mutant: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _root(tmp_path)
    _plant_both(root)
    _assert_both_planted(sweep_processes(NEEDLES, [71], proc_root=root))
    if mutant == "environ_not_read":
        monkeypatch.setattr(proc_sweep, "_FILES", (CMDLINE,))
    else:
        monkeypatch.setattr(proc_sweep, "_entries", lambda content: [content])
    mutated = sweep_processes(NEEDLES, [71], proc_root=root)
    with pytest.raises(AssertionError):
        _assert_both_planted(mutated)


# --- arguments and records ------------------------------------------------------------------


def test_bad_arguments_are_refused(tmp_path: Path) -> None:
    root = _root(tmp_path)
    with pytest.raises(TypeError, match="needles must be a CanaryNeedles"):
        sweep_processes(cast("Any", TEXTS), [1], proc_root=root)
    for pids in ("123", b"123", 123):
        with pytest.raises(TypeError, match="pids must be an iterable"):
            sweep_processes(NEEDLES, cast("Any", pids), proc_root=root)
    for bad in (0, -1, True, 1.5, PID_MAX_LIMIT):
        with pytest.raises(ValueError, match="pid must be a native integer"):
            sweep_processes(NEEDLES, [cast("Any", bad)], proc_root=root)
    with pytest.raises(ValueError, match="at most max_pids"):
        sweep_processes(NEEDLES, [1, 2, 3], proc_root=root, max_pids=2)
    for bad in (0, -1, True, 1.5, proc_sweep.MAX_FILE_BYTES + 1):
        with pytest.raises(ValueError, match="max_file_bytes must be"):
            sweep_processes(NEEDLES, [1], proc_root=root, max_file_bytes=cast("Any", bad))
    for bad in (0, True, PID_MAX_LIMIT + 1):
        with pytest.raises(ValueError, match="max_pids must be"):
            sweep_processes(NEEDLES, [1], proc_root=root, max_pids=cast("Any", bad))
    with pytest.raises(TypeError, match="proc_root must be a str"):
        sweep_processes(NEEDLES, [1], proc_root=cast("Any", b"/proc"))
    with pytest.raises(ValueError, match="proc_root must not be empty"):
        sweep_processes(NEEDLES, [1], proc_root="")


def _assert_empty_pids_refused(root: Path) -> None:
    empties: tuple[Iterable[int], ...] = ([], (), set(), iter(()))
    for pids in empties:
        with pytest.raises(ValueError, match="pids must hold at least one value"):
            sweep_processes(NEEDLES, pids, proc_root=root)


def test_an_empty_explicit_pid_list_is_refused_never_a_clean_sweep(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _root(tmp_path)
    _process(root, 8, cmdline=b"p\0", environ=b"A=1\0")
    _assert_empty_pids_refused(root)
    assert sweep_processes(NEEDLES, [8], proc_root=root).swept == (8,)
    # Mutant (lesson 81): without the refusal a sweep of no process reads clean, nothing swept.
    real = proc_sweep._chosen

    def chosen_without_refusal(pids: Iterable[int], most: int) -> list[int]:
        values = list(pids)
        return real(values, most) if values else []

    monkeypatch.setattr(proc_sweep, "_chosen", chosen_without_refusal)
    mutated = sweep_processes(NEEDLES, [], proc_root=root)
    assert mutated == ProcSweepResult((), (), (), (), truncated=False)
    assert mutated.clean
    with pytest.raises(pytest.fail.Exception):
        _assert_empty_pids_refused(root)


def test_records_refuse_values_outside_their_closed_domain() -> None:
    label = ((CanaryForm.VALUE, SweepEncoding.UTF8),)
    assert ProcCanaryFinding(1, CMDLINE, 0, 0, label).labels == label
    assert ProcShapeFinding(1, ENVIRON, 0, SecretKind.JWT).kind is SecretKind.JWT
    assert ProcError(None, None, R.MALFORMED).pid is None
    with pytest.raises(ValueError, match="pid must be"):
        ProcCanaryFinding(0, CMDLINE, 0, 0, label)
    with pytest.raises(ValueError, match="file must be a ProcFile"):
        ProcCanaryFinding(1, cast("Any", "CMDLINE"), 0, 0, label)
    with pytest.raises(ValueError, match="entry must be"):
        ProcShapeFinding(1, CMDLINE, -1, SecretKind.JWT)
    with pytest.raises(ValueError, match="canary must be"):
        ProcCanaryFinding(1, CMDLINE, 0, -1, label)
    for labels in ((), (("VALUE", "UTF8"),), [label[0]]):
        with pytest.raises(ValueError, match="labels must be"):
            ProcCanaryFinding(1, CMDLINE, 0, 0, cast("Any", labels))
    with pytest.raises(ValueError, match="kind must be"):
        ProcShapeFinding(1, CMDLINE, 0, cast("Any", "JWT"))
    with pytest.raises(ValueError, match="a proc root error names no file"):
        ProcError(None, CMDLINE, R.MALFORMED)
    with pytest.raises(ValueError, match="reason must be"):
        ProcError(1, None, cast("Any", "VANISHED"))


# --- the module itself is stdlib only and read-only ------------------------------------------

# The exact stdlib modules the sweep needs, and the two obs modules it builds on.
_STDLIB_IMPORTS = frozenset(
    {"errno", "os", "re", "stat", "collections", "dataclasses", "enum", "itertools", "typing"}
)
_PROJECT_IMPORTS = frozenset({"trader.obs.byte_sweep", "trader.obs.sink_scanner"})
_WRITE_FLAGS = frozenset({"O_WRONLY", "O_RDWR", "O_CREAT", "O_TRUNC", "O_APPEND", "O_TMPFILE"})
_WRITING_CALLS = frozenset(
    {
        "write", "writev", "pwrite", "truncate", "ftruncate", "unlink", "remove", "rename",
        "replace", "mkdir", "makedirs", "rmdir", "chmod", "chown", "symlink", "link", "kill",
        "system",
    }
)  # fmt: skip
_BUILTIN_CALLS = frozenset({"open", "print", "exec", "eval", "compile", "__import__"})


def _read_only_findings(source: str) -> list[str]:
    """Imports beyond the pinned set, write flags and writing or dynamic calls in ``source``."""
    findings: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            findings += [
                f"import {alias.name}"
                for alias in node.names
                if alias.name.split(".", 1)[0] not in _STDLIB_IMPORTS
            ]
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            pinned = module.split(".", 1)[0] in _STDLIB_IMPORTS or module in _PROJECT_IMPORTS
            if node.level or not pinned:
                findings.append(f"from {module}")
        elif isinstance(node, ast.Attribute) and node.attr in _WRITE_FLAGS:
            findings.append(f"flag {node.attr}")
        elif isinstance(node, ast.Call):
            function = node.func
            if isinstance(function, ast.Name) and function.id in _BUILTIN_CALLS | _WRITING_CALLS:
                findings.append(f"call {function.id}")
            elif isinstance(function, ast.Attribute) and function.attr in _WRITING_CALLS:
                findings.append(f"call {function.attr}")
    return findings


def test_the_module_is_stdlib_only_and_read_only_and_the_check_can_fail() -> None:
    source = _SOURCE.read_text(encoding="utf-8")
    assert _read_only_findings(source) == []
    assert source.count("os.open(") == 2
    assert source.count("os.O_RDONLY") == 2
    # Each mutant of the subject is seen by the same check (lesson 81).
    assert _read_only_findings(source.replace("os.O_RDONLY", "os.O_RDWR", 1)) == ["flag O_RDWR"]
    assert _read_only_findings(source + "\nimport socket\n") == ["import socket"]
    assert _read_only_findings(source + "\nfrom trader.store import x\n") == ["from trader.store"]
    assert _read_only_findings(source + "\nos.unlink(DEFAULT_PROC_ROOT)\n") == ["call unlink"]


# --- a real child sweeps its own /proc files --------------------------------------------------

# The child reads its spec (source root, every canary, the mutant) from a file in its working
# directory, so nothing but the planted values reaches its argv or environment.
_CHILD = r"""
import json, os, sys
with open(sys.argv[1], encoding="utf-8") as handle:
    spec = json.load(handle)
sys.path.insert(0, spec["src"])
import trader
from trader.obs import proc_sweep
from trader.obs.byte_sweep import CanaryNeedles
if spec["mutant"] == "environ":
    proc_sweep._FILES = (proc_sweep.ProcFile.CMDLINE,)
elif spec["mutant"] == "split":
    proc_sweep._entries = lambda content: [content]
pid = os.getpid()
result = proc_sweep.sweep_processes(CanaryNeedles(spec["canaries"]), [pid])
rows = result.findings
print(json.dumps({
    "origin": trader.__file__,
    "argc": len(sys.orig_argv),
    "pid": pid,
    "clean": result.clean,
    "swept": list(result.swept),
    "errors": [[row.pid, row.file, row.reason] for row in result.errors],
    "findings": [[row.pid, row.file, row.entry, row.canary, row.labels] for row in rows],
    "shapes": [[row.pid, row.file, row.entry, row.kind] for row in result.shapes],
}))
"""


def _interpreter(tmp_path: Path) -> str:
    """Execute this interpreter through a short argv0; hash-bearing venv paths remain scanned.

    The official native venv path contains a dependency digest, which the secret-shape
    heuristic correctly reports. A relative symlink keeps that unrelated fixture path out
    of the subject's cmdline without changing the interpreter or suppressing findings.
    """
    executable = tmp_path / "python"
    executable.symlink_to(sys.executable)
    assert executable.samefile(sys.executable)
    command = "./python"
    assert scan_text(command) == ()
    return command


def _child(
    tmp_path: Path, *, planted: bool, mutant: str = "none"
) -> tuple[dict[str, Any], dict[int, tuple[str, int]]]:
    """Run the child; even canaries go to its argv, odd ones to its environment."""
    compile(_CHILD, "<proc-sweep-child>", "exec")
    command = [_interpreter(tmp_path), "-I", "-B", "-c", _CHILD, _SPEC]
    environment = {"P18_PLAIN": "benign-value"}
    places: dict[int, tuple[str, int]] = {}
    if planted:
        for index, text in enumerate(TEXTS):
            if index % 2 == 0:
                places[index] = (CMDLINE.value, len(command))
                command.append(text)
            else:
                # The environment is passed to execve in this dict's order.
                places[index] = (ENVIRON.value, len(environment))
                environment[f"P18_CANARY_{index:02d}"] = text
    else:
        command.append("benign-argument")
    assert all("\0" not in value for value in [*command, *environment.values()])
    spec = {"src": _SRC, "canaries": list(TEXTS), "mutant": mutant}
    (tmp_path / _SPEC).write_text(json.dumps(spec), encoding="utf-8")
    done = run_bounded(command, cwd=tmp_path, env=environment, timeout_s=_CHILD_TIMEOUT_S)
    assert done.returncode == 0, done.stderr[-4000:]
    report: dict[str, Any] = json.loads(done.stdout)
    # The child imported this tree's trader (lesson 36) and its argv is the one planned here.
    assert Path(report["origin"]).is_relative_to(_SRC)
    assert report["argc"] == len(command)
    for text in TEXTS:
        for fragment in _fragments(text):
            assert fragment not in done.stdout
    return report, places


def _assert_planted(report: dict[str, Any], places: dict[int, tuple[str, int]]) -> None:
    """Every planted canary is found, with its kind, in its own file and entry, and nowhere else."""
    pid = report["pid"]
    found = {tuple(row[:4]) for row in report["findings"]}
    shapes = {tuple(row) for row in report["shapes"]}
    for index, (file, entry) in places.items():
        assert (pid, file, entry, index) in found, f"canary {index}: {file}[{entry}]"
        assert (pid, file, entry, KINDS[index].value) in shapes, f"kind {index}: {file}[{entry}]"
    planted = set(places.values())
    assert {(row[1], row[2]) for row in report["findings"]} <= planted
    assert {(row[1], row[2]) for row in report["shapes"]} <= planted


def test_a_real_child_finds_every_planted_canary_in_its_own_proc_files(tmp_path: Path) -> None:
    report, places = _child(tmp_path, planted=True)
    assert {file for file, _ in places.values()} == {CMDLINE.value, ENVIRON.value}
    _assert_planted(report, places)
    assert report["errors"] == []
    assert report["swept"] == [report["pid"]]
    assert report["clean"] is False


def test_a_real_child_without_canaries_is_clean_for_its_pid(tmp_path: Path) -> None:
    # The relative interpreter argv0 is checked when the fixture is constructed.
    assert scan_text(_CHILD) == ()
    report, places = _child(tmp_path, planted=False)
    assert places == {}
    assert report["findings"] == []
    assert report["shapes"] == []
    assert report["errors"] == []
    assert report["swept"] == [report["pid"]]
    assert report["clean"] is True


def test_a_hash_bearing_venv_path_keeps_all_real_proc_findings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = tmp_path / ("a" * 64)
    directory.mkdir()
    interpreter = directory / "python"
    interpreter.symlink_to(sys.executable)
    assert scan_text(str(interpreter))
    monkeypatch.setattr(sys, "executable", str(interpreter))
    report, places = _child(tmp_path, planted=True)
    _assert_planted(report, places)
    assert report["errors"] == []
    assert report["clean"] is False


@pytest.mark.parametrize("mutant", ["environ", "split"])
def test_a_mutant_child_sweep_misses_its_planted_canaries(mutant: str, tmp_path: Path) -> None:
    report, places = _child(tmp_path, planted=True, mutant=mutant)
    with pytest.raises(AssertionError):
        _assert_planted(report, places)
    rows = report["findings"] + report["shapes"]
    assert rows
    if mutant == "environ":
        assert {row[1] for row in rows} == {CMDLINE.value}
    else:
        assert {row[2] for row in rows} == {0}


def test_a_reaped_child_is_vanished_never_a_finding(tmp_path: Path) -> None:
    done = run_bounded(
        [sys.executable, "-I", "-B", "-c", "import os; print(os.getpid())"],
        cwd=tmp_path,
        env={},
        timeout_s=_CHILD_TIMEOUT_S,
    )
    assert done.returncode == 0, done.stderr
    gone = int(done.stdout)
    # Precondition (lesson 75): the reaped pid is not in use again.
    assert not Path(f"/proc/{gone}").exists()
    result = sweep_processes(NEEDLES, [gone])
    assert result.errors == (ProcError(gone, None, R.VANISHED),)
    assert result.vanished == (gone,)
    assert result.findings == ()
    assert result.shapes == ()
    assert result.swept == ()
    assert result.clean


# --- a guarded child, swept from this process: environ refused, never absent ------------------

# Bits of the CapEff mask in /proc/<pid>/status (include/uapi/linux/capability.h).
_CAP_DAC_OVERRIDE = 1
_CAP_DAC_READ_SEARCH = 2
_GUARD_SPEC = "guard.json"
_READY = "ready.json"
# A plain argument of the child: found in its cmdline, it proves that file was read and swept.
_MARKER = "p18.guarded.child.marker"
# The child's own bound on its wait for the release signal (lesson 4). A healthy run releases it
# as soon as the two sweeps are done; run_bounded's limit (_CHILD_TIMEOUT_S) is above this one.
_RELEASE_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
# How long one look for the ready file waits on the child itself before looking again.
_READY_TICK_S = 0.01

# The child reads its spec from a file, so its argv holds no path and its environment only the
# one canary. It blocks SIGUSR1 first, runs the product guard (unless it is the mutant), writes
# its pid and the dumpable flag it then has, and waits for SIGUSR1 for at most its bound.
_GUARDED_CHILD = r"""
import ctypes, json, os, signal, sys
with open(sys.argv[1], encoding="utf-8") as handle:
    spec = json.load(handle)
sys.path.insert(0, spec["src"])
import trader
from trader.admin.vault.process_guard import guard_process
signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGUSR1})
if spec["guarded"]:
    guard_process()
PR_GET_DUMPABLE = 3
prctl = ctypes.CDLL(None, use_errno=True).prctl
prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
prctl.restype = ctypes.c_int
state = {
    "pid": os.getpid(),
    "dumpable": prctl(PR_GET_DUMPABLE, 0, 0, 0, 0),
    "origin": trader.__file__,
}
with open("ready.tmp", "w", encoding="utf-8") as handle:
    json.dump(state, handle)
os.replace("ready.tmp", spec["ready"])
released = signal.sigtimedwait({signal.SIGUSR1}, spec["wait_s"])
print(json.dumps({"released": released is not None}))
"""


def _effective_capabilities() -> int:
    """The CapEff mask of this process, read from /proc/self/status."""
    for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
        name, _, value = line.partition(":")
        if name == "CapEff":
            return int(value.strip(), 16)
    pytest.fail("precondition: /proc/self/status names no CapEff")


def _assert_unprivileged_sweeper(tmp_path: Path) -> None:
    """Lesson 75, measured before the child starts: this process cannot read a root-owned file.

    A non-dumpable process has its /proc environ (mode 0400) owned by root, so only a sweeper
    that is root or holds CAP_DAC_OVERRIDE or CAP_DAC_READ_SEARCH could open it. The ids, the
    effective mask and a mode-0 file this process owns (the _assert_refused pattern) say it
    holds none of them.
    """
    assert os.geteuid() != 0, "precondition: the sweep runs as root"
    capabilities = _effective_capabilities()
    for bit in (_CAP_DAC_OVERRIDE, _CAP_DAC_READ_SEARCH):
        assert not (capabilities >> bit) & 1, f"precondition: capability {bit} is effective"
    probe = tmp_path / "mode-0"
    probe.write_bytes(b"")
    probe.chmod(0)
    try:
        _assert_refused(probe)
    finally:
        probe.chmod(0o600)


@dataclasses.dataclass(frozen=True)
class _GuardedRun:
    pid: int
    dumpable: int
    result: ProcSweepResult
    marked: ProcSweepResult
    marker_entry: int


def _guarded_child(tmp_path: Path, *, guarded: bool) -> _GuardedRun:
    """Start the child, sweep its pid twice while it waits, then release it with SIGUSR1.

    The first sweep looks for every canary, the second for the marker argument only. With
    ``guarded`` False (the mutant) the child skips guard_process and stays dumpable.
    """
    compile(_GUARDED_CHILD, "<guarded-proc-sweep-child>", "exec")
    command = [_interpreter(tmp_path), "-I", "-B", "-c", _GUARDED_CHILD, _GUARD_SPEC, _MARKER]
    marker_entry = command.index(_MARKER)
    environment = {"P18_CANARY": TEXTS[TVK1]}
    # Preconditions (lesson 75): no argument is secret-shaped or holds a canary, so a finding
    # in this child can only come from its environment. The link resolves to this exact interpreter.
    for argument in command:
        assert scan_text(argument) == (), argument[:40]
        assert sweep_bytes(NEEDLES, argument.encode("utf-8")).findings == (), argument[:40]
    spec = {"src": _SRC, "guarded": guarded, "ready": _READY, "wait_s": _RELEASE_WAIT_S}
    (tmp_path / _GUARD_SPEC).write_text(json.dumps(spec), encoding="utf-8")
    ready = tmp_path / _READY
    with ThreadPoolExecutor(max_workers=1) as executor:
        running = executor.submit(
            run_bounded, command, cwd=tmp_path, env=environment, timeout_s=_CHILD_TIMEOUT_S
        )
        handle: int | None = None
        try:
            # Each look waits on the child's own end, and run_bounded bounds the whole wait.
            while not ready.exists():
                if wait([running], timeout=_READY_TICK_S).done:
                    pytest.fail(f"the child ended before it was ready: {running.result()!r}")
            state = json.loads(ready.read_text(encoding="utf-8"))
            pid = state["pid"]
            handle = os.pidfd_open(pid)
            # The pid is this child's: the child was not reaped yet when the handle was taken.
            assert not running.done()
            result = sweep_processes(NEEDLES, [pid])
            marked = sweep_processes(CanaryNeedles((_MARKER,)), [pid])
        finally:
            if handle is not None:
                with contextlib.suppress(ProcessLookupError):
                    signal.pidfd_send_signal(handle, signal.SIGUSR1)
                os.close(handle)
        done = running.result()
    assert done.returncode == 0, done.stderr[-4000:]
    # Released by this test's signal, not by its own bound: it lived through both sweeps.
    assert json.loads(done.stdout) == {"released": True}
    # The child imported this tree's trader (lesson 36).
    assert Path(state["origin"]).is_relative_to(_SRC)
    return _GuardedRun(pid, state["dumpable"], result, marked, marker_entry)


def _assert_environ_refused(run: _GuardedRun) -> None:
    """The environ is PERMISSION, never absence, and the cmdline was read and swept in full."""
    refused = (ProcError(run.pid, ENVIRON, R.PERMISSION),)
    assert run.result.errors == refused
    assert run.result.findings == ()
    assert run.result.shapes == ()
    assert run.result.swept == ()
    assert run.result.vanished == ()
    assert not run.result.clean
    # The marker is found in its own cmdline entry and nowhere else.
    assert run.marked.errors == refused
    found = {(row.file, row.entry, row.canary) for row in run.marked.findings}
    assert found == {(CMDLINE, run.marker_entry, 0)}


def test_a_guarded_child_has_its_environ_refused_and_its_cmdline_swept(tmp_path: Path) -> None:
    _assert_unprivileged_sweeper(tmp_path)
    run = _guarded_child(tmp_path, guarded=True)
    # Measured by the child after the guard and before the sweeps: it is not dumpable.
    assert run.dumpable == 0
    _assert_environ_refused(run)


def test_an_unguarded_child_mutant_has_its_environ_read(tmp_path: Path) -> None:
    """Mutant (lesson 81): without guard_process the same child is dumpable and its environ read."""
    _assert_unprivileged_sweeper(tmp_path)
    run = _guarded_child(tmp_path, guarded=False)
    assert run.dumpable == 1
    with pytest.raises(AssertionError):
        _assert_environ_refused(run)
    assert run.result.errors == ()
    _assert_found(run.result, run.pid, ENVIRON, 0, TVK1)
    assert run.result.swept == (run.pid,)
