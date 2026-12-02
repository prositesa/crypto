# ruff: noqa: INP001
"""Closed real-Linux IR26 controls; no pytest skip or production approval claim.

Core journal lineage, profile/approval projection and the tiny CLI program are
explicit DATA. Native identities, RO alias, custody/claim, helper control/ACK,
process cleanup, raw wait status and EOF all use unchanged actual owners.
"""

from __future__ import annotations

import ast
import asyncio
import errno
import hashlib
import importlib.util
import json
import os
import select
import shutil
import signal
import socket
import stat
import struct
import sys
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn, cast

if TYPE_CHECKING:
    from types import ModuleType

    from deploy.router import brain_spawn_helper as helper_types

REPO = Path(__file__).resolve().parents[3]
if __name__ == "__main__":
    sys.path[:0] = [str(REPO), str(REPO / "src")]

from deploy.router import brain_runtime_policy as budgets  # noqa: E402
from deploy.router import supervisor as kernel  # noqa: E402
from tests.unit.deploy import test_brain_clock_daemon_relay as assets  # noqa: E402
from tests.unit.deploy import test_brain_spawn_helper as native  # noqa: E402

from trader_domain.clock import SystemClock  # noqa: E402

_PINS = {
    "brain_spawn_helper.py": "8379e05f82b986ddf31c46d3088aab3afd5b42122cbb556e3787829233e552db",
    "brain_account_homes.py": "1764b7a80251c7f4c377bcf7128c2201ee29dfbf349fc2fe5c4cd714a9aac9e8",
    "brain_root_policy.py": "9db5694a2ef0ea865868065fb906600a4f77779390822e467fd5c88ab049f0ad",
    "brain_clock_probe.py": "591f89c453aaae165759a8f8b759b02efd4d6304f7db64e1a61c22ed996787b1",
    "brain_startup_coordinator.py": (
        "50d4cf1fe9b8483743b43340e366aa2fc1ea454b4e6015e8a6500f1600760ce5"
    ),
}
_IMAGE = Path("/usr/local/lib/trader-vps")
_RUN = Path("/run/brain")
_HOME = Path("/home/ai")
_CATALOG = Path("/data/brain/account-homes")
_CONTEXT = Path("/run/trader-brain-context")
_ACCOUNT = "acc_" + "0" * 26
_PROVIDER = "claude_cli"
_REFERENCE = "status/claude_cli.json"
_CAP = 8192
_SECONDS = 5.0
_ERROR_CLASSES = frozenset(
    {
        "AssertionError",
        "HelperFailureError",
        "HelperHeldError",
        "HelperError",
        "ConnectionResetError",
        "ConnectionAbortedError",
        "BrokenPipeError",
        "BlockingIOError",
        "TimeoutError",
        "OSError",
        "ValueError",
        "TypeError",
        "CancelledError",
        "ExceptionGroup",
        "BaseExceptionGroup",
        "UNKNOWN",
    }
)


def _need(value: object, code: str) -> None:
    if not value:
        raise AssertionError(code)


def _raw(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
    ).encode("ascii")


def _emit(event: str, **value: object) -> None:
    print(json.dumps({"event": event, **value}, sort_keys=True), flush=True)  # noqa: T201 -- Closed native evidence only.


def _integer(value: object) -> int:
    _need(type(value) is int and value > 0, "NATIVE_INTEGER_REQUIRED")
    return cast("int", value)


def _send(channel: socket.socket, value: dict[str, object]) -> None:
    data = _raw(value)
    _need(len(data) <= _CAP and channel.send(data) == len(data), "PRIVATE_DATA_SEND_REFUSED")


def _receive(channel: socket.socket) -> dict[str, object]:
    _need(select.select([channel], [], [], _SECONDS)[0], "PRIVATE_DATA_DEADLINE")
    raw, ancillary, flags, _ = channel.recvmsg(
        _CAP + 1, socket.CMSG_SPACE(16), socket.MSG_CMSG_CLOEXEC
    )
    for level, kind, data in ancillary:
        if (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS):
            for (descriptor,) in struct.iter_unpack("i", data[: len(data) - len(data) % 4]):
                os.close(descriptor)
    if not (not ancillary and not flags & ~int(socket.MSG_CMSG_CLOEXEC) and 0 < len(raw) <= _CAP):
        _emit(
            "IR26_PRIVATE_FRAME_FAILURE",
            raw_length=len(raw),
            flags=int(flags),
            ancillary_count=len(ancillary),
            eof=not raw and not ancillary and not flags & ~int(socket.MSG_CMSG_CLOEXEC),
        )
    _need(
        not ancillary and not flags & ~int(socket.MSG_CMSG_CLOEXEC) and 0 < len(raw) <= _CAP,
        "PRIVATE_DATA_FRAMING_REFUSED",
    )
    value = json.loads(raw.decode("ascii"))
    _need(type(value) is dict, "PRIVATE_DATA_OBJECT_REQUIRED")
    return cast("dict[str, object]", value)


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    _need(spec is not None and spec.loader is not None, "PROTECTED_LOADER_REQUIRED")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _mounts() -> dict[str, object]:
    rows = [line.split() for line in Path("/proc/self/mountinfo").read_bytes().splitlines()]
    selected = []
    for target, readonly in ((b"/scratch", False), (str(_CONTEXT).encode(), True)):
        found = [row for row in rows if len(row) > 6 and row[4] == target]
        _need(len(found) == 1 and b"-" in found[0], "DISTINCT_CONTEXT_MOUNT_REQUIRED")
        row = found[0]
        _need((b"ro" in row[5].split(b",")) is readonly, "NATIVE_MOUNT_ACCESS_REFUSED")
        selected.append(row)
    a, b = (Path("/scratch").stat(), _CONTEXT.stat())
    _need(
        (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino) and selected[0][0] != selected[1][0],
        "SAME_VOLUME_DISTINCT_MOUNTS_REQUIRED",
    )
    _need(
        (b.st_uid, b.st_gid, stat.S_IMODE(b.st_mode)) == (0, 0, 0o755),
        "CONTEXT_ROOT_CUSTODY_REQUIRED",
    )
    try:
        descriptor = os.open(
            _CONTEXT / "root-write-must-fail", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600
        )
    except OSError as error:
        _need(error.errno == errno.EROFS, "ROOT_RO_WRITE_DENIAL_REQUIRED")
    else:
        os.close(descriptor)
        raise AssertionError("ROOT_RO_VIEW_WAS_WRITABLE")
    return {
        "rw_mount_id": int(selected[0][0]),
        "ro_mount_id": int(selected[1][0]),
        "device": b.st_dev,
        "inode": b.st_ino,
        "root_uid": b.st_uid,
        "root_gid": b.st_gid,
        "root_mode": b.st_mode,
        "root_write_errno": errno.EROFS,
    }


def _core_entry() -> NoReturn:
    channel = socket.socket(fileno=3)
    _need(os.getresuid() == os.getresgid() == (1001, 1001, 1001), "ACTUAL_CORE_UID_REQUIRED")
    _send(
        channel, {"event": "CORE_ACK", "pid": os.getpid(), "uid": os.getuid(), "gid": os.getgid()}
    )
    owned: dict[str, tuple[int, int]] = {}
    while True:
        message = _receive(channel)
        command = message.get("command")
        if command == "EXIT":
            channel.close()
            os._exit(0)
        folder = message.get("folder")
        _need(folder in {"login", "status"}, "FIXED_CORE_FOLDER_REQUIRED")
        directory = Path("/scratch") / cast("str", folder)
        name = "claude_cli.json"
        parent = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            if command == "PUBLISH":
                raw_hex = message.get("raw_hex")
                _need(type(raw_hex) is str, "CORE_DATA_BYTES_REQUIRED")
                data = bytes.fromhex(cast("str", raw_hex))
                _need(0 < len(data) <= _CAP, "CORE_DATA_BOUND")
                descriptor = os.open(
                    name,
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                    0o444,
                    dir_fd=parent,
                )
                try:
                    with os.fdopen(descriptor, "wb", closefd=False) as output:
                        output.write(data)
                        output.flush()
                    os.fchmod(descriptor, 0o444)
                    os.fsync(descriptor)
                    stamp = os.fstat(descriptor)
                    _need(
                        (stamp.st_uid, stamp.st_gid, stamp.st_nlink, stat.S_IMODE(stamp.st_mode))
                        == (1001, 1001, 1, 0o444),
                        "CORE_PUBLICATION_CUSTODY",
                    )
                    owned[cast("str", folder)] = (stamp.st_dev, stamp.st_ino)
                finally:
                    os.close(descriptor)
                os.fsync(parent)
                _send(
                    channel,
                    {
                        "event": "PUBLISHED",
                        "sha256": hashlib.sha256(data).hexdigest(),
                        "inode": stamp.st_ino,
                    },
                )
            else:
                _need(command == "RETIRE" and folder in owned, "CORE_OWN_RETIRE_REQUIRED")
                stamp = os.stat(name, dir_fd=parent, follow_symlinks=False)
                _need(
                    (stamp.st_dev, stamp.st_ino) == owned[cast("str", folder)],
                    "CORE_RETIRE_IDENTITY_CHANGED",
                )
                os.unlink(name, dir_fd=parent)
                os.fsync(parent)
                _send(channel, {"event": "RETIRED", "inode": stamp.st_ino})
        finally:
            os.close(parent)


def _peer_entry() -> NoReturn:  # noqa: PLR0915 -- Single isolated real-client lifecycle.
    from trader_safebox.attestd.helper_client import HandoffKind, HelperClient, HelperFailureError  # noqa: PLC0415
    from trader_safebox.vault.clock import SystemClock as SafeClock  # noqa: PLC0415

    _need(os.getresuid() == os.getresgid() == (1120, 1120, 1120), "ACTUAL_PEER_UID_REQUIRED")
    channel = socket.socket(fileno=3)
    _send(
        channel, {"event": "PEER_ACK", "pid": os.getpid(), "uid": os.getuid(), "gid": os.getgid()}
    )
    message = _receive(channel)
    raw_hex = message.get("raw_hex")
    _need(
        message.get("command") == "START" and type(raw_hex) is str, "STATUS_DATA_REQUEST_REQUIRED"
    )

    async def run() -> None:
        from trader_safebox.attestd.transport_policy import load  # noqa: PLC0415

        policy = load()
        client = HelperClient(
            SafeClock(),
            frame_timeout_ms=policy.frame_timeout_ms,
            cleanup_timeout_ms=policy.helper_cleanup_timeout_ms,
        )
        # Profile/Core request projection DATA; actual _start auth/handoff/session is unchanged.
        session = await client._start(bytes.fromhex(cast("str", raw_hex)), HandoffKind.CALL, 5000)
        stdin, stdout, stderr = session.take_descriptors()
        try:
            _need(select.select([stdout], [], [], _SECONDS)[0], "CLI_NATIVE_REPORT_DEADLINE")
            info = bytearray()
            while b"\n" not in info:
                _need(select.select([stdout], [], [], _SECONDS)[0], "CLI_NATIVE_REPORT_DEADLINE")
                part = os.read(stdout, _CAP)
                _need(part, "CLI_NATIVE_REPORT_EOF")
                info.extend(part)
                _need(len(info) <= _CAP, "CLI_NATIVE_REPORT_BOUND")
            facts = json.loads(info.decode("ascii"))
            _need(type(facts) is dict, "CLI_NATIVE_REPORT_REQUIRED")
            _send(channel, {"event": "CLI_READY", "facts": facts})
            _need(_receive(channel) == {"command": "GO"}, "CLI_RELEASE_REQUIRED")
            os.write(stdin, b"G")
            os.close(stdin)
            stdin = -1
            _need(_receive(channel) == {"command": "CANCEL"}, "ACTUAL_CANCEL_REQUIRED")
            failure = None
            terminal = None
            try:
                terminal = await session.cancel_and_wait()
            except HelperFailureError as error:
                failure = error
            _need(session._complete, "ACTUAL_HELPER_TERMINAL_EOF_REQUIRED")
            _need(
                os.read(stdout, _CAP) == os.read(stderr, _CAP) == b"", "OWNED_OUTPUT_DRAIN_REQUIRED"
            )
            payload, ancillary, flags, _ = session.connection.recvmsg(
                1, socket.CMSG_SPACE(16), socket.MSG_CMSG_CLOEXEC
            )
            _need(
                not payload and not ancillary and not flags & ~int(socket.MSG_CMSG_CLOEXEC),
                "INDEPENDENT_PUBLIC_EOF_REQUIRED",
            )
            peer = struct.unpack(
                "3i", session.connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
            )
            if failure is not None:
                value: dict[str, object] = {
                    "type": "helper.failure",
                    "code": failure.code,
                    "cleanup": failure.cleanup,
                    "wait_status": failure.wait_status,
                }
            else:
                assert terminal is not None
                value = {
                    "type": "helper.exit",
                    "reason": terminal.reason,
                    "cleanup": "COMPLETE",
                    "wait_status": terminal.wait_status,
                }
            _send(
                channel,
                {
                    "event": "RESULT",
                    "terminal": value,
                    "eof": True,
                    "session_complete": session._complete,
                    "root_peer": list(peer),
                },
            )
            _need(_receive(channel) == {"command": "EXIT"}, "PEER_RETAIN_UNTIL_RESULT_REQUIRED")
        except BaseException as error:
            _report_peer_failure(channel, error, session._complete, session._cancel_sent)
            raise
        finally:
            for descriptor in (stdin, stdout, stderr):
                if descriptor >= 0:
                    os.close(descriptor)
            await session.close()
            client.close_identity()

    asyncio.run(run())
    channel.close()
    os._exit(0)


def _public_stream() -> socket.socket:
    connection: socket.socket | None = None
    try:
        for entry in Path("/proc/self/fd").iterdir():
            candidate = None
            try:
                descriptor = int(entry.name)
                if not stat.S_ISSOCK(os.fstat(descriptor).st_mode):
                    continue
                candidate = socket.socket(fileno=os.dup(descriptor))
                if candidate.family == socket.AF_UNIX and candidate.type == socket.SOCK_STREAM:
                    _pid, uid, gid = struct.unpack(
                        "3i", candidate.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
                    )
                    if uid == gid == 1120:
                        _need(connection is None, "EXACT_ONE_NATIVE_PUBLIC_STREAM_REQUIRED")
                        connection, candidate = candidate, None
            except OSError:
                continue
            finally:
                if candidate is not None:
                    candidate.close()
        _need(connection is not None, "NATIVE_PUBLIC_STREAM_REQUIRED")
        assert connection is not None
    except BaseException:
        if connection is not None:
            connection.close()
        raise
    else:
        return connection


class _ProjectionData:
    """Not RootPolicy: approval/table/profile/CLI program are explicit fixture DATA.

    Unchanged RootPolicy builders and status_fence invoke real AccountHomes,
    native clock, retained RO Core bytes, held custody and durable claim. There
    is no root.trust artifact, signature/human decision or provider readiness.
    """

    protocol_version = 1

    def __init__(self, module: ModuleType, root: Path) -> None:
        self.module = module
        self.helper = module.helper
        self.account_homes = module.accounts.AccountHomes(module._AccountMeasurements())
        self.clock_limits = module._clock_budgets()
        self.root = root
        self.binary = root / "bin/synthetic-cli"
        self.pin = hashlib.sha256(self.binary.read_bytes()).hexdigest()
        self.profile = module._Profile(
            _PROVIDER,
            1101,
            self.binary,
            "fixture-DATA",
            self.pin,
            5000,
            ("--status",),
            (
                ("HOME", "{home}"),
                ("TMPDIR", "{tmp}"),
                ("PATH", "/usr/bin:/bin"),
                ("LANG", "C.UTF-8"),
            ),
            "[A-Za-z0-9_.-]+",
            "STDIN",
            (),
            (("STATUS", ("--status",)),),
            None,
        )

    def _current(self) -> None:
        self.helper._root_file(self.binary)
        _need(
            hashlib.sha256(self.binary.read_bytes()).hexdigest() == self.pin,
            "OBSERVED_FIXTURE_BINARY_CHANGED",
        )

    def _selected(self, provider: str) -> object:
        self._current()
        _need(provider == _PROVIDER, "FIXTURE_PROVIDER_REQUIRED")
        return self.profile

    def resolve(self, request: bytes) -> helper_types.Launch:
        return cast("helper_types.Launch", self.module.RootPolicy.resolve(self, request))

    def _status(self, value: dict[str, object], profile: object) -> helper_types.Launch:
        return cast("helper_types.Launch", self.module.RootPolicy._status(self, value, profile))

    def _bound_launch(
        self, value: dict[str, object], launch: helper_types.Launch
    ) -> helper_types.Launch:
        return cast(
            "helper_types.Launch", self.module.RootPolicy._bound_launch(self, value, launch)
        )

    def verify_tree(self, launch: helper_types.Launch) -> None:
        self._current()
        _need(
            launch.binary == self.binary and launch.tree_sha256 == self.pin,
            "ACTUAL_DATA_BINARY_PIN_DIFFERS",
        )
        _need(launch.account_context is not None, "ACTUAL_CONTEXT_REQUIRED")
        self.account_homes.check_context(launch.account_context)
        if launch.home_custody is not None:
            launch.home_custody.check()

    def prepare_account(self, launch: helper_types.Launch, lease_fd: int) -> helper_types.Launch:
        result = cast(
            "helper_types.Launch", self.module.RootPolicy.prepare_account(self, launch, lease_fd)
        )
        self.helper._require_lock(lease_fd)
        stamp = os.fstat(lease_fd)
        home = result.home.stat()
        _emit(
            "CUSTODY_READY",
            worker_pid=os.getpid(),
            lease_identity=[
                stamp.st_dev,
                stamp.st_ino,
                stamp.st_uid,
                stamp.st_gid,
                stamp.st_mode,
                stamp.st_nlink,
            ],
            home_identity=[home.st_dev, home.st_ino, home.st_uid, home.st_gid, home.st_mode],
        )
        return result

    def render(
        self, launch: helper_types.Launch, paths: helper_types.RunPaths
    ) -> helper_types.Invocation:
        return cast("helper_types.Invocation", self.module.RootPolicy.render(self, launch, paths))

    def status_timeout(self, launch: helper_types.Launch) -> int:
        return cast("int", self.module.RootPolicy.status_timeout(self, launch))

    def status_fence(self, launch: helper_types.Launch) -> None:
        _emit("POST_FENCE", worker_pid=os.getpid(), root_uid=os.getuid())
        deadline = SystemClock().monotonic_ns() + min(5000, self.clock_limits[0]) * 1_000_000
        connection = _public_stream()
        _need(connection is not None, "NATIVE_PUBLIC_STREAM_REQUIRED")
        assert connection is not None
        try:
            while (
                not (self.root / "fence-ready").exists()
                or not select.select([connection], [], [], 0)[0]
            ):
                _need(SystemClock().monotonic_ns() < deadline, "FENCE_SCHEDULE_DEADLINE")
                select.select([], [], [], 0.001)
            _need(
                connection.recv(2, socket.MSG_PEEK | socket.MSG_DONTWAIT) == b"C",
                "ACTUAL_C_QUEUED_AFTER_EXIT_REQUIRED",
            )
            pid, uid, gid = struct.unpack(
                "3i", connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
            )
            _emit("C_QUEUED", peer_pid=pid, peer_uid=uid, peer_gid=gid)
            self.module.RootPolicy.status_fence(self, launch)
        finally:
            connection.close()


def _daemon_entry(root: Path) -> NoReturn:
    module = _load("_ir26_root_policy", _IMAGE / "brain_root_policy.py")
    policy = _ProjectionData(module, root)
    helper = module.helper
    signal.signal(signal.SIGTERM, helper._daemon_shutdown)
    lock = helper._daemon_lock(_RUN)
    try:
        helper._accept_loop(
            _RUN / "helper.sock", _RUN / "calls", lock, policy, helper.MonotonicClock()
        )
    except SystemExit:
        os._exit(0)
    except BaseException:  # noqa: BLE001 -- fixed error only, never source/account data.
        os._exit(70)
    finally:
        os.close(lock)
    os._exit(70)


def _role(role: str) -> tuple[kernel.Child, socket.socket]:
    parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET | socket.SOCK_CLOEXEC)
    try:
        specification = kernel.ServiceSpec(
            role,
            (sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--" + role),
            Path("/"),
            (1110,) if role == "attestd" else (),
        )
        process = kernel._fork_exec(
            specification.command(),
            Path("/"),
            specification.environment(),
            child.fileno(),
            track_pidfd=True,
        )
    except BaseException:
        parent.close()
        raise
    finally:
        child.close()
    return process, parent


def _reap(process: kernel.Child) -> int:
    _need(process.pid_fd is not None, "ACTUAL_OWNED_PIDFD_REQUIRED")
    assert process.pid_fd is not None
    _need(select.select([process.pid_fd], [], [], _SECONDS)[0], "OWNED_PROCESS_REAP_DEADLINE")
    pid, status = os.waitpid(process.pid, 0)
    _need(pid == process.pid, "OWNED_PROCESS_REAP_IDENTITY")
    os.close(process.pid_fd)
    os.close(process.log_fd)
    return status


def _case(*, early: bool) -> None:  # noqa: C901, PLR0912, PLR0915 -- Bounded single native lifecycle; no foreign ownership.
    _need(
        sys.platform == "linux" and os.getresuid() == os.getresgid() == (0, 0, 0),
        "ACTUAL_ROOT_REQUIRED",
    )
    _need(sys.dont_write_bytecode, "BYTECODE_DISABLED_REQUIRED")
    kernel.harden_root()
    descriptor = os.open("/scratch", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        stamp = os.fstat(descriptor)
        _need(stamp.st_uid == stamp.st_gid == 0, "OWNED_VOLUME_ROOT_REQUIRED")
        os.fchmod(descriptor, 0o755)
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    mount = _mounts()
    files: list[assets._StageFile] = []
    directories: list[assets._StageDirectory] = []
    for path in (_IMAGE, _RUN, _HOME, _CATALOG):
        _need(not path.exists(), "FIXED_FIXTURE_PATH_MUST_BE_ABSENT")
    fixture = native._root_fixture()
    core = peer = daemon = None
    core_channel = peer_channel = None
    pinned: list[assets._PinnedProcess] = []
    product = None
    try:
        for path, mode in ((_IMAGE, 0o755), (_RUN, 0o711), (_RUN / "calls", 0o711), (_HOME, 0o755)):
            path.mkdir(mode=mode)
            path.chmod(mode)
            directories.append(assets._StageDirectory.capture(path, mode))
        for name, pin in _PINS.items():
            data = (REPO / "deploy/router" / name).read_bytes()
            _need(hashlib.sha256(data).hexdigest() == pin, "FROZEN_SOURCE_REQUIRED")
            path = _IMAGE / name
            path.write_bytes(data)
            mode = 0o644 if name == "brain_startup_coordinator.py" else 0o555
            path.chmod(mode)
            files.append(assets._StageFile.capture(path, data, mode))
        budgets.publish()
        files.append(
            assets._StageFile.capture(budgets.PUBLIC_PATH, budgets.defaults().encode(), 0o444)
        )
        if not Path("/data").exists():
            Path("/data").mkdir(mode=0o755)
            Path("/data").chmod(0o755)
            directories.append(assets._StageDirectory.capture(Path("/data"), 0o755))
        for path in (Path("/data/brain"), _HOME / "claude"):
            _need(not path.exists(), "OWNED_PARENT_MUST_BE_ABSENT")
            path.mkdir(mode=0o700)
            if path == _HOME / "claude":
                os.chown(path, 1101, 1101)
            else:
                directories.append(assets._StageDirectory.capture(path, 0o700))
        for folder in ("login", "status"):
            path = Path("/scratch") / folder
            _need(not path.exists(), "CORE_DATA_FOLDER_MUST_BE_ABSENT")
            path.mkdir(mode=0o755)
            path.chmod(0o755)
            os.chown(path, 1001, 1001)
        core, core_channel = _role("core")
        _need(
            _receive(core_channel)
            == {"event": "CORE_ACK", "pid": core.pid, "uid": 1001, "gid": 1001},
            "ACTUAL_CORE_ACK_REQUIRED",
        )
        core_pin = assets._PinnedProcess.capture(core.pid)
        pinned.append(core_pin)
        core_facts = assets._credentials(core_pin, 1001)
        module = _load("_ir26_parent_policy", _IMAGE / "brain_root_policy.py")
        measurements = module._AccountMeasurements()
        stamp = measurements.measure()
        common: dict[str, object] = {
            "provider_id": _PROVIDER,
            "runner_uid": 1131,
            "account_id": _ACCOUNT,
            "core_signin_session_id": "sgn_" + "1" * 26,
            "account_add_record_hash": "a" * 64,
            "signin_admin_record_hash": "b" * 64,
            "boot_id": stamp.boot_id,
            "time_namespace": stamp.time_namespace,
            "issued_mono_ns": stamp.monotonic_ns,
            "expires_mono_ns": stamp.monotonic_ns + 300000 * 1_000_000,
            "start_nonce": "c" * 32,
        }
        login = _raw({"format": "brain.account-login-context.v1", **common})
        status = {
            "format": "brain.account-status-context.v1",
            "purpose": "POST_SIGNIN_STATUS",
            **common,
        }
        identity = {
            "format": "brain.post-signin-status-id.v1",
            **{
                name: status[name]
                for name in (
                    "provider_id",
                    "account_id",
                    "core_signin_session_id",
                    "signin_admin_record_hash",
                    "start_nonce",
                )
            },
        }
        status["operation_id"] = hashlib.sha256(_raw(identity)[:-1]).hexdigest()
        status_raw = _raw(status)
        shared = Path("/scratch/ir26-context.DATA.json")
        if early:
            _need(not shared.exists(), "FRESH_SHARED_CORE_DATA_REQUIRED")
            descriptor = os.open(
                shared, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o444
            )
            try:
                data = _raw({"login_hex": login.hex(), "status_hex": status_raw.hex()})
                with os.fdopen(descriptor, "wb", closefd=False) as output:
                    output.write(data)
                    output.flush()
                os.fchmod(descriptor, 0o444)
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
        else:
            descriptor = os.open(shared, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
            try:
                before = os.fstat(descriptor)
                _need(
                    (before.st_uid, before.st_gid, stat.S_IMODE(before.st_mode), before.st_nlink)
                    == (0, 0, 0o444, 1),
                    "SHARED_CORE_DATA_CUSTODY",
                )
                data = os.read(descriptor, _CAP + 1)
                _need(
                    0 < len(data) <= _CAP
                    and assets._full_stamp(os.fstat(descriptor)) == assets._full_stamp(before),
                    "SHARED_CORE_DATA_CHANGED",
                )
            finally:
                os.close(descriptor)
            values = json.loads(data)
            _need(
                type(values) is dict and set(values) == {"login_hex", "status_hex"},
                "SHARED_CORE_DATA_SCHEMA",
            )
            login = bytes.fromhex(values["login_hex"])
            status_raw = bytes.fromhex(values["status_hex"])
            status = json.loads(status_raw)
        for folder, raw in (("login", login), ("status", status_raw)):
            _send(core_channel, {"command": "PUBLISH", "folder": folder, "raw_hex": raw.hex()})
            response = _receive(core_channel)
            _need(
                response.get("event") == "PUBLISHED"
                and response.get("sha256") == hashlib.sha256(raw).hexdigest(),
                "ACTUAL_CORE_FSYNC_PUBLICATION_REQUIRED",
            )
        owner = module.accounts.AccountHomes(measurements)
        context = owner.resolve(
            _PROVIDER,
            _ACCOUNT,
            "LOGIN",
            "",
            "",
            "login/claude_cli.json",
            hashlib.sha256(login).hexdigest(),
        )
        lease = os.open(
            _RUN / "calls/claude_cli.lock", os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o600
        )
        try:
            os.fchmod(lease, 0o600)
            custody = owner.prepare_login(context, lease)
            custody.check()
            custody.close()
        finally:
            os.close(lease)
        _send(core_channel, {"command": "RETIRE", "folder": "login"})
        _need(_receive(core_channel).get("event") == "RETIRED", "LOGIN_DATA_RETIRE_REQUIRED")
        script = (
            "#!" + str(Path(sys.executable).resolve()) + "\n"
            "import json,os,sys\n"
            "assert sys.argv[1:]==['--status']\n"
            "print(json.dumps({'pid':os.getpid(),'parent':os.getppid(),"
            "'uid':os.getuid(),'gid':os.getgid(),'home':os.environ['HOME']}),flush=True)\n"
            "assert sys.stdin.buffer.read(1)==b'G'\n"
            "sys.exit(0)\n"
        )
        fixture.binary.write_text(script, encoding="utf-8", newline="\n")
        fixture.binary.chmod(0o755)
        specification = kernel.ServiceSpec(
            "brain-helper",
            (
                sys.executable,
                "-I",
                "-B",
                str(Path(__file__).resolve()),
                "--daemon",
                str(fixture.root),
            ),
            Path("/"),
        )
        daemon = kernel._fork_exec(
            specification.command(), Path("/"), specification.environment(), None, track_pidfd=True
        )
        daemon_pin = assets._PinnedProcess.capture(daemon.pid)
        pinned.append(daemon_pin)
        daemon_facts = assets._credentials(daemon_pin, 0)
        deadline = SystemClock().monotonic_ns() + 5_000_000_000
        while not (_RUN / "helper.sock").exists():
            _need(SystemClock().monotonic_ns() < deadline, "ACTUAL_DAEMON_LISTEN_DEADLINE")
            select.select([], [], [], 0.001)
        peer, peer_channel = _role("attestd")
        _need(
            _receive(peer_channel)
            == {"event": "PEER_ACK", "pid": peer.pid, "uid": 1120, "gid": 1120},
            "ACTUAL_PEER_ACK_REQUIRED",
        )
        peer_pin = assets._PinnedProcess.capture(peer.pid)
        pinned.append(peer_pin)
        peer_facts = assets._credentials(peer_pin, 1120)
        request = {
            "helper_mode": "CALL",
            "provider": _PROVIDER,
            "kind": "STATUS",
            "system": "",
            "prompt": "",
            "schema_id": "",
            "schema": "",
            "timeout_ms": 5000,
            "helper_version": 2,
            "account_id": _ACCOUNT,
            "context_ref": _REFERENCE,
            "context_sha256": hashlib.sha256(status_raw).hexdigest(),
        }
        _send(peer_channel, {"command": "START", "raw_hex": _raw(request)[:-1].hex()})
        ready = _receive(peer_channel)
        _need(
            ready.get("event") == "CLI_READY" and type(ready.get("facts")) is dict,
            "ACTUAL_CLI_READY_REQUIRED",
        )
        facts = cast("dict[str, object]", ready["facts"])
        cli = assets._PinnedProcess.capture(_integer(facts["pid"]))
        worker = assets._PinnedProcess.capture(_integer(facts["parent"]))
        pinned.extend((cli, worker))
        cli_facts = assets._credentials(cli, 1101)
        worker_facts = assets._credentials(worker, 0)
        _need(
            cli.record[0] == worker.pid and worker.record[0] == daemon.pid,
            "ACTUAL_WORKER_CHILD_LINEAGE_REQUIRED",
        )
        home = _HOME / "claude/accounts" / _ACCOUNT / "home"
        _need(
            facts
            == {"pid": cli.pid, "parent": worker.pid, "uid": 1101, "gid": 1101, "home": str(home)},
            "ACTUAL_CLI_HOME_DIFFERS",
        )
        _send(peer_channel, {"command": "GO"})
        events: list[dict[str, object]] = []
        buffer = bytearray()
        while not any(row.get("event") == "POST_FENCE" for row in events):
            _need(select.select([daemon.log_fd], [], [], _SECONDS)[0], "ACTUAL_POSTFENCE_DEADLINE")
            buffer.extend(os.read(daemon.log_fd, _CAP))
            _need(len(buffer) <= _CAP, "OWNED_DAEMON_LOG_BOUND")
            while b"\n" in buffer:
                line, _, rest = buffer.partition(b"\n")
                buffer[:] = rest
                value = json.loads(line)
                _need(type(value) is dict, "OWNED_EVENT_REQUIRED")
                events.append(value)
        _need(
            bool(select.select([cli.pidfd], [], [], 0)[0])
            and not Path(f"/proc/{cli.pid}").exists(),
            "ACTUAL_CLI_REAP_BEFORE_FENCE_REQUIRED",
        )
        status_path = _CONTEXT / _REFERENCE
        held_stamp = status_path.stat()
        _need(
            status_path.read_bytes() == status_raw
            and held_stamp.st_uid == held_stamp.st_gid == 1001,
            "IDENTICAL_STATUS_PERMIT_REQUIRED",
        )
        if early:
            _send(core_channel, {"command": "RETIRE", "folder": "status"})
            _need(
                _receive(core_channel).get("event") == "RETIRED" and not status_path.exists(),
                "ACTUAL_EARLY_CORE_UNLINK_REQUIRED",
            )
        (fixture.root / "fence-ready").write_bytes(b"ready\n")
        _send(peer_channel, {"command": "CANCEL"})
        reply = _receive(peer_channel)
        _forward_peer_failure(reply, early=early)
        _need(
            reply.get("event") == "RESULT"
            and reply.get("eof") is True
            and reply.get("session_complete") is True,
            "ACTUAL_TERMINAL_AND_EOF_REQUIRED",
        )
        deadline = SystemClock().monotonic_ns() + 5_000_000_000
        while not any(row.get("event") == "C_QUEUED" for row in events):
            _need(SystemClock().monotonic_ns() < deadline, "C_QUEUE_AUDIT_DEADLINE")
            _need(select.select([daemon.log_fd], [], [], _SECONDS)[0], "C_QUEUE_AUDIT_REQUIRED")
            buffer.extend(os.read(daemon.log_fd, _CAP))
            _need(len(buffer) <= _CAP, "OWNED_DAEMON_LOG_BOUND")
            while b"\n" in buffer:
                line, _, rest = buffer.partition(b"\n")
                buffer[:] = rest
                value = json.loads(line)
                _need(type(value) is dict, "OWNED_EVENT_REQUIRED")
                events.append(value)
        _need(len(events) == 3, "EXACT_CUSTODY_FENCE_C_EVENTS_REQUIRED")
        _need(
            events[0].get("event") == "CUSTODY_READY" and events[0].get("worker_pid") == worker.pid,
            "ACTUAL_LEASED_CUSTODY_REQUIRED",
        )
        _need(
            events[1:]
            == [
                {"event": "POST_FENCE", "worker_pid": worker.pid, "root_uid": 0},
                {"event": "C_QUEUED", "peer_pid": peer.pid, "peer_uid": 1120, "peer_gid": 1120},
            ],
            "NATIVE_POST_EXIT_C_ORDER_REQUIRED",
        )
        terminal = reply.get("terminal")
        _need(type(terminal) is dict, "ACTUAL_TERMINAL_REQUIRED")
        if early:
            _need(
                terminal
                == {
                    "type": "helper.failure",
                    "code": "EXECUTION_FAILED",
                    "cleanup": "COMPLETE",
                    "wait_status": 0,
                },
                "EARLY_UNLINK_POSTFENCE_FAILURE_REQUIRED",
            )
        else:
            _need(
                terminal
                == {
                    "type": "helper.exit",
                    "reason": "EXITED",
                    "cleanup": "COMPLETE",
                    "wait_status": 0,
                },
                "RETAINED_PERMIT_CLEAN_EXIT_REQUIRED",
            )
            current = status_path.stat()
            _need(
                (held_stamp.st_dev, held_stamp.st_ino) == (current.st_dev, current.st_ino)
                and status_path.read_bytes() == status_raw,
                "PERMIT_REWRITTEN_DURING_CANCEL",
            )
            _send(core_channel, {"command": "RETIRE", "folder": "status"})
            _need(
                _receive(core_channel).get("event") == "RETIRED" and not status_path.exists(),
                "POST_CLEANUP_OWNED_RETIRE_REQUIRED",
            )
        _need(not list((_RUN / "calls").glob("call-*")), "ACTUAL_RUN_CLEANUP_REQUIRED")
        claim_name = (
            hashlib.sha256(
                ("STATUS:" + _PROVIDER + ":" + cast("str", status["operation_id"])).encode()
            ).hexdigest()
            + ".json"
        )
        claim = _CATALOG / "claims" / claim_name
        _need(
            claim.is_file()
            and json.loads(claim.read_bytes())["context_sha256"]
            == hashlib.sha256(status_raw).hexdigest(),
            "DURABLE_STATUS_CLAIM_REQUIRED",
        )
        peer_pin.check()
        _need(peer_pin.alive(), "PEER_ALIVE_AT_PRODUCT_RESULT_REQUIRED")
        daemon_pin.check()
        core_pin.check()
        _need(daemon_pin.alive() and core_pin.alive(), "DAEMON_AND_CORE_ALIVE_AT_RESULT_REQUIRED")
        product = {
            "event": "IR26_ROOT_CANCEL_PRODUCT",
            "case": "early-unlink" if early else "retained",
            "terminal": terminal,
            "public_eof": True,
            "actual_peer": peer_facts,
            "actual_core": core_facts,
            "home_identity": [
                home.stat().st_dev,
                home.stat().st_ino,
                home.stat().st_uid,
                home.stat().st_gid,
                home.stat().st_mode,
            ],
            "actual_cli": cli_facts,
            "actual_worker": worker_facts,
            "actual_daemon": daemon_facts,
            "root_peer": reply["root_peer"],
            "native_mount": mount,
            "actual_exit_before_C_events": events,
            "permit_sha256": hashlib.sha256(status_raw).hexdigest(),
            "durable_claim_sha256": hashlib.sha256(claim.read_bytes()).hexdigest(),
            "run_removed": True,
            "permit_retired": True,
            "DATA_Core_report_approval_CLI": True,
            "full_factory_provider_P0": False,
        }
        _emit("IR26_ROOT_CANCEL_PRODUCT", **{k: v for k, v in product.items() if k != "event"})
    finally:
        errors: list[BaseException] = []
        for process, channel in ((peer, peer_channel), (core, core_channel)):
            if process is not None and channel is not None:
                try:
                    with suppress(OSError):
                        _send(channel, {"command": "EXIT"})
                    assert process.pid_fd is not None
                    if not select.select([process.pid_fd], [], [], _SECONDS)[0]:
                        signal.pidfd_send_signal(process.pid_fd, signal.SIGKILL)
                    role_status = _reap(process)
                    if product is not None:
                        _need(role_status == 0, "OWNED_ROLE_EXIT_REQUIRED")
                except BaseException as error:  # noqa: BLE001 -- retain cleanup debt; continue all owners.
                    errors.append(error)
                finally:
                    channel.close()
        if daemon is not None:
            try:
                assert daemon.pid_fd is not None
                if not select.select([daemon.pid_fd], [], [], 0)[0]:
                    signal.pidfd_send_signal(daemon.pid_fd, signal.SIGTERM)
                if not select.select([daemon.pid_fd], [], [], _SECONDS)[0]:
                    signal.pidfd_send_signal(daemon.pid_fd, signal.SIGKILL)
                _need(
                    select.select([daemon.pid_fd], [], [], _SECONDS)[0],
                    "OWNED_DAEMON_TERMINAL_REQUIRED",
                )
                # Hold the unreaped owned leader while inspecting adopted exact-SID children.
                for pid, record in kernel._native_children().items():
                    if pid != daemon.pid and record[2] == daemon.pid:
                        owned = assets._PinnedProcess.capture(pid)
                        try:
                            owned.kill()
                            _need(
                                select.select([owned.pidfd], [], [], _SECONDS)[0],
                                "OWNED_ADOPTED_TERMINAL_REQUIRED",
                            )
                            reaped, _status = os.waitpid(pid, 0)
                            _need(reaped == pid, "OWNED_ADOPTED_REAP_REQUIRED")
                        finally:
                            owned.close()
                daemon_status = _reap(daemon)
                if product is not None:
                    _need(daemon_status == 0, "OWNED_DAEMON_REAP_REQUIRED")
            except BaseException as error:  # noqa: BLE001 -- retain cleanup debt; continue all owners.
                errors.append(error)
        for owned_pin in pinned:
            try:
                owned_pin.close()
            except OSError as error:
                errors.append(error)
        for name in ("helper.sock", "helper.lock", "calls/claude_cli.lock"):
            try:
                (_RUN / name).unlink(missing_ok=True)
            except OSError as error:
                errors.append(error)
        for path in (_CATALOG, _HOME / "claude"):
            try:
                if path.exists():
                    shutil.rmtree(path)
            except OSError as error:
                errors.append(error)
        for folder in ("login", "status"):
            try:
                path = Path("/scratch") / folder
                if path.exists():
                    for child in path.iterdir():
                        _need(child.name == "claude_cli.json", "UNKNOWN_CORE_FIXTURE_FILE")
                        child.unlink()
                    path.rmdir()
            except (OSError, AssertionError) as error:
                errors.append(error)
        file_receipts = []
        directory_receipts = []
        for file_asset in reversed(files):
            try:
                file_receipts.append(file_asset.remove())
            except BaseException as error:  # noqa: BLE001 -- continue independent held descriptors.
                errors.append(error)
        for directory_asset in reversed(directories):
            try:
                directory_receipts.append(directory_asset.remove())
            except BaseException as error:  # noqa: BLE001 -- continue independent held descriptors.
                errors.append(error)
        try:
            shutil.rmtree(fixture.root)
        except OSError as error:
            errors.append(error)
        if errors:
            raise BaseExceptionGroup("OWNED_IR26_FIXTURE_CLEANUP_FAILED", errors)
        _need(product is not None, "PRODUCT_RESULT_MISSING")
        _emit(
            "IR26_ROOT_CANCEL_FIXTURE_CLEANUP",
            files=file_receipts,
            directories=directory_receipts,
            complete=True,
            native_authority=False,
        )


def _failure_sites(error: BaseException) -> dict[str, object]:
    """Code-only diagnosis; never inspect locals, exception arguments or text."""
    source = Path(__file__).resolve()
    data = source.read_bytes()
    _need(len(data) <= 65536, "DIAGNOSTIC_SOURCE_BOUND")
    tree = ast.parse(data.decode("utf-8"))
    nodes = list(ast.walk(tree))
    _need(len(nodes) <= 20000, "DIAGNOSTIC_AST_BOUND")
    functions = [
        (node.name, node.lineno, node.end_lineno)
        for node in nodes
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    reasons = [
        (node.lineno, node.end_lineno, node.args[1].value)
        for node in nodes
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "_need"
        and len(node.args) == 2
        and isinstance(node.args[1], ast.Constant)
        and isinstance(node.args[1].value, str)
        and node.args[1].value.isascii()
        and node.args[1].value.replace("_", "").isalnum()
        and node.args[1].value.isupper()
        and len(node.args[1].value) <= 96
    ]
    _need(len(functions) <= 256 and len(reasons) <= 256, "DIAGNOSTIC_SITE_BOUND")
    chain: list[dict[str, object]] = []
    seen: set[int] = set()
    current: BaseException | None = error
    truncated = False
    while current is not None and len(chain) < 4 and id(current) not in seen:
        seen.add(id(current))
        trace = current.__traceback__
        frames: list[dict[str, object]] = []
        scanned = 0
        while trace is not None and scanned < 64:
            code, line = trace.tb_frame.f_code, trace.tb_lineno
            allowed = [
                name
                for name, start, end in functions
                if end is not None and name == code.co_name and start <= line <= end
            ]
            if code.co_filename == str(source) and allowed and len(frames) < 8:
                literal = [
                    reason
                    for start, end, reason in reasons
                    if end is not None and start <= line <= end
                ]
                frames.append(
                    {
                        "source": "tests/unit/deploy/test_brain_status_cancel_native.py",
                        "function": code.co_name,
                        "line": line,
                        "literal_reason": literal[0] if len(literal) == 1 else None,
                    }
                )
            trace = trace.tb_next
            scanned += 1
        truncated |= trace is not None
        chain.append({"frames": frames})
        current = current.__context__
    return {
        "available": True,
        "source_sha256": hashlib.sha256(data).hexdigest(),
        "chain": chain,
        "truncated": truncated or current is not None,
    }


def _case_process(*, early: bool) -> None:
    reader, writer = os.pipe2(os.O_CLOEXEC)
    pid = os.fork()
    if pid == 0:
        try:
            os.close(reader)
            os.setsid()
            os.dup2(writer, 1)
            os.dup2(writer, 2)
            os.close(writer)
            _case(early=early)
        except BaseException as error:  # noqa: BLE001 -- fixed class only, no arbitrary fixture data.
            try:
                diagnosis = _failure_sites(error)
            except BaseException:  # noqa: BLE001 -- diagnosis never replaces the actual error.
                diagnosis = {"available": False}
            _emit(
                "IR26_CASE_ERROR",
                case="early-unlink" if early else "retained",
                error_class=type(error).__name__,
                diagnosis=diagnosis,
            )
            os._exit(1)
        os._exit(0)
    os.close(writer)
    pidfd = os.pidfd_open(pid)
    raw = bytearray()
    eof = False
    status = None
    deadline = SystemClock().monotonic_ns() + 40_000_000_000
    try:
        while not eof or not select.select([pidfd], [], [], 0)[0]:
            _need(SystemClock().monotonic_ns() < deadline, "OWNED_CASE_DEADLINE")
            if not eof and select.select([reader], [], [], 0.01)[0]:
                data = os.read(reader, _CAP)
                if not data:
                    eof = True
                raw.extend(data)
                _need(len(raw) <= 131072, "OWNED_CASE_RECEIPT_BOUND")
        actual, status = os.waitpid(pid, 0)
        _need(actual == pid, "OWNED_CASE_WAIT_IDENTITY")
    finally:
        if status is None:
            signal.pidfd_send_signal(pidfd, signal.SIGKILL)
            _need(select.select([pidfd], [], [], _SECONDS)[0], "OWNED_CASE_ABORT_REAP")
            os.waitpid(pid, 0)
        os.close(reader)
        os.close(pidfd)
    for line in raw.splitlines():
        value = json.loads(line)
        _need(
            type(value) is dict
            and value.get("event")
            in {
                "IR26_ROOT_CANCEL_PRODUCT",
                "IR26_ROOT_CANCEL_FIXTURE_CLEANUP",
                "IR26_CASE_ERROR",
                "IR26_PRIVATE_FRAME_FAILURE",
                "IR26_PEER_FAILURE",
            },
            "CLOSED_CASE_EVENT_REQUIRED",
        )
        print(json.dumps(value, sort_keys=True), flush=True)  # noqa: T201 -- already closed child receipt.
    if status != 0:
        _emit(
            "IR26_CASE_ERROR_REAP",
            case="early-unlink" if early else "retained",
            pid=pid,
            native_wait_status=status,
            eof=eof,
            pidfd_closed=True,
            reaped=True,
        )
    _need(status == 0 and eof, "ACTUAL_NATIVE_CASE_FAILED")
    _emit(
        "IR26_CASE_PROCESS_REAP",
        case="early-unlink" if early else "retained",
        pid=pid,
        native_wait_status=status,
        eof=eof,
        pidfd_closed=True,
        reaped=True,
    )


def _closed_diagnosis(value: object) -> dict[str, object]:
    _need(type(value) is dict, "DIAGNOSIS_MAPPING_REQUIRED")
    row = cast("dict[str, object]", value)
    if row == {"available": False}:
        return row
    _need(
        set(row) == {"available", "source_sha256", "chain", "truncated"}
        and row["available"] is True
        and type(row["truncated"]) is bool,
        "DIAGNOSIS_FIELDS_REQUIRED",
    )
    data = Path(__file__).read_bytes()
    _need(row["source_sha256"] == hashlib.sha256(data).hexdigest(), "DIAGNOSIS_SOURCE_REQUIRED")
    tree = ast.parse(data.decode("utf-8"))
    functions = [
        n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    reasons = {
        n.args[1].value
        for n in ast.walk(tree)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Name)
        and n.func.id == "_need"
        and len(n.args) == 2
        and isinstance(n.args[1], ast.Constant)
        and isinstance(n.args[1].value, str)
    }
    chain = row["chain"]
    _need(type(chain) is list and 1 <= len(chain) <= 4, "DIAGNOSIS_CHAIN_BOUND")
    for item in cast("list[object]", chain):
        _need(type(item) is dict and set(item) == {"frames"}, "DIAGNOSIS_CONTEXT_REQUIRED")
        frames = cast("dict[str, object]", item)["frames"]
        _need(type(frames) is list and len(frames) <= 8, "DIAGNOSIS_FRAME_BOUND")
        for raw in cast("list[object]", frames):
            _need(type(raw) is dict, "DIAGNOSIS_FRAME_REQUIRED")
            frame = cast("dict[str, object]", raw)
            _need(
                set(frame) == {"source", "function", "line", "literal_reason"},
                "DIAGNOSIS_FRAME_KEYS",
            )
            _need(
                frame["source"] == "tests/unit/deploy/test_brain_status_cancel_native.py"
                and type(frame["line"]) is int
                and type(frame["function"]) is str,
                "DIAGNOSIS_CODE_SITE_REQUIRED",
            )
            line = cast("int", frame["line"])
            _need(
                any(
                    n.name == frame["function"]
                    and n.end_lineno is not None
                    and n.lineno <= line <= n.end_lineno
                    for n in functions
                ),
                "DIAGNOSIS_CODE_RANGE",
            )
            _need(
                frame["literal_reason"] is None or frame["literal_reason"] in reasons,
                "DIAGNOSIS_LITERAL_REQUIRED",
            )
    return row


def _report_peer_failure(
    channel: socket.socket, error: BaseException, complete: bool, cancelled: bool
) -> None:
    """Best effort only; caller bare-raises the identical original exception."""
    try:
        classes: list[str] = []
        current: BaseException | None = error
        seen: set[int] = set()
        while current is not None and len(classes) < 4 and id(current) not in seen:
            seen.add(id(current))
            name = type(current).__name__
            classes.append(name if name in _ERROR_CLASSES else "UNKNOWN")
            current = current.__context__
        try:
            diagnosis = _closed_diagnosis(_failure_sites(error))
        except BaseException:  # noqa: BLE001 -- report failure never masks original.
            diagnosis = {"available": False}
        data = _raw(
            {
                "event": "PEER_FAILURE",
                "error_classes": classes,
                "diagnosis": diagnosis,
                "observed_session_complete": complete,
                "observed_cancel_sent": cancelled,
            }
        )
        if len(data) <= _CAP:
            channel.send(data, socket.MSG_DONTWAIT | socket.MSG_NOSIGNAL)
    except BaseException:  # noqa: BLE001, S110 -- Report failure never masks original.
        pass


def _forward_peer_failure(value: dict[str, object], *, early: bool) -> None:
    if value.get("event") != "PEER_FAILURE":
        return
    _need(
        set(value)
        == {
            "event",
            "error_classes",
            "diagnosis",
            "observed_session_complete",
            "observed_cancel_sent",
        },
        "PEER_DIAGNOSTIC_KEYS",
    )
    classes = value["error_classes"]
    _need(type(classes) is list and 1 <= len(classes) <= 4, "PEER_CLASS_CHAIN_BOUND")
    _need(
        all(type(n) is str and n in _ERROR_CLASSES for n in cast("list[object]", classes)),
        "PEER_CLASS_NAME_REFUSED",
    )
    _need(
        type(value["observed_session_complete"]) is bool
        and type(value["observed_cancel_sent"]) is bool,
        "PEER_STATE_TYPES_REQUIRED",
    )
    diagnosis = _closed_diagnosis(value["diagnosis"])
    _emit(
        "IR26_PEER_FAILURE",
        case="early-unlink" if early else "retained",
        error_classes=classes,
        diagnosis=diagnosis,
        observed_session_complete=value["observed_session_complete"],
        observed_cancel_sent=value["observed_cancel_sent"],
    )


def _descriptor_fence() -> dict[int, tuple[int, ...]]:
    result: dict[int, tuple[int, ...]] = {}
    vanished = 0
    names = os.listdir("/proc/self/fd")  # noqa: PTH208 -- Exact low-level native FD enumeration.
    _need(len(names) <= 1024, "OWNED_DESCRIPTOR_BOUND")
    for name in names:
        _need(name.isascii() and name.isdecimal(), "OWNED_DESCRIPTOR_NAME_REQUIRED")
        descriptor = int(name)
        try:
            info = os.fstat(descriptor)
        except OSError as error:
            _need(error.errno == errno.EBADF, "OWNED_DESCRIPTOR_INSPECTION_FAILED")
            vanished += 1
        else:
            result[descriptor] = (
                info.st_dev,
                info.st_ino,
                info.st_mode,
                info.st_uid,
                info.st_gid,
                info.st_nlink,
                info.st_rdev,
            )
    _need(vanished <= 1, "OWNED_DESCRIPTOR_UNCERTAIN")
    return result


def _retained_fence(
    descriptors: dict[int, tuple[int, ...]], run_names: set[str], data_exists: bool
) -> tuple[int, list[int], str]:
    _need(_descriptor_fence() == descriptors, "EARLY_DESCRIPTOR_CLEANUP_REQUIRED")
    _need(not kernel._native_children(), "EARLY_OWNED_PROCESS_CLEANUP_REQUIRED")
    try:
        os.waitid(os.P_ALL, 0, os.WEXITED | os.WNOHANG | os.WNOWAIT)
    except ChildProcessError as error:
        _need(error.errno == errno.ECHILD, "EARLY_CHILD_OWNERSHIP_UNCERTAIN")
    else:
        raise AssertionError("EARLY_CHILD_DEBT_REMAINS")
    _need(
        {p.name for p in Path("/run").iterdir()} == run_names, "EARLY_RUN_FIXTURE_CLEANUP_REQUIRED"
    )
    _need(
        not any(p.exists() for p in (_IMAGE, _RUN, _HOME, Path("/data/brain"))),
        "EARLY_FIXED_FIXTURE_CLEANUP_REQUIRED",
    )
    _need(Path("/data").exists() is data_exists, "EARLY_DATA_PARENT_CLEANUP_REQUIRED")
    _need(
        {p.name for p in Path("/scratch").iterdir()} == {"ir26-context.DATA.json"},
        "EARLY_CONTEXT_DIRECTORY_CLEANUP_REQUIRED",
    )
    path = Path("/scratch/ir26-context.DATA.json")
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        before = assets._full_stamp(os.fstat(descriptor))
        _need(
            before == assets._full_stamp(path.lstat())
            and before[2:6] == [stat.S_IFREG | 0o444, 0, 0, 1]
            and 0 < before[6] <= _CAP,
            "EARLY_SHARED_CUSTODY_REQUIRED",
        )
        raw = bytearray()
        while part := os.read(descriptor, _CAP + 1):
            raw.extend(part)
            _need(len(raw) <= _CAP, "EARLY_SHARED_BYTES_BOUND")
        value = json.loads(raw)
        _need(
            type(value) is dict
            and set(value) == {"login_hex", "status_hex"}
            and _raw(value) == raw,
            "EARLY_SHARED_SCHEMA_REQUIRED",
        )
        _need(
            all(type(v) is str and len(bytes.fromhex(v)) <= _CAP for v in value.values()),
            "EARLY_SHARED_DATA_REQUIRED",
        )
        digest = hashlib.sha256(raw).hexdigest()
        _need(
            assets._held_hash(descriptor, before[6], before) == digest, "EARLY_SHARED_HASH_REQUIRED"
        )
    except BaseException:
        os.close(descriptor)
        raise
    _emit(
        "IR26_SAFE_RETAINED_CONTINUATION",
        shared_sha256=digest,
        shared_full_stamp=before,
        descriptor_identity_held=True,
        no_owned_children=True,
        fixture_paths_clear=True,
        helper_receipt_or_cleanup_claim=False,
    )
    return descriptor, before, digest


def _native_status_cancel_retention_control() -> None:  # noqa: PLR0912 -- At most two owned cases.
    """Two fresh native sandboxes, identical Core permit bytes, opposite retirement order."""
    kernel.harden_root()
    shared = Path("/scratch/ir26-context.DATA.json")
    _need(not shared.exists(), "SHARED_CORE_DATA_MUST_BE_ABSENT")
    descriptors = _descriptor_fence()
    run_names = {p.name for p in Path("/run").iterdir()}
    data_exists = Path("/data").exists()
    errors: list[BaseException] = []
    try:
        try:
            _case_process(early=True)
        except BaseException as error:  # noqa: BLE001 -- Retain original failure and cleanup debt.
            errors.append(error)
        if not errors:
            _case_process(early=False)
        else:
            held = None
            try:
                held, stamp, digest = _retained_fence(descriptors, run_names, data_exists)
            except BaseException as error:  # noqa: BLE001 -- Retain original failure and cleanup debt.
                errors.append(error)
            else:
                try:
                    try:
                        _case_process(early=False)
                    except BaseException as error:  # noqa: BLE001 -- Retain original failure and cleanup debt.
                        errors.append(error)
                    try:
                        _need(
                            assets._full_stamp(shared.lstat()) == stamp
                            and assets._held_hash(held, stamp[6], stamp) == digest,
                            "RETAINED_SHARED_IDENTITY_OR_HASH_CHANGED",
                        )
                    except BaseException as error:  # noqa: BLE001 -- Retain original failure and cleanup debt.
                        errors.append(error)
                finally:
                    try:
                        os.close(held)
                    except OSError as error:
                        errors.append(error)
    finally:
        try:
            if shared.exists():
                stamp_info = shared.lstat()
                _need(
                    stat.S_ISREG(stamp_info.st_mode)
                    and stamp_info.st_uid == stamp_info.st_gid == 0
                    and stamp_info.st_nlink == 1,
                    "OWNED_SHARED_DATA_REMOVAL_REFUSED",
                )
                shared.unlink()
        except BaseException as error:  # noqa: BLE001 -- Retain original failure and cleanup debt.
            errors.append(error)
    if len(errors) == 1:
        raise errors[0]
    if errors:
        raise BaseExceptionGroup("IR26_ORIGINAL_CASE_OR_CONTINUATION_FAILED", errors)


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--core"]:
            _core_entry()
        elif sys.argv[1:] == ["--attestd"]:
            _peer_entry()
        elif len(sys.argv) == 3 and sys.argv[1] == "--daemon":
            _daemon_entry(Path(sys.argv[2]))
        else:
            os._exit(64)
    except BaseException:  # noqa: BLE001 -- isolated fixture child emits no arbitrary exception text.
        os._exit(70)
