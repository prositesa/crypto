"""Closed, uncollected native Root controls; ROOT alone executes in an owned image.

The positive factory is explicitly CLOCK-engine DATA, not an approved release or
initialized production RootPolicy. All clock/native/transport methods run from
the pinned product bytes. The separately traced negative is a causal schedule,
not untraced deployment acceptance. No pytest skip or synthetic Root success.
"""

# ruff: noqa: INP001 -- Closed native IMAGE fixture exercises private owners.
from __future__ import annotations

import array
import ast
import asyncio
import errno
import hashlib
import importlib.util
import io
import json
import os
import select
import signal
import socket
import stat
import sys
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn, Protocol, cast

if TYPE_CHECKING:
    from types import FrameType, ModuleType

_REPOSITORY = Path(__file__).resolve(strict=True).parents[3]
# Isolated -I exec: use only this known frozen source tree, never PYTHONPATH.
if __name__ == "__main__":
    sys.path[:0] = [str(_REPOSITORY), str(_REPOSITORY / "src")]

from deploy.router import brain_runtime_policy as budgets  # noqa: E402 -- Fixed isolated bootstrap.
from deploy.router import supervisor as kernel  # noqa: E402 -- Fixed isolated bootstrap.

from trader_domain.clock import SystemClock  # noqa: E402 -- Existing actual clock boundary.

_IMAGE = Path("/usr/local/lib/trader-vps")
_RUN = Path("/run/brain")
_CAP = 8192
_OP_SECONDS = 5
_NATIVE_SECONDS = 45
_PINS = {
    "brain_spawn_helper.py": "dcd65b336a05a743b04a49bf26120e6c4677eaf475b716b66a711d7d7dec50e1",
    "brain_clock_probe.py": "591f89c453aaae165759a8f8b759b02efd4d6304f7db64e1a61c22ed996787b1",
    "brain_root_policy.py": "d767df33e093fedd70660a5eacad77f2ef79f5e374dfa4beebb5dc2c2362087c",
    "brain_account_homes.py": "1764b7a80251c7f4c377bcf7128c2201ee29dfbf349fc2fe5c4cd714a9aac9e8",
    "brain_startup_coordinator.py": (
        "50d4cf1fe9b8483743b43340e366aa2fc1ea454b4e6015e8a6500f1600760ce5"
    ),
}
_KERNEL_SHA = "2f5339bc49b4a6dfdc90cdc346625c6ec4203f53786afdab92e8bc8cc6641927"
_CLOCK_FIELDS = {
    "helper_reply",
    "helper_version",
    "nonce",
    "peer_pid",
    "peer_uid",
    "peer_start_ticks",
    "boot_id",
    "time_namespace",
    "measured_mono_ns",
    "peer_proc_dev",
    "peer_proc_ino",
    "peer_ns_dev",
    "peer_ns_ino",
}


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def _now() -> float:
    return SystemClock().monotonic_ns() / kernel.NS


def _wait(descriptor: int, deadline: float) -> None:
    remaining = deadline - _now()
    _require(remaining > 0, "NATIVE_FIXTURE_DEADLINE")
    _require(bool(select.select([descriptor], [], [], remaining)[0]), "NATIVE_FIXTURE_TIMEOUT")


def _emit(event: str, **facts: object) -> None:
    sys.stdout.write(json.dumps({"event": event, **facts}, sort_keys=True) + "\n")
    sys.stdout.flush()


def _sources() -> None:
    _require(sys.dont_write_bytecode, "BYTECODE_MUST_BE_DISABLED")
    for name, expected in _PINS.items():
        _require(
            hashlib.sha256((_REPOSITORY / "deploy/router" / name).read_bytes()).hexdigest()
            == expected,
            "FROZEN_IMAGE_SOURCE_CHANGED",
        )
    _require(
        hashlib.sha256((_REPOSITORY / "deploy/router/supervisor.py").read_bytes()).hexdigest()
        == _KERNEL_SHA,
        "FROZEN_KERNEL_CHANGED",
    )


def _root() -> None:
    _require(sys.platform == "linux", "NATIVE_LINUX_REQUIRED")
    _require(os.getresuid() == os.getresgid() == (0, 0, 0), "ACTUAL_ROOT_REQUIRED")
    _sources()


def _load(name: str, path: Path) -> ModuleType:
    specification = importlib.util.spec_from_file_location(name, path)
    _require(specification is not None and specification.loader is not None, "FIXED_LOADER_MISSING")
    assert specification is not None
    assert specification.loader is not None
    module = importlib.util.module_from_spec(specification)
    sys.modules[name] = module
    specification.loader.exec_module(module)
    return module


def _dispose_rights(ancillary: list[tuple[int, int, bytes]]) -> None:
    """Close only descriptors actually received from the kernel with SCM_RIGHTS."""
    for level, kind, data in ancillary:
        if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
            descriptors = array.array("i")
            descriptors.frombytes(data[: len(data) - len(data) % descriptors.itemsize])
            for descriptor in descriptors:
                os.close(descriptor)


class _ProbeOperation(Protocol):
    pid: int | None
    pidfd: int | None
    channel: socket.socket | None
    wait_status: int | None
    closed: bool
    failed: bool


class _HomeOperation(Protocol):
    native: _ProbeOperation


class _ReplyOperation(Protocol):
    operation: _HomeOperation

    @property
    def closed(self) -> bool: ...
    @property
    def descriptors(self) -> tuple[int, ...]: ...
    def poll(self) -> object: ...
    def abort(self) -> None: ...


class _AuditedOperation:
    """Observe-only DATA composition: duplicates never read before real success."""

    def __init__(self, operation: _ReplyOperation) -> None:
        self.actual = operation
        self.pidfd: int | None = None
        self.channel: socket.socket | None = None
        self.pid: int | None = None
        self.recorded = False

    @property
    def closed(self) -> bool:
        return self.actual.closed

    @property
    def descriptors(self) -> tuple[int, ...]:
        return self.actual.descriptors

    def _close_duplicates(self) -> None:
        channel, self.channel = self.channel, None
        descriptor, self.pidfd = self.pidfd, None
        if channel is not None:
            channel.close()
        if descriptor is not None:
            os.close(descriptor)

    def abort(self) -> None:
        try:
            self.actual.abort()
        finally:
            self._close_duplicates()

    def _eof(self) -> None:
        assert self.channel is not None
        _require(
            self.channel.getsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED) == 1,
            "AUDIT_CREDENTIAL_FRAMING_CHANGED",
        )
        raw, ancillary, flags, _address = self.channel.recvmsg(
            _CAP + 1, socket.CMSG_SPACE(_CAP), socket.MSG_CMSG_CLOEXEC
        )
        # A zero-length queued record still carries SCM_CREDENTIALS. Native EOF
        # has neither bytes nor ancillary data; unknown rights cannot leak FDs.
        _dispose_rights(ancillary)
        _require(
            raw == b"" and not ancillary and not flags & ~int(socket.MSG_CMSG_CLOEXEC),
            "AUDIT_EXTRA_RECORD_NOT_EOF",
        )

    def poll(self) -> object:
        try:
            result = self.actual.poll()  # Unchanged native owner remains sole consumer.
            native = self.actual.operation.native
            if self.pidfd is None and not native.closed and native.pidfd is not None:
                _require(
                    native.pid is not None and native.channel is not None,
                    "AUDIT_NATIVE_BIRTH_MISSING",
                )
                assert native.channel is not None
                self.pid = native.pid
                self.pidfd = os.dup(native.pidfd)
                self.channel = socket.socket(fileno=os.dup(native.channel.fileno()))
                _emit("DATA_OBSERVER_BIRTH", observer=self.pid, daemon=os.getpid())
            if result is None:
                return None
            _require(
                native.closed and not native.failed and native.wait_status == 0,
                "PRODUCT_REAP_NOT_ZERO",
            )
            if self.recorded:
                return result
            _require(
                self.pidfd is not None and self.channel is not None and self.pid is not None,
                "AUDIT_HANDLES_MISSING",
            )
            assert self.pidfd is not None
            assert self.channel is not None
            assert self.pid is not None
            _require(bool(select.select([self.pidfd], [], [], 0)[0]), "AUDIT_OBSERVER_NOT_TERMINAL")
            _require(bool(select.select([self.channel], [], [], 0)[0]), "AUDIT_EOF_NOT_READY")
            self._eof()
            try:
                os.waitid(
                    os.P_PID, self.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT | kernel._PROC_WAIT_ALL
                )
            except ChildProcessError as error:
                _require(error.errno == errno.ECHILD, "AUDIT_UNKNOWN_WAIT_ERROR")
            else:
                raise AssertionError("AUDIT_PRODUCT_DID_NOT_REAP")
            _emit(
                "DATA_OBSERVER_TERMINAL",
                observer=self.pid,
                daemon=os.getpid(),
                raw_wait_status=native.wait_status,
                actual_EOF=True,
                native_ECHILD=True,
                product_closed=native.closed,
                duplicate_only_audit=True,
            )
            self.recorded = True  # Fixture-only audit caching after actual native checks.
        except BaseException:
            self._close_duplicates()
            raise
        else:
            self._close_duplicates()
            return result  # The identical genuine ClockObservation, never constructed here.


class _ClockEngineData:
    """Not initialized production policy; no receipt/table/profile/release exists.

    The DATA view supplies only the two dependencies consulted by the unchanged
    CLOCK method: real AccountHomes(_AccountMeasurements()) and protected limits.
    Every non-CLOCK entry fails explicitly before the view could be consulted.
    """

    def __init__(self, module: ModuleType) -> None:
        self.module = module
        self.protocol_version = cast("int", module.RootPolicy.protocol_version)
        self.clock_limits = cast("tuple[int, int]", module._clock_budgets())
        self.view = object.__new__(module.RootPolicy)
        self.view.account_homes = module.accounts.AccountHomes(module._AccountMeasurements())
        self.view.clock_limits = self.clock_limits

    def begin_clock_observation(
        self, peer: tuple[int, int, int], nonce: str, *, deadline_ns: int, cleanup_deadline_ns: int
    ) -> _AuditedOperation:
        actual = self.module.RootPolicy.begin_clock_observation(
            self.view, peer, nonce, deadline_ns=deadline_ns, cleanup_deadline_ns=cleanup_deadline_ns
        )
        return _AuditedOperation(cast("_ReplyOperation", actual))

    def resolve(self, _data: bytes) -> NoReturn:
        raise self.module.helper.HeldError("DATA_CLOCK_ONLY_NO_RELEASE_AUTHORITY")

    def verify_tree(self, _launch: object) -> NoReturn:
        raise self.module.helper.HeldError("DATA_CLOCK_ONLY_NO_RELEASE_AUTHORITY")

    def render(self, _launch: object, _paths: object) -> NoReturn:
        raise self.module.helper.HeldError("DATA_CLOCK_ONLY_NO_RELEASE_AUTHORITY")

    def prepare_account(self, _launch: object, _lease_fd: int) -> NoReturn:
        raise self.module.helper.HeldError("DATA_CLOCK_ONLY_NO_RELEASE_AUTHORITY")


class _Trace(Protocol):
    def __call__(self, frame: FrameType, event: str, argument: object, /) -> _Trace | None: ...


def _worker_fence(helper: ModuleType) -> None:
    """Negative-only trace; stop after real setpgid, before original first prctl."""
    path = _IMAGE / "brain_spawn_helper.py"
    source = path.read_bytes()
    _require(hashlib.sha256(source).hexdigest() == _PINS[path.name], "TRACE_SOURCE_CHANGED")
    function = next(
        n
        for n in ast.parse(source).body
        if isinstance(n, ast.FunctionDef) and n.name == "_worker_identity"
    )
    target = next(
        n.lineno
        for n in function.body
        if isinstance(n, ast.Assign)
        and isinstance(n.value, ast.Call)
        and ast.unparse(n.value.func) == "ctypes.CDLL"
    )
    code = helper._worker_identity.__code__

    def fence(frame: FrameType, event: str, _argument: object) -> _Trace | None:
        if event == "line" and frame.f_code is code and frame.f_lineno == target:
            sys.settrace(None)
            os.write(1, f"WORKER_BIRTH_FENCE:{os.getpid()}\n".encode("ascii"))
            os.kill(os.getpid(), signal.SIGSTOP)
        return fence

    sys.settrace(fence)


def _helper_entry(mode: str) -> None:
    _root()
    helper = _load("brain_spawn_helper", _IMAGE / "brain_spawn_helper.py")
    policy_module = _load("brain_root_policy", _IMAGE / "brain_root_policy.py")
    policy = _ClockEngineData(policy_module)
    if mode == "causal":
        _worker_fence(helper)
    _emit("DATA_CLOCK_ENGINE_ONLY", approved_release=False, model_or_credentials=False)
    helper.serve_forever(
        policy=policy, clock=helper.MonotonicClock(), startup_notice=helper._StartupNotice(4)
    )


def _send(channel: socket.socket, value: dict[str, object]) -> None:
    data = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")
    _require(len(data) <= _CAP, "PRIVATE_FIXTURE_PACKET_LIMIT")
    _require(channel.send(data) == len(data), "PRIVATE_FIXTURE_PACKET_SHORT")


def _receive(channel: socket.socket, deadline: float) -> dict[str, object]:
    _wait(channel.fileno(), deadline)
    raw, rights, flags, _address = channel.recvmsg(
        _CAP + 1, socket.CMSG_SPACE(16), socket.MSG_CMSG_CLOEXEC
    )
    _dispose_rights(rights)
    _require(
        not rights and not flags & ~int(socket.MSG_CMSG_CLOEXEC) and 0 < len(raw) <= _CAP,
        "PRIVATE_FIXTURE_PACKET_REFUSED",
    )
    value = json.loads(raw.decode("ascii"))
    _require(type(value) is dict, "PRIVATE_FIXTURE_PACKET_SCHEMA")
    return cast("dict[str, object]", value)


def _peer_entry() -> None:
    # Actual ServiceSpec.command supplies uid/gid/groups/capability policy.
    from trader_safebox.attestd.helper_client import HelperClient  # noqa: PLC0415 -- Real independent peer exec only.
    from trader_safebox.vault.clock import SystemClock  # noqa: PLC0415 -- SafeBox's actual clock boundary.

    _sources()
    _require(
        os.getresuid() == os.getresgid() == (1120, 1120, 1120), "PEER_NATIVE_IDENTITY_REQUIRED"
    )
    channel = socket.socket(fileno=3)
    policy = budgets.defaults()
    client = HelperClient(
        SystemClock(),
        frame_timeout_ms=policy.attestd_frame_timeout_ms,
        cleanup_timeout_ms=policy.helper_cleanup_timeout_ms,
    )
    try:
        _send(
            channel,
            {
                "event": "PEER_ACK",
                "pid": os.getpid(),
                "uids": list(os.getresuid()),
                "gids": list(os.getresgid()),
            },
        )
        _require(
            _receive(channel, _now() + _OP_SECONDS) == {"command": "MEASURE"},
            "PEER_COMMAND_REFUSED",
        )
        try:
            asyncio.run(client.measure())
        except Exception:  # noqa: BLE001 -- Fixed HELD, never exception text or success.
            _send(channel, {"event": "PRODUCT_HELD"})
        else:
            proof = client._clock_cache
            _require(proof is not None, "ACTUAL_CLIENT_PROOF_MISSING")
            assert proof is not None
            _send(channel, {"event": "PRODUCT_CLOCK", "raw_hex": proof.raw.hex()})
        _require(
            _receive(channel, _now() + _NATIVE_SECONDS) == {"command": "EXIT"},
            "PEER_EXIT_COMMAND_REFUSED",
        )
    finally:
        client.close_identity()
        channel.close()


class _Clock:
    def __init__(self) -> None:
        self.clock = SystemClock()

    def wall_ns(self) -> int:
        return self.clock.now_utc_ns()

    def mono_ns(self) -> int:
        return self.clock.monotonic_ns()


@dataclass
class _PinnedProcess:
    pid: int
    pidfd: int
    directory: int
    identity: tuple[int, int, int, int, int]
    record: tuple[int, int, int, int]

    @classmethod
    def capture(cls, pid: int) -> _PinnedProcess:
        directory = os.open(
            f"/proc/{pid}", os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        )
        descriptor = -1
        try:
            identity = kernel._proc_identity(os.fstat(directory))
            first = kernel._proc_group_record(pid)
            descriptor = os.pidfd_open(pid)
            value = cls(pid, descriptor, directory, identity, first)
            value.check()
        except BaseException:
            os.close(directory)
            if descriptor >= 0:
                os.close(descriptor)
            raise
        else:
            return value

    def check(self) -> None:
        _require(
            kernel._proc_identity(os.fstat(self.directory)) == self.identity, "PROCESS_FD_CHANGED"
        )
        _require(
            kernel._proc_identity(Path(f"/proc/{self.pid}").lstat()) == self.identity,
            "PROCESS_PATH_CHANGED",
        )
        _require(kernel._proc_group_record(self.pid) == self.record, "PROCESS_START_CHANGED")
        info = Path(f"/proc/self/fdinfo/{self.pidfd}").read_bytes().splitlines()
        _require(
            [line.split()[1] for line in info if line.startswith(b"Pid:")]
            == [str(self.pid).encode()],
            "PIDFD_GENERATION_CHANGED",
        )

    def alive(self) -> bool:
        return not select.select([self.pidfd], [], [], 0)[0]

    def kill(self) -> None:
        with suppress(ProcessLookupError):
            signal.pidfd_send_signal(self.pidfd, signal.SIGKILL)

    def close(self) -> None:
        os.close(self.pidfd)
        os.close(self.directory)


def _credentials(process: _PinnedProcess, uid: int) -> dict[str, object]:
    process.check()
    status = Path(f"/proc/{process.pid}/status").read_bytes()
    fields = dict(line.split(b":", 1) for line in status.splitlines() if b":" in line)
    uids = [int(v) for v in fields[b"Uid"].split()]
    gids = [int(v) for v in fields[b"Gid"].split()]
    _require(uids == gids == [uid] * 4, "INDEPENDENT_NATIVE_PEER_CREDENTIALS_DIFFER")
    caps = {
        name.decode(): int(fields[name].strip(), 16)
        for name in (b"CapInh", b"CapPrm", b"CapEff", b"CapBnd", b"CapAmb")
    }
    groups = [int(v) for v in fields[b"Groups"].split()]
    nnp = int(fields[b"NoNewPrivs"].strip())
    if uid == 1120:
        _require(
            not any(caps.values()) and groups == [1110] and nnp == 1,
            "ACTUAL_PEER_EXEC_POLICY_DIFFERS",
        )
    process.check()
    return {
        "pid": process.pid,
        "uids": uids,
        "gids": gids,
        "start_ticks": process.record[3],
        "caps": caps,
        "groups": groups,
        "nnp": nnp,
    }


def _full_stamp(info: os.stat_result) -> list[int]:
    return [
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_gid,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    ]


def _absent(path: Path) -> bool:
    try:
        path.lstat()
    except FileNotFoundError:
        return True
    return False


def _closed_descriptor(descriptor: int) -> bool:
    os.close(descriptor)
    try:
        os.fstat(descriptor)
    except OSError as error:
        _require(error.errno == errno.EBADF, "STAGE_FD_CLOSURE_UNKNOWN")
        return True
    raise AssertionError("STAGE_FD_NOT_CLOSED")


def _held_hash(descriptor: int, size: int, expected_stamp: list[int]) -> str:
    _require(0 < size <= 1024 * 1024, "STAGE_FILE_SIZE_REFUSED")
    _require(_full_stamp(os.fstat(descriptor)) == expected_stamp, "STAGE_HASH_INPUT_STAMP_CHANGED")
    data = os.pread(descriptor, size + 1, 0)
    _require(len(data) == size, "STAGE_FILE_READ_INCOMPLETE")
    _require(_full_stamp(os.fstat(descriptor)) == expected_stamp, "STAGE_FILE_READ_CHANGED")
    return hashlib.sha256(data).hexdigest()


@dataclass
class _StageFile:
    path: Path
    descriptor: int
    stamp: list[int]
    sha256: str

    @classmethod
    def capture(cls, path: Path, expected: bytes, mode: int) -> _StageFile:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            info = os.fstat(descriptor)
            stamp = _full_stamp(info)
            _require(
                stat.S_ISREG(info.st_mode)
                and info.st_uid == info.st_gid == 0
                and stat.S_IMODE(info.st_mode) == mode
                and info.st_nlink == 1
                and _full_stamp(path.lstat()) == stamp,
                "STAGED_FILE_NATIVE_CUSTODY_REFUSED",
            )
            measured = _held_hash(descriptor, info.st_size, stamp)
            _require(measured == hashlib.sha256(expected).hexdigest(), "STAGED_ACTUAL_HASH_DIFFERS")
        except BaseException:
            os.close(descriptor)
            raise
        else:
            return cls(path, descriptor, stamp, measured)

    def close(self) -> bool:
        descriptor, self.descriptor = self.descriptor, -1
        return _closed_descriptor(descriptor) if descriptor >= 0 else False

    def remove(self) -> dict[str, object]:
        try:
            before = _full_stamp(os.fstat(self.descriptor))
            named = _full_stamp(self.path.lstat())
            measured = _held_hash(self.descriptor, before[6], before)
            _require(
                before == named == self.stamp and measured == self.sha256, "STAGE_PREUNLINK_CHANGED"
            )
            self.path.unlink()
            after = _full_stamp(os.fstat(self.descriptor))
            _require(
                after[:5] == before[:5] and after[5] == 0 and after[6:8] == before[6:8],
                "STAGE_POSTUNLINK_IDENTITY_CHANGED",
            )
            post_hash = _held_hash(self.descriptor, after[6], after)
            removed = _absent(self.path)
            _require(post_hash == measured and removed, "STAGE_POSTUNLINK_READ_REFUSED")
        finally:
            closed = self.close()
        return {
            "path": str(self.path),
            "sha256": measured,
            "mode": stat.S_IMODE(before[2]),
            "uid": before[3],
            "gid": before[4],
            "nlink": before[5],
            "before_full_stamp": before,
            "path_before_unlink_full_stamp": named,
            "fd_after_unlink_full_stamp": after,
            "post_unlink_sha256": post_hash,
            "removed": removed,
            "fd_closed": closed,
        }


@dataclass
class _StageDirectory:
    path: Path
    descriptor: int
    identity: list[int]

    @classmethod
    def capture(cls, path: Path, mode: int) -> _StageDirectory:
        descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            info = os.fstat(descriptor)
            stamp = _full_stamp(info)
            _require(
                stat.S_ISDIR(info.st_mode)
                and info.st_uid == info.st_gid == 0
                and stat.S_IMODE(info.st_mode) == mode
                and _full_stamp(path.lstat()) == stamp,
                "STAGED_DIRECTORY_NATIVE_CUSTODY_REFUSED",
            )
        except BaseException:
            os.close(descriptor)
            raise
        else:
            return cls(path, descriptor, stamp[:5])

    def close(self) -> bool:
        descriptor, self.descriptor = self.descriptor, -1
        return _closed_descriptor(descriptor) if descriptor >= 0 else False

    def before(self) -> list[int]:
        held = _full_stamp(os.fstat(self.descriptor))
        _require(
            held[:5] == self.identity and _full_stamp(self.path.lstat()) == held,
            "STAGE_DIRECTORY_CHANGED",
        )
        return held

    def removed(self, before: list[int]) -> dict[str, object]:
        try:
            after = _full_stamp(os.fstat(self.descriptor))
            absent = _absent(self.path)
            _require(
                before[:5] == after[:5] == self.identity and after[5] == 0 and absent,
                "STAGE_DIRECTORY_REMOVAL_UNCONFIRMED",
            )
        finally:
            closed = self.close()
        return {
            "path": str(self.path),
            "before_full_stamp": before,
            "fd_after_rmdir_full_stamp": after,
            "removed": absent,
            "fd_closed": closed,
        }

    def remove(self) -> dict[str, object]:
        before = self.before()
        self.path.rmdir()
        return self.removed(before)


class _Fixture:
    def __init__(self, mode: str) -> None:
        _root()
        self.deadline = _now() + _NATIVE_SECONDS
        self.files: list[_StageFile] = []
        self.directories: list[_StageDirectory] = []
        self.file_receipts: list[dict[str, object]] = []
        self.directory_receipts: list[dict[str, object]] = []
        self.safe: list[kernel.SafeDirectory] = []
        self.owner: kernel.Supervisor | None = None
        self.peer: _PinnedProcess | None = None
        self.worker: _PinnedProcess | None = None
        self.fixture_debt: dict[int, _PinnedProcess] = {}
        self.peer_child: kernel.Child | None = None
        self.channel: socket.socket | None = None
        self.logs = bytearray()
        self.events: list[dict[str, object]] = []
        self.runtime_paths: dict[Path, tuple[int, int]] = {}
        self.run_owned = False
        self.mode = mode
        self.helper_pid = 0
        self.helper_fd = -1
        self.private = Path(f"/run/p6-clock-relay-{os.urandom(12).hex()}")

    def _directory(self, path: Path, mode: int) -> None:
        path.mkdir(mode=mode)
        descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            os.fchmod(descriptor, mode)  # Exact mode of this newly-created fixture directory.
        finally:
            os.close(descriptor)
        info = path.lstat()
        _require(
            (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (0, 0, mode),
            "FIXTURE_DIRECTORY_CUSTODY",
        )
        self.directories.append(_StageDirectory.capture(path, mode))

    def _file(self, path: Path, data: bytes, mode: int) -> None:
        descriptor = os.open(
            path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, mode
        )
        try:
            with os.fdopen(descriptor, "wb", closefd=False) as output:
                output.write(data)
                output.flush()
                os.fsync(descriptor)
            os.fchmod(descriptor, mode)
        finally:
            os.close(descriptor)
        self.files.append(_StageFile.capture(path, data, mode))

    def start(self) -> None:
        kernel.harden_root()
        # Never replace pre-existing fixed files/directories in the throwaway image.
        self._directory(_IMAGE, 0o755)
        self._directory(_RUN, 0o711)
        self.run_owned = True
        for name in _PINS:
            mode = 0o644 if name == "brain_startup_coordinator.py" else 0o555
            self._file(_IMAGE / name, (_REPOSITORY / "deploy/router" / name).read_bytes(), mode)
        budgets.publish()  # Actual protected ten-field default DATA writer/reader.
        self.files.append(
            _StageFile.capture(budgets.PUBLIC_PATH, budgets.defaults().encode(), 0o444)
        )
        self._directory(self.private, 0o700)
        for name in ("run", "logs", "state"):
            self._directory(self.private / name, 0o700)
            self.safe.append(kernel.SafeDirectory(self.private / name, 0))
        keys = kernel.KeyPayload(bytearray())  # Explicitly empty fixture DATA, no vault input.
        specifications = (
            kernel.ServiceSpec("sshd", ("/usr/bin/true",), Path("/")),
            kernel.ServiceSpec(
                "brain-helper",
                (
                    sys.executable,
                    "-I",
                    "-B",
                    str(Path(__file__).resolve()),
                    "--helper-data",
                    self.mode,
                    "--ready-fd",
                    "4",
                ),
                Path("/"),
            ),
        )
        run, logs, state = self.safe
        self.owner = kernel.Supervisor(
            specifications,
            clock=_Clock(),
            keys=keys,
            run=run,
            logs=kernel.LogSink(logs, keys, io.StringIO()),
            state=state,
            heartbeat=None,
            build_utc_ns=0,
            watchdog_poll_s=None,
            helper_cleanup_timeout_ms=budgets.defaults().helper_cleanup_timeout_ms,
        )
        row = self.owner.services["brain-helper"]
        self.owner.start(row, self.owner.clock.mono_ns())
        _require(row.child is not None, "REAL_HELPER_BIRTH_MISSING")
        assert row.child is not None
        self.helper_pid = row.child.pid
        self.helper_fd = os.pidfd_open(self.helper_pid)
        deadline = min(self.deadline, _now() + _OP_SECONDS)
        while not self.owner._helper_allows("attestd", self.owner.clock.mono_ns()):
            self.owner._helper_tick(self.owner.clock.mono_ns())
            _require(
                not select.select([self.helper_fd], [], [], 0)[0],
                "ACTUAL_HELPER_EXITED_BEFORE_READY",
            )
            _require(_now() < deadline, "ACTUAL_HELPER_READY_TIMEOUT")
            select.select([], [], [], min(0.001, max(0, deadline - _now())))
        _require(
            self.owner._helper_group is not None and self.owner._helper_group.bound,
            "ACTUAL_GROUP_NOT_BOUND",
        )
        for path in (_RUN / "helper.sock", _RUN / "helper.lock", _RUN / "calls"):
            info = path.lstat()
            self.runtime_paths[path] = info.st_dev, info.st_ino

    def peer_start(self) -> dict[str, object]:
        parent, child = socket.socketpair(
            socket.AF_UNIX, socket.SOCK_SEQPACKET | socket.SOCK_CLOEXEC
        )
        self.channel = parent
        try:
            spec = kernel.ServiceSpec(
                "attestd",
                (sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--peer"),
                Path("/"),
                (1110,),
            )
            self.peer_child = kernel._fork_exec(
                spec.command(), Path("/"), spec.environment(), child.fileno(), track_pidfd=True
            )
        finally:
            child.close()
        message = _receive(parent, min(self.deadline, _now() + _OP_SECONDS))
        self.peer = _PinnedProcess.capture(self.peer_child.pid)
        facts = _credentials(self.peer, 1120)
        _require(
            message
            == {"event": "PEER_ACK", "pid": self.peer.pid, "uids": [1120] * 3, "gids": [1120] * 3},
            "ADVISORY_PEER_ACK_DIFFERS_FROM_NATIVE",
        )
        _require(
            self.peer.record[0] == os.getpid() and self.peer.alive(),
            "ORIGINAL_PEER_NOT_OWNED_ALIVE",
        )
        return facts

    def read_logs(self) -> None:
        assert self.owner is not None
        child = self.owner.services["brain-helper"].child
        if child is None:
            return
        while select.select([child.log_fd], [], [], 0)[0]:
            part = os.read(child.log_fd, _CAP)
            if not part:
                break
            self.logs.extend(part)
            _require(len(self.logs) <= _CAP, "FIXTURE_HELPER_LOG_BOUND")
        while b"\n" in self.logs:
            line, _, tail = self.logs.partition(b"\n")
            self.logs[:] = tail
            if line.startswith(b"WORKER_BIRTH_FENCE:"):
                pid = int(line.partition(b":")[2])
                self.worker = _PinnedProcess.capture(pid)  # Notice itself is never authority.
            else:
                value = json.loads(line.decode("ascii"))
                _require(type(value) is dict, "FIXTURE_LOG_SCHEMA")
                self.events.append(cast("dict[str, object]", value))
                _require(len(self.events) <= 3, "FIXTURE_HELPER_EVENT_LIMIT")

    def begin_helper_death(self, deadline: float | None = None) -> float:
        assert self.owner is not None
        until = min(self.deadline, _now() + budgets.defaults().helper_cleanup_timeout_ms / 1000)
        if deadline is not None:
            until = min(until, deadline)
        with suppress(ProcessLookupError):
            signal.pidfd_send_signal(self.helper_fd, signal.SIGKILL)
        if self.owner._helper_group is not None:
            _wait(self.helper_fd, until)  # Nonconsuming held leader anchor, before the real reaper.
            for pid, record in kernel._native_children().items():
                if (
                    pid != self.helper_pid
                    and record[2] == self.helper_pid
                    and pid not in self.fixture_debt
                    and (self.worker is None or pid != self.worker.pid)
                ):
                    # Observe-only outer-fixture provenance. Never kill these
                    # members before the product result or inject into Group.
                    self.fixture_debt[pid] = _PinnedProcess.capture(pid)
        return until

    def reap_helper(self) -> None:
        assert self.owner is not None
        until = self.begin_helper_death()
        while self.owner._helper_group is not None:
            self.owner._reap(self.owner.clock.mono_ns())
            self.owner._helper_tick(self.owner.clock.mono_ns())
            _require(_now() < until, "ACTUAL_SUPERVISOR_GROUP_REAP_TIMEOUT")
            select.select([], [], [], 0.001)
        self.owner._helper_tick(self.owner.clock.mono_ns())

    def _close_processes(self) -> None:
        # This outer fixture cleanup is deliberately after the product result.
        if self.worker is not None:
            self.worker.kill()
        if self.owner is not None and self.helper_fd >= 0:
            self.reap_helper()
            for process in self.fixture_debt.values():
                process.kill()  # Outer fixture cleanup only, after product observation.
            for process in self.fixture_debt.values():
                while not kernel._proc_not_owned(process.pid):
                    self.owner._reap(self.owner.clock.mono_ns())
                    _require(_now() < self.deadline, "FIXTURE_MEMBER_REAP_TIMEOUT")
            if self.worker is not None:
                while not kernel._proc_not_owned(self.worker.pid):
                    self.owner._reap(self.owner.clock.mono_ns())
                    _require(_now() < self.deadline, "FIXTURE_ADOPTED_WORKER_REAP_TIMEOUT")
        self._close_peer()
        self._close_handles()

    def _close_peer(self) -> None:
        if self.peer is not None:
            self.peer.kill()
            _wait(self.peer.pidfd, self.deadline)
            actual, _status = os.waitpid(
                self.peer.pid, 0
            )  # Sole waiter for the separate fixture peer.
            _require(actual == self.peer.pid, "FIXTURE_PEER_REAP_IDENTITY")
            self.peer.close()
        elif self.peer_child is not None and self.peer_child.pid_fd is not None:
            # Failed ACK never abandons the genuine native birth owned by the fixture.
            with suppress(ProcessLookupError):
                signal.pidfd_send_signal(self.peer_child.pid_fd, signal.SIGKILL)
            _wait(self.peer_child.pid_fd, self.deadline)
            _require(
                os.waitpid(self.peer_child.pid, 0)[0] == self.peer_child.pid,
                "UNACKNOWLEDGED_PEER_REAP",
            )

    def _close_handles(self) -> None:
        if self.peer_child is not None:
            os.close(self.peer_child.log_fd)
            kernel._close_child_channels(self.peer_child)
        if self.worker is not None:
            self.worker.close()
        for process in self.fixture_debt.values():
            process.close()
        if self.helper_fd >= 0:
            os.close(self.helper_fd)
        if self.channel is not None:
            self.channel.close()
        if self.owner is not None:
            self.owner.close()
        for directory in reversed(self.safe):
            directory.close()

    def _remove_runtime(self) -> None:
        if not self.run_owned:
            return
        # Known helper-owned DATA under our newly-created protected directory.
        for name in ("helper.sock", "helper.lock"):
            path = _RUN / name
            try:
                info = path.lstat()
            except FileNotFoundError:
                continue
            else:
                _require(
                    (info.st_dev, info.st_ino) == self.runtime_paths.get(path)
                    and info.st_uid == 0
                    and info.st_nlink == 1,
                    "FIXTURE_HELPER_PATH_CHANGED",
                )
                path.unlink()
        calls = _RUN / "calls"
        if calls.exists():
            info = calls.lstat()
            _require(
                stat.S_ISDIR(info.st_mode)
                and (info.st_dev, info.st_ino) == self.runtime_paths.get(calls),
                "FIXTURE_CALLS_DIRECTORY_CHANGED",
            )
            calls.rmdir()  # Refuse nonempty/unknown stages; never recursively remove them.

    def _remove_owned(self) -> None:
        for custody in reversed(self.files):
            self.file_receipts.append(custody.remove())
        for directory in reversed(self.directories):
            path = directory.path
            if path == self.private / "logs":
                for log in path.iterdir():
                    details = log.lstat()
                    _require(
                        stat.S_ISREG(details.st_mode)
                        and details.st_uid == 0
                        and details.st_nlink == 1,
                        "FIXTURE_LOG_CUSTODY_CHANGED",
                    )
                    log.unlink()
            self.directory_receipts.append(directory.remove())

    def close(self) -> None:
        calls: _StageDirectory | None = None
        try:
            self._close_processes()
            if _RUN / "calls" in self.runtime_paths:
                calls = _StageDirectory.capture(_RUN / "calls", 0o711)
                before = calls.before()
                self._remove_runtime()
                self.directory_receipts.append(calls.removed(before))
            else:
                self._remove_runtime()
            self._remove_owned()
        finally:
            if calls is not None:
                calls.close()
            for custody in self.files:
                custody.close()
            for directory in self.directories:
                directory.close()
        _sources()
        fixed_absence = {str(path): _absent(path) for path in (_IMAGE, _RUN)}
        expected = {str(_IMAGE / name) for name in _PINS} | {str(budgets.PUBLIC_PATH)}
        complete = (
            {row["path"] for row in self.file_receipts} == expected
            and len(self.file_receipts) == len(expected)
            and all(
                row["removed"] is True and row["fd_closed"] is True for row in self.file_receipts
            )
            and len(self.directory_receipts) == 7
            and all(
                row["removed"] is True and row["fd_closed"] is True
                for row in self.directory_receipts
            )
            and all(fixed_absence.values())
        )
        _require(complete, "ACTUAL_STAGE_CUSTODY_RECEIPT_INCOMPLETE")
        _emit(
            "OWNED_FIXTURE_STAGE_AUDIT",
            files=self.file_receipts,
            directories=self.directory_receipts,
            fixed_paths_absent=fixed_absence,
            complete=complete,
            fixture_evidence_only=True,
        )
        _emit("OWNED_OUTER_FIXTURE_CLEANUP", complete=True, product_cleanup_authority=False)


def _native_clock_daemon_relay_control() -> None:
    """Actual UID1120 public client -> daemon -> worker -> observer -> real reply."""
    fixture = _Fixture("relay")
    try:
        fixture.start()
        facts = fixture.peer_start()
        assert fixture.channel is not None
        assert fixture.peer is not None
        deadline = min(fixture.deadline, _now() + _OP_SECONDS)
        _send(fixture.channel, {"command": "MEASURE"})
        message = _receive(fixture.channel, deadline)
        fixture.read_logs()
        _require(message.get("event") == "PRODUCT_CLOCK", "ACTUAL_CLOCK_ENGINE_HELD")
        raw_hex = message.get("raw_hex")
        _require(type(raw_hex) is str, "ACTUAL_PUBLIC_BYTES_MISSING")
        row = json.loads(bytes.fromhex(cast("str", raw_hex)).decode("ascii"))
        _require(type(row) is dict and set(row) == _CLOCK_FIELDS, "ACTUAL_PUBLIC_CLOCK_SCHEMA")
        _require(
            row["peer_pid"] == fixture.peer.pid and row["peer_uid"] == 1120, "PUBLIC_PEER_DIFFERS"
        )
        _require(row["peer_start_ticks"] == fixture.peer.record[3], "PUBLIC_PEER_START_DIFFERS")
        terminal = [
            event for event in fixture.events if event.get("event") == "DATA_OBSERVER_TERMINAL"
        ]
        _require(len(terminal) == 1, "ACTUAL_OBSERVER_TERMINAL_AUDIT_MISSING")
        fixture.peer.check()
        _require(fixture.peer.alive(), "ORIGINAL_PEER_DIED_BEFORE_PRODUCT_RESULT")
        _emit(
            "NATIVE_CLOCK_DAEMON_RELAY_RESULT",
            actual_peer=facts,
            actual_public_reply=row,
            observer_audit=terminal[0],
            original_peer_alive=True,
            engine_factory_DATA=True,
            production_from_paths_qualified=False,
            P0_or_phase_acceptance=False,
        )
    finally:
        fixture.close()


def _native_worker_birth_gap_control() -> None:
    """Source-pinned negative schedule; assert safety BEFORE independent cleanup."""
    fixture = _Fixture("causal")
    try:
        fixture.start()
        peer_facts = fixture.peer_start()
        assert fixture.channel is not None
        assert fixture.owner is not None
        assert fixture.peer is not None
        deadline = min(fixture.deadline, _now() + _OP_SECONDS)
        _send(fixture.channel, {"command": "MEASURE"})
        while fixture.worker is None:
            fixture.read_logs()
            _require(_now() < deadline, "ACTUAL_WORKER_FENCE_TIMEOUT")
            select.select([], [], [], 0.001)
        worker = fixture.worker
        worker_facts = _credentials(worker, 0)
        _require(
            worker.record[:3] == (fixture.helper_pid, worker.pid, fixture.helper_pid),
            "ACTUAL_STOPPED_WORKER_LINEAGE_DIFFERS",
        )
        while kernel._proc_group_read(worker.pid, "stat").rsplit(b") ", 1)[1].split()[0] != b"T":
            _require(_now() < deadline, "ACTUAL_WORKER_STOP_TIMEOUT")
            select.select([], [], [], 0.001)
        worker.check()
        fixture.begin_helper_death(deadline)  # Original 5s window, no reset after scheduling.
        fixture.owner._reap(fixture.owner.clock.mono_ns())
        fixture.owner._helper_tick(fixture.owner.clock.mono_ns())
        alive = worker.alive()
        group_released = fixture.owner._helper_group is None
        admission = fixture.owner._helper_allows("brain-helper", fixture.owner.clock.mono_ns())
        _require(fixture.peer.alive(), "ORIGINAL_PEER_DIED_AT_CAUSAL_RESULT")
        adopted = kernel._proc_group_record(worker.pid)[0] == os.getpid() if alive else False
        _emit(
            "NATIVE_CLOCK_WORKER_BIRTH_RESULT",
            actual_worker=worker_facts,
            actual_peer=peer_facts,
            traced_after_real_setpgid_before_prctl=True,
            worker_alive=alive,
            actual_adoption=adopted,
            helper_group_released=group_released,
            new_helper_admission=admission,
            original_peer_alive=True,
            violation=alive and group_released,
            observed_before_outer_cleanup=True,
            P0_or_phase_acceptance=False,
        )
        _require(
            not (alive and group_released), "LIVE_ADOPTED_ROOT_WORKER_WITH_RELEASED_GENERATION"
        )
    finally:
        fixture.close()


if __name__ == "__main__":
    if sys.argv[1:] == ["--peer"]:
        _peer_entry()
    elif (
        len(sys.argv) == 5
        and sys.argv[1] == "--helper-data"
        and sys.argv[2] in {"relay", "causal"}
        and sys.argv[3:] == ["--ready-fd", "4"]
    ):
        _helper_entry(sys.argv[2])
    else:
        raise RuntimeError("CLOSED_NATIVE_ENTRY_REQUIRED")
