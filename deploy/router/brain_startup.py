# IMAGE is a protected standalone script namespace, never a product import path.
# ruff: noqa: INP001
"""B10 actual CLI observation producer for the B6 runner's public startup metadata.

Root selects only the installed approved policy. A bounded trusted IMAGE child
drops to actual uid1120 and asks the existing root helper for its frozen VERSION
command. No bot code executes as an ai uid and no credential/account file is read
here. Only a completed v1 helper receipt, actual output parsing, and equal tree
measurements before/after can produce a protected observation. Missing pins HOLD.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import secrets
import select
import signal
import socket
import stat
import struct
import sys
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING, Final, NoReturn, Protocol, cast


def _load_image(name: str) -> None:
    path = Path(__file__).absolute().with_name(name + ".py")
    for parent in reversed(path.parents):
        info = parent.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise RuntimeError("unprotected IMAGE startup ancestor")
    info = path.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != 0
        or info.st_mode & 0o022
        or info.st_nlink != 1
    ):
        raise RuntimeError("unprotected IMAGE startup module")
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("IMAGE startup loader unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)


if TYPE_CHECKING:
    from deploy.router import brain_ollama_server as server_module


if TYPE_CHECKING or __package__ == "deploy.router":
    from deploy.router import brain_root_policy as policy
    from deploy.router import brain_spawn_helper as helper
else:
    _load_image("brain_spawn_helper")
    _load_image("brain_root_policy")
    policy = sys.modules["brain_root_policy"]
    helper = sys.modules["brain_spawn_helper"]

OBSERVATIONS: Final = Path("/run/brain/startup")
HELPER_SOCKET: Final = Path("/run/brain/helper.sock")
_CAP: Final = 64 * 1024
_MEDIATOR_CAP: Final = 4 * _CAP + 4096
_OBSERVATION_CAP: Final = 4096
_MS_NS: Final = 1_000_000
_SOCKET_MODE: Final = 0o660
_DIRECTORY_MODE: Final = 0o755
_PUBLIC_MODE: Final = 0o444
_UCRED: Final = struct.Struct("3i")
_UNREAPED: Final[set[int]] = set()
_VERSION_PATTERNS: Final = {
    "claude_cli": r"(\d+\.\d+\.\d+) \(Claude Code\)",
    "agy_cli": r"(\d+\.\d+\.\d+)",
    "codex_cli": r"codex-cli (\d+\.\d+\.\d+)",
    "grok_cli": r"grok (\d+\.\d+\.\d+) \([0-9a-f]+\)",
}


class StartupHeldError(RuntimeError):
    """Fixed IMAGE refusal, never a raw program response or foreign error detail."""


class VersionOperationalError(StartupHeldError):
    """Only an authenticated, completed local VERSION failure, never a trust refusal."""

    def __init__(self, code: str, wait_status: int, cleanup: str = "COMPLETE") -> None:
        if code not in {"CLI_EXIT_NONZERO", "CLI_VERSION_UNOBSERVED", "CLI_VERSION_MISMATCH"}:
            raise StartupHeldError("VERSION_RESULT_REFUSED")
        if cleanup != "COMPLETE" or type(wait_status) is not int:
            raise StartupHeldError("VERSION_RESULT_REFUSED")
        raw = helper._raw_status(wait_status)  # noqa: SLF001 -- Reuse the exact native terminal-status decoder.
        if raw is None or not os.WIFEXITED(raw):
            raise StartupHeldError("VERSION_RESULT_REFUSED")
        if (code == "CLI_EXIT_NONZERO") != (os.WEXITSTATUS(raw) != 0):
            raise StartupHeldError("VERSION_RESULT_REFUSED")
        super().__init__(code)
        self.code, self.wait_status, self.cleanup = code, raw, cleanup


def _model_free_request(request: bytes) -> bool:
    """The actual parent already resolved this closed private request through RootPolicy."""
    value = json.loads(request)
    return (
        type(value) is dict
        and value.get("helper_mode") == "CALL"
        and value.get("kind") == "VERSION"
        and "model" not in value
    )


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )


_OLLAMA_CLI_LINE_COUNT: Final = 2


def _ollama_parse_cli_version(raw: bytes) -> tuple[str, str]:
    lines = raw.splitlines(keepends=True)
    if (
        len(lines) != _OLLAMA_CLI_LINE_COUNT
        or lines[0] != b"Warning: could not connect to a running Ollama instance\n"
    ):
        raise RuntimeError("CLI_VERSION_UNOBSERVED")
    matched = re.fullmatch(
        rb"Warning: client version is ([0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6})\n", lines[1]
    )
    if matched is None:
        raise RuntimeError("CLI_VERSION_UNOBSERVED")
    return matched[1].decode("ascii"), hashlib.sha256(lines[1]).hexdigest()


def parse_version(provider: str, stdout: bytes) -> str:
    """Pinned B5 fullmatch parser; terminal escapes are conservatively refused.

    The four patterns are parity-tested against L0. A desired version is never
    returned for absent, malformed, extra or undecodable observed output.
    """
    if type(stdout) is not bytes or not 0 < len(stdout) <= _CAP:
        raise StartupHeldError("CLI_VERSION_UNOBSERVED")
    if provider == "ollama":
        try:
            actual, _public_line_sha256 = _ollama_parse_cli_version(stdout)
        except RuntimeError:
            raise StartupHeldError("CLI_VERSION_UNOBSERVED") from None
        return actual
    pattern = _VERSION_PATTERNS.get(provider)
    if pattern is None or type(stdout) is not bytes or not 0 < len(stdout) <= _CAP:
        raise StartupHeldError("CLI_VERSION_UNOBSERVED")
    try:
        text = stdout.decode("utf-8").strip()
    except UnicodeError:
        raise StartupHeldError("CLI_VERSION_UNOBSERVED") from None
    found = re.fullmatch(pattern, text)
    if found is None:
        raise StartupHeldError("CLI_VERSION_UNOBSERVED")
    return found[1]


def _limit(value: int) -> int:
    if type(value) is not int or not 0 < value <= helper.CLOUD_CEILING_MS:
        raise StartupHeldError("FINITE_STARTUP_LIMIT_REQUIRED")
    return value


def _endpoint() -> os.stat_result:
    helper._root_parents(HELPER_SOCKET)  # noqa: SLF001 - same protected IMAGE custody owner.
    info = HELPER_SOCKET.lstat()
    if (
        not stat.S_ISSOCK(info.st_mode)
        or info.st_uid != 0
        or info.st_gid != helper.ATTESTD_UID
        or stat.S_IMODE(info.st_mode) != _SOCKET_MODE
        or info.st_nlink != 1
    ):
        raise StartupHeldError("HELPER_ENDPOINT_REFUSED")
    return info


def _authenticate(connection: socket.socket) -> None:
    pid, uid, _gid = _UCRED.unpack(
        connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _UCRED.size)
    )
    if pid <= 0 or uid != 0:
        raise StartupHeldError("HELPER_ROOT_PEER_REQUIRED")


def _drain(
    connection: socket.socket,
    descriptors: tuple[int, ...],
    clock: helper.ClockPort,
    deadline: int,
    *,
    operational: bool = False,
) -> tuple[bytes, bytes]:
    stdin, stdout, stderr = descriptors
    os.close(stdin)
    pending = {stdout: bytearray(), stderr: bytearray()}
    output = pending[stdout], pending[stderr]
    terminal: helper.Exit | None = None
    try:
        for descriptor in pending:
            os.set_blocking(descriptor, False)
        while pending or terminal is None:
            remaining = deadline - clock.monotonic_ns()
            if remaining <= 0:
                raise StartupHeldError("VERSION_PROBE_DEADLINE")
            watching = list(pending)
            if terminal is None:
                watching.append(connection.fileno())
            ready, _writing, _errors = select.select(watching, [], [], remaining / 1_000_000_000)
            for descriptor in ready:
                if descriptor == connection.fileno():
                    terminal = helper.receive_exit(
                        connection, clock=clock, deadline=deadline, protocol_version=1
                    )
                else:
                    _drain_part(pending, descriptor)
        if operational:
            _version_terminal(connection, terminal, clock, deadline)
        else:
            _completed(terminal)
        return bytes(output[0]), bytes(output[1])
    finally:
        for descriptor in pending:
            os.close(descriptor)


def _drain_part(pending: dict[int, bytearray], descriptor: int) -> None:
    data = os.read(descriptor, 16 * 1024)
    if data:
        pending[descriptor].extend(data)
        if len(pending[descriptor]) > _CAP:
            raise StartupHeldError("VERSION_OUTPUT_LIMIT")
    else:
        os.close(descriptor)
        del pending[descriptor]


def _completed(terminal: helper.Exit | None) -> None:
    if (
        terminal is None
        or terminal.reason != "EXITED"
        or terminal.wait_status != 0
        or terminal.cleanup != "COMPLETE"
    ):
        raise StartupHeldError("VERSION_HELPER_COMPLETION_REQUIRED")


def _version_terminal(
    connection: socket.socket,
    terminal: helper.Exit | None,
    clock: helper.ClockPort,
    deadline: int,
) -> None:
    if (
        type(terminal) is not helper.Exit
        or terminal.reason != "EXITED"
        or terminal.cleanup != "COMPLETE"
        or terminal.protocol_version != 1
    ):
        raise StartupHeldError("VERSION_HELPER_COMPLETION_REQUIRED")
    raw = helper._raw_status(terminal.wait_status)  # noqa: SLF001 -- Native terminal fact, not an exit-code guess.
    if raw is None or not os.WIFEXITED(raw):
        raise StartupHeldError("VERSION_HELPER_COMPLETION_REQUIRED")
    remaining = deadline - clock.monotonic_ns()
    if remaining <= 0 or not select.select([connection], [], [], remaining / _MS_NS / 1000)[0]:
        raise StartupHeldError("VERSION_HELPER_EOF_REQUIRED")
    payload, ancillary, flags, _address = connection.recvmsg(
        1, socket.CMSG_SPACE(16 * struct.calcsize("i")), socket.MSG_CMSG_CLOEXEC
    )
    descriptors = helper._extract_rights(ancillary)  # noqa: SLF001 -- Close any refused received rights.
    try:
        if payload or ancillary or flags & ~socket.MSG_CMSG_CLOEXEC:
            raise StartupHeldError("VERSION_HELPER_EOF_REQUIRED")
    finally:
        helper._close(descriptors)  # noqa: SLF001 -- Native owned received descriptors only.
    if raw != 0:
        raise VersionOperationalError("CLI_EXIT_NONZERO", raw)


def _helper_version(
    request: bytes, timeout_ms: int, frame_ms: int, cleanup_ms: int
) -> tuple[bytes, bytes]:
    if os.getuid() != helper.ATTESTD_UID or os.geteuid() != helper.ATTESTD_UID:
        raise StartupHeldError("ACTUAL_ATTESTD_UID_REQUIRED")
    clock = helper.MonotonicClock()
    endpoint = _endpoint()
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(frame_ms / 1000)
        connection.connect(str(HELPER_SOCKET))
        _authenticate(connection)  # BEFORE any request byte.
        after = _endpoint()
        if (endpoint.st_dev, endpoint.st_ino) != (after.st_dev, after.st_ino):
            raise StartupHeldError("HELPER_ENDPOINT_CHANGED")
        connection.sendall(len(request).to_bytes(4, "big") + request)
        deadline = clock.monotonic_ns() + frame_ms * _MS_NS
        handoff = helper.receive_handoff(connection, kind="CALL", clock=clock, deadline=deadline)
        connection.settimeout((timeout_ms + cleanup_ms) / 1000)
        return _drain(
            connection,
            handoff.descriptors,
            clock,
            clock.monotonic_ns() + (timeout_ms + cleanup_ms) * _MS_NS,
            operational=_model_free_request(request),
        )


def _write_all(descriptor: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        count = os.write(descriptor, view)
        if count <= 0:
            raise StartupHeldError("STARTUP_WRITE_REFUSED")
        view = view[count:]


def _mediator_child(
    read_fd: int, write_fd: int, request: bytes, limits: tuple[int, int, int]
) -> NoReturn:
    try:
        os.close(read_fd)
        helper._close_except({write_fd})  # noqa: SLF001 - IMAGE closes inherited root descriptors.
        os.setgroups([])
        os.setgid(helper.ATTESTD_UID)
        os.setuid(helper.ATTESTD_UID)
        try:
            stdout, stderr = _helper_version(request, *limits)
        except VersionOperationalError as error:
            _write_all(
                write_fd,
                _canonical(
                    {
                        "format": "brain.version.result.v1",
                        "outcome": "OPERATIONAL_FAILURE",
                        "code": error.code,
                        "wait_status": error.wait_status,
                        "cleanup": error.cleanup,
                    }
                ),
            )
        else:
            value: dict[str, object] = {"stdout": stdout.hex(), "stderr": stderr.hex()}
            if _model_free_request(request):
                value.update(
                    format="brain.version.result.v1",
                    outcome="OBSERVED",
                    wait_status=0,
                    cleanup="COMPLETE",
                )
            _write_all(write_fd, _canonical(value))
    except (
        OSError,
        RuntimeError,
        ValueError,
        TypeError,
        AttributeError,
        helper.HelperError,
        struct.error,
    ):
        os._exit(1)
    os._exit(0)


def _mediator(
    request: bytes, timeout_ms: int, frame_ms: int, cleanup_ms: int
) -> tuple[bytes, bytes]:
    read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
    try:
        pid = os.fork()
    except OSError:
        os.close(read_fd)
        os.close(write_fd)
        raise
    if pid == 0:
        _mediator_child(read_fd, write_fd, request, (timeout_ms, frame_ms, cleanup_ms))
    os.close(write_fd)
    clock = helper.MonotonicClock()
    deadline = clock.monotonic_ns() + (timeout_ms + frame_ms + cleanup_ms) * _MS_NS
    data = bytearray()
    reaped = False
    try:
        while True:
            remaining = deadline - clock.monotonic_ns()
            if remaining <= 0 or not select.select([read_fd], [], [], remaining / 1_000_000_000)[0]:
                raise StartupHeldError("VERSION_MEDIATOR_DEADLINE")
            chunk = os.read(read_fd, 16 * 1024)
            if not chunk:
                break
            data.extend(chunk)
            if len(data) > _MEDIATOR_CAP:
                raise StartupHeldError("VERSION_MEDIATOR_LIMIT")
        while clock.monotonic_ns() < deadline:
            waited, status = os.waitpid(pid, os.WNOHANG)
            if waited:
                reaped = True
                if _model_free_request(request):
                    return _decode_version_result(data, status)
                return _decode_mediator(data, status)
            select.select(
                [], [], [], min(0.01, max(0, deadline - clock.monotonic_ns()) / 1_000_000_000)
            )
        raise StartupHeldError("VERSION_MEDIATOR_DEADLINE")
    finally:
        os.close(read_fd)
        if not reaped:
            _reap_owned(pid, cleanup_ms)


def _reap_owned(pid: int, cleanup_ms: int) -> None:
    """Bounded actual waitpid ownership/reaping; never forget an unconfirmed child."""
    clock = helper.MonotonicClock()
    deadline = clock.monotonic_ns() + _limit(cleanup_ms) * _MS_NS
    try:
        waited, _status = os.waitpid(pid, os.WNOHANG)
    except ChildProcessError:
        _UNREAPED.discard(pid)
        return
    if not waited:
        with suppress(ProcessLookupError):
            os.kill(pid, signal.SIGKILL)
    while not waited and clock.monotonic_ns() < deadline:
        select.select(
            [], [], [], min(0.01, max(0, deadline - clock.monotonic_ns()) / 1_000_000_000)
        )
        try:
            waited, _status = os.waitpid(pid, os.WNOHANG)
        except ChildProcessError:
            waited = pid
    if not waited:
        _UNREAPED.add(pid)
        raise StartupHeldError("VERSION_MEDIATOR_CLEANUP_UNCONFIRMED")
    _UNREAPED.discard(pid)


def pending_children() -> tuple[int, ...]:
    """Owned cleanup debt for the IMAGE supervisor; never a success receipt."""
    return tuple(sorted(_UNREAPED))


def reap_pending(cleanup_timeout_ms: int) -> None:
    for pid in pending_children():
        _reap_owned(pid, cleanup_timeout_ms)


def _result_pairs(values: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in values:
        if key in result:
            raise StartupHeldError("VERSION_MEDIATOR_FAILED")
        result[key] = value
    return result


def _version_result(value: object) -> tuple[bytes, bytes]:
    if type(value) is not dict:
        raise StartupHeldError("VERSION_MEDIATOR_FAILED")
    if value.get("format") != "brain.version.result.v1" or value.get("cleanup") != "COMPLETE":
        raise StartupHeldError("VERSION_MEDIATOR_FAILED")
    if value.get("outcome") == "OPERATIONAL_FAILURE":
        if (
            set(value) != {"format", "outcome", "code", "wait_status", "cleanup"}
            or value["code"] != "CLI_EXIT_NONZERO"
        ):
            raise StartupHeldError("VERSION_MEDIATOR_FAILED")
        raise VersionOperationalError(value["code"], value["wait_status"], value["cleanup"])
    if (
        set(value) != {"format", "outcome", "stdout", "stderr", "wait_status", "cleanup"}
        or value["outcome"] != "OBSERVED"
        or type(value["wait_status"]) is not int
        or value["wait_status"] != 0
        or type(value["stdout"]) is not str
        or type(value["stderr"]) is not str
    ):
        raise StartupHeldError("VERSION_MEDIATOR_FAILED")
    stdout, stderr = bytes.fromhex(value["stdout"]), bytes.fromhex(value["stderr"])
    if len(stdout) > _CAP or len(stderr) > _CAP:
        raise StartupHeldError("VERSION_MEDIATOR_FAILED")
    return stdout, stderr


def _decode_version_result(data: bytes | bytearray, status: int) -> tuple[bytes, bytes]:
    if type(status) is not int or status != 0 or type(data) not in {bytes, bytearray}:
        raise StartupHeldError("VERSION_MEDIATOR_FAILED")
    try:
        value = json.loads(data, object_pairs_hook=_result_pairs)
        _version_canonical(value, data)
        result = _version_result(value)
    except VersionOperationalError:
        raise
    except (ValueError, TypeError, KeyError, RecursionError):
        raise StartupHeldError("VERSION_MEDIATOR_FAILED") from None
    else:
        return result


def _version_canonical(value: object, data: bytes | bytearray) -> None:
    if _canonical(value) != data:
        raise StartupHeldError("VERSION_MEDIATOR_FAILED")


def _decode_mediator(data: bytes | bytearray, status: int) -> tuple[bytes, bytes]:
    value = json.loads(data)
    if status != 0 or type(value) is not dict or set(value) != {"stdout", "stderr"}:
        raise StartupHeldError("VERSION_MEDIATOR_FAILED")
    if any(type(value[name]) is not str for name in ("stdout", "stderr")):
        raise StartupHeldError("VERSION_MEDIATOR_FAILED")
    stdout, stderr = bytes.fromhex(value["stdout"]), bytes.fromhex(value["stderr"])
    if len(stdout) > _CAP or len(stderr) > _CAP:
        raise StartupHeldError("VERSION_MEDIATOR_FAILED")
    return stdout, stderr


class _OllamaPublicationInstaller(Protocol):
    def _rename_new(self, parent: int, source: str, target: str) -> None: ...


def _ollama_publication_installer() -> _OllamaPublicationInstaller:
    # One fixed existing IMAGE implementation, never a caller module selector.
    if "brain_cli_install" not in sys.modules:
        _load_image("brain_cli_install")
    return cast("_OllamaPublicationInstaller", sys.modules["brain_cli_install"])


class _OllamaPublicationBirth:
    """Private bytes custody only; original Kernel lifetime binding is NOT implemented.

    This object deliberately has no accept/withdraw-after-worker API. A pidfd
    becoming readable does not establish original group/EOF/retiring-IO barriers.
    The Root owner must retain this object before its future fixed fork. No
    current IMAGE call site constructs or dispatches it.
    """

    def __init__(
        self,
        server: server_module.OwnedOllamaServer,
        installed: server_module.InstalledOllamaDescriptor,
    ) -> None:
        if server.root_parent_pid != os.getpid() or server.installed is not installed:
            raise StartupHeldError("OLLAMA_ORIGINAL_ROOT_GRAPH_REQUIRED")
        # All graph facts are rechecked against held native handles. No PID/FD
        # number, caller boolean, path or response establishes this custody.
        server.publication_fds(installed)
        self.server, self.installed = server, installed
        self._installer = _ollama_publication_installer()
        self.parent = -1
        self.file: int | None = None
        self.temporary = ".ollama." + secrets.token_hex(8)
        self.name = "ollama.json"
        self._renamed = False
        self._close_error: BaseException | None = None
        try:
            helper._root_parents(OBSERVATIONS)  # noqa: SLF001 -- Original immutable parent guard.
            created = _create_observations()
            self.parent = os.open(
                OBSERVATIONS, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
            )
            if created:
                os.fchmod(self.parent, _DIRECTORY_MODE)
            self._initial_directory()
            self.file = os.open(
                self.temporary,
                os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                _PUBLIC_MODE,
                dir_fd=self.parent,
            )
            os.fchmod(self.file, _PUBLIC_MODE)
            self.birth = _target_identity(os.fstat(self.file))
            self._directory()
        except BaseException as primary:
            # Constructor has not returned or handed resources to a fork. This
            # one unshared constructor rollback is not worker retirement.
            try:
                self._discard_unshared_constructor_birth()
                self._close_unlinked()
            except BaseException as cleanup:  # noqa: BLE001 -- Retain both failures/cancellation.
                vars(primary)["ollama_publication_debt"] = self
                raise BaseExceptionGroup(
                    "Ollama publication birth", [primary, cleanup]
                ) from primary
            raise

    def _initial_directory(self) -> None:
        info = os.fstat(self.parent)
        self.parent_identity = _directory_identity(info)
        if (
            info.st_uid != 0
            or stat.S_IMODE(info.st_mode) != _DIRECTORY_MODE
            or self.parent_identity != _directory_identity(OBSERVATIONS.lstat())
        ):
            raise StartupHeldError("OBSERVATION_DIRECTORY_REFUSED")
        # Same previous-owner refusal and error ordering as constructor V3.
        if _target(self.parent, self.name) is not None:
            raise StartupHeldError("OLLAMA_PUBLICATION_PRIOR_OWNER_REQUIRED")

    def _directory(self) -> None:
        if (
            self.parent < 0
            or self.parent_identity != _directory_identity(os.fstat(self.parent))
            or self.parent_identity != _directory_identity(OBSERVATIONS.lstat())
        ):
            raise StartupHeldError("OBSERVATION_DIRECTORY_CHANGED")

    def inherited_fds(self) -> tuple[int, ...]:
        self._directory()
        if self.file is None:
            raise StartupHeldError("OBSERVATION_CUSTODY_UNAVAILABLE")
        return (*self.server.publication_fds(self.installed), self.parent, self.file)

    def write_once(self, value: dict[str, object]) -> tuple[str, int]:
        """Only DATA; no completed/accepted observation or process retirement claim."""
        if (
            os.getpid() == self.server.root_parent_pid
            or os.getppid() != self.server.root_parent_pid
        ):
            raise StartupHeldError("OLLAMA_FIXED_INHERITED_WORKER_REQUIRED")
        self.inherited_fds()
        if self.file is None or value.get("provider_id") != "ollama":
            raise StartupHeldError("OLLAMA_PUBLICATION_INPUT_REFUSED")
        if (
            os.fstat(self.file).st_size != 0
            or _target_identity(_target(self.parent, self.temporary)) != self.birth
        ):
            raise StartupHeldError("OBSERVATION_BIRTH_CHANGED")
        data = _canonical(value)
        if not 0 < len(data) <= _OBSERVATION_CAP:
            raise StartupHeldError("OBSERVATION_LIMIT")
        try:
            _write_all(self.file, data)
            os.fsync(self.file)
            self._directory()
            self._written_temporary(self.file)
            # Atomic NO_REPLACE, including a foreign arrival AFTER any earlier
            # check. Never replace a matching or apparently Root-owned target.
            self._installer._rename_new(self.parent, self.temporary, self.name)  # noqa: SLF001 -- Same original atomic installer primitive.
            self._renamed = True
            os.fsync(self.parent)
            self._written_bytes(data)
        except BaseException as primary:
            vars(primary)["ollama_publication_debt"] = self
            raise
        return hashlib.sha256(data).hexdigest(), len(data)

    def _written_temporary(self, descriptor: int) -> None:
        if _target_identity(_target(self.parent, self.temporary)) != _target_identity(
            os.fstat(descriptor)
        ):
            raise StartupHeldError("OBSERVATION_BIRTH_CHANGED")

    def _written_bytes(self, expected: bytes) -> None:
        if self.read_owned_bytes() != expected:
            raise StartupHeldError("OBSERVATION_OWNED_BYTES_CHANGED")

    def read_owned_bytes(self) -> bytes:
        """An owned DATA read, never acceptance of a worker, group or success."""
        self._directory()
        if self.file is None:
            raise StartupHeldError("OBSERVATION_CUSTODY_UNAVAILABLE")
        info = os.fstat(self.file)
        own = _target_identity(info)
        published = _target_identity(_target(self.parent, self.name)) == own
        name = self.name if published else self.temporary
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != 0
            or info.st_nlink != 1
            or stat.S_IMODE(info.st_mode) != _PUBLIC_MODE
            or not 0 < info.st_size <= _OBSERVATION_CAP
            or _target_identity(_target(self.parent, name)) != own
        ):
            raise StartupHeldError("OBSERVATION_OWNED_INODE_CHANGED")
        data = os.pread(self.file, _OBSERVATION_CAP + 1, 0)
        if (
            len(data) != info.st_size
            or _target_identity(os.fstat(self.file)) != own
            or _target_identity(_target(self.parent, name)) != own
        ):
            raise StartupHeldError("OBSERVATION_OWNED_BYTES_CHANGED")
        return data

    def withdraw_retired(self) -> None:
        """DATA ownership only; the Kernel-bound caller must first retire its run.

        This method deliberately provides no PID/token/boolean acceptance API.
        Its caller is the concrete original installation lifecycle owner.
        """
        if self._close_error is not None:
            raise self._close_error
        self._directory()
        if self.file is None:
            raise StartupHeldError("OBSERVATION_CUSTODY_UNAVAILABLE")
        info = os.fstat(self.file)
        own = _target_identity(info)
        if info.st_nlink == 0:
            os.fsync(self.parent)
            self._close_unlinked()
            return
        name = (
            self.name
            if _target_identity(_target(self.parent, self.name)) == own
            else self.temporary
        )
        if info.st_nlink != 1 or _target_identity(_target(self.parent, name)) != own:
            raise StartupHeldError("OLLAMA_PUBLICATION_WITHDRAWAL_OWNER_CHANGED")
        tombstone = ".ollama-owned-retire-" + secrets.token_hex(8)
        self._installer._rename_new(self.parent, name, tombstone)  # noqa: SLF001 -- Same NO_REPLACE custody primitive.
        after = _target_identity(os.fstat(self.file))
        if (
            after is None
            or own is None
            or after[:8] != own[:8]
            or _target_identity(_target(self.parent, tombstone)) != after
        ):
            self._installer._rename_new(self.parent, tombstone, name)  # noqa: SLF001 -- Never overwrite a foreign arrival while restoring.
            raise StartupHeldError("OLLAMA_PUBLICATION_WITHDRAWAL_OWNER_CHANGED")
        os.unlink(tombstone, dir_fd=self.parent)
        os.fsync(self.parent)
        self._close_unlinked()

    def _discard_unshared_constructor_birth(self) -> None:
        if self.file is None:
            return
        self._directory()
        info = os.fstat(self.file)
        own = _target_identity(info)
        if (
            info.st_size != 0
            or info.st_nlink != 1
            or _target_identity(_target(self.parent, self.temporary)) != own
        ):
            raise StartupHeldError("OLLAMA_PUBLICATION_UNSHARED_ROLLBACK_DEBT")
        tombstone = ".ollama-unshared-retire-" + secrets.token_hex(8)
        self._installer._rename_new(self.parent, self.temporary, tombstone)  # noqa: SLF001 -- Existing NO_REPLACE preserves any foreign destination.
        after = _target_identity(os.fstat(self.file))
        # rename legitimately advances ctime. Keep every other before-field,
        # and compare the named leaf to the actual held descriptor AFTER rename.
        if (
            after is None
            or own is None
            or after[:8] != own[:8]
            or _target_identity(_target(self.parent, tombstone)) != after
        ):
            self._installer._rename_new(self.parent, tombstone, self.temporary)  # noqa: SLF001 -- Restore without overwriting a new foreign leaf.
            raise StartupHeldError("OLLAMA_PUBLICATION_UNSHARED_ROLLBACK_DEBT")
        os.unlink(tombstone, dir_fd=self.parent)
        os.fsync(self.parent)

    def _close_unlinked(self) -> None:
        # Only the failed, not-yet-exposed constructor calls this method. There
        # is intentionally NO public close/withdraw-after-worker API to guess
        # whether original Child/group/EOF/retiring IO are really finished.
        if self._close_error is not None:
            raise self._close_error
        errors: list[BaseException] = []
        if self.file is not None and os.fstat(self.file).st_nlink != 0:
            raise StartupHeldError("OLLAMA_PUBLICATION_LINK_DEBT")
        for name in ("file", "parent"):
            descriptor = getattr(self, name)
            if descriptor is None or descriptor < 0:
                continue
            try:
                os.close(descriptor)
            except BaseException as error:  # noqa: BLE001 -- Finish all closes; rethrow faults.
                errors.append(error)
            else:
                setattr(self, name, None if name == "file" else -1)
        if errors:
            self._close_error = (
                errors[0]
                if len(errors) == 1
                else BaseExceptionGroup("Ollama publication constructor close", errors)
            )
            vars(self._close_error)["ollama_publication_debt"] = self
            raise self._close_error


def _publish(provider: str, value: dict[str, object]) -> Path:
    if provider == "ollama":
        raise StartupHeldError("OLLAMA_ORIGINAL_INHERITED_PUBLICATION_REQUIRED")
    helper._root_parents(OBSERVATIONS)  # noqa: SLF001 - same IMAGE custody owner.
    created = _create_observations()
    directory = os.open(OBSERVATIONS, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    temporary = "." + provider + "." + secrets.token_hex(8)
    try:
        info = os.fstat(directory)
        if created:
            os.fchmod(directory, _DIRECTORY_MODE)
            info = os.fstat(directory)
        if (
            info.st_uid != 0
            or stat.S_IMODE(info.st_mode) != _DIRECTORY_MODE
            or _directory_identity(info) != _directory_identity(OBSERVATIONS.lstat())
        ):
            raise StartupHeldError("OBSERVATION_DIRECTORY_REFUSED")
        name = provider + ".json"
        old = _target(directory, name)
        if old is not None and (
            not stat.S_ISREG(old.st_mode)
            or old.st_uid != 0
            or old.st_nlink != 1
            or stat.S_IMODE(old.st_mode) != _PUBLIC_MODE
        ):
            raise StartupHeldError("OBSERVATION_TARGET_REFUSED")
        data = _canonical(value)
        if len(data) > _OBSERVATION_CAP:
            raise StartupHeldError("OBSERVATION_LIMIT")
        descriptor = os.open(
            temporary,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            _PUBLIC_MODE,
            dir_fd=directory,
        )
        try:
            os.fchmod(descriptor, _PUBLIC_MODE)
            _write_all(descriptor, data)
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        current = _target(directory, name)
        if _target_identity(current) != _target_identity(old) or _directory_identity(
            info
        ) != _directory_identity(OBSERVATIONS.lstat()):
            raise StartupHeldError("OBSERVATION_TARGET_CHANGED")
        os.replace(temporary, name, src_dir_fd=directory, dst_dir_fd=directory)
        os.fsync(directory)
        return OBSERVATIONS / name
    finally:
        with suppress(FileNotFoundError):
            os.unlink(temporary, dir_fd=directory)
        os.close(directory)


def _create_observations() -> bool:
    try:
        OBSERVATIONS.mkdir(mode=_DIRECTORY_MODE)
    except FileExistsError:
        return False
    return True


def _directory_identity(info: os.stat_result) -> tuple[int, int, int, int, int]:
    return info.st_dev, info.st_ino, info.st_uid, info.st_gid, info.st_mode


def _target_identity(info: os.stat_result | None) -> tuple[int, ...] | None:
    """Readers may advance atime; every custody/content identity field still binds."""
    if info is None:
        return None
    return (
        info.st_dev,
        info.st_ino,
        info.st_uid,
        info.st_gid,
        info.st_mode,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _target(directory: int, name: str) -> os.stat_result | None:
    try:
        return os.stat(name, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return None


def _observe_value(
    trusted_release: Path,
    provider: str,
    model_fields: dict[str, str],
    *,
    timeout_ms: int,
    frame_timeout_ms: int,
    cleanup_timeout_ms: int,
) -> dict[str, object]:
    """Actual IMAGE bootstrap operation; authority is installed policy plus native observations."""
    if os.getuid() != 0 or os.geteuid() != 0:
        raise StartupHeldError("IMAGE_ROOT_REQUIRED")
    if _UNREAPED:
        raise StartupHeldError("VERSION_MEDIATOR_CLEANUP_UNCONFIRMED")
    timeout, frame, cleanup = (
        _limit(value) for value in (timeout_ms, frame_timeout_ms, cleanup_timeout_ms)
    )
    owner = policy.RootPolicy.from_paths(trusted_release)
    receipt = policy._protected_bytes(trusted_release / "root.trust.json", 4096)  # noqa: SLF001 - reuse actual immutable receipt reader.
    metadata = json.loads(receipt)
    request = _canonical(
        {
            "helper_mode": "CALL",
            "provider": provider,
            "kind": "VERSION",
            **model_fields,
            "system": "",
            "prompt": "",
            "schema_id": "",
            "schema": "",
            "timeout_ms": timeout,
        }
    )
    launch = owner.resolve(request)
    before = policy.tree_sha256(launch.binary.parent.parent)
    if before != launch.tree_sha256:
        raise StartupHeldError("CLI_TREE_PIN_MISMATCH")
    operational_error: VersionOperationalError | None = None
    try:
        stdout, stderr = _mediator(request, timeout, frame, cleanup)
    except VersionOperationalError as error:
        operational_error = error
        stdout = stderr = b""
    actual = ""
    if operational_error is None:
        try:
            actual = parse_version(provider, stdout)
        except StartupHeldError:
            if model_fields:
                raise
            operational_error = VersionOperationalError("CLI_VERSION_UNOBSERVED", 0)
    after = policy.tree_sha256(launch.binary.parent.parent)
    if (
        owner.resolve(request) != launch
        or before != after
        or policy._protected_bytes(trusted_release / "root.trust.json", 4096) != receipt  # noqa: SLF001 - exact protected receipt recheck.
    ):
        raise StartupHeldError("CLI_RELEASE_CHANGED")
    if operational_error is not None:
        raise operational_error
    row = next(row for row in owner.profiles if row.provider == provider)
    if actual != row.version:
        if not model_fields:
            raise VersionOperationalError("CLI_VERSION_MISMATCH", 0)
        raise StartupHeldError("CLI_VERSION_MISMATCH")
    return {
        "format": "brain.startup.v1",
        "provider_id": provider,
        "runner_uid": launch.cli_uid + 30,
        "cli_uid": launch.cli_uid,
        "sv": metadata["sv"],
        "seq": metadata["seq"],
        "bundle_sha256": metadata["bundle_sha256"],
        "table_sha256": metadata["table_sha256"],
        "receipt_sha256": hashlib.sha256(receipt).hexdigest(),
        "tree_pin_sha256": launch.tree_sha256,
        "tree_sha256": after,
        "cli_version": actual,
        "stdout_sha256": hashlib.sha256(stdout).hexdigest(),
        "stderr_sha256": hashlib.sha256(stderr).hexdigest(),
        "measured_mono_ns": helper.MonotonicClock().monotonic_ns(),
    }


def _observe(
    trusted_release: Path,
    provider: str,
    model_fields: dict[str, str],
    *,
    timeout_ms: int,
    frame_timeout_ms: int,
    cleanup_timeout_ms: int,
) -> Path:
    if provider == "ollama":
        raise StartupHeldError("OLLAMA_ORIGINAL_INHERITED_PUBLICATION_REQUIRED")
    value = _observe_value(
        trusted_release,
        provider,
        model_fields,
        timeout_ms=timeout_ms,
        frame_timeout_ms=frame_timeout_ms,
        cleanup_timeout_ms=cleanup_timeout_ms,
    )
    return _publish(provider, value)


def observe(
    trusted_release: Path,
    provider: str,
    model: str,
    *,
    timeout_ms: int,
    frame_timeout_ms: int,
    cleanup_timeout_ms: int,
) -> Path:
    """Retain the strict supplied-model IMAGE API and all observation guards."""
    return _observe(
        trusted_release,
        provider,
        {"model": model},
        timeout_ms=timeout_ms,
        frame_timeout_ms=frame_timeout_ms,
        cleanup_timeout_ms=cleanup_timeout_ms,
    )


def observe_version(
    trusted_release: Path,
    provider: str,
    *,
    timeout_ms: int,
    frame_timeout_ms: int,
    cleanup_timeout_ms: int,
) -> Path:
    """Observe installed code without selecting a model or claiming account readiness."""
    return _observe(
        trusted_release,
        provider,
        {},
        timeout_ms=timeout_ms,
        frame_timeout_ms=frame_timeout_ms,
        cleanup_timeout_ms=cleanup_timeout_ms,
    )
