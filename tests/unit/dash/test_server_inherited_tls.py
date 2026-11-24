"""Native-required Linux UID1002/FD/SSL controls on synthetic TLS DATA only.

Only the official fixed native Root graph calls run_native_fd7_controls. These
are not collected/passed/skipped as ordinary x86 UID1000 pytest cases. The parent
is the existing Root broker; production default CA integration is a separate gate.
"""

from __future__ import annotations

import fcntl
import json
import os
import selectors
import signal
import socket
import ssl
import subprocess
import sys
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import TYPE_CHECKING

from deploy.router import supervisor as kernel

from tests.contract.transport.tls_material import loopback_names, make_ca, make_server_certificate
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Iterator

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
SEALS = fcntl.F_SEAL_SEAL | fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK
_PROCESS_CLEANUP_DEBT: list[object] = []
SCRIPT = r"""
import fcntl, json, os, socket, ssl, sys
# Original fixed native graph dependency export. -I never inherits parent paths.
sys.path[:0] = [
    "/run/trader-trade-portal-control/packages",
    "/run/trader-trade-portal-control/source/src",
    "/run/trader-trade-portal-control/source",
]
from trader_dash import server
source, mode = int(sys.argv[1]), sys.argv[2]
os.dup2(source, 7)
if source != 7:
    os.close(source)
assert os.getresuid() == (1002, 1002, 1002)
assert os.getresgid() == (1002, 1002, 1002)
assert os.getgroups() == [1004]
with open("/proc/self/status", encoding="ascii") as metadata:
    status = dict(line.split(":", 1) for line in metadata if ":" in line)
assert status["NoNewPrivs"].strip() == "1"
assert int(status["CapEff"].strip(), 16) == 0
assert int(status["CapPrm"].strip(), 16) == 0
assert int(status["CapBnd"].strip(), 16) == 0
def held_fds():
    found = set()
    for value in os.listdir("/proc/self/fd"):
        number = int(value)
        try:
            os.fstat(number)
        except OSError:
            continue
        found.add(number)
    return found
before = held_fds()
assert before == {0, 1, 2, 7}
assert os.pread(7, 1, 0) == b"-"
if mode == "healthy":
    try:
        with open(sys.argv[3], "rb"):
            raise AssertionError("persistent Root key became path-readable")
    except PermissionError:
        pass
    try:
        ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain("/proc/self/fd/7")
        raise AssertionError("Root0400 procfd reopen unexpectedly succeeded")
    except PermissionError:
        pass
    context = server._inherited_tls_context()
else:
    try:
        server._inherited_tls_context()
        raise AssertionError("invalid inherited TLS was accepted")
    except (OSError, ValueError):
        pass
try:
    os.fstat(7)
    raise AssertionError("inherited7 leaked after TLS boundary")
except OSError:
    pass
assert held_fds() == before - {7}
if mode != "healthy":
    print("HELD", flush=True)
    raise SystemExit(0)
listener = socket.socket()
listener.settimeout(float(sys.argv[4]))
listener.bind(("127.0.0.1", 0))
listener.listen(1)
print(json.dumps({"port": listener.getsockname()[1], "uid": os.getuid()}), flush=True)
try:
    raw, _ = listener.accept()
    with raw, context.wrap_socket(raw, server_side=True) as channel:
        channel.settimeout(float(sys.argv[4]))
        assert channel.recv(2) == b"ok"
        channel.sendall(b"yes")
finally:
    listener.close()
"""


@contextmanager
def bundle(material: bytes, *, sealed: bool = True, readonly: bool = True) -> Iterator[int]:
    assert os.geteuid() == 0
    writer = os.memfd_create("synthetic-Root-portal-leaf", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    reader: int | None = None
    try:
        view = memoryview(material)
        try:
            while view:
                count = os.write(writer, view)
                assert count > 0
                view = view[count:]
        finally:
            view.release()
        os.fchmod(writer, 0o400)
        if sealed:
            fcntl.fcntl(writer, fcntl.F_ADD_SEALS, SEALS)
        if readonly:
            reader = os.open(f"/proc/self/fd/{writer}", os.O_RDONLY | os.O_CLOEXEC)
        yield writer if reader is None else reader
    finally:
        try:
            if reader is not None:
                os.close(reader)
        finally:
            os.close(writer)


def command(descriptor: int, mode: str, key_path: Path) -> list[str]:
    spec = kernel.ServiceSpec(
        "portal",
        (
            sys.executable,
            "-I",
            "-B",
            "-c",
            SCRIPT,
            str(descriptor),
            mode,
            str(key_path),
            str(WAIT_S),
        ),
        Path("/"),
        (1004,),
    )
    return list(spec.command())


def _retire_process(process: subprocess.Popen[bytes]) -> list[BaseException]:
    """Terminate this still-unreaped child's session, then drain/reap and close all pipes."""
    failures: list[BaseException] = []
    if process.returncode is None:
        try:
            # WNOWAIT keeps the real direct child as the non-reusable group anchor.
            # An exited leader may still own a live descendant's captured pipes.
            os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            if os.getpgid(process.pid) != process.pid or os.getsid(process.pid) != process.pid:
                raise RuntimeError("TLS child session ownership unconfirmed")  # noqa: TRY301
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
        except BaseException as failure:  # noqa: BLE001 -- Retain custody and continue other cleanup.
            failures.append(failure)
            _PROCESS_CLEANUP_DEBT.append(process)
        try:
            process.communicate(timeout=WAIT_S)
        except BaseException as failure:  # noqa: BLE001 -- Every independent pipe still needs a close.
            failures.append(failure)
            _PROCESS_CLEANUP_DEBT.append(process)
    for stream in (process.stdout, process.stderr):
        if stream is not None:
            try:
                stream.close()
            except BaseException as failure:  # noqa: BLE001 -- Never replace the initiating failure.
                failures.append(failure)
                _PROCESS_CLEANUP_DEBT.append(stream)
    return failures


@contextmanager
def _owned_process(
    arguments: list[str], *, pass_fds: tuple[int, ...]
) -> Iterator[subprocess.Popen[bytes]]:
    """One fixed helper launch; uncertainty keeps owners and blocks later births."""
    if _PROCESS_CLEANUP_DEBT:
        raise RuntimeError("TLS test child retirement unconfirmed")
    process = subprocess.Popen(
        arguments,
        pass_fds=pass_fds,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        stdin=subprocess.DEVNULL,
        start_new_session=True,
        cwd="/",
    )
    primary: BaseException | None = None
    try:
        yield process
    except BaseException as failure:
        primary = failure
        raise
    finally:
        failures = _retire_process(process)
        if failures:
            first = primary if primary is not None else failures[0]
            for cleanup_failure in failures:
                if cleanup_failure is not first:
                    first.add_note("TLS child cleanup: " + type(cleanup_failure).__name__)
            if _PROCESS_CLEANUP_DEBT:
                first.add_note(
                    "TLS child/resource custody retained; further helper launches refused"
                )
            if primary is None:
                raise first


def _ready_line(process: subprocess.Popen[bytes]) -> bytes:
    """Read a bounded readiness record without an unbounded buffered readline."""
    assert process.stdout is not None
    clock = SystemClock()
    deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
    result = bytearray()
    with selectors.DefaultSelector() as selection:
        selection.register(process.stdout, selectors.EVENT_READ)
        while b"\n" not in result:
            remaining = (deadline - clock.monotonic_ns()) / 1_000_000_000
            if remaining <= 0 or not selection.select(remaining):
                raise TimeoutError("TLS child readiness expired")
            part = os.read(process.stdout.fileno(), 4096 - len(result))
            if not part or len(result) + len(part) >= 4096:
                raise RuntimeError("TLS child readiness framing refused")
            result.extend(part)
    return bytes(result)


def native_uid1002_tls(
    tmp_path: Path,
) -> None:
    tls = make_server_certificate(tmp_path, "portal", make_ca(tmp_path, "portal"), loopback_names())
    key = tmp_path / "Root-only-leaf.key"
    key.write_bytes(tls.key_file.read_bytes())
    key.chmod(0o600)
    before = key.stat()
    material = tls.cert_file.read_bytes() + key.read_bytes()
    with (
        bundle(material) as descriptor,
        _owned_process(command(descriptor, "healthy", key), pass_fds=(descriptor,)) as process,
    ):
        facts = json.loads(_ready_line(process))
        assert facts["uid"] == 1002
        client = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        client.load_verify_locations(cafile=tls.ca_file)
        with (
            socket.create_connection(("127.0.0.1", facts["port"]), timeout=WAIT_S) as raw,
            client.wrap_socket(raw, server_hostname="127.0.0.1") as channel,
        ):
            channel.sendall(b"ok")
            assert channel.recv(3) == b"yes"
        process.communicate(timeout=WAIT_S)
        assert process.returncode == 0
    after = key.stat()
    assert (before.st_ino, before.st_uid, before.st_mode, before.st_size) == (
        after.st_ino,
        after.st_uid,
        after.st_mode,
        after.st_size,
    )


def native_fd_refusal(tmp_path: Path, mode: str) -> None:
    tls = make_server_certificate(tmp_path, "portal", make_ca(tmp_path, "portal"), loopback_names())
    material = tls.cert_file.read_bytes() + tls.key_file.read_bytes()
    if mode == "truncated":
        material = material[:10]
    with bundle(material, sealed=mode != "unsealed", readonly=mode != "write-open") as descriptor:
        result = _capture(command(descriptor, "held", tmp_path / "absent"), pass_fds=(descriptor,))
    assert result.returncode == 0
    assert result.stdout == b"HELD\n"


def _capture(
    arguments: list[str], *, pass_fds: tuple[int, ...], timeout_s: float = WAIT_S
) -> subprocess.CompletedProcess[bytes]:
    """Capture the same binary result within an owned, bounded session lifetime."""
    with _owned_process(arguments, pass_fds=pass_fds) as process:
        output, errors = process.communicate(timeout=timeout_s)
        return subprocess.CompletedProcess(arguments, process.returncode, output, errors)


def run_native_fd7_controls(directory: Path) -> dict[str, str | int]:
    """Closed official Root-case API; never an arbitrary user/pytest escalation."""
    if sys.platform != "linux" or os.getresuid() != (0, 0, 0):
        raise RuntimeError("official native Root broker required")
    healthy = directory / "healthy"
    healthy.mkdir(mode=0o700)
    native_uid1002_tls(healthy)
    for mode in ("unsealed", "write-open", "truncated"):
        target = directory / mode
        target.mkdir(mode=0o700)
        native_fd_refusal(target, mode)
    return {
        "profile": "OFFICIAL_NATIVE_ROOT_REQUIRED",
        "cases": 4,
        "Portal_uid": 1002,
        "Root_uid": 0,
    }
