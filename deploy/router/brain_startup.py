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
import select
import secrets
import signal
import socket
import stat
import struct
import sys
from pathlib import Path
from typing import Final, cast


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


if __package__ == "deploy.router":
    from deploy.router import brain_root_policy as policy
    from deploy.router import brain_spawn_helper as helper
else:
    _load_image("brain_spawn_helper")
    _load_image("brain_root_policy")
    import brain_root_policy as policy  # type: ignore[import-not-found]
    import brain_spawn_helper as helper  # type: ignore[import-not-found]

OBSERVATIONS: Final = Path("/run/brain/startup")
HELPER_SOCKET: Final = Path("/run/brain/helper.sock")
_CAP: Final = 64 * 1024
_MEDIATOR_CAP: Final = 4 * _CAP + 4096
_OBSERVATION_CAP: Final = 4096
_MS_NS: Final = 1_000_000
_UCRED: Final = struct.Struct("3i")
_VERSION_PATTERNS: Final = {
    "claude_cli": r"(\d+\.\d+\.\d+) \(Claude Code\)",
    "agy_cli": r"(\d+\.\d+\.\d+)",
    "codex_cli": r"codex-cli (\d+\.\d+\.\d+)",
    "grok_cli": r"grok (\d+\.\d+\.\d+) \([0-9a-f]+\)",
}


class StartupHeldError(RuntimeError):
    """Fixed IMAGE refusal, never a raw program response or foreign error detail."""


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )


def parse_version(provider: str, stdout: bytes) -> str:
    """Pinned B5 fullmatch parser; terminal escapes are conservatively refused.

    The four patterns are parity-tested against L0. A desired version is never
    returned for absent, malformed, extra or undecodable observed output.
    """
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
        or stat.S_IMODE(info.st_mode) != 0o660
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
    connection: socket.socket, descriptors: tuple[int, ...], clock: helper.ClockPort, deadline: int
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
                    data = os.read(descriptor, 16 * 1024)
                    if data:
                        pending[descriptor].extend(data)
                        if len(pending[descriptor]) > _CAP:
                            raise StartupHeldError("VERSION_OUTPUT_LIMIT")
                    else:
                        os.close(descriptor)
                        del pending[descriptor]
        if (
            terminal is None
            or terminal.reason != "EXITED"
            or terminal.wait_status != 0
            or terminal.cleanup != "COMPLETE"
        ):
            raise StartupHeldError("VERSION_HELPER_COMPLETION_REQUIRED")
        return bytes(output[0]), bytes(output[1])
    finally:
        for descriptor in pending:
            os.close(descriptor)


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
        )


def _write_all(descriptor: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        count = os.write(descriptor, view)
        if count <= 0:
            raise StartupHeldError("STARTUP_WRITE_REFUSED")
        view = view[count:]


def _mediator(
    request: bytes, timeout_ms: int, frame_ms: int, cleanup_ms: int
) -> tuple[bytes, bytes]:
    read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
    pid = os.fork()
    if pid == 0:
        try:
            os.close(read_fd)
            helper._close_except({write_fd})  # noqa: SLF001 - IMAGE closes inherited root descriptors.
            os.setgroups([])
            os.setgid(helper.ATTESTD_UID)
            os.setuid(helper.ATTESTD_UID)
            stdout, stderr = _helper_version(request, timeout_ms, frame_ms, cleanup_ms)
            _write_all(write_fd, _canonical({"stdout": stdout.hex(), "stderr": stderr.hex()}))
        except BaseException:
            os._exit(1)
        os._exit(0)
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
                if status != 0:
                    raise StartupHeldError("VERSION_MEDIATOR_FAILED")
                value = json.loads(data)
                if type(value) is not dict or set(value) != {"stdout", "stderr"}:
                    raise StartupHeldError("VERSION_MEDIATOR_FAILED")
                return bytes.fromhex(value["stdout"]), bytes.fromhex(value["stderr"])
            select.select(
                [], [], [], min(0.01, max(0, deadline - clock.monotonic_ns()) / 1_000_000_000)
            )
        raise StartupHeldError("VERSION_MEDIATOR_DEADLINE")
    finally:
        os.close(read_fd)
        if not reaped:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            os.waitpid(pid, os.WNOHANG)


def _publish(provider: str, value: dict[str, object]) -> Path:
    helper._root_parents(OBSERVATIONS)  # noqa: SLF001 - same IMAGE custody owner.
    try:
        os.mkdir(OBSERVATIONS, 0o755)
    except FileExistsError:
        pass
    directory = os.open(OBSERVATIONS, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    temporary = "." + provider + "." + secrets.token_hex(8)
    try:
        info = os.fstat(directory)
        if info.st_uid != 0 or stat.S_IMODE(info.st_mode) != 0o755 or info != OBSERVATIONS.lstat():
            raise StartupHeldError("OBSERVATION_DIRECTORY_REFUSED")
        name = provider + ".json"
        try:
            old = os.stat(name, dir_fd=directory, follow_symlinks=False)
        except FileNotFoundError:
            old = None
        if old is not None and (
            not stat.S_ISREG(old.st_mode)
            or old.st_uid != 0
            or old.st_nlink != 1
            or stat.S_IMODE(old.st_mode) != 0o444
        ):
            raise StartupHeldError("OBSERVATION_TARGET_REFUSED")
        data = _canonical(value)
        if len(data) > _OBSERVATION_CAP:
            raise StartupHeldError("OBSERVATION_LIMIT")
        descriptor = os.open(
            temporary,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o444,
            dir_fd=directory,
        )
        try:
            os.fchmod(descriptor, 0o444)
            _write_all(descriptor, data)
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        current = (
            os.stat(name, dir_fd=directory, follow_symlinks=False) if old is not None else None
        )
        if current != old or info != OBSERVATIONS.lstat():
            raise StartupHeldError("OBSERVATION_TARGET_CHANGED")
        os.replace(temporary, name, src_dir_fd=directory, dst_dir_fd=directory)
        os.fsync(directory)
        return OBSERVATIONS / name
    finally:
        try:
            os.unlink(temporary, dir_fd=directory)
        except FileNotFoundError:
            pass
        os.close(directory)


def observe(
    trusted_release: Path,
    provider: str,
    model: str,
    *,
    timeout_ms: int,
    frame_timeout_ms: int,
    cleanup_timeout_ms: int,
) -> Path:
    """Actual IMAGE bootstrap operation; authority is installed policy plus native observations."""
    if os.getuid() != 0 or os.geteuid() != 0:
        raise StartupHeldError("IMAGE_ROOT_REQUIRED")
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
            "model": model,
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
    stdout, stderr = _mediator(request, timeout, frame, cleanup)
    actual = parse_version(provider, stdout)
    after = policy.tree_sha256(launch.binary.parent.parent)
    if (
        owner.resolve(request) != launch
        or before != after
        or policy._protected_bytes(trusted_release / "root.trust.json", 4096) != receipt
    ):  # noqa: SLF001 - exact protected receipt recheck.
        raise StartupHeldError("CLI_RELEASE_CHANGED")
    row = next(row for row in owner.profiles if row.provider == provider)
    if actual != row.version:
        raise StartupHeldError("CLI_VERSION_MISMATCH")
    return _publish(
        provider,
        {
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
        },
    )
