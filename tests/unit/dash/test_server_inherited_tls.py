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
from typing import TYPE_CHECKING, Literal, TypedDict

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
import ctypes, fcntl, json, os, resource, socket, ssl, sys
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
expected_uid = 1001 if mode == "wrong-uid" else 1002
assert os.getresuid() == (expected_uid,) * 3
assert os.getresgid() == (expected_uid,) * 3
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
native_prctl = ctypes.CDLL(None, use_errno=True).prctl
native_prctl.argtypes = [
    ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong
]
native_prctl.restype = ctypes.c_int
production_reads = []
original_pread = server.os.pread

def protected_read(fd, count, offset):
    assert native_prctl(3, 0, 0, 0, 0) == 0
    assert native_prctl(39, 0, 0, 0, 0) == 1
    assert resource.getrlimit(resource.RLIMIT_CORE) == (0, 0)
    assert os.umask(0o077) == 0o077
    production_reads.append((fd, count, offset))
    return original_pread(fd, count, offset)

server.os.pread = protected_read
if mode in {"guard-refused", "wrong-uid"}:
    def refused_guard():
        from trader_dash.process_guard import ProcessGuardError
        if mode == "wrong-uid":
            raise AssertionError("wrong UID reached irreversible guard")
        raise ProcessGuardError("DASH_PROCESS_GUARD_REFUSED")
    def forbidden_ssl(*args, **kwargs):
        raise AssertionError("refused guard reached private SSL")
    server.guard_process = refused_guard
    server.ssl.SSLContext = forbidden_ssl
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
if mode in {"guard-refused", "wrong-uid"}:
    assert production_reads == []
elif mode == "healthy":
    assert production_reads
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
    compile(SCRIPT, "<inherited-portal-tls-child>", "exec")
    spec = kernel.ServiceSpec(
        "core" if mode == "wrong-uid" else "portal",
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


_TLS_FIXED_REASONS = frozenset(
    {
        "TLS child group retirement expired",
        "TLS child group anchor changed",
        "TLS child anchor consumed before retirement",
        "TLS child session ownership unconfirmed",
        "TLS child reap expired",
        "TLS test child retirement unconfirmed",
        "TLS child readiness expired",
        "TLS child readiness framing refused",
        "helper group proc identity unavailable",
        "helper group proc directory changed",
        "helper group requires native procfs",
        "helper group proc file changed",
        "helper group proc read changed",
        "helper group process record refused",
        "helper group process record incomplete",
        "helper group process identity refused",
    }
)
_TLS_FAILURE_TYPES: dict[type[BaseException], str] = {
    OSError: "OSError",
    PermissionError: "PermissionError",
    ProcessLookupError: "ProcessLookupError",
    FileNotFoundError: "FileNotFoundError",
    ChildProcessError: "ChildProcessError",
    BlockingIOError: "BlockingIOError",
    TimeoutError: "TimeoutError",
    RuntimeError: "RuntimeError",
    ValueError: "ValueError",
    subprocess.TimeoutExpired: "TimeoutExpired",
    kernel.SupervisorError: "SupervisorError",
}


type _TLSFailureSite = Literal["collect", "owned_body", "retire", "stream_close"]


class _TLSFailureRecord(TypedDict):
    site: _TLSFailureSite
    type: str
    errno: int | None
    fixed_reason: str | None


def _tls_failure_facts(failure: BaseException) -> tuple[_TLSFailureRecord, ...]:
    """Only records generated below, never parsed exception text, arguments or free notes."""
    records: tuple[_TLSFailureRecord, ...] = failure.__dict__.get("_tls_failure_records", ())
    return records


def _tls_failure_metadata(failure: BaseException, site: _TLSFailureSite) -> None:
    """Attach fixed generated facts while preserving original exception identity and arguments."""
    number = None
    if isinstance(failure, OSError) and type(failure) in _TLS_FAILURE_TYPES:
        native_errno = failure.errno
        if type(native_errno) is int and 0 <= native_errno <= 4095:
            number = native_errno
    reason = None
    if (
        type(failure) in (RuntimeError, TimeoutError, kernel.SupervisorError)
        and len(failure.args) == 1
    ):
        native_reason = failure.args[0]
        if type(native_reason) is str and native_reason in _TLS_FIXED_REASONS:
            reason = native_reason
    record: _TLSFailureRecord = {
        "site": site,
        "type": _TLS_FAILURE_TYPES.get(type(failure), "OTHER"),
        "errno": number,
        "fixed_reason": reason,
    }
    failure.__dict__["_tls_failure_records"] = (*_tls_failure_facts(failure), record)
    BaseException.add_note(
        failure, "TLS_HELPER_METADATA " + json.dumps(record, sort_keys=True, separators=(",", ":"))
    )


def _tls_transfer_facts(source: BaseException, target: BaseException) -> None:
    """Transfer only generated typed source facts, preserving their original diagnostic site."""
    records = _tls_failure_facts(source)
    target.__dict__["_tls_failure_records"] = (*_tls_failure_facts(target), *records)
    for record in records:
        BaseException.add_note(
            target,
            "TLS_HELPER_METADATA " + json.dumps(record, sort_keys=True, separators=(",", ":")),
        )


def _collect(process: subprocess.Popen[bytes], timeout_s: float) -> tuple[bytes, bytes, int]:
    """Drain pipes and observe exit with WNOWAIT; never consume the group anchor."""
    assert process.stdout is not None
    assert process.stderr is not None
    clock = SystemClock()
    deadline = clock.monotonic_ns() + int(timeout_s * 1_000_000_000)
    output, errors = bytearray(), bytearray()
    with selectors.DefaultSelector() as selection:
        selection.register(process.stdout, selectors.EVENT_READ, output)
        selection.register(process.stderr, selectors.EVENT_READ, errors)
        while True:
            observed = os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            if observed is not None and not selection.get_map():
                code = (
                    observed.si_status if observed.si_code == os.CLD_EXITED else -observed.si_status
                )
                return bytes(output), bytes(errors), code
            remaining = (deadline - clock.monotonic_ns()) / 1_000_000_000
            if remaining <= 0:
                raise subprocess.TimeoutExpired(
                    process.args, timeout_s, bytes(output), bytes(errors)
                )
            # Empty-pipe exit observation is passive, with a nonzero functional
            # wait. No Popen.poll/wait/communicate can consume the leader here.
            for key, _events in selection.select(min(remaining, WAIT_S / 100)):
                part = os.read(key.fd, 65536)
                if part:
                    key.data.extend(part)
                else:
                    selection.unregister(key.fileobj)


def _quiet_group(process: subprocess.Popen[bytes], deadline: int) -> None:
    """Confirm physical retirement while the original unreaped leader still anchors its ID."""
    clock = SystemClock()
    with selectors.DefaultSelector() as waiting:
        while True:
            remaining = (deadline - clock.monotonic_ns()) / 1_000_000_000
            if remaining <= 0:
                raise TimeoutError("TLS child group retirement expired")
            observed = os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            leader = kernel._proc_group_record(process.pid)
            if leader[:3] != (os.getpid(), process.pid, process.pid):
                raise RuntimeError("TLS child group anchor changed")
            live = False
            for entry in Path("/proc").iterdir():
                if not entry.name.isascii() or not entry.name.isdecimal():
                    continue
                pid = int(entry.name)
                try:
                    raw = kernel._proc_group_read(pid, "stat")
                except (FileNotFoundError, ProcessLookupError):
                    continue
                record = kernel._proc_decode_record(pid, raw)
                if process.pid in record[1:3]:
                    state = raw.rsplit(b") ", 1)[1].split()[0]
                    if state not in {b"Z", b"X", b"x"}:
                        live = True
            if observed is not None and not live:
                return
            waiting.select(min(remaining, WAIT_S / 100))


def _retire_process(process: subprocess.Popen[bytes]) -> list[BaseException]:
    """Terminate this still-unreaped child's session, then drain/reap and close all pipes."""
    failures: list[BaseException] = []
    clock = SystemClock()
    deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
    try:
        if process.returncode is not None:
            raise RuntimeError("TLS child anchor consumed before retirement")  # noqa: TRY301
        # WNOWAIT keeps the real direct child as the non-reusable group anchor.
        # An exited leader may still own a live descendant's captured pipes.
        os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
        if os.getpgid(process.pid) != process.pid or os.getsid(process.pid) != process.pid:
            raise RuntimeError("TLS child session ownership unconfirmed")  # noqa: TRY301
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        _quiet_group(process, deadline)
        remaining = (deadline - clock.monotonic_ns()) / 1_000_000_000
        if remaining <= 0:
            raise TimeoutError("TLS child reap expired")  # noqa: TRY301
        process.wait(timeout=remaining)
    except BaseException as failure:  # noqa: BLE001 -- Unknown group keeps its actual anchor unreaped.
        _tls_failure_metadata(failure, "retire")
        failures.append(failure)
        _PROCESS_CLEANUP_DEBT.append(process)
    for stream in (process.stdout, process.stderr):
        if stream is not None:
            try:
                stream.close()
            except BaseException as failure:  # noqa: BLE001 -- Never replace the initiating failure.
                _tls_failure_metadata(failure, "stream_close")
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
        _tls_failure_metadata(failure, "owned_body")
        primary = failure
        raise
    finally:
        failures = _retire_process(process)
        if failures:
            first = primary if primary is not None else failures[0]
            for cleanup_failure in failures:
                if cleanup_failure is not first:
                    _tls_transfer_facts(cleanup_failure, first)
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
        _output, _errors, code = _collect(process, WAIT_S)
        assert code == 0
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
        result = _capture(
            command(
                descriptor,
                mode if mode in {"guard-refused", "wrong-uid"} else "held",
                tmp_path / "absent",
            ),
            pass_fds=(descriptor,),
        )
    assert result.returncode == 0
    assert result.stdout == b"HELD\n"


def _capture(
    arguments: list[str], *, pass_fds: tuple[int, ...], timeout_s: float = WAIT_S
) -> subprocess.CompletedProcess[bytes]:
    """Capture the same binary result within an owned, bounded session lifetime."""
    with _owned_process(arguments, pass_fds=pass_fds) as process:
        try:
            output, errors, code = _collect(process, timeout_s)
        except BaseException as failure:
            _tls_failure_metadata(failure, "collect")
            raise
        return subprocess.CompletedProcess(arguments, code, output, errors)


def run_native_fd7_controls(directory: Path) -> dict[str, str | int]:
    """Closed official Root-case API; never an arbitrary user/pytest escalation."""
    if sys.platform != "linux" or os.getresuid() != (0, 0, 0):
        raise RuntimeError("official native Root broker required")
    healthy = directory / "healthy"
    healthy.mkdir(mode=0o700)
    native_uid1002_tls(healthy)
    for mode in ("unsealed", "write-open", "truncated", "guard-refused", "wrong-uid"):
        target = directory / mode
        target.mkdir(mode=0o700)
        native_fd_refusal(target, mode)
    return {
        "profile": "OFFICIAL_NATIVE_ROOT_REQUIRED",
        "cases": 6,
        "Portal_uid": 1002,
        "Root_uid": 0,
    }
