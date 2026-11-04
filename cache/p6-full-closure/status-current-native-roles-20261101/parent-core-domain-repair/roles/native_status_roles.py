"""Actual native roles; synthetic business/installation DATA, not full factory/target proof.

A separate first connection measures native Core-side credentials before the
acceptor gets its first turn. It conveys no request/authority; only connection
TWO uses unmodified StatusCoreRpc/StatusCurrentRpc. No PID namespace override.
The fixed UID1000 client additionally joins1110 as explicit negative-test DATA.
"""

from __future__ import annotations

import asyncio
import ctypes
import grp
import hashlib
import inspect
import json
import os
import re
import resource
import runpy
import select
import signal
import socket
import stat
import struct
import subprocess
import sys
import time
from contextlib import AsyncExitStack
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, cast

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import CoroutineType

    from trader.sys.service.server import PeerIdentity
    from trader_domain.clock import Clock

REFERENCE = Path("/witness/native_admin_reference.py")
REFERENCE_SHA = "fdfd589f89ab4ce0c833af4dfd9263352d241e9c8ceef7e596750e70b63572cd"
CONTEXT = Path("/run/trader-brain-context")
SOCKET = CONTEXT / "status/status-current.sock"
DATA = Path("/run/status-native-data")
SECONDS = 15
GROUPS = {"core": (1004, 1110), "sbox": (1110,), "forbidden": (1110,), "measure-core": (1004, 1110)}
UIDS = {"core": 1001, "sbox": 1120, "forbidden": 1000, "measure-core": 1001}

_HELPER_REASONS = frozenset(
    {
        "IMAGE receipt transport refused",
        "IMAGE transport deadline",
        "invalid SafeBox monotonic clock",
        "Core STATUS observation unavailable",
    }
)
_INSTALL_REASONS = frozenset(
    [
        "BRAIN_INSTALLATION_CUSTODY_REFUSED",
        "BRAIN_INSTALLATION_DUPLICATE_PROVIDER",
        "BRAIN_INSTALLATION_FILE_CHANGED",
        "BRAIN_INSTALLATION_KERNEL_BOOT_DIFFERS",
        "BRAIN_INSTALLATION_LINUX_REQUIRED",
        "BRAIN_INSTALLATION_OBSERVATION_REFUSED",
        "BRAIN_INSTALLATION_PARENT_CHANGED",
        "BRAIN_INSTALLATION_PROVIDER_UNAVAILABLE",
        "BRAIN_INSTALLATION_SCHEMA_REFUSED",
        "BRAIN_INSTALLATION_SHARED_RO_MOUNT_REQUIRED",
        "BRAIN_INSTALLATION_STALE_OR_FUTURE",
        "BRAIN_INSTALLATION_TIME_NAMESPACE_DIFFERS",
        "BRAIN_INSTALLATION_UNAVAILABLE",
    ]
)

READER_FILE = Path("/work/src/trader/sys/service/brain_installation.py")
sys.path.insert(0, "/witness")
import core_domain_data as domain_data  # noqa: E402 -- Fixed hashed read-only instrumentation, no caller path.


class Reaper(Protocol):
    def __call__(
        self, pid: int, pidfd: int, channel: socket.socket, *, stop: bool = False
    ) -> int: ...


SEND: Callable[[socket.socket, object], None]
RECEIVE: Callable[[socket.socket], dict[str, object]]
IDENTITY: Callable[[int], dict[str, object]]
REAP: Reaper


def need(value: object) -> None:
    if not value:
        raise AssertionError("STATUS_NATIVE_REFUSED")


def emit(value: object) -> None:
    sys.stdout.write(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    )
    sys.stdout.flush()


def peer(raw: socket.socket) -> list[int]:
    return list(struct.unpack("3i", raw.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)))


def drop(role: str) -> None:
    need(role in UIDS and os.getresuid() == os.getresgid() == (0, 0, 0))
    library = ctypes.CDLL(None, use_errno=True)
    call = library.prctl
    call.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
    call.restype = ctypes.c_int
    last = int(Path("/proc/sys/kernel/cap_last_cap").read_text(encoding="utf-8"))
    need(0 <= last < 64)
    for cap in range(last + 1):
        need(call(24, cap, 0, 0, 0) == 0)
    uid = UIDS[role]
    os.setgroups(GROUPS[role])
    os.setresgid(uid, uid, uid)
    os.setresuid(uid, uid, uid)
    need(call(38, 1, 0, 0, 0) == call(4, 0, 0, 0, 0) == 0)
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    identity = IDENTITY(os.getpid())
    need(identity["uids"] == identity["gids"] == [uid] * 4)
    need(identity["groups"] == list(GROUPS[role]) and identity["nnp"] == 1)
    need(all(value == 0 for value in cast("dict[str, object]", identity["caps"]).values()))


def reader_digest() -> str:
    def stamp(info: os.stat_result) -> tuple[int, ...]:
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

    path = READER_FILE.lstat()
    need(stat.S_ISREG(path.st_mode) and path.st_uid == path.st_gid == 0)
    need(not path.st_mode & 0o022 and path.st_nlink == 1 and 0 < path.st_size <= 1024 * 1024)
    fd = os.open(READER_FILE, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        need(stamp(os.fstat(fd)) == stamp(path))
        raw = bytearray()
        while part := os.read(fd, 16384):
            raw.extend(part)
            need(len(raw) <= 1024 * 1024)
        need(stamp(os.fstat(fd)) == stamp(READER_FILE.lstat()) == stamp(path))
        need(len(raw) == path.st_size)
        return hashlib.sha256(raw).hexdigest()
    finally:
        os.close(fd)


def native_namespaces() -> dict[str, str]:
    return {name: str((Path("/proc/self/ns") / name).readlink()) for name in ("pid", "mnt", "user")}


def measure_core(channel: socket.socket) -> None:
    from trader.sys.service import brain_installation as installed  # noqa: PLC0415 -- Actual Core1001 only after native drop.

    need(os.getresuid() == os.getresgid() == (1001, 1001, 1001))
    need(Path(installed.__file__) == READER_FILE)
    SEND(
        channel,
        {
            "boot_id": installed._boot_id(),
            "time_namespace": installed._time_namespace(),
            "namespaces": native_namespaces(),
            "reader_sha256": reader_digest(),
            "identity": IDENTITY(os.getpid()),
        },
    )


def measurement_cli() -> None:
    before = descriptors()
    child = spawn("measure-core")
    reaped = False
    try:
        value = RECEIVE(child[2])
        closed = RECEIVE(child[2])
        need(closed["event"] == "role.closed")
        status = REAP(*child)
        reaped = True
        need(status == 0 and child[2].fileno() == -1)
        try:
            os.fstat(child[1])
        except OSError as error:
            need(error.errno == 9)
        else:
            raise AssertionError("OWNED_PIDFD_NOT_CLOSED")
        need(descriptors() == before)
        record = {
            "format": domain_data.FORMAT,
            "purpose": "FIXTURE_DATA_ONLY",
            **value,
            "role_closed_identity": closed["identity"],
            "raw_wait_status": status,
            "fd_inventory_held": True,
            "pidfd_closed": True,
            "channel_closed": True,
        }
        frame = domain_data.encode(record, reader_digest())
        while frame:
            count = os.write(1, frame)
            need(count > 0)
            frame = frame[count:]
    finally:
        if not reaped:
            REAP(*child, stop=True)
        need(descriptors() == before)


def spawn(role: str) -> tuple[int, int, socket.socket]:
    need(role in UIDS)
    parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET | socket.SOCK_CLOEXEC)
    parent_pid = os.getpid()
    pid = os.fork()
    if pid == 0:
        try:
            parent.close()
            os.setsid()
            signal.signal(signal.SIGTERM, signal.SIG_DFL)
            drop(role)
            if role == "measure-core":
                call = ctypes.CDLL(None, use_errno=True).prctl
                call.argtypes = [
                    ctypes.c_int,
                    ctypes.c_ulong,
                    ctypes.c_ulong,
                    ctypes.c_ulong,
                    ctypes.c_ulong,
                ]
                call.restype = ctypes.c_int
                need(call(1, signal.SIGKILL, 0, 0, 0) == 0 and os.getppid() == parent_pid)
            for entry in Path("/proc/self/fd").iterdir():
                fd = int(entry.name)
                if fd > 2 and fd != child.fileno():
                    try:
                        os.close(fd)
                    except OSError as error:
                        need(error.errno == 9)
            before = descriptors()
            if role == "core":
                asyncio.run(core(child))
            elif role == "sbox":
                asyncio.run(sbox(child))
            elif role == "measure-core":
                measure_core(child)
            else:
                forbidden(child)
            need(descriptors() == before)
            SEND(child, {"event": "role.closed", "identity": IDENTITY(os.getpid())})
            child.close()
            os._exit(0)
        except BaseException as error:  # noqa: BLE001 -- Fork child never returns into parent.
            emit({"event": "role.error", "role": role, "class": type(error).__name__})
            os._exit(70)
    child.close()
    return pid, os.pidfd_open(pid), parent


def descriptors() -> dict[int, list[int]]:
    result = {}
    for entry in Path("/proc/self/fd").iterdir():
        try:
            info = os.fstat(int(entry.name))
        except OSError as error:
            need(error.errno == 9)
        else:
            result[int(entry.name)] = [info.st_dev, info.st_ino, info.st_mode]
    return result


def closed_reason(error: BaseException, allowed: frozenset[str]) -> str:
    if len(error.args) == 1 and type(error.args[0]) is str and error.args[0] in allowed:
        return error.args[0]
    return "UNCLASSIFIED"


def installation_preflight(clock: Clock, boot: str, domain: str) -> None:
    """Ordinary fixed protected reader calls in Core; no grant or altered premise."""
    from trader.sys.service import brain_installation as installed  # noqa: PLC0415 -- Actual Core-only observation after native drop.
    from trader_domain.canonical_json import loads_strict  # noqa: PLC0415 -- Core-only parser.

    document: dict[str, object] = {}
    digest = None
    projection_error = None
    projection_reason = None
    try:
        data = installed._protected_projection()
        native = loads_strict(data)
        if type(native) is not dict:
            raise ValueError("BRAIN_INSTALLATION_SCHEMA_REFUSED")  # noqa: TRY301 -- Record malformed protected fixture DATA without granting authority.
        document = cast("dict[str, object]", native)
        digest = hashlib.sha256(data).hexdigest()
    except (OSError, ValueError, installed.InstallationUnavailableError) as error:
        projection_error = type(error).__name__
        projection_reason = closed_reason(error, _INSTALL_REASONS)
    accepted = False
    error_class = None
    reason = None
    snapshot_digest = None
    try:
        snapshot = installed.installed_snapshot(clock, max_age_ms=300000)
        snapshot_digest = hashlib.sha256(snapshot.data).hexdigest()
    except (OSError, ValueError, installed.InstallationUnavailableError) as error:
        error_class = type(error).__name__
        reason = closed_reason(error, _INSTALL_REASONS)
    else:
        accepted = True
    fixture_boot = document.get("boot_id")
    fixture_domain = document.get("time_namespace")
    if (
        type(fixture_boot) is not str
        or re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", fixture_boot) is None
    ):
        fixture_boot = None
    if (
        type(fixture_domain) is not str
        or re.fullmatch(r"(?:time:\[[1-9][0-9]*\]|kernel-global)", fixture_domain) is None
    ):
        fixture_domain = None
    emit(
        {
            "event": "core.installation-preflight",
            "identity": IDENTITY(os.getpid()),
            "kernel_boot_id": boot,
            "kernel_time_namespace": domain,
            "fixture_boot_id": fixture_boot,
            "fixture_time_namespace": fixture_domain,
            "fixture_sha256": digest,
            "reader_snapshot_sha256": snapshot_digest,
            "projection_error_class": projection_error,
            "projection_error_reason": projection_reason,
            "reader_accepted": accepted,
            "reader_error_class": error_class,
            "reader_error_reason": reason,
            "fixture_domain_matches_kernel": fixture_domain == domain,
            "fixture_boot_matches_kernel": fixture_boot == boot,
            "clock_mono_ns": clock.monotonic_ns(),
            "fixture_Clock_DATA": True,
            "authority_granted": False,
        }
    )


async def core(channel: socket.socket) -> None:  # noqa: PLR0915 -- One closed actual Core lifetime.
    # All actual product/test business imports occur AFTER native Core1001 drop.
    from tests.unit.brain.test_admin import action, owners  # noqa: PLC0415 -- Import only after the actual fixed-role drop.
    from tests.unit.brain.test_admin_accounts import add, applied  # noqa: PLC0415 -- Import only after the actual fixed-role drop.
    from tests.unit.brain.test_budget import P  # noqa: PLC0415 -- Import only after the actual fixed-role drop.
    from tests.unit.brain.test_runtime import Channel, hello  # noqa: PLC0415 -- Import only after the actual fixed-role drop.

    from trader.sys.service import brain_account_context as contexts  # noqa: PLC0415 -- Import only after the actual fixed-role drop.
    from trader.sys.service import brain_installation as installed  # noqa: PLC0415 -- Import only after the actual fixed-role drop.
    from trader.sys.service import brain_status_rpc as current_rpc  # noqa: PLC0415 -- Same actual reader used by the production acceptor.
    from trader.sys.service.brain_admin import BrainAdmin  # noqa: PLC0415 -- Import only after the actual fixed-role drop.
    from trader.sys.service.brain_status_listener import BrainStatusListener  # noqa: PLC0415 -- Import only after the actual fixed-role drop.
    from trader_domain.brain_records import AdminVerb  # noqa: PLC0415 -- Import only after the actual fixed-role drop.
    from trader_domain.brain_wire import SignInEvent, SignInState  # noqa: PLC0415 -- Import only after the actual fixed-role drop.

    class NativeKernel:
        def measure(self) -> contexts.ContextIdentity:
            return contexts.ContextIdentity(installed._boot_id(), installed._time_namespace())

    binding = domain_data.validate(RECEIVE(channel), reader_digest())
    with owners(DATA) as (base, clock, journal, runtime, settings, _unused):
        async with AsyncExitStack() as resources:
            resources.push_async_callback(runtime.close)
            publisher = contexts.AccountContextPublisher(journal, clock, NativeKernel())
            runtime.bind_login_contexts(publisher)
            runtime.bind_status_contexts(publisher)
            controller = BrainAdmin(base, runtime, settings, contexts=publisher)
            # Actual Runtime ownership, but synthetic runner channel/HELLO/HUMAN DATA.
            session = runtime.attach(1131, hello(), Channel(journal))
            account = add(controller)
            reply = applied(controller.handle(action(AdminVerb.SIGNIN_START, account=account)))
            need(reply.session_id is not None)
            runtime.signin_event(
                session,
                SignInEvent(
                    provider_id=P,
                    account_id=account,
                    session_id=cast("str", reply.session_id),
                    state=SignInState.VERIFYING,
                    url=None,
                    user_code=None,
                    needs_paste=False,
                    expires_utc_ns=None,
                    reason=None,
                ),
            )
            intent = runtime.pending_status(session, cast("str", reply.session_id))
            need(intent is not None)
            before = journal.replay()
            measured = NativeKernel().measure()
            need(
                (measured.boot_id, measured.time_namespace)
                == (binding["boot_id"], binding["time_namespace"])
            )
            need(native_namespaces() == binding["namespaces"])
            emit(
                {
                    "event": "core.measurement-bound",
                    "identity": IDENTITY(os.getpid()),
                    "boot_id": measured.boot_id,
                    "time_namespace": measured.time_namespace,
                    "namespaces": native_namespaces(),
                    "reader_sha256": reader_digest(),
                    "measurement_pid": cast("dict[str, object]", binding["identity"])["pid"],
                }
            )
            installation_preflight(clock, measured.boot_id, measured.time_namespace)
            target = BrainStatusListener(runtime, publisher, timeout_ms=5000)
            resources.push_async_callback(target.close)
            await target.start()
            need(target._socket is not None and target.rpc._acceptor is not None)
            raw = cast("socket.socket", target._socket)
            acceptor = target.rpc._acceptor
            if acceptor is None:
                raise AssertionError("MISSING_ACTUAL_ACCEPTOR")
            phase = inspect.getcoroutinestate(
                cast("CoroutineType[object, object, object]", acceptor.get_coro())
            )
            need(phase == inspect.CORO_CREATED)
            identity = SOCKET.lstat()
            need(
                (identity.st_uid, identity.st_gid, identity.st_mode, identity.st_nlink)
                == (1001, 1110, 0o140660, 1)
            )
            SEND(
                channel,
                {
                    "event": "core.ready",
                    "identity": IDENTITY(os.getpid()),
                    "pid_namespace": str(Path("/proc/self/ns/pid").readlink()),  # noqa: ASYNC240 -- Fixed native proc metadata, before any extra loop turn.
                    "socket_inode": [identity.st_dev, identity.st_ino],
                    "acceptor_state_before_native_probe": phase,
                },
            )
            # Deliberate finite metadata-only accept BEFORE any acceptor loop turn.
            need(select.select([raw], [], [], SECONDS)[0])
            observed, _ = raw.accept()
            with observed:
                credentials = peer(observed)
                reader = cast(
                    "Callable[[socket.socket], PeerIdentity]", vars(current_rpc)["peer_identity"]
                )
                accepted = False
                reader_error = None
                try:
                    parsed = reader(observed)  # Normal production reader on connection1 only.
                except (OSError, ValueError) as error:
                    reader_error = type(error).__name__
                else:
                    need([parsed.pid, parsed.uid, parsed.gid] == credentials)
                    accepted = True
            need(SOCKET.lstat().st_ino == identity.st_ino)
            target._current()
            need(raw.fileno() >= 0)
            SEND(
                channel,
                {
                    "event": "core.native-probe",
                    "credentials": credentials,
                    "reader": {
                        "module": reader.__module__,
                        "name": reader.__qualname__,
                        "accepted": accepted,
                        "exception_class": reader_error,
                    },
                    "connection": 1,
                    "request_bytes": 0,
                    "probe_fd_closed": True,
                    "not_trace_of_second_connection": True,
                },
            )
            need(credentials[1:] == [1120, 1120])  # Preserve raw native tuple before refusal.
            stop = asyncio.Event()
            loop = asyncio.get_running_loop()

            def finish() -> None:
                need(RECEIVE(channel) == {"event": "finish"})
                stop.set()

            loop.add_reader(channel.fileno(), finish)
            try:
                async with asyncio.timeout(SECONDS):
                    await stop.wait()
                need(journal.replay() == before)
            finally:
                loop.remove_reader(channel.fileno())
        need(not SOCKET.exists() and not (CONTEXT / "status/claude_cli.json").exists())
        need(not (CONTEXT / "login/claude_cli.json").exists())
        SEND(
            channel,
            {
                "event": "core.done",
                "query_has_owned_identity": bool(target.producer._owned),
                "endpoint_removed": True,
                "status_and_login_permits_removed": True,
                "journal_unchanged_by_queries": True,
            },
        )


async def sbox(channel: socket.socket) -> None:
    need(not any(name == "trader" or name.startswith("trader.") for name in sys.modules))
    from trader_safebox.attestd.accounts import _mount_snapshot, _read  # noqa: PLC0415 -- Import only after the actual fixed-role drop.
    from trader_safebox.attestd.helper_client import HelperError  # noqa: PLC0415 -- Import only after the actual fixed-role drop.
    from trader_safebox.attestd.status_core_custody import core_custody  # noqa: PLC0415 -- Import only after the actual fixed-role drop.
    from trader_safebox.attestd.status_core_rpc import StatusCoreRpc  # noqa: PLC0415 -- Import only after the actual fixed-role drop.
    from trader_safebox.attestd.status_protocol import AccountStatusRequestV1  # noqa: PLC0415 -- Import only after the actual fixed-role drop.
    from trader_safebox.vault.clock import SystemClock  # noqa: PLC0415 -- Import only after the actual fixed-role drop.

    body = _read("status/claude_cli.json", mounts=_mount_snapshot())
    document = json.loads(body)
    check = AccountStatusRequestV1(
        document["account_id"],
        document["core_signin_session_id"],
        document["operation_id"],
        hashlib.sha256(body).hexdigest(),
    )
    loop = asyncio.get_running_loop()
    with core_custody() as custody:
        async with asyncio.timeout(5):
            await loop.sock_connect(custody.connection, custody.path)
            native = custody.peer()  # Actual Core UID proof BEFORE any bytes, probe only.
            need(await loop.sock_recv(custody.connection, 1) == b"")
            need(custody.peer() == native)
    after_probe_body = _read("status/claude_cli.json", mounts=_mount_snapshot())
    emit(
        {
            "event": "sbox.context-preflight",
            "identity": IDENTITY(os.getpid()),
            "before_sha256": hashlib.sha256(body).hexdigest(),
            "after_probe_sha256": hashlib.sha256(after_probe_body).hexdigest(),
            "bytes_unchanged": after_probe_body == body,
            "original_check_preserved": True,
            "authority_granted": False,
        }
    )
    before = SOCKET.lstat()
    observation = None
    failure = None
    failure_reason = None
    try:
        observation = await StatusCoreRpc(SystemClock(), timeout_ms=5000).query(
            "claude_cli", document["start_nonce"], check
        )
    except (HelperError, OSError, TimeoutError) as error:
        failure = type(error).__name__
        failure_reason = closed_reason(error, _HELPER_REASONS)
    if observation is not None:
        need(
            (
                observation["account_id"],
                observation["session_id"],
                observation["operation_id"],
                observation["context_sha256"],
                observation["start_nonce"],
            )
            == (
                check.account_id,
                check.session_id,
                check.operation_id,
                check.context_sha256,
                document["start_nonce"],
            )
        )
    after = SOCKET.lstat()
    need(
        (before.st_dev, before.st_ino, before.st_mode, before.st_uid, before.st_gid)
        == (after.st_dev, after.st_ino, after.st_mode, after.st_uid, after.st_gid)
    )
    core_loaded = any(name == "trader" or name.startswith("trader.") for name in sys.modules)
    need(not core_loaded)
    SEND(
        channel,
        {
            "event": "sbox.done",
            "core_modules_imported": core_loaded,
            "identity": IDENTITY(os.getpid()),
            "pid_namespace": str(Path("/proc/self/ns/pid").readlink()),  # noqa: ASYNC240 -- Fixed native proc metadata, before any extra loop turn.
            "probe_core_peer": list(struct.unpack("3i", native)),
            "connections": 2,
            "metadata_probe_request_bytes": 0,
            "production_query_succeeded": observation is not None,
            "query_failure_class": failure,
            "query_failure_reason": failure_reason,
            "fixed_readonly_custody_passed": True,
            "observation": observation,
        },
    )


def forbidden(channel: socket.socket) -> None:
    with socket.socket(socket.AF_UNIX) as raw:
        raw.settimeout(2)  # Shorter than actual RPC's 5s frame timeout: no bytes sent.
        raw.connect(str(SOCKET))
        native = peer(raw)
        need(native[1:] == [1001, 1001])
        need(raw.recv(1) == b"")
    SEND(
        channel,
        {
            "event": "forbidden.done",
            "identity": IDENTITY(os.getpid()),
            "core_peer": native,
            "request_bytes": 0,
            "refused_with_eof": True,
        },
    )


def command(value: bytes) -> None:
    deadline = time.monotonic() + SECONDS  # noqa: TID251 -- Standalone Root witness transport bound.
    for expected in (value, b""):
        remaining = deadline - time.monotonic()  # noqa: TID251 -- Same fixed witness deadline.
        need(select.select([0], [], [], max(0, remaining))[0])
        need(os.read(0, 2) == expected)


def clean_data(identity: tuple[int, int]) -> None:
    root = DATA.lstat()
    need(
        (root.st_dev, root.st_ino, root.st_uid, root.st_gid, root.st_mode)
        == (*identity, 1001, 1001, stat.S_IFDIR | 0o700)
    )
    children = list(DATA.rglob("*"))
    need(len(children) <= 64)
    for path in children:
        info = path.lstat()
        need(info.st_uid == info.st_gid == 1001 and not info.st_mode & 0o022)
        need(stat.S_ISDIR(info.st_mode) or (stat.S_ISREG(info.st_mode) and info.st_nlink == 1))
    for path in sorted(children, key=lambda item: len(item.parts), reverse=True):
        if path.is_dir():
            path.rmdir()
        else:
            path.unlink()
    DATA.rmdir()
    need(not DATA.exists())


def record_reap(role: str, child: tuple[int, int, socket.socket]) -> int:
    need(role in UIDS)
    status = REAP(*child)
    need(child[2].fileno() == -1)
    try:
        os.fstat(child[1])
    except OSError as error:
        need(error.errno == 9)
    else:
        raise AssertionError("OWNED_PIDFD_NOT_CLOSED")
    emit(
        {
            "event": "role.reaped",
            "role": role,
            "pid": child[0],
            "native_wait_status": status,
            "pidfd_closed": True,
            "channel_closed": True,
        }
    )
    return status


def main() -> None:  # noqa: PLR0912, PLR0915 -- Fixed roles and exhaustive owned cleanup.
    global SEND, RECEIVE, IDENTITY, REAP  # noqa: PLW0603 -- Load only immutable fixed support before fork.
    need(sys.argv[1:] in [["core"], ["sbox"], ["measure-core"]])
    need(os.getresuid() == os.getresgid() == (0, 0, 0) and sys.dont_write_bytecode)
    need(sys.gettrace() is None and sys.getprofile() is None)
    need(grp.getgrnam("brainrun").gr_gid == 1110)
    need(hashlib.sha256(REFERENCE.read_bytes()).hexdigest() == REFERENCE_SHA)
    support = runpy.run_path(str(REFERENCE), run_name="native_status_fixed_support")
    SEND = cast("Callable[[socket.socket, object], None]", support["_send"])
    RECEIVE = cast("Callable[[socket.socket], dict[str, object]]", support["_receive"])
    IDENTITY = cast("Callable[[int], dict[str, object]]", support["_identity"])
    REAP = cast("Reaper", support["_reap"])
    sys.path[:0] = ["/work", "/work/src"]
    before = descriptors()
    role = sys.argv[1]
    if role == "measure-core":
        measurement_cli()
        return
    binding = domain_data.read_frame(0, reader_digest(), eof=False)
    data_identity = None
    if role == "sbox":
        subprocess.run(  # One fixed Root-only fixture program, not caller execution.
            [sys.executable, "-I", "-B", "/witness/prepare_fixture.py"],
            input=domain_data.encode(binding, reader_digest()),
            timeout=SECONDS,
            check=True,
        )
        emit(
            {
                "event": "fixture.prep-reaped",
                "wait_status": 0,
                "core_modules_in_parent": any(
                    name == "trader" or name.startswith("trader.") for name in sys.modules
                ),
            }
        )
        command(b"R")  # Parent sends one byte+EOF only AFTER actual core.ready.
    else:
        need(not DATA.exists())
        DATA.mkdir(mode=0o700)
        os.chown(DATA, 1001, 1001)
        info = DATA.lstat()
        data_identity = info.st_dev, info.st_ino
    owned: list[tuple[int, int, socket.socket]] = []
    success = False
    try:
        child = spawn(role)
        owned.append(child)
        if role == "core":
            SEND(child[2], binding)
        first = RECEIVE(child[2])
        emit(first)
        if role == "core":
            need(first["event"] == "core.ready")
            probe = RECEIVE(child[2])
            need(probe["event"] == "core.native-probe")
            emit(probe)
            command(b"F")  # Parent sends one byte+EOF AFTER SBox exited/was reaped.
            SEND(child[2], {"event": "finish"})
            emit(RECEIVE(child[2]))
            success = True
        else:
            need(first["event"] == "sbox.done")
            success = first["production_query_succeeded"] is True
        emit(RECEIVE(child[2]))
        need(record_reap(role, child) == 0)
        owned.remove(child)
        if role == "sbox":
            negative = spawn("forbidden")
            owned.append(negative)
            reply = RECEIVE(negative[2])
            need(reply["event"] == "forbidden.done")
            emit(reply)
            emit(RECEIVE(negative[2]))
            need(record_reap("forbidden", negative) == 0)
            owned.remove(negative)
    finally:
        errors: list[BaseException] = []
        for child in reversed(owned):
            try:
                REAP(*child, stop=True)
            except BaseException as error:  # noqa: BLE001 -- Aggregate and rethrow all owned-cleanup errors.
                errors.append(error)
        if data_identity is not None and not errors:
            try:
                clean_data(data_identity)  # Fresh private fixture; all exact writers reaped.
            except BaseException as error:  # noqa: BLE001 -- Aggregate and rethrow all owned-cleanup errors.
                errors.append(error)
        closed = descriptors() == before
        counts = None
        if role == "core" and not errors:
            try:
                counts = {
                    name: len(list((CONTEXT / name).iterdir()))
                    for name in ("calls", "login", "status")
                }
                need(all(count == 0 for count in counts.values()))
            except BaseException as error:  # noqa: BLE001 -- Preserve cleanup uncertainty.
                errors.append(error)
        emit(
            {
                "event": "root.done",
                "mode": role,
                "positive": success,
                "owned_children_reaped": not errors,
                "owned_fds_closed": closed,
                "private_data_removed": role != "core" or not DATA.exists(),
                "core_context_entries_after": counts,
                "target_or_factory_acceptance": False,
            }
        )
        if errors:
            active = sys.exception()
            raise BaseExceptionGroup(
                "STATUS_FIXTURE_CLEANUP_FAILED", ([active] if active is not None else []) + errors
            )
        need(closed)
    need(success)


if __name__ == "__main__":
    main()
