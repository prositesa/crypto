"""UID1120 attestd startup over IMAGE's verified SafeBox slot and inherited fd3.

This checks the ACTUAL interpreter, isolated module/package bytes, pinned table,
privilege state and root-prebound listener. UID1120 relistens and measures its
own kernel peer credentials before serving. No caller 'verified' flag exists.

The default composition uses the protected transport policy, the real sbox
client and the Core-context account owner over the Root-authenticated helper.
Missing approved state, account context, native clock or receiver still refuses
the operation. Listening is never account, canary or provider readiness.
"""

from __future__ import annotations

import asyncio
import fcntl
import hashlib
import json
import os
import re
import signal
import socket
import stat
import struct
import sys
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Final

from trader_safebox.attestd.accounts import AccountBindings
from trader_safebox.attestd.execution import (
    AccountBindingPort,
    CharterPort,
    HelperExecution,
    HelperSignInPort,
    LocalRenderBindingPort,
)
from trader_safebox.attestd.export import (
    MAX_ARCHIVE_BYTES,
    MAX_FILE_BYTES,
    MAX_MANIFEST_BYTES,
    TABLE_PATH,
    validate_archive,
)
from trader_safebox.attestd.helper_client import HelperClient
from trader_safebox.attestd.sbox_client import SboxClient
from trader_safebox.attestd.server import AttestationPort, AttestServer
from trader_safebox.attestd.signin import SignInRelay
from trader_safebox.attestd.slots import SlotPool
from trader_safebox.attestd.spawn_profile import ProfileTable, load_profiles
from trader_safebox.attestd.transport_policy import load as load_transport_budgets
from trader_safebox.gate.peerauth import PEER_AUTH
from trader_safebox.process_guard import ProcessGuardError, guard_process
from trader_safebox.vault.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Sequence

    from trader_safebox.attestd.account_execution import HelperAccountExecution
    from trader_safebox.attestd.status_execution import HelperStatusExecution
    from trader_safebox.vault.clock import Clock

ATTESTD_UID: Final = 1120
BRAINRUN_GID: Final = 1110
LISTEN_FD: Final = 3
LISTEN_PATH: Final = Path("/run/brain/attestd.sock")
RELEASE_ROOT: Final = Path("/opt/brain-sb")
# The existing frozen IMAGE service table, supervisor_image.ATTESTD_BACKLOG.
# Relistening preserves that exact backlog; this is not a caller knob.
_LISTEN_BACKLOG: Final = 16
_SOCKET_MODE: Final = 0o660
_RUN_MODE: Final = 0o711
_READ_MODE: Final = 0o444
_EXEC_MODE: Final = 0o555
_META_CAP: Final = 4096
_TABLE_CAP: Final = 64 * 1024
_CHUNK: Final = 64 * 1024
_MAX_SEQUENCE: Final = 2**63 - 1
_ARGUMENT_COUNT: Final = 4
_VERSION: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
_DIGEST: Final = re.compile(r"[0-9a-f]{64}")
_CREDENTIALS: Final = struct.Struct("3i")


class StartupCode(StrEnum):
    IDENTITY = "HELD_ATTESTD_PROCESS_IDENTITY"
    RELEASE = "HELD_ATTESTD_RELEASE_IDENTITY"
    LISTENER = "HELD_ATTESTD_LISTENER_CUSTODY"
    INPUTS = "HELD_ATTESTD_TRUSTED_PRODUCERS_UNAVAILABLE"
    SHUTDOWN = "HELD_ATTESTD_CLEANUP_UNCONFIRMED"
    REFUSED = "HELD_ATTESTD_STARTUP_REFUSED"


class StartupHeldError(ValueError):
    def __init__(self, code: StartupCode) -> None:
        super().__init__(code.value)
        self.code = code


@dataclass(frozen=True, slots=True)
class RuntimeInputs:
    """Trusted finite configuration and genuine producers; all fields required.

    No existing table pins attestd's 512KiB whole-frame timeout or helper cleanup
    budget. SI5's separate 64KiB/1s channel is not silently projected onto it.
    A later production factory must supply these values and actual ports.
    """

    frame_timeout_ms: int
    helper_cleanup_timeout_ms: int
    charter: CharterPort
    attestation: AttestationPort
    accounts: AccountBindingPort

    def __post_init__(self) -> None:
        if any(
            type(value) is not int or value <= 0
            for value in (self.frame_timeout_ms, self.helper_cleanup_timeout_ms)
        ):
            raise StartupHeldError(StartupCode.INPUTS)
        if any(
            not callable(getattr(owner, name, None))
            for owner, name in (
                (self.charter, "charter_core"),
                (self.attestation, "submit"),
                (self.accounts, "bind"),
                (self.accounts, "for_call"),
                (self.accounts, "revalidate"),
            )
        ):
            raise StartupHeldError(StartupCode.INPUTS)


@dataclass(frozen=True, slots=True)
class ReleaseIdentity:
    """Measured local identity, never accepted as a substitute for revalidation."""

    path: Path
    sequence: int
    bundle_sha256: str
    table_sha256: str
    profiles: ProfileTable


@dataclass(frozen=True, slots=True)
class _RuntimeComposition:
    inputs: RuntimeInputs
    helper: HelperClient
    owner: _OwnedServer


def _production_composition(identity: ReleaseIdentity, clock: Clock) -> _RuntimeComposition:
    """One owned Clock and helper; all production ports are actual implementations."""
    from trader_safebox.attestd.account_core_rpc import AccountCoreRpc  # noqa: PLC0415 - actual same Clock native Core owner.
    from trader_safebox.attestd.account_execution import HelperAccountExecution  # noqa: PLC0415 - actual shared pool composition.
    from trader_safebox.attestd.status_core_rpc import StatusCoreRpc  # noqa: PLC0415 -- Actual owners depend on the fully initialized startup module.
    from trader_safebox.attestd.status_execution import HelperStatusExecution  # noqa: PLC0415 -- Same actual factory boundary, not a callback.
    from trader_safebox.attestd.status_identity_rpc import StatusIdentityRpc  # noqa: PLC0415 -- Avoid circular approved-release runtime measurement import.

    budgets = load_transport_budgets()
    helper = HelperClient(
        clock,
        frame_timeout_ms=budgets.frame_timeout_ms,
        cleanup_timeout_ms=budgets.helper_cleanup_timeout_ms,
    )
    try:
        backend = SboxClient(identity.path, clock, peer_auth=PEER_AUTH)
        accounts = AccountBindings(clock, identity.profiles, identity=helper)
        inputs = RuntimeInputs(
            frame_timeout_ms=budgets.frame_timeout_ms,
            helper_cleanup_timeout_ms=budgets.helper_cleanup_timeout_ms,
            charter=backend,
            attestation=backend,
            accounts=accounts,
        )
        slots = SlotPool(identity.profiles)
        status = HelperStatusExecution(
            identity.profiles,
            slots,
            helper,
            clock,
            accounts=accounts,
            identity=StatusIdentityRpc(
                identity.path, accounts, StatusCoreRpc(clock, timeout_ms=inputs.frame_timeout_ms)
            ),
        )
        operation_rpc = AccountCoreRpc(clock, frame_timeout_ms=inputs.frame_timeout_ms)
        account_operations = HelperAccountExecution(
            identity.profiles, slots, helper, clock, current=operation_rpc, budgets=operation_rpc
        )
        owner = _OwnedServer(
            identity.profiles,
            slots,
            inputs=inputs,
            helper=helper,
            status=status,
            account_operations=account_operations,
            local_context=accounts,
        )
        return _RuntimeComposition(inputs, helper, owner)
    except BaseException:
        helper.close_identity()
        raise


def require_identity() -> None:
    if (
        sys.platform != "linux"
        or os.getresuid() != (ATTESTD_UID,) * 3
        or os.getresgid() != (ATTESTD_UID,) * 3
        or set(os.getgroups()) != {BRAINRUN_GID}
    ):
        raise StartupHeldError(StartupCode.IDENTITY)
    fields = dict(
        line.split(":", 1)
        for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines()
        if ":" in line
    )
    if fields.get("NoNewPrivs", "").strip() != "1" or any(
        int(fields.get(name, "1").strip(), 16) != 0
        for name in ("CapEff", "CapPrm", "CapInh", "CapAmb", "CapBnd")
    ):
        raise StartupHeldError(StartupCode.IDENTITY)
    try:
        guard_process()
    except ProcessGuardError:
        raise StartupHeldError(StartupCode.IDENTITY) from None


def _directory(path: Path) -> None:
    if not path.is_absolute() or path != Path(os.path.normpath(str(path))):
        raise StartupHeldError(StartupCode.RELEASE)
    for parent in (*reversed(path.parents), path):
        details = parent.lstat()
        if (
            not stat.S_ISDIR(details.st_mode)
            or details.st_uid != 0
            or stat.S_IMODE(details.st_mode) not in {0o711, 0o755}
        ):
            raise StartupHeldError(StartupCode.RELEASE)


def _read(path: Path, maximum: int, mode: int = _READ_MODE) -> bytes:
    _directory(path.parent)
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        details = os.fstat(descriptor)
        if (
            not stat.S_ISREG(details.st_mode)
            or details.st_uid != 0
            or details.st_nlink != 1
            or stat.S_IMODE(details.st_mode) != mode
            or not 0 <= details.st_size <= maximum
        ):
            raise StartupHeldError(StartupCode.RELEASE)
        data = bytearray()
        while chunk := os.read(descriptor, min(_CHUNK, maximum + 1 - len(data))):
            data.extend(chunk)
            if len(data) > maximum:
                raise StartupHeldError(StartupCode.RELEASE)
        after = os.fstat(descriptor)
        if _stat_identity(details) != _stat_identity(after) or len(data) != details.st_size:
            raise StartupHeldError(StartupCode.RELEASE)
        return bytes(data)
    finally:
        os.close(descriptor)


def _stat_identity(details: os.stat_result) -> tuple[int, ...]:
    return (
        details.st_dev,
        details.st_ino,
        details.st_uid,
        details.st_gid,
        details.st_mode,
        details.st_nlink,
        details.st_size,
        details.st_mtime_ns,
        details.st_ctime_ns,
    )


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    value = dict(pairs)
    if len(value) != len(pairs):
        raise StartupHeldError(StartupCode.RELEASE)
    return value


def _receipt(raw: bytes, release: Path) -> tuple[int, str, str]:
    value = json.loads(raw.decode("ascii"), object_pairs_hook=_pairs)
    if type(value) is not dict or set(value) != {
        "format",
        "sv",
        "seq",
        "bundle_sha256",
        "table_sha256",
    }:
        raise StartupHeldError(StartupCode.RELEASE)
    sequence, bundle, table = value["seq"], value["bundle_sha256"], value["table_sha256"]
    if (
        type(value["format"]) is not int
        or value["format"] != 1
        or value["sv"] != release.name
        or type(sequence) is not int
        or not 1 <= sequence <= _MAX_SEQUENCE
        or type(bundle) is not str
        or _DIGEST.fullmatch(bundle) is None
        or type(table) is not str
        or _DIGEST.fullmatch(table) is None
    ):
        raise StartupHeldError(StartupCode.RELEASE)
    canonical = (
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
    ).encode("ascii")
    if raw != canonical:
        raise StartupHeldError(StartupCode.RELEASE)
    return sequence, bundle, table


def _interpreter(release: Path) -> Path:
    expected = release / "venv"
    executable = Path(sys.executable)
    version = (sys.version_info.major, sys.version_info.minor)
    if (
        version != (3, 14)
        or Path(sys.prefix) != expected
        or sys.prefix == sys.base_prefix
        or executable.parent != expected / "bin"
        or executable.name not in {"python", "python3", "python3.14"}
        or not sys.flags.isolated
        or not sys.flags.ignore_environment
        or not sys.flags.no_user_site
        or not sys.dont_write_bytecode
    ):
        raise StartupHeldError(StartupCode.RELEASE)
    _read(executable, MAX_ARCHIVE_BYTES, _EXEC_MODE)
    named = executable.lstat()
    running = Path("/proc/self/exe").stat()
    if (named.st_dev, named.st_ino) != (running.st_dev, running.st_ino):
        raise StartupHeldError(StartupCode.RELEASE)
    configuration = _read(expected / "pyvenv.cfg", _META_CAP).decode("utf-8").splitlines()
    if [
        line.strip().lower()
        for line in configuration
        if line.startswith("include-system-site-packages")
    ] != ["include-system-site-packages = false"]:
        raise StartupHeldError(StartupCode.RELEASE)
    return expected / "lib/python3.14/site-packages/trader_safebox"


def release_identity(release: Path) -> ReleaseIdentity:
    """Trust the IMAGE's protected installed chain, then measure actual own bytes.

    The root-only approval pin is not readable by uid1120. Its owner is IMAGE's
    real signed-export installer. This never approves/installs a remote receipt:
    it accepts only that protected fixed slot, checks the bound original archive
    and every manifest row, and compares the actual isolated package byte set.
    """
    require_identity()
    if (
        type(release) is not type(RELEASE_ROOT)
        or release.parent != RELEASE_ROOT
        or _VERSION.fullmatch(release.name) is None
    ):
        raise StartupHeldError(StartupCode.RELEASE)
    _directory(release)
    package = _interpreter(release)
    if Path(__file__) != package / "attestd/runtime.py":
        raise StartupHeldError(StartupCode.RELEASE)
    sequence, bundle, table_sha256 = _receipt(
        _read(release / "root.trust.json", _META_CAP), release
    )
    archive = _read(release / "release.tar", MAX_ARCHIVE_BYTES)
    manifest = _read(release / "MANIFEST.toml", MAX_MANIFEST_BYTES)
    if hashlib.sha256(archive).hexdigest() != bundle:
        raise StartupHeldError(StartupCode.RELEASE)
    contents = dict(validate_archive(archive, manifest))
    expected = {
        name.removeprefix("src/trader_safebox/"): data
        for name, data in contents.items()
        if name.startswith("src/trader_safebox/")
    }
    actual: dict[str, bytes] = {}
    for directory, dirs, files in os.walk(package, followlinks=False):
        folder = Path(directory)
        _directory(folder)
        for name in dirs:
            _directory(folder / name)
        for name in files:
            path = folder / name
            actual[path.relative_to(package).as_posix()] = _read(path, MAX_FILE_BYTES)
    if actual != expected:
        raise StartupHeldError(StartupCode.RELEASE)
    table = _read(package / "attestd/data/deciders.toml", _TABLE_CAP)
    if table != contents[TABLE_PATH] or hashlib.sha256(table).hexdigest() != table_sha256:
        raise StartupHeldError(StartupCode.RELEASE)
    return ReleaseIdentity(release, sequence, bundle, table_sha256, load_profiles(table))


def _listener_entry() -> os.stat_result:
    _directory(LISTEN_PATH.parent)
    if stat.S_IMODE(LISTEN_PATH.parent.lstat().st_mode) != _RUN_MODE:
        raise StartupHeldError(StartupCode.LISTENER)
    entry = LISTEN_PATH.lstat()
    if (
        not stat.S_ISSOCK(entry.st_mode)
        or entry.st_uid != 0
        or entry.st_gid != BRAINRUN_GID
        or entry.st_nlink != 1
        or stat.S_IMODE(entry.st_mode) != _SOCKET_MODE
    ):
        raise StartupHeldError(StartupCode.LISTENER)
    return entry


def adopt_listener(descriptor: int) -> socket.socket:
    require_identity()
    if (
        type(descriptor) is not int
        or descriptor != LISTEN_FD
        or not stat.S_ISSOCK(os.fstat(descriptor).st_mode)
    ):
        raise StartupHeldError(StartupCode.LISTENER)
    entry = _listener_entry()
    listener = socket.socket(fileno=descriptor)
    try:
        if (
            listener.family != socket.AF_UNIX
            or listener.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) != socket.SOCK_STREAM
            or listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) != 1
            or listener.getsockname() != str(LISTEN_PATH)
            or os.fstat(descriptor).st_uid != 0
            or _stat_identity(LISTEN_PATH.lstat()) != _stat_identity(entry)
        ):
            raise StartupHeldError(StartupCode.LISTENER)  # noqa: TRY301 - close the adopted FD.
        fcntl.fcntl(
            descriptor, fcntl.F_SETFD, fcntl.fcntl(descriptor, fcntl.F_GETFD) | fcntl.FD_CLOEXEC
        )
        listener.settimeout(0.0)
    except BaseException:
        listener.close()
        raise
    return listener


async def relisten(listener: socket.socket, *, timeout_ms: int) -> None:
    """Refresh the kernel listener identity under uid1120, then measure the peer."""
    require_identity()
    if type(timeout_ms) is not int or timeout_ms <= 0:
        raise StartupHeldError(StartupCode.INPUTS)
    entry, descriptor = _listener_entry(), os.fstat(listener.fileno())
    listener.listen(_LISTEN_BACKLOG)
    probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    probe.settimeout(0.0)
    loop = asyncio.get_running_loop()
    try:
        async with asyncio.timeout(timeout_ms / 1000):
            await loop.sock_connect(probe, str(LISTEN_PATH))
            while True:
                connection, _ = await loop.sock_accept(listener)
                try:
                    if _credentials(connection) == (os.getpid(), ATTESTD_UID, ATTESTD_UID):
                        break
                finally:
                    connection.close()
            if _credentials(probe) != (os.getpid(), ATTESTD_UID, ATTESTD_UID):
                raise StartupHeldError(StartupCode.LISTENER)
        after = os.fstat(listener.fileno())
        if _stat_identity(_listener_entry()) != _stat_identity(entry) or (
            descriptor.st_dev,
            descriptor.st_ino,
        ) != (after.st_dev, after.st_ino):
            raise StartupHeldError(StartupCode.LISTENER)
    finally:
        probe.close()


def _credentials(connection: socket.socket) -> tuple[int, int, int]:
    pid, uid, gid = _CREDENTIALS.unpack(
        connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _CREDENTIALS.size)
    )
    return pid, uid, gid


class _OwnedServer(AttestServer):
    """Existing server with connection-task ownership for bounded process shutdown."""

    def __init__(
        self,
        profiles: ProfileTable,
        slots: SlotPool,
        *,
        inputs: RuntimeInputs,
        helper: HelperClient,
        status: HelperStatusExecution | None = None,
        account_operations: HelperAccountExecution | None = None,
        local_context: LocalRenderBindingPort | None = None,
    ) -> None:
        execution = HelperExecution(
            profiles,
            helper,
            helper.clock,
            charter=inputs.charter,
            accounts=inputs.accounts,
            local_context=local_context,
        )
        super().__init__(
            profiles,
            slots,
            execution=execution,
            attestation=inputs.attestation,
            frame_timeout_ms=inputs.frame_timeout_ms,
            signin=SignInRelay(slots, HelperSignInPort(helper, accounts=inputs.accounts)),
            status=status,
            account_operations=account_operations,
            local_render=execution,
        )
        self.account_operations = account_operations
        self.connections: set[asyncio.Task[None]] = set()
        self._closing = False
        self._close_frame_ms = inputs.frame_timeout_ms

    async def handle_connection(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        task = asyncio.current_task()
        if task is None:
            raise StartupHeldError(StartupCode.REFUSED)
        self.connections.add(task)
        try:
            if self._closing:
                writer.close()
                async with asyncio.timeout(self._close_frame_ms / 1000):
                    await writer.wait_closed()
                return
            await super().handle_connection(reader, writer)
        finally:
            self.connections.discard(task)

    async def close_connections(self, *, timeout_ms: int) -> None:
        try:
            self._closing = True
            tasks = tuple(self.connections)
            if not tasks:
                return
            for task in tasks:
                task.cancel()
            done, pending = await asyncio.wait(tasks, timeout=timeout_ms / 1000)
            await asyncio.gather(*done, return_exceptions=True)
            if pending:
                raise StartupHeldError(StartupCode.SHUTDOWN)

        finally:
            if self.account_operations is not None:
                await self.account_operations.aclose()


async def _shutdown_owned(
    service: asyncio.AbstractServer,
    owner: _OwnedServer,
    helper: HelperClient,
    timeout_ms: int,
) -> None:
    """Stop admission, then close connections before waiting for the server."""
    try:
        async with asyncio.timeout(timeout_ms / 1000):
            try:
                service.close()
            except BaseException:
                await owner.close_connections(timeout_ms=timeout_ms)
                raise
            # Server.wait_closed waits for existing clients in Python3.14.
            # Always retire those clients first, also after a close failure.
            await owner.close_connections(timeout_ms=timeout_ms)
            await service.wait_closed()
    except (OSError, ValueError, RuntimeError, TypeError):
        helper.hold()
        raise StartupHeldError(StartupCode.SHUTDOWN) from None
    except BaseException:
        helper.hold()
        raise
    if helper._held:  # noqa: SLF001 -- The owned client's actual cleanup latch.
        raise StartupHeldError(StartupCode.SHUTDOWN)


async def _join_shutdown(task: asyncio.Task[None]) -> None:
    """One cleanup owner survives repeated caller cancellation."""
    cancelled = False
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            cancelled = True
    task.result()
    if cancelled:
        raise asyncio.CancelledError


async def run(
    release: Path,
    descriptor: int,
    *,
    inputs: RuntimeInputs | None = None,
    stop: asyncio.Event | None = None,
) -> None:
    identity = release_identity(release)
    listener = adopt_listener(descriptor)
    helper: HelperClient | None = None
    owner: _OwnedServer
    try:
        clock = SystemClock()
        if inputs is None:
            try:
                composition = _production_composition(identity, clock)
            except (OSError, ValueError, RuntimeError, TypeError):
                raise StartupHeldError(StartupCode.INPUTS) from None
            inputs, helper, owner = composition.inputs, composition.helper, composition.owner
        if type(inputs) is not RuntimeInputs:
            raise StartupHeldError(StartupCode.INPUTS)
        inputs.__post_init__()
        if helper is None:
            helper = HelperClient(
                clock,
                frame_timeout_ms=inputs.frame_timeout_ms,
                cleanup_timeout_ms=inputs.helper_cleanup_timeout_ms,
            )
            slots = SlotPool(identity.profiles)
            owner = _OwnedServer(identity.profiles, slots, inputs=inputs, helper=helper)
        await relisten(listener, timeout_ms=inputs.frame_timeout_ms)
        service = await owner.start(listener)
        loop = asyncio.get_running_loop()
        installed_signals: list[signal.Signals] = []
        try:
            listener.listen(_LISTEN_BACKLOG)  # Preserve IMAGE's backlog after asyncio's own listen.
            requested = asyncio.Event() if stop is None else stop
            if stop is None:
                for signum in (signal.SIGTERM, signal.SIGINT):
                    loop.add_signal_handler(signum, requested.set)
                    installed_signals.append(signum)
            sys.stdout.write("READY_ATTESTD\n")
            sys.stdout.flush()
            await requested.wait()
        finally:
            try:
                shutdown = asyncio.create_task(
                    _shutdown_owned(
                        service,
                        owner,
                        helper,
                        inputs.frame_timeout_ms + inputs.helper_cleanup_timeout_ms,
                    )
                )
                await _join_shutdown(shutdown)
            finally:
                for signum in installed_signals:
                    loop.remove_signal_handler(signum)
    finally:
        try:
            if helper is not None:
                helper.close_identity()
        finally:
            listener.close()


def main(argv: Sequence[str] | None = None, *, inputs: RuntimeInputs | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if (
        len(args) != _ARGUMENT_COUNT
        or args[0] != "--trusted-release"
        or args[2:] != ["--listen-fd", str(LISTEN_FD)]
    ):
        sys.stderr.write("USAGE_ATTESTD\n")
        return 2
    try:
        asyncio.run(run(Path(args[1]), LISTEN_FD, inputs=inputs))
    except StartupHeldError as error:
        sys.stderr.write(error.code.value + "\n")
        return 78
    except (OSError, ValueError, RuntimeError, TypeError):
        sys.stderr.write(StartupCode.REFUSED.value + "\n")
        return 78
    return 0
