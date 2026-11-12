"""Sweep /proc/<pid>/cmdline and environ for canaries and secret-shaped text (Phase 18 FN15).

Owner document: .cache/p17-design/PLAN.md FN15 and its container check C-S1: the canaries are
searched for in "/proc/*/cmdline and environ". This module is the detector only; registering
C-S1 among the container checks is later work. It reads and never writes, and every read is
bounded.

For each process the sweep reads ``cmdline`` and ``environ`` (at most ``max_file_bytes`` each),
splits each file on NUL into entries (one argument, or one ``NAME=value``) and sweeps every
entry twice: for the registered canaries with ``byte_sweep.sweep_bytes`` and for secret-shaped
text with ``sink_scanner.scan_text`` on the entry's UTF-8 decoding (an invalid byte becomes
U+FFFD). A canary finding names the pid, the file, the entry index, the canary index and the
(form, encoding) labels seen in that entry; a shape finding names the pid, the file, the entry
index and the ``SecretKind``. No value, needle, offset or digest is kept.

Errors are a closed set:

* ``PERMISSION``: EACCES or EPERM. It is never read as absence (AGENTS lesson 75). A process
  that is not dumpable (the core makes itself so in ``process_guard.guard_process``) has
  root-owned /proc files, and a sweep without the privilege to read them reports PERMISSION.
* ``VANISHED``: ENOENT or ESRCH, a process that exited between the listing (or the caller's
  choice of pid) and the read. An exited process has no command line or environment left to
  leak, so VANISHED alone does not make a result unclean. Its pid is not in ``swept``; a caller
  that needs a given process swept checks ``swept``. VANISHED never proves that the process
  exited: where /proc is mounted with ``hidepid`` set to hide processes (``invisible``, 2), the
  kernel answers ENOENT for a hidden process as for an exited one, so an explicitly given hidden
  pid is VANISHED too and only ``swept`` tells the caller it was not swept.
* ``TOO_LARGE``: a file longer than ``max_file_bytes`` (its first ``max_file_bytes`` bytes are
  still swept), or a proc root that lists more than ``max_pids`` processes.
* ``MALFORMED``: a pid entry or a file of the wrong type or a link (links are not followed), an
  environ whose last entry has no NUL (it is still swept), any other read failure, and a proc
  root that is missing, not a directory, lists an all-digit name that is no pid, lists no
  process at all, or lists processes of which none was swept (every one VANISHED, say): a
  listing that swept nothing is no sweep of the root (AGENTS lesson 75).

An explicit ``pids`` that holds no pid is refused with ValueError: a sweep of no process would
read clean with nothing swept.

``ProcSweepResult.clean`` is true only with no canary finding, no shape finding, no truncation
and no error other than VANISHED.

Limits, stated plainly: a value spread over several entries, or held with NUL bytes (UTF-16), is
not found, since each entry is swept alone; /proc/<pid>/environ shows the environment the process
started with (a variable set later lives elsewhere in its memory); a process hidden by the
``hidepid`` mount option is not listed, and given explicitly it is VANISHED (above); threads are
swept through their process; a file is read as the kernel serves it at that moment; a program
that rewrote its command line (setproctitle) is swept as served, and its cmdline may end without
NUL.
"""

import errno
import os
import re
import stat
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from itertools import islice
from typing import Final

from trader.obs.byte_sweep import CanaryForm, CanaryNeedles, SweepEncoding, sweep_bytes
from trader.obs.sink_scanner import SecretKind, scan_text

DEFAULT_PROC_ROOT: Final = "/proc"
DEFAULT_MAX_FILE_BYTES: Final = 1 << 23
MAX_FILE_BYTES: Final = 1 << 26
DEFAULT_MAX_PIDS: Final = 1 << 16
# PID_MAX_LIMIT of 64-bit Linux (include/linux/threads.h): every pid is below it.
PID_MAX_LIMIT: Final = 1 << 22
MAX_FINDINGS: Final = 10_000
_READ_BYTES: Final = 1 << 16
_LABEL_PARTS: Final = 2
_DIGITS: Final = re.compile(r"[0-9]+")
# Every pid below PID_MAX_LIMIT is written with one to seven digits and no leading zero.
_PID_NAME: Final = re.compile(r"[1-9][0-9]{0,6}")
_PERMISSION_ERRNOS: Final = frozenset({errno.EACCES, errno.EPERM})
_VANISHED_ERRNOS: Final = frozenset({errno.ENOENT, errno.ESRCH})


class ProcFile(StrEnum):
    """The two swept files of a process."""

    CMDLINE = "CMDLINE"
    ENVIRON = "ENVIRON"


class ProcErrorReason(StrEnum):
    """Why a process, a file or the proc root was not swept in full; no OS message is kept."""

    PERMISSION = "PERMISSION"
    VANISHED = "VANISHED"
    TOO_LARGE = "TOO_LARGE"
    MALFORMED = "MALFORMED"


# Read at call time by sweep_processes: the files swept for every process, in this order.
_FILES: Final = (ProcFile.CMDLINE, ProcFile.ENVIRON)


def _check_pid(pid: object) -> None:
    if type(pid) is not int or not 0 < pid < PID_MAX_LIMIT:
        raise ValueError("pid must be a native integer from 1 to below PID_MAX_LIMIT")


def _check_place(pid: object, file: object, entry: object) -> None:
    _check_pid(pid)
    if type(file) is not ProcFile:
        raise ValueError("file must be a ProcFile")
    if type(entry) is not int or entry < 0:
        raise ValueError("entry must be a native non-negative integer")


def _is_label(label: object) -> bool:
    return (
        type(label) is tuple
        and len(label) == _LABEL_PARTS
        and type(label[0]) is CanaryForm
        and type(label[1]) is SweepEncoding
    )


@dataclass(frozen=True, slots=True)
class ProcCanaryFinding:
    """A registered canary in one entry of one /proc file; no canary bytes are kept."""

    pid: int
    file: ProcFile
    entry: int
    canary: int
    labels: tuple[tuple[CanaryForm, SweepEncoding], ...]

    def __post_init__(self) -> None:
        _check_place(self.pid, self.file, self.entry)
        if type(self.canary) is not int or self.canary < 0:
            raise ValueError("canary must be a native non-negative integer")
        if (
            type(self.labels) is not tuple
            or not self.labels
            or not all(_is_label(label) for label in self.labels)
        ):
            raise ValueError("labels must be a non-empty tuple of (CanaryForm, SweepEncoding)")


@dataclass(frozen=True, slots=True)
class ProcShapeFinding:
    """Secret-shaped text in one entry of one /proc file; only its kind is kept."""

    pid: int
    file: ProcFile
    entry: int
    kind: SecretKind

    def __post_init__(self) -> None:
        _check_place(self.pid, self.file, self.entry)
        if type(self.kind) is not SecretKind:
            raise ValueError("kind must be a SecretKind")


@dataclass(frozen=True, slots=True)
class ProcError:
    """A process (``file`` None: its /proc directory), one file, or the proc root (both None)."""

    pid: int | None
    file: ProcFile | None
    reason: ProcErrorReason

    def __post_init__(self) -> None:
        if self.pid is None:
            if self.file is not None:
                raise ValueError("a proc root error names no file")
        else:
            _check_pid(self.pid)
        if self.file is not None and type(self.file) is not ProcFile:
            raise ValueError("file must be a ProcFile or None")
        if type(self.reason) is not ProcErrorReason:
            raise ValueError("reason must be a ProcErrorReason")


@dataclass(frozen=True, slots=True)
class ProcSweepResult:
    """Outcome of one sweep; ``swept`` holds the pids whose two files were read in full."""

    findings: tuple[ProcCanaryFinding, ...]
    shapes: tuple[ProcShapeFinding, ...]
    errors: tuple[ProcError, ...]
    swept: tuple[int, ...]
    truncated: bool

    @property
    def vanished(self) -> tuple[int, ...]:
        """The pids that exited before both their files were read."""
        pids = {error.pid for error in self.errors if error.reason is ProcErrorReason.VANISHED}
        return tuple(sorted(pid for pid in pids if pid is not None))

    @property
    def clean(self) -> bool:
        """True only with no finding, no truncation and no error but VANISHED."""
        return (
            not self.findings
            and not self.shapes
            and not self.truncated
            and all(error.reason is ProcErrorReason.VANISHED for error in self.errors)
        )


class _Sweep:
    """What one call has found so far; local to that call."""

    __slots__ = ("errors", "findings", "needles", "shapes", "truncated")

    def __init__(self, needles: CanaryNeedles) -> None:
        self.needles = needles
        self.findings: list[ProcCanaryFinding] = []
        self.shapes: list[ProcShapeFinding] = []
        self.errors: list[ProcError] = []
        self.truncated = False

    def room(self) -> bool:
        """False, and the sweep marked cut, once MAX_FINDINGS rows are held."""
        if len(self.findings) + len(self.shapes) >= MAX_FINDINGS:
            self.truncated = True
        return not self.truncated


def _reason(error: OSError) -> ProcErrorReason:
    if error.errno in _PERMISSION_ERRNOS:
        return ProcErrorReason.PERMISSION
    if error.errno in _VANISHED_ERRNOS:
        return ProcErrorReason.VANISHED
    return ProcErrorReason.MALFORMED


def _entries(content: bytes) -> list[bytes]:
    """Split NUL-separated entries; a final NUL ends the last entry and adds no empty one."""
    pieces = content.split(b"\0")
    if pieces[-1] == b"":
        pieces.pop()
    return pieces


def _read_capped(handle: int, limit: int) -> tuple[bytes, bool]:
    """Read at most ``limit`` bytes; the flag is True when the file holds more."""
    parts: list[bytes] = []
    total = 0
    while total <= limit:
        chunk = os.read(handle, min(_READ_BYTES, limit + 1 - total))
        if not chunk:
            return b"".join(parts), False
        parts.append(chunk)
        total += len(chunk)
    return b"".join(parts)[:limit], True


def _read_file(directory: int, file: ProcFile, limit: int) -> tuple[bytes, bool] | ProcErrorReason:
    """Open one file of a /proc directory read-only, without following a link, and read it."""
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    try:
        handle = os.open(file.value.lower(), flags, dir_fd=directory)
    except OSError as error:
        return _reason(error)
    read: tuple[bytes, bool] | None = None
    try:
        if stat.S_ISREG(os.fstat(handle).st_mode):
            read = _read_capped(handle, limit)
    except OSError as error:
        return _reason(error)
    finally:
        os.close(handle)
    return ProcErrorReason.MALFORMED if read is None else read


def _sweep_entry(state: _Sweep, pid: int, file: ProcFile, index: int, entry: bytes) -> None:
    """Record the entry's canary and shape rows first, then the cut its own byte sweep made.

    An entry whose byte sweep stopped at ``byte_sweep.MAX_FINDINGS`` still holds the canaries it
    found: marking the cut first would make ``room()`` refuse the very rows that name them.
    """
    swept = sweep_bytes(state.needles, entry, label=file.value)
    labels: dict[int, set[tuple[CanaryForm, SweepEncoding]]] = {}
    for finding in swept.findings:
        labels.setdefault(finding.canary, set()).add((finding.form, finding.encoding))
    for canary in sorted(labels):
        if not state.room():
            return
        found = tuple(sorted(labels[canary]))
        state.findings.append(ProcCanaryFinding(pid, file, index, canary, found))
    text = entry.decode("utf-8", errors="replace")
    for kind in sorted({finding.kind for finding in scan_text(text)}):
        if not state.room():
            return
        state.shapes.append(ProcShapeFinding(pid, file, index, kind))
    if swept.truncated:
        state.truncated = True


def _sweep_file(state: _Sweep, directory: int, pid: int, file: ProcFile, limit: int) -> bool:
    """Sweep one file; True when it was read in full and well formed."""
    read = _read_file(directory, file, limit)
    if isinstance(read, ProcErrorReason):
        state.errors.append(ProcError(pid, file, read))
        return False
    content, cut = read
    problem: ProcErrorReason | None = None
    if cut:
        problem = ProcErrorReason.TOO_LARGE
    elif file is ProcFile.ENVIRON and content and not content.endswith(b"\0"):
        problem = ProcErrorReason.MALFORMED
    if problem is not None:
        state.errors.append(ProcError(pid, file, problem))
    for index, entry in enumerate(_entries(content)):
        if state.truncated:
            break
        _sweep_entry(state, pid, file, index, entry)
    return problem is None


def _sweep_pid(state: _Sweep, root: str, pid: int, limit: int) -> bool:
    """Sweep the files of one process through one directory handle (one process instance)."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        directory = os.open(f"{root}/{pid}", flags)
    except OSError as error:
        state.errors.append(ProcError(pid, None, _reason(error)))
        return False
    whole = True
    try:
        for file in _FILES:
            whole = _sweep_file(state, directory, pid, file, limit) and whole
    finally:
        os.close(directory)
    return whole


def _listed_pid(name: str) -> int | ProcErrorReason | None:
    """The pid of a pid name, MALFORMED for another all-digit name, None for any other name."""
    if _DIGITS.fullmatch(name) is None:
        return None
    if _PID_NAME.fullmatch(name) is None or int(name) >= PID_MAX_LIMIT:
        return ProcErrorReason.MALFORMED
    return int(name)


def _listed(state: _Sweep, root: str, most: int) -> list[int]:
    """Every pid named in the proc root, at most ``most`` of them, in ascending order."""
    found: list[int] = []
    try:
        with os.scandir(root) as listing:
            for item in listing:
                pid = _listed_pid(item.name)
                if pid is None:
                    continue
                if isinstance(pid, ProcErrorReason):
                    state.errors.append(ProcError(None, None, pid))
                    continue
                if len(found) == most:
                    state.errors.append(ProcError(None, None, ProcErrorReason.TOO_LARGE))
                    break
                found.append(pid)
    except OSError as error:
        permission = error.errno in _PERMISSION_ERRNOS
        reason = ProcErrorReason.PERMISSION if permission else ProcErrorReason.MALFORMED
        state.errors.append(ProcError(None, None, reason))
    else:
        if not found:
            state.errors.append(ProcError(None, None, ProcErrorReason.MALFORMED))
    return sorted(found)


def _listing_swept(state: _Sweep, listed: list[int], swept: list[int]) -> None:
    """A listing that named processes but swept none of them is MALFORMED (lesson 75).

    Every listed process VANISHED (or was refused) means the root was not swept at all; without
    this error a result of VANISHED rows alone would read clean with ``swept == ()``.
    """
    if listed and not swept:
        state.errors.append(ProcError(None, None, ProcErrorReason.MALFORMED))


def _chosen(pids: object, most: int) -> list[int]:
    if type(pids) in (str, bytes) or not isinstance(pids, Iterable):
        raise TypeError("pids must be an iterable of native integers")
    values = list(islice(pids, most + 1))
    if len(values) > most:
        raise ValueError("pids must hold at most max_pids values")
    if not values:
        raise ValueError("pids must hold at least one value")
    for pid in values:
        _check_pid(pid)
    return sorted(set(values))


def _bounded(value: object, upper: int, name: str) -> int:
    if type(value) is not int or not 1 <= value <= upper:
        raise ValueError(f"{name} must be a native integer from 1 to {upper}")
    return value


def _root_text(root: str | os.PathLike[str]) -> str:
    text = os.fspath(root)
    if type(text) is not str:
        raise TypeError("proc_root must be a str or a str path object")
    if not text:
        raise ValueError("proc_root must not be empty")
    return text


def sweep_processes(
    needles: CanaryNeedles,
    pids: Iterable[int] | None = None,
    *,
    proc_root: str | os.PathLike[str] = DEFAULT_PROC_ROOT,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    max_pids: int = DEFAULT_MAX_PIDS,
) -> ProcSweepResult:
    """Sweep the given pids, or every pid the proc root lists, read-only and bounded.

    An explicit ``pids`` must hold at least one pid. A given pid that VANISHED (exited, or hidden
    by ``hidepid``) leaves the result clean but is not in ``swept``: a caller that needs that
    process swept checks ``swept``. A listing that swept no process at all is MALFORMED.
    """
    if type(needles) is not CanaryNeedles:
        raise TypeError("needles must be a CanaryNeedles")
    root = _root_text(proc_root)
    limit = _bounded(max_file_bytes, MAX_FILE_BYTES, "max_file_bytes")
    most = _bounded(max_pids, PID_MAX_LIMIT, "max_pids")
    state = _Sweep(needles)
    listing = pids is None
    chosen = _listed(state, root, most) if pids is None else _chosen(pids, most)
    swept: list[int] = []
    for pid in chosen:
        if state.truncated:
            break
        if _sweep_pid(state, root, pid, limit):
            swept.append(pid)
    if listing:
        _listing_swept(state, chosen, swept)
    return ProcSweepResult(
        tuple(state.findings),
        tuple(state.shapes),
        tuple(state.errors),
        tuple(swept),
        state.truncated,
    )
