#!/usr/local/bin/python3
# ruff: noqa: SLF001 -- One IMAGE owner deliberately reuses the original private native child/build mechanics.
"""Original Root first-slot/start-check/export transaction, composed into the sbox owner.

The protected IMAGE archive is initial source eligibility, never confirmation.
Only actual installed runtime, native owned SBOX_UID health and actual WEB_UID TLS health
can confirm STATE. Existing confirmed releases are not auto-upgraded by an IMAGE
change: later install/manual rollback stays with the SI4.13 token/judge owner.
"""

from __future__ import annotations

import fcntl
import hashlib
import importlib.util
import json
import os
import re
import secrets
import select
import socket
import stat
import struct
import sys
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Final, Protocol, cast

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from types import ModuleType

ROOT: Final = Path("/data/sb/releases")
IMAGE: Final = Path("/opt/sbox-bootstrap")
LIB: Final = Path("/usr/local/lib/trader-vps")
PYTHON: Final = Path("/usr/local/bin/python3")
CONTROL: Final = Path("/run/sbox-local/root.sock")
MAX_ARCHIVE: Final = 64 * 1024 * 1024
MAX_META: Final = 65536
NS: Final = 1_000_000
SBOX_UID: Final = 1010
WEB_UID: Final = 1012
WEB_SOCKET_MODE: Final = 0o660
_MOUNT_PREFIX: Final = 6
_HELPER_WORDS: Final = 2
_PID_DIGITS: Final = 10
_PID_MAX: Final = (1 << 31) - 1
_SV: Final = re.compile(r"[0-9a-f]{40}")
_STAGE: Final = re.compile(r"\.staging-[0-9a-f]{40}-[0-9a-f]{32}")
_SHA: Final = re.compile(r"[0-9a-f]{64}")
_CREDENTIALS: Final = struct.Struct("3i")
_BOOT: Final = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_PREFIX: Final = struct.Struct("!I")
_ENV: Final = {"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "PYTHONUTF8": "1"}
# These are deliberately unqualified until the original functional Linux/native
# measurement selects actual production values. No unrelated deadline is borrowed.
START_CHECK_MS: Final[int | None] = None
BUILD_JOB_MS: Final[int | None] = None
EXPORT_JOB_MS: Final[int | None] = None
RETIRE_JOB_MS: Final[int | None] = None


class SboxReleaseError(ValueError):
    """Fixed data-free Root refusal; no failed slot/STATE/key is silently replaced."""


@dataclass(frozen=True, slots=True)
class Timing:
    start_ms: int
    build_ms: int
    export_ms: int
    retire_ms: int

    def __post_init__(self) -> None:
        if any(
            type(value) is not int or value <= 0
            for value in (self.start_ms, self.build_ms, self.export_ms, self.retire_ms)
        ):
            raise SboxReleaseError("SBOX_ACTIVATION_TIMING_REFUSED")

    @classmethod
    def production(cls) -> Timing:
        values = (START_CHECK_MS, BUILD_JOB_MS, EXPORT_JOB_MS, RETIRE_JOB_MS)
        if any(value is None for value in values):
            raise SboxReleaseError("SBOX_ACTIVATION_TIMING_UNQUALIFIED")
        return cls(*cast("tuple[int, int, int, int]", values))


@dataclass(frozen=True, slots=True)
class TimingObservation:
    """Passive elapsed facts; reference labels are not verified load evidence."""

    operation: str
    purpose: str
    start_ns: int | None
    end_ns: int | None
    elapsed_ns: int | None
    completed: bool
    reason: str
    error_category: str | None


@dataclass(slots=True)
class TimingObserver:
    """Bounded latest-per-purpose capture, never authority to select production timing.

    The original native case must independently bind these REFERENCES to its actual
    source, run and measured load. No sample or timeout lower bound grants READY.
    Clock/capture faults remain available in ``fault`` and invalidate measurement.
    """

    source_reference: str
    run_reference: str
    load_reference: str
    observations: dict[str, TimingObservation] = field(default_factory=dict)
    fault: str | None = None


def _timing_start(owner: Activation) -> int | None:
    observer = owner.timing_observer
    if observer is None:
        return None
    try:
        return cast("int", owner.kernel.NativeClock.mono_ns())
    except BaseException:  # noqa: BLE001 -- Diagnostics must not replace operation/cancellation or cleanup.
        observer.fault = "CLOCK_FAILED"
        return None


def _timing_finish(
    owner: Activation, purpose: str, start: int | None, *, completed: bool, reason: str
) -> None:
    observer = owner.timing_observer
    if observer is None:
        return
    error = sys.exception()
    category = (
        None
        if error is None
        else (
            type(error).__name__
            if type(error)
            in {OSError, ValueError, RuntimeError, SboxReleaseError, KeyboardInterrupt, SystemExit}
            else "OTHER"
        )
    )
    end = _timing_start(owner)
    elapsed = None if start is None or end is None or end < start else end - start
    if elapsed is None:
        observer.fault = "CLOCK_UNAVAILABLE_OR_REVERSED"
    try:
        observer.observations[purpose] = TimingObservation(
            owner.operation,
            purpose,
            start,
            end,
            elapsed,
            completed and error is None and elapsed is not None,
            reason if error is None else "OPERATION_ERROR",
            category,
        )
    except BaseException:  # noqa: BLE001 -- Retain diagnostic failure without replacing original error.
        observer.fault = "CAPTURE_FAILED"


class WebObservation(Protocol):
    @property
    def uid(self) -> tuple[int, int, int, int]: ...
    @property
    def at_ns(self) -> int: ...


class WebOwner(Protocol):
    @property
    def fds(self) -> tuple[int, ...]: ...
    def tick(self, now_ns: int) -> WebObservation | None: ...
    def close(self, deadline_ns: int) -> None: ...


class _JobGroup(Protocol):
    pid: int | None


class _JobChild(Protocol):
    log_fd: int


@dataclass(slots=True)
class _OwnedJob:
    group: _JobGroup
    child: _JobChild | None = None


def _prior_proc_pid(name: str) -> int | None:
    if not name.isascii() or not name.isdigit():
        return None
    if len(name) > _PID_DIGITS:
        raise SboxReleaseError("SBOX_ACTIVATION_PRIOR_CHILD_RETIREMENT_UNCONFIRMED")
    pid = int(name)
    if not 0 < pid <= _PID_MAX or str(pid) != name:
        raise SboxReleaseError("SBOX_ACTIVATION_PRIOR_CHILD_RETIREMENT_UNCONFIRMED")
    return pid


def _close_descriptors(
    descriptors: Sequence[int], note: str, *, failures: list[BaseException] | None = None
) -> None:
    """Attempt each actually owned FD once, preserving the primary or first cleanup failure."""
    primary = sys.exception() if failures is None else None
    failure: BaseException | None = None
    for descriptor in descriptors:
        try:
            os.close(descriptor)
        except BaseException as error:  # noqa: BLE001 -- Cancellation and independent native cleanup debt must not skip the other owned FDs.
            if failures is not None:
                failures.append(error)
            elif primary is not None:
                primary.add_note(note)
            elif failure is None:
                failure = error
            else:
                failure.add_note(note)
    if failure is not None:
        raise failure


def _root() -> None:
    if sys.platform != "linux" or os.getresuid() != (0, 0, 0):
        raise SboxReleaseError("SBOX_ACTIVATION_ROOT_REQUIRED")


def _canonical(value: Mapping[str, object]) -> bytes:
    return (
        json.dumps(dict(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
    ).encode("ascii")


def _pairs(rows: list[tuple[str, object]]) -> dict[str, object]:
    value: dict[str, object] = {}
    for key, item in rows:
        if key in value:
            raise SboxReleaseError("SBOX_ACTIVATION_JSON_REFUSED")
        value[key] = item
    return value


def _number(_value: str) -> object:
    raise SboxReleaseError("SBOX_ACTIVATION_JSON_REFUSED")


def _json(raw: bytes) -> dict[str, object]:
    if not 0 < len(raw) <= MAX_META:
        raise SboxReleaseError("SBOX_ACTIVATION_JSON_REFUSED")
    try:
        value = json.loads(
            raw.decode("ascii"),
            object_pairs_hook=_pairs,
            parse_float=_number,
            parse_constant=_number,
        )
    except (ValueError, UnicodeError, RecursionError):
        raise SboxReleaseError("SBOX_ACTIVATION_JSON_REFUSED") from None
    if type(value) is not dict or _canonical(value) != raw:
        raise SboxReleaseError("SBOX_ACTIVATION_JSON_REFUSED")
    return cast("dict[str, object]", value)


def _snapshot(info: os.stat_result) -> tuple[int, ...]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_gid,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _directory(path: Path, modes: frozenset[int] = frozenset({0o755})) -> None:
    info = path.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or (info.st_uid, info.st_gid) != (0, 0)
        or stat.S_IMODE(info.st_mode) not in modes
        or path.resolve(strict=True) != path
    ):
        raise SboxReleaseError("SBOX_ACTIVATION_DIRECTORY_REFUSED")


def _read(path: Path, maximum: int, mode: int = 0o444) -> bytes:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or (before.st_uid, before.st_gid, before.st_nlink) != (0, 0, 1)
            or stat.S_IMODE(before.st_mode) != mode
            or not 0 < before.st_size <= maximum
            or _snapshot(path.lstat()) != _snapshot(before)
        ):
            raise SboxReleaseError("SBOX_ACTIVATION_FILE_REFUSED")
        result = bytearray()
        while len(result) <= maximum:
            piece = os.read(descriptor, min(65536, maximum + 1 - len(result)))
            if not piece:
                break
            result.extend(piece)
        if (
            len(result) != before.st_size
            or _snapshot(os.fstat(descriptor)) != _snapshot(before)
            or _snapshot(path.lstat()) != _snapshot(before)
        ):
            raise SboxReleaseError("SBOX_ACTIVATION_FILE_CHANGED")
        return bytes(result)
    finally:
        os.close(descriptor)


def _sync(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _atomic(name: str, raw: bytes, mode: int = 0o400) -> None:
    temporary = ROOT / ("." + name + "-" + secrets.token_hex(16))
    descriptor = os.open(
        temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, mode
    )
    identity = os.fstat(descriptor)
    published = False
    try:
        position = 0
        while position < len(raw):
            count = os.write(descriptor, raw[position:])
            if count <= 0:
                raise SboxReleaseError("SBOX_ACTIVATION_WRITE_REFUSED")
            position += count
        os.fchmod(descriptor, mode)
        os.fsync(descriptor)
        destination = ROOT / name
        if destination.exists():
            existing = destination.lstat()
            if (
                not stat.S_ISREG(existing.st_mode)
                or (existing.st_uid, existing.st_gid, existing.st_nlink) != (0, 0, 1)
                or stat.S_IMODE(existing.st_mode) != mode
            ):
                raise SboxReleaseError("SBOX_ACTIVATION_DESTINATION_REFUSED")
        Path(temporary).replace(destination)
        published = True
        _sync(ROOT)
    finally:
        os.close(descriptor)
        if not published:
            current: os.stat_result | None
            try:
                current = temporary.lstat()
            except FileNotFoundError:
                current = None
            if current is not None and (current.st_dev, current.st_ino) == (
                identity.st_dev,
                identity.st_ino,
            ):
                temporary.unlink()


def _module(name: str) -> ModuleType:
    path = LIB / (name + ".py")
    _directory(LIB)
    raw = _read(path, 4 * 1024 * 1024, 0o644)
    specification = importlib.util.spec_from_file_location("_sbox_" + name, path)
    if specification is None:
        raise SboxReleaseError("SBOX_ACTIVATION_IMAGE_LOADER_REFUSED")
    module = importlib.util.module_from_spec(specification)
    sys.modules[specification.name] = module
    exec(compile(raw, str(path), "exec"), module.__dict__)  # noqa: S102 -- Only held fixed Root-owned IMAGE bytes.
    return module


@dataclass(frozen=True, slots=True)
class Source:
    record: dict[str, object]
    raw_record: bytes
    archive: bytes
    manifest: bytes

    @property
    def sv(self) -> str:
        return cast("str", self.record["sv"])


def _source(folder: Path) -> Source:
    _directory(folder, frozenset({0o755, 0o555}))
    raw = _read(folder / "release.json", MAX_META)
    value = _json(raw)
    fields = {"format", "sv", "source_head", "source_sha256", "archive_sha256", "manifest_sha256"}
    if (
        set(value) != fields
        or value["format"] != "trader.sbox-bootstrap-release.v1"
        or type(value["sv"]) is not str
        or _SV.fullmatch(value["sv"]) is None
        or value["sv"] != value["source_head"]
        or any(
            type(value[key]) is not str or _SHA.fullmatch(cast("str", value[key])) is None
            for key in ("source_sha256", "archive_sha256", "manifest_sha256")
        )
    ):
        raise SboxReleaseError("SBOX_ACTIVATION_SOURCE_REFUSED")
    archive = _read(folder / "release.tar", MAX_ARCHIVE)
    manifest = _read(folder / "MANIFEST.toml", 1024 * 1024)
    hashes = {
        "release.tar": hashlib.sha256(archive).hexdigest(),
        "MANIFEST.toml": hashlib.sha256(manifest).hexdigest(),
        "release.json": hashlib.sha256(raw).hexdigest(),
    }
    if (
        hashes["release.tar"] != value["archive_sha256"]
        or hashes["MANIFEST.toml"] != value["manifest_sha256"]
    ):
        raise SboxReleaseError("SBOX_ACTIVATION_SOURCE_DIFFERS")
    if folder == IMAGE:
        context = _json(_read(Path("/opt/trader/context-manifest.json"), MAX_META))
        source = context.get("source")
        if (
            type(source) is not dict
            or source.get("head") != value["source_head"]
            or source.get("inventory_sha256") != value["source_sha256"]
        ):
            raise SboxReleaseError("SBOX_ACTIVATION_IMAGE_CONTEXT_DIFFERS")
        files = context.get("files")
        if type(files) is not dict:
            raise SboxReleaseError("SBOX_ACTIVATION_IMAGE_CONTEXT_DIFFERS")
        for name, content in (
            ("release.json", raw),
            ("release.tar", archive),
            ("MANIFEST.toml", manifest),
        ):
            row = files.get("sbox-bootstrap/" + name)
            if (
                type(row) is not dict
                or set(row) != {"sha256", "size"}
                or row["sha256"] != hashes[name]
                or row["size"] != len(content)
            ):
                raise SboxReleaseError("SBOX_ACTIVATION_IMAGE_INPUT_DIFFERS")
    return Source(value, raw, archive, manifest)


@dataclass(frozen=True, slots=True)
class RuntimeInput:
    """Verified initial IMAGE content for offline build mechanics, not a signed release."""

    contents: tuple[tuple[str, bytes], ...]


def _build_initial(stage_name: str) -> None:
    _root()
    if _STAGE.fullmatch(stage_name) is None:
        raise SboxReleaseError("SBOX_ACTIVATION_STAGE_REFUSED")
    source = _source(IMAGE)
    if not stage_name.startswith(".staging-" + source.sv + "-"):
        raise SboxReleaseError("SBOX_ACTIVATION_STAGE_SOURCE_DIFFERS")
    stage = ROOT / stage_name
    _directory(stage)
    builder = _module("brain_release")
    contents = tuple(builder._archive(source.archive, source.manifest))
    for relative, content in contents:
        target = stage / relative
        builder._parents(target, stage)
        builder._new_file(target, content)
    for name, content in (
        ("release.tar", source.archive),
        ("MANIFEST.toml", source.manifest),
        ("release.json", source.raw_record),
    ):
        builder._new_file(stage / name, content)
    builder._build_runtime(stage, RuntimeInput(contents))
    builder._freeze_tree(stage)


def _check_slot(sv: str) -> None:
    _root()
    if _SV.fullmatch(sv) is None:
        raise SboxReleaseError("SBOX_ACTIVATION_SLOT_REFUSED")
    slot = ROOT / sv
    _directory(slot)
    source = _source(slot)
    if source.sv != sv:
        raise SboxReleaseError("SBOX_ACTIVATION_SLOT_SOURCE_DIFFERS")
    builder = _module("brain_release")
    contents = tuple(builder._archive(source.archive, source.manifest))
    for path in slot.rglob("*"):
        info = path.lstat()
        if info.st_uid != 0 or info.st_mode & 0o022 or stat.S_ISLNK(info.st_mode):
            raise SboxReleaseError("SBOX_ACTIVATION_SLOT_CUSTODY_REFUSED")
    builder._runtime_check(slot, RuntimeInput(contents))


def _retire_owned_job(
    kernel: ModuleType, owner: Activation, job: _OwnedJob, now: int, retire_ms: int
) -> None:
    measured = _timing_start(owner)
    try:
        _retire_owned_job_operation(kernel, owner, job, now, retire_ms)
    finally:
        _timing_finish(
            owner,
            "RETIRE_JOB",
            measured,
            completed=job not in owner.jobs,
            reason="RETIRED" if job not in owner.jobs else "JOB_STILL_OWNED",
        )


def _retire_owned_job_operation(
    kernel: ModuleType, owner: Activation, job: _OwnedJob, now: int, retire_ms: int
) -> None:
    primary = sys.exception()
    retired = False
    try:
        if job.group.pid is not None:
            kernel._sbox_group_reap(
                job.group, job.child, kernel.NativeClock.mono_ns() + retire_ms * NS, now
            )
        retired = True
    except BaseException:
        if primary is None:
            raise
        primary.add_note("SBOX_ACTIVATION_CHILD_RETIREMENT_FAILED")
    finally:
        if retired:
            try:
                if job.child is not None:
                    os.close(job.child.log_fd)
            except BaseException:
                if primary is None:
                    raise
                primary.add_note("SBOX_ACTIVATION_LOG_RETIREMENT_FAILED")
            else:
                owner.jobs.remove(job)


def _owned_job(  # noqa: PLR0913 -- One actual bounded native owner/framing transaction retains its cleanup paths.
    kernel: object,
    argv: tuple[str, ...],
    deadline: int,
    retire_ms: int,
    *,
    owner: Activation,
    incoming: int | None = None,
    metadata: tuple[int, ...] = (),
    cancelled: Callable[[], bool] = lambda: False,
) -> None:
    """The original native helper group owns this fixed bounded build/public child."""
    k = cast("ModuleType", kernel)
    group = k._HelperGroup()
    child = None
    now = k.NativeClock.mono_ns()
    if cancelled():
        raise SboxReleaseError("SBOX_ACTIVATION_CANCELLED")
    if now >= deadline:
        raise SboxReleaseError("SBOX_ACTIVATION_CHILD_DEADLINE")
    measured = _timing_start(owner)
    job = _OwnedJob(group)
    owner.jobs.append(job)  # Retain the actual group before a partial native fork can exist.
    try:
        child = k._fork_exec(argv, Path("/"), _ENV, incoming, helper_group=group, metadata=metadata)
        job.child = child
        _atomic(
            "JOB_OWNER",
            _canonical(
                {
                    "format": "trader.sbox.job-owner.v1",
                    "root_pid": os.getpid(),
                    "child_pid": group.pid,
                    "child_start_ticks": group.start,
                    "boot_id": owner.boot,
                }
            ),
        )
        while not group.observe_terminal():
            current = k.NativeClock.mono_ns()
            if cancelled():
                raise SboxReleaseError("SBOX_ACTIVATION_CANCELLED")
            if current < now or current >= deadline:
                raise SboxReleaseError("SBOX_ACTIVATION_CHILD_DEADLINE")
            now = current
            if group.pid is None:
                raise SboxReleaseError("SBOX_ACTIVATION_CHILD_UNAVAILABLE")
            if k._proc_group_record(group.pid)[1:3] == (group.pid, group.pid):
                group.bind()
            readable, _, _ = select.select(
                [child.log_fd], [], [], min(0.05, (deadline - now) / 1_000_000_000)
            )
            if readable:
                with suppress(BlockingIOError):
                    os.read(child.log_fd, 65536)
        observed = (
            os.waitid(os.P_PIDFD, group.pidfd, os.WEXITED | os.WNOWAIT)
            if group.pidfd is not None
            else os.waitid(os.P_PID, group.pid, os.WEXITED | os.WNOWAIT)
        )
        if observed is None or observed.si_code != os.CLD_EXITED or observed.si_status != 0:
            raise SboxReleaseError("SBOX_ACTIVATION_CHILD_REFUSED")
    finally:
        try:
            _retire_owned_job(k, owner, job, now, retire_ms)
        finally:
            purpose = (
                "EXPORT_PUBLISH"
                if incoming is not None
                else ("BUILD_INITIAL" if "--build-initial" in argv else "BUILD_CHECK_SLOT")
            )
            _timing_finish(
                owner,
                purpose,
                measured,
                completed=job not in owner.jobs,
                reason="RETIRED" if job not in owner.jobs else "JOB_STILL_OWNED",
            )


def _state(raw: bytes) -> dict[str, object]:
    value = _json(raw)
    if (
        set(value) != {"confirmed", "previous", "pending", "tries"}
        or type(value["tries"]) is not int
        or value["tries"] < 0
    ):
        raise SboxReleaseError("SBOX_ACTIVATION_STATE_REFUSED")
    for key in ("confirmed", "previous", "pending"):
        item = value[key]
        if item is not None and (type(item) is not str or _SV.fullmatch(item) is None):
            raise SboxReleaseError("SBOX_ACTIVATION_STATE_REFUSED")
    return value


def _current(sv: str) -> None:
    target = ROOT / "current"
    try:
        before = target.lstat()
    except FileNotFoundError:
        before = None
    if before is not None and (not stat.S_ISLNK(before.st_mode) or before.st_uid != 0):
        raise SboxReleaseError("SBOX_ACTIVATION_CURRENT_REFUSED")
    temporary = ROOT / (".current-" + secrets.token_hex(16))
    temporary.symlink_to(sv)
    Path(temporary).replace(target)
    _sync(ROOT)


def _request(  # noqa: C901 -- One actual bounded native owner/framing transaction retains its cleanup paths.
    verb: str,
    payload: Mapping[str, object],
    pid: int,
    deadline: int,
    kernel: object,
    descriptors: tuple[int, ...] = (),
    *,
    cancelled: Callable[[], bool] = lambda: False,
) -> dict[str, object]:
    k = cast("ModuleType", kernel)
    raw = _canonical({"v": 1, "verb": verb, "payload": dict(payload)}).removesuffix(b"\n")
    connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)

    def remaining() -> float:
        if cancelled():
            raise SboxReleaseError("SBOX_ACTIVATION_CANCELLED")
        left = deadline - cast("int", k.NativeClock.mono_ns())
        if left <= 0:
            raise SboxReleaseError("SBOX_ACTIVATION_EXCHANGE_DEADLINE")
        return left / 1_000_000_000

    try:
        connection.settimeout(remaining())
        connection.connect(str(CONTROL))
        peer = _CREDENTIALS.unpack(
            connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _CREDENTIALS.size)
        )
        if peer != (pid, SBOX_UID, SBOX_UID):
            raise SboxReleaseError("SBOX_ACTIVATION_PEER_REFUSED")
        frame = _PREFIX.pack(len(raw)) + raw
        if descriptors:
            rights = struct.pack("i" * len(descriptors), *descriptors)
            connection.settimeout(remaining())
            count = connection.sendmsg(
                [frame[:1]], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, rights)]
            )
            if count != 1:
                raise SboxReleaseError("SBOX_ACTIVATION_RIGHTS_REFUSED")
            frame = frame[1:]
        connection.settimeout(remaining())
        connection.sendall(frame)

        def exact(count: int) -> bytes:
            result = bytearray()
            while len(result) < count:
                connection.settimeout(min(remaining(), 0.1))
                try:
                    piece = connection.recv(count - len(result))
                except TimeoutError:
                    continue  # Blocking cancellation observation; never extends the deadline.
                if not piece:
                    raise SboxReleaseError("SBOX_ACTIVATION_REPLY_EOF")
                result.extend(piece)
            return bytes(result)

        size = _PREFIX.unpack(exact(_PREFIX.size))[0]
        if not 0 < size <= MAX_META:
            raise SboxReleaseError("SBOX_ACTIVATION_REPLY_SIZE")
        body = exact(size)
        value = _json(body + b"\n")
        if (
            set(value) != {"v", "verb", "payload"}
            or type(value["v"]) is not int
            or value["v"] != 1
            or value["verb"] != verb
            or type(value["payload"]) is not dict
        ):
            raise SboxReleaseError("SBOX_ACTIVATION_REPLY_REFUSED")
        return cast("dict[str, object]", value["payload"])
    finally:
        connection.close()


class Activation:
    """One Root transaction inside the original sbox child owner, not another supervisor."""

    def __init__(
        self,
        kernel: object,
        timing: Timing | None,
        *,
        timing_observer: TimingObserver | None = None,
    ) -> None:
        self.kernel = cast("ModuleType", kernel)
        self._timing = timing
        self.timing_observer = timing_observer
        self.setup_only = True
        self.restart_requested = False
        self.metadata: tuple[int, int, int] | None = None
        self.setup_inputs: tuple[tuple[int, ...] | None, ...] | None = None
        self.setup_reason = "SBOX_SETUP_UNQUALIFIED"
        self.lock = -1
        self.web: WebOwner | None = None
        self.jobs: list[_OwnedJob] = []
        self.began: int | None = None
        self.confirmed = False
        self.charter_state: str | None = None
        self.charter_error: Exception | None = None
        self.exported = False
        self.last_vault_identity: tuple[int, ...] | None = None
        self.operation = secrets.token_hex(16)
        self.state: dict[str, object] = {}
        self.sv = ""
        self.cancelled = False
        self.owner_written = False
        self.web_prepared = False
        self.boot = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()

    def request_stop(self) -> None:
        self.cancelled = True

    def is_cancelled(self) -> bool:
        return self.cancelled

    @property
    def timing(self) -> Timing:
        if self._timing is None:
            raise SboxReleaseError("SBOX_ACTIVATION_TIMING_UNQUALIFIED")
        return self._timing

    def retirement_deadline(self, now: int) -> int:
        # The setup stage owns no web/helper job; original child retirement stays
        # with the original supervisor purpose-specific grace.
        return now if self._timing is None else now + self._timing.retire_ms * NS

    @property
    def command(self) -> tuple[str, ...]:
        if self.setup_only:
            return (
                str(IMAGE / "venv/bin/python"),
                "-I",
                "-B",
                "-m",
                "trader_safebox.bootstrap",
                "--tls-setup",
            )
        return (
            str(ROOT / self.sv / "venv/bin/python"),
            "-I",
            "-B",
            "-m",
            "trader_safebox.bootstrap",
        )

    @property
    def fds(self) -> tuple[int, ...]:
        return () if self.web is None else tuple(self.web.fds)

    def _close_metadata(self, *, failures: list[BaseException] | None = None) -> None:
        held, self.metadata = self.metadata, None
        _close_descriptors(
            held or (), "SBOX_ACTIVATION_METADATA_RETIREMENT_FAILED", failures=failures
        )

    def _setup_snapshot(self) -> tuple[tuple[int, ...] | None, ...]:
        # Cheap actual configuration identities. Expensive TLS/ledger setup is
        # never retried until a real input changes or a fresh Root start occurs.
        paths = (
            tuple(
                Path("/data/sb/trust/sbweb-tls") / name
                for name in ("key.pem", "cert.pem", "ca.pem", "setup.json")
            )
            + tuple(ROOT / name for name in ("INIT_RESULT", "INIT_INTENT", "INIT_BASIS"))
            + (Path("/data/sb/trust/pins.json"),)
        )
        rows: list[tuple[int, ...] | None] = []
        for path in paths:
            try:
                rows.append(_snapshot(path.lstat()))
            except FileNotFoundError:
                rows.append(None)
        return tuple(rows)

    def _eligible(self) -> bool:
        self._close_metadata()
        held = None
        try:
            web_setup = _module("safebox_web")
            web_setup.validate_setup(web_setup.TlsFiles())
            state = _module("safebox_state")
            held = state.open_init_metadata()
            if held is None:
                raise SboxReleaseError("SBOX_SETUP_BINDING_UNFINALIZED")
            if self._timing is None:
                self._timing = Timing.production()
        except (OSError, ValueError, RuntimeError) as error:
            text = str(error)
            self.setup_reason = (
                text
                if re.fullmatch(r"SBOX_[A-Z0-9_]+", text)
                else "SBOX_SETUP_CONFIGURATION_UNQUALIFIED"
            )
            sys.stderr.write(self.setup_reason + "\n")
            return False
        else:
            self.metadata = cast("tuple[int, int, int]", held)
            held = None
            return True
        finally:
            _close_descriptors(held or (), "SBOX_ACTIVATION_METADATA_RETIREMENT_FAILED")

    def prepare(self) -> None:
        _root()
        self._check_prior_owners()
        self.restart_requested = False
        self.setup_inputs = self._setup_snapshot()
        if not self._eligible():
            self.setup_only = True
            self._setup_runtime_directory()
            return
        # This invocation starts AFTER the old setup group was fully retired.
        # Fresh preflight/metadata precede every STATE/slot effect and capture a
        # new startup deadline; an operator's idle setup time is never borrowed.
        self.setup_only = False
        self.began = None
        self._prepare_active()

    def _setup_runtime_directory(self) -> None:
        runtime = Path("/run/sbox-local")
        descriptor = os.open(runtime, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            before = os.fstat(descriptor)
            if not stat.S_ISDIR(before.st_mode) or (
                before.st_uid,
                before.st_gid,
                stat.S_IMODE(before.st_mode),
            ) not in {(SBOX_UID, SBOX_UID, 0o700), (SBOX_UID, WEB_UID, 0o750)}:
                raise SboxReleaseError("SBOX_SETUP_LOCAL_DIRECTORY_REFUSED")
            os.fchown(descriptor, SBOX_UID, SBOX_UID)
            os.fchmod(descriptor, 0o700)
            os.fsync(descriptor)
            after = runtime.lstat()
            if (after.st_dev, after.st_ino) != (before.st_dev, before.st_ino):
                raise SboxReleaseError("SBOX_SETUP_LOCAL_DIRECTORY_CHANGED")
        finally:
            os.close(descriptor)

    def _prepare_active(self) -> None:
        raw_mounts = Path("/proc/self/mountinfo").read_bytes()
        if len(raw_mounts) > 1024 * 1024:
            raise SboxReleaseError("SBOX_ACTIVATION_MOUNT_REFUSED")
        mount_rows = [
            fields
            for fields in (line.split() for line in raw_mounts.splitlines())
            if len(fields) > _MOUNT_PREFIX and fields[4] == b"/data/sb"
        ]
        if len(mount_rows) != 1 or b"rw" not in mount_rows[0][5].split(b","):
            raise SboxReleaseError("SBOX_ACTIVATION_PRIVATE_RW_MOUNT_REQUIRED")
        _directory(Path("/data/sb"))
        _directory(ROOT, frozenset({0o700, 0o711}))
        self.lock = os.open(
            ROOT / "release.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600
        )
        info = os.fstat(self.lock)
        if not stat.S_ISREG(info.st_mode) or (
            info.st_uid,
            info.st_gid,
            info.st_nlink,
            stat.S_IMODE(info.st_mode),
        ) != (0, 0, 1, 0o600):
            raise SboxReleaseError("SBOX_ACTIVATION_LOCK_REFUSED")
        fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self._check_prior_owners()
        self._runtime_directory()
        # The only traversal change: this original private metadata directory
        # becomes execute-only to service UIDs; all STATE/INIT files stay0400.
        Path(ROOT).chmod(0o711)
        _sync(ROOT)
        self._initial_state()
        self._select_slot()

    def _check_prior_owners(self) -> None:
        for owner_name in ("STARTUP_OWNER", "JOB_OWNER"):
            try:
                prior_owner = _json(_read(ROOT / owner_name, MAX_META, 0o400))
            except FileNotFoundError:
                prior_owner = None
            if prior_owner is not None:
                self._prior_owner_record(owner_name, prior_owner)
            if prior_owner is not None and prior_owner["boot_id"] == self.boot:
                old_pid, old_start = (
                    prior_owner.get("child_pid"),
                    prior_owner.get("child_start_ticks"),
                )
                try:
                    old_identity = self.kernel._proc_group_record(old_pid)
                except (FileNotFoundError, ProcessLookupError):
                    old_identity = None
                except (OSError, self.kernel.SupervisorError):
                    raise SboxReleaseError(
                        "SBOX_ACTIVATION_PRIOR_CHILD_RETIREMENT_UNCONFIRMED"
                    ) from None
                if old_identity is not None and old_identity[3] == old_start:
                    raise SboxReleaseError("SBOX_ACTIVATION_PRIOR_CHILD_RETIREMENT_UNCONFIRMED")
                self._prior_group_absent(cast("int", old_pid))

    @staticmethod
    def _prior_owner_record(name: str, value: Mapping[str, object]) -> None:
        expected = {"format", "root_pid", "child_pid", "child_start_ticks", "boot_id"}
        if name == "STARTUP_OWNER":
            expected.add("sv")
        boot = value.get("boot_id")
        if (
            set(value) != expected
            or value.get("format")
            != (
                "trader.sbox.start-owner.v1"
                if name == "STARTUP_OWNER"
                else "trader.sbox.job-owner.v1"
            )
            or type(boot) is not str
            or _BOOT.fullmatch(boot) is None
            or any(
                type(value[key]) is not int or not 0 < cast("int", value[key]) <= _PID_MAX
                for key in ("root_pid", "child_pid")
            )
            or type(value["child_start_ticks"]) is not int
            or value["child_start_ticks"] < 0
            or (
                name == "STARTUP_OWNER"
                and (type(value["sv"]) is not str or _SV.fullmatch(value["sv"]) is None)
            )
        ):
            raise SboxReleaseError("SBOX_ACTIVATION_OWNER_RECORD_REFUSED")

    def _prior_group_absent(self, old_pid: int) -> None:
        # Same retirement purpose, never a borrowed startup or provider deadline.
        began = self.kernel.NativeClock.mono_ns()
        deadline = self.retirement_deadline(began)
        if deadline <= began:
            raise SboxReleaseError("SBOX_ACTIVATION_PRIOR_CHILD_RETIREMENT_UNCONFIRMED")
        view = None
        try:
            view = self.kernel._ProcCensus()
            with os.scandir(view.fd) as entries:
                for entry in entries:
                    pid = _prior_proc_pid(entry.name)
                    if pid is None:
                        continue
                    now = self.kernel.NativeClock.mono_ns()
                    if self.cancelled or now < began or now >= deadline:
                        raise SboxReleaseError("SBOX_ACTIVATION_PRIOR_CHILD_RETIREMENT_UNCONFIRMED")
                    try:
                        raw, _identity = view._read(f"{pid}/stat", self.kernel.CONTROL_LIMIT)
                        record = self.kernel._proc_decode_record(pid, raw)
                    except (FileNotFoundError, ProcessLookupError):
                        continue
                    if old_pid in record[1:3]:
                        raise SboxReleaseError("SBOX_ACTIVATION_PRIOR_CHILD_RETIREMENT_UNCONFIRMED")
            view.check()
            final = self.kernel.NativeClock.mono_ns()
            if self.cancelled or final < began or final >= deadline:
                raise SboxReleaseError("SBOX_ACTIVATION_PRIOR_CHILD_RETIREMENT_UNCONFIRMED")
        except (OSError, self.kernel.SupervisorError):
            raise SboxReleaseError("SBOX_ACTIVATION_PRIOR_CHILD_RETIREMENT_UNCONFIRMED") from None
        finally:
            if view is not None:
                primary = sys.exception()
                try:
                    view.close()
                except BaseException:
                    if primary is None:
                        raise
                    primary.add_note("SBOX_ACTIVATION_PRIOR_CENSUS_RETIREMENT_FAILED")

    def _retain_web(self, web: WebOwner) -> None:
        if self.web is not None:
            raise SboxReleaseError("SBOX_ACTIVATION_WEB_OWNER_ALREADY_HELD")
        self.web = web

    def _runtime_directory(self) -> None:
        runtime = Path("/run/sbox-local")
        descriptor = os.open(runtime, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            before = os.fstat(descriptor)
            if not stat.S_ISDIR(before.st_mode) or (
                before.st_uid,
                before.st_gid,
                stat.S_IMODE(before.st_mode),
            ) not in {(SBOX_UID, SBOX_UID, 0o700), (SBOX_UID, WEB_UID, 0o750)}:
                raise SboxReleaseError("SBOX_ACTIVATION_LOCAL_DIRECTORY_REFUSED")
            os.fchown(descriptor, SBOX_UID, WEB_UID)
            os.fchmod(descriptor, 0o750)
            os.fsync(descriptor)
            after = runtime.lstat()
            if (after.st_dev, after.st_ino) != (before.st_dev, before.st_ino):
                raise SboxReleaseError("SBOX_ACTIVATION_LOCAL_DIRECTORY_CHANGED")
        finally:
            os.close(descriptor)

    def _initial_state(self) -> None:
        try:
            self.state = _state(_read(ROOT / "STATE", MAX_META, 0o400))
        except FileNotFoundError:
            if (ROOT / "current").exists() or (ROOT / "current").is_symlink():
                raise SboxReleaseError("SBOX_ACTIVATION_STATE_MISSING") from None
            source = _source(IMAGE)
            target = ROOT / source.sv
            if not target.exists():
                stage = ".staging-" + source.sv + "-" + secrets.token_hex(16)
                (ROOT / stage).mkdir(mode=0o755)
                _owned_job(
                    self.kernel,
                    (
                        str(PYTHON),
                        "-I",
                        "-B",
                        str(LIB / "sbox_release.py"),
                        "--build-initial",
                        stage,
                    ),
                    self.kernel.NativeClock.mono_ns() + self.timing.build_ms * NS,
                    self.timing.retire_ms,
                    owner=self,
                    cancelled=self.is_cancelled,
                )
                Path(ROOT / stage).rename(target)
                _sync(ROOT)
            self.state = {"confirmed": None, "previous": None, "pending": source.sv, "tries": 0}
            _atomic("STATE", _canonical(self.state))

    def _select_slot(self) -> None:
        pending = self.state["pending"]
        if pending is not None and cast("int", self.state["tries"]) >= 1:
            parent = self.state["confirmed"]
            if type(parent) is not str:
                raise SboxReleaseError("SBOX_ACTIVATION_NO_CONFIRMED_PARENT")
            self.state = {**self.state, "pending": None, "tries": 0}
            _atomic("STATE", _canonical(self.state))
            pending = None
        selected = pending if pending is not None else self.state["confirmed"]
        if type(selected) is not str:
            raise SboxReleaseError("SBOX_ACTIVATION_NO_SLOT")
        self.sv = selected
        _owned_job(
            self.kernel,
            (str(PYTHON), "-I", "-B", str(LIB / "sbox_release.py"), "--check-slot", self.sv),
            self.kernel.NativeClock.mono_ns() + self.timing.build_ms * NS,
            self.timing.retire_ms,
            owner=self,
            cancelled=self.is_cancelled,
        )
        if pending is not None:
            self.state["tries"] = 1
            _atomic("STATE", _canonical(self.state))
        _current(self.sv)

    def tick(self, now: int, pid: int, start: int, pidfd: int | None) -> None:
        if self.cancelled:
            raise SboxReleaseError("SBOX_ACTIVATION_CANCELLED")
        if (
            pidfd is None
            or select.select([pidfd], [], [], 0)[0]
            or self.kernel._proc_group_record(pid)[3] != start
        ):
            raise SboxReleaseError("SBOX_ACTIVATION_CHILD_NOT_LIVE")
        if self.setup_only:
            self._setup_tick()
            return
        if not self.owner_written:
            _atomic(
                "STARTUP_OWNER",
                _canonical(
                    {
                        "format": "trader.sbox.start-owner.v1",
                        "root_pid": os.getpid(),
                        "child_pid": pid,
                        "child_start_ticks": start,
                        "sv": self.sv,
                        "boot_id": self.boot,
                    }
                ),
            )
            self.owner_written = True
        if self.began is None:
            self.began = now
        deadline = self.began + self.timing.start_ms * NS
        if not self.confirmed and now >= deadline:
            raise SboxReleaseError("SBOX_ACTIVATION_START_CHECK_DEADLINE")
        if not self.web_prepared and not self._provision_web_access(pid, start, deadline):
            return
        if self.web is None:
            web_module = _module("safebox_web")
            # Actual fixed TLS inputs; missing/unqualified setup is a real HOLD.
            self.web = web_module.WebOwner.start(
                self.kernel,
                ROOT / self.sv / "venv/bin/python",
                deadline_ns=deadline,
                tls=web_module.TlsFiles(),
                retain=self._retain_web,
                cancelled=self.is_cancelled,
            )
        observation = self.web.tick(now)
        if observation is None:
            return
        health = (
            None
            if self.confirmed
            else self._confirm_local(observation, pid, start, pidfd, deadline)
        )
        if not self.confirmed or self.charter_state != "READY":
            return  # Confirmed child keeps protection; Charter debt blocks export/admission.
        self._export_current(pid, health)

    def _setup_tick(self) -> None:
        inputs = self._setup_snapshot()
        if inputs != self.setup_inputs:
            self.setup_inputs = inputs
            if self._eligible():
                self.restart_requested = True

    def _provision_web_access(self, pid: int, start: int, deadline: int) -> bool:
        for address in (
            "/run/trader-sbox/sbox.sock",
            "/run/sbox-local/root.sock",
            "/run/sbox-local/web.sock",
            "/run/trader-attest/attest.sock",
        ):
            try:
                info = Path(address).lstat()
            except FileNotFoundError:
                return False
            if not stat.S_ISSOCK(info.st_mode) or info.st_uid != SBOX_UID:
                raise SboxReleaseError("SBOX_ACTIVATION_LISTENER_CUSTODY_REFUSED")
        try:
            local = _request(
                "release.health",
                {
                    "format": "trader.sbox.local-health-request.v1",
                    "operation_id": self.operation,
                },
                pid,
                deadline,
                self.kernel,
                cancelled=self.is_cancelled,
            )
        except (FileNotFoundError, ConnectionRefusedError):
            return False
        if (
            local.get("pid") != pid
            or local.get("start_ticks") != start
            or local.get("operation_id") != self.operation
            or type(local.get("listeners")) is not list
        ):
            raise SboxReleaseError("SBOX_ACTIVATION_WEB_ACCESS_SOURCE_REFUSED")
        rows = [
            row
            for row in cast("list[object]", local["listeners"])
            if type(row) is dict and row.get("name") == "web.sock"
        ]
        if len(rows) != 1:
            raise SboxReleaseError("SBOX_ACTIVATION_WEB_ACCESS_SOURCE_REFUSED")
        web_row = cast("dict[str, object]", rows[0])
        path = Path("/run/sbox-local/web.sock")
        before = path.lstat()
        if (
            web_row.get("path") != str(path)
            or (before.st_dev, before.st_ino)
            != (web_row.get("path_device"), web_row.get("path_inode"))
            or before.st_uid != SBOX_UID
            or stat.S_IMODE(before.st_mode) != WEB_SOCKET_MODE
        ):
            raise SboxReleaseError("SBOX_ACTIVATION_WEB_ACCESS_CUSTODY_REFUSED")
        os.chown(path, SBOX_UID, WEB_UID, follow_symlinks=False)
        after = path.lstat()
        if (
            after.st_dev,
            after.st_ino,
            after.st_uid,
            after.st_gid,
            stat.S_IMODE(after.st_mode),
        ) != (before.st_dev, before.st_ino, SBOX_UID, WEB_UID, WEB_SOCKET_MODE):
            raise SboxReleaseError("SBOX_ACTIVATION_WEB_ACCESS_CHANGED")
        self.web_prepared = True
        return True

    def _confirm_local(
        self, observation: WebObservation, pid: int, start: int, pidfd: int, deadline: int
    ) -> dict[str, object] | None:
        socket_paths = (
            "/run/trader-sbox/sbox.sock",
            "/run/sbox-local/root.sock",
            "/run/sbox-local/web.sock",
            "/run/trader-attest/attest.sock",
        )
        for address in socket_paths:
            try:
                socket_info = Path(address).lstat()
            except FileNotFoundError:
                return None
            if not stat.S_ISSOCK(socket_info.st_mode) or socket_info.st_uid != SBOX_UID:
                raise SboxReleaseError("SBOX_ACTIVATION_LISTENER_CUSTODY_REFUSED")
        try:
            health = _request(
                "release.health",
                {
                    "format": "trader.sbox.local-health-request.v1",
                    "operation_id": self.operation,
                },
                pid,
                deadline,
                self.kernel,
                cancelled=self.is_cancelled,
            )
        except (FileNotFoundError, ConnectionRefusedError):
            return None
        required = {
            "format",
            "operation_id",
            "pid",
            "start_ticks",
            "boot_id",
            "uids",
            "gids",
            "state_id",
            "genesis_sha256",
            "selftest_failures",
            "selftest_notices",
            "listeners",
            "approval_sha256",
            "observed_mono_ns",
        }
        if (
            set(health) != required
            or health["format"] != "trader.sbox.local-health.v1"
            or health["operation_id"] != self.operation
            or health["pid"] != pid
            or health["start_ticks"] != start
            or health["boot_id"] != self.boot
            or health["uids"] != [SBOX_UID] * 3
            or health["gids"] != [SBOX_UID] * 3
            or health["selftest_failures"] != []
            or type(health["observed_mono_ns"]) is not int
            or not cast("int", self.began)
            <= health["observed_mono_ns"]
            <= self.kernel.NativeClock.mono_ns()
        ):
            raise SboxReleaseError("SBOX_ACTIVATION_LOCAL_HEALTH_REFUSED")
        if (
            observation.uid != (WEB_UID,) * 4
            or not cast("int", self.began) <= observation.at_ns <= self.kernel.NativeClock.mono_ns()
        ):
            raise SboxReleaseError("SBOX_ACTIVATION_WEB_HEALTH_REFUSED")
        if select.select([pidfd], [], [], 0)[0] or self.kernel._proc_group_record(pid)[3] != start:
            raise SboxReleaseError("SBOX_ACTIVATION_CHILD_CHANGED_AT_RECHECK")
        if (ROOT / "current").readlink() != Path(self.sv):
            raise SboxReleaseError("SBOX_ACTIVATION_CURRENT_CHANGED")
        previous = self.state["confirmed"]
        self.state = {
            "confirmed": self.sv,
            "previous": previous if previous != self.sv else self.state["previous"],
            "pending": None,
            "tries": 0,
        }
        _atomic("STATE", _canonical(self.state))
        self._after_confirmed_full(pid, deadline)
        return health

    def _after_confirmed_full(self, pid: int, deadline: int) -> None:
        self.confirmed = True  # This durable slot confirmation has already completed.
        try:
            self.charter_state = cast("str", self._confirm_charter(pid, deadline)["state"])
        except Exception as error:  # noqa: BLE001 -- Keep protection while exposing and retaining this one component failure.
            self.charter_error = error
            self.charter_state = "HELD"
            sys.stderr.write(f"SBOX_CHARTER_HELD {type(error).__name__}\n")
        else:
            if self.charter_state == "HELD":
                sys.stderr.write("SBOX_CHARTER_HELD HISTORY_UNAVAILABLE_OR_DIFFERENT\n")

        _timing_finish(
            self,
            "START_CHECK",
            self.began,
            completed=self.confirmed
            and self.charter_state == "READY"
            and self.charter_error is None,
            reason="CONFIRMED" if self.charter_state == "READY" else "CHARTER_HELD",
        )

    def _confirm_charter(self, pid: int, deadline: int) -> dict[str, object]:
        """Pass this actual confirmed slot to the existing SafeBox state owner."""
        descriptors: list[int] = []
        primary: BaseException | None = None
        try:
            for path in (
                ROOT / "STATE",
                ROOT / self.sv / "release.tar",
                ROOT / self.sv / "MANIFEST.toml",
            ):
                # The list retains each opened descriptor even if a later open fails.
                descriptors.append(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC))  # noqa: PERF401 -- Retain each opened FD on partial failure.
            result = _request(
                "charter.confirm",
                {
                    "format": "trader.sbox.charter-confirm-request.v1",
                    "operation_id": self.operation,
                },
                pid,
                deadline,
                self.kernel,
                tuple(descriptors),
                cancelled=self.is_cancelled,
            )
            expected = {"format", "operation_id", "sv", "state", "reason"}
            if (
                set(result) != expected
                or result["format"] != "trader.sbox.charter-confirmed.v1"
                or result["operation_id"] != self.operation
                or result["sv"] != self.sv
                or (result["state"], result["reason"])
                not in {("READY", "CONFIRMED_SLOT"), ("HELD", "HISTORY_UNAVAILABLE_OR_DIFFERENT")}
            ):
                raise SboxReleaseError("SBOX_ACTIVATION_CHARTER_CONFIRM_REFUSED")  # noqa: TRY301 -- Preserve the primary through descriptor retirement.
        except BaseException as error:
            primary = error
            raise
        finally:
            try:
                _close_descriptors(descriptors, "SBOX_ACTIVATION_CHARTER_RETIREMENT_FAILED")
            except BaseException as cleanup:
                if primary is not None:
                    raise BaseExceptionGroup(
                        "charter confirmation and descriptor retirement", [primary, cleanup]
                    ) from None
                raise
        return result

    def _export_current(self, pid: int, health: dict[str, object] | None) -> None:
        if self.timing_observer is None:
            self._export_current_operation(pid, health)
            return
        previous = self.last_vault_identity
        measured = _timing_start(self)
        try:
            self._export_current_operation(pid, health)
        finally:
            if previous != self.last_vault_identity:
                _timing_finish(
                    self,
                    "EXPORT_TRANSACTION",
                    measured,
                    completed=self.exported and not self.jobs,
                    reason="EXPORTED" if self.exported else "EXPORT_NOT_COMPLETED",
                )

    def _export_current_operation(self, pid: int, health: dict[str, object] | None) -> None:
        if self.exported:
            return
        vault = Path("/data/sb/state/vault.tv1").stat()
        identity = _snapshot(vault)
        if identity == self.last_vault_identity:
            return  # A known missing-key result is retried only after a real input change.
        self.last_vault_identity = identity
        until = self.kernel.NativeClock.mono_ns() + self.timing.export_ms * NS
        if health is None:
            health = _request(
                "release.health",
                {"format": "trader.sbox.local-health-request.v1", "operation_id": self.operation},
                pid,
                until,
                self.kernel,
                cancelled=self.is_cancelled,
            )
        if health.get("approval_sha256") is None:
            return  # Explicit approval-key-init remains reachable; no creation on this path.
        descriptors: list[int] = []
        public = -1
        try:
            descriptors.extend(
                os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
                for path in (
                    ROOT / "STATE",
                    ROOT / self.sv / "release.tar",
                    ROOT / self.sv / "MANIFEST.toml",
                )
            )
            result = _request(
                "release.export",
                {"format": "trader.sbox.export-request.v1", "operation_id": self.operation},
                pid,
                until,
                self.kernel,
                tuple(descriptors),
                cancelled=self.is_cancelled,
            )
            if result.get("approval_sha256") != health["approval_sha256"]:
                raise SboxReleaseError("SBOX_ACTIVATION_APPROVAL_CHANGED")
            public = os.memfd_create("sbox-public-export", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
            raw = _canonical(result)
            position = 0
            while position < len(raw):
                written = os.write(public, raw[position:])
                if written <= 0:
                    raise SboxReleaseError("SBOX_ACTIVATION_PUBLIC_REPLY_WRITE_REFUSED")
                position += written
            fcntl.fcntl(
                public,
                fcntl.F_ADD_SEALS,
                fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL,
            )
            _owned_job(
                self.kernel,
                (
                    str(ROOT / self.sv / "venv/bin/python"),
                    "-I",
                    "-B",
                    "-m",
                    "trader_safebox.attestd.root_publish",
                    "publish",
                    "4",
                    "5",
                    "6",
                    "3",
                ),
                until,
                self.timing.retire_ms,
                owner=self,
                incoming=public,
                metadata=tuple(descriptors),
                cancelled=self.is_cancelled,
            )
            self.exported = True
        finally:
            _close_descriptors(
                (*(() if public < 0 else (public,)), *descriptors),
                "SBOX_ACTIVATION_EXPORT_RETIREMENT_FAILED",
            )

    def close(self, deadline: int) -> None:
        try:
            self._close_operation(deadline)
        finally:
            observer = self.timing_observer
            if (
                observer is not None
                and self.began is not None
                and "START_CHECK" not in observer.observations
            ):
                _timing_finish(
                    self,
                    "START_CHECK",
                    self.began,
                    completed=False,
                    reason="CLOSED_BEFORE_START_CONFIRMED",
                )

    def _close_operation(self, deadline: int) -> None:  # noqa: C901, PLR0912 -- Ordered retirement preserves each independent failure and the original owner.
        primary = sys.exception()
        previous_cause = None if primary is None else primary.__cause__
        failures: list[BaseException] = []
        if self.charter_error is not None:
            failures.append(self.charter_error)
        if self.jobs:
            failures.append(SboxReleaseError("SBOX_ACTIVATION_JOB_RETIREMENT_UNCONFIRMED"))
        else:
            # An unretired web child keeps the admission lock. Independent
            # metadata is still attempted even when web retirement fails.
            if self.web is not None:
                try:
                    self.web.close(deadline)
                except BaseException as error:  # noqa: BLE001 -- Retain retirement debt while closing independent FDs.
                    # WebOwner preserves an active outer failure as its raised
                    # object and puts its actual retirement debt in the cause.
                    failures.append(
                        error.__cause__
                        if error is primary and error.__cause__ is not None
                        else error
                    )
                else:
                    self.web = None
            if self.web is None and self.lock >= 0:
                descriptor, self.lock = self.lock, -1
                try:
                    os.close(descriptor)
                except BaseException as error:  # noqa: BLE001 -- Attempt independent metadata and preserve both failures.
                    failures.append(error)
            try:
                self._close_metadata(failures=failures)
            except BaseException as error:  # noqa: BLE001 -- Keep every owned retirement failure visible.
                failures.append(error)
        if primary is not None and failures:
            debt = [failure for failure in failures if failure is not primary]
            if debt:
                if previous_cause is not None and all(
                    previous_cause is not error for error in debt
                ):
                    debt.insert(0, previous_cause)
                raise primary from BaseExceptionGroup("activation retirement", debt)
            raise primary
        if len(failures) == 1:
            raise failures[0]
        if failures:
            raise BaseExceptionGroup("charter failure and activation retirement", failures)


def prepare(
    kernel: object,
    *,
    timing: Timing | None = None,
    timing_observer: TimingObserver | None = None,
) -> Activation:
    """Construct the transaction; the original signal-owning loop calls .prepare."""
    return Activation(kernel, timing, timing_observer=timing_observer)


def approval_key_init(kernel: object, live_role: Mapping[str, object]) -> dict[str, object]:
    """Explicit original Root wrapper, never an automatic start/sign repair."""
    _root()
    k = cast("ModuleType", kernel)
    owner = _json(_read(ROOT / "STARTUP_OWNER", MAX_META, 0o400))
    if (
        owner.get("root_pid") != live_role.get("pid")
        or owner.get("boot_id")
        != Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
    ):
        raise SboxReleaseError("SBOX_APPROVAL_INIT_OWNER_REFUSED")
    pid, start = owner.get("child_pid"), owner.get("child_start_ticks")
    if type(pid) is not int or type(start) is not int or k._proc_group_record(pid)[3] != start:
        raise SboxReleaseError("SBOX_APPROVAL_INIT_CHILD_REFUSED")
    timing = Timing.production()
    operation = secrets.token_hex(16)
    return _request(
        "approval.initialize",
        {"format": "trader.sbox.approval-init.v1", "operation_id": operation},
        pid,
        k.NativeClock.mono_ns() + timing.export_ms * NS,
        kernel,
    )


def main(argv: Sequence[str] | None = None) -> int:
    words = tuple(sys.argv[1:] if argv is None else argv)
    try:
        _root()
        if len(words) == _HELPER_WORDS and words[0] == "--build-initial":
            _build_initial(words[1])
        elif len(words) == _HELPER_WORDS and words[0] == "--check-slot":
            _check_slot(words[1])
        else:
            return 78
    except Exception:  # noqa: BLE001 -- Fixed data-free privileged CLI refusal.
        return 78
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
