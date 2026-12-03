# Existing deploy tests use namespace imports without a test package initializer.
# ruff: noqa: INP001
"""IMAGE kernel controls; ordinary pytest is the official UID1000 run.

Supplemental ROOT mode is an explicit command, not a skipped pytest cohort:
python -m tests.unit.deploy.test_brain_spawn_helper --root-native
Use the same pinned source/image/locked interpreter, user0, no network. It
creates only synthetic container-local /run paths and numeric kernel UIDs.
It does not install SF1 policy, claim vendor trust, or run provider accounts.
"""

from __future__ import annotations

import array
import ctypes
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
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from deploy.router import brain_spawn_helper as helper

from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from tests.unit.brain.cli_fixtures import Fixture

    from trader_domain.brain_wire import BrainInvocationV1
    from trader_safebox.attestd.server import AttestationPort, ExecutionPort
    from trader_safebox.attestd.status_execution import HelperStatusExecution


import asyncio
import contextlib
import fcntl
from typing import TYPE_CHECKING

from deploy.router import brain_root_policy as image_policy
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.fakecli import behaviour_of, read_observation, write_fake
from tests.unit.brain.test_wire import call_request
from tests.unit.deploy import brain_credential_audit as credential_audit
from tests.unit.deploy import brain_process_controls as process_controls
from tests.unit.deploy import brain_security_controls as security
from tests.unit.deploy import brain_signin_controls as signin_controls
from tests.unit.deploy.brain_call_scenarios import (
    REGULAR_CALL_SCENARIOS,
    assert_regular_result,
    regular_fixture,
    regular_result_summary,
)
from tests.unit.deploy.brain_special_process import (
    CORE_CANCEL_ENDPOINT,
    CORE_CANCEL_NOTICE,
    PROCESS_SPECIAL_SCENARIOS,
    RSS_ALLOCATION_BYTES,
    S18_REQUEST_BUDGET_MS,
    assert_process_result,
    cancel_hello,
    cancel_invocation,
    cancel_runner_session,
    core_cancel_peer,
    memory_preflight,
    process_fixture,
)
from tests.unit.deploy.brain_special_status import (
    STATUS_SCENARIOS,
    NoLegacyStatusCall,
    NoStatusAttestation,
    StatusCase,
    make_status_case,
    run_model_refusal,
    special_fixture,
    status_backend,
    status_current,
    status_helper_budget,
    status_remaining_budget,
    status_runner,
)

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_specs import CLAUDE_SPEC, render_argv, render_env
from trader_domain.brain_wire import BrainCallRequest, BrainCallResult
from trader_harness.supervisor.attest_client import (
    AttestCallClient,
    CallContext,
    encode_call_payload,
)
from trader_harness.supervisor.attest_output import RunKind
from trader_harness.supervisor.invocation import _WorkPort, context_of
from trader_harness.supervisor.runner import AdmissionRefusal, BrainRunner, RunnerScope
from trader_harness.supervisor.startup import guard_process
from trader_safebox.attestd.execution import AccountBinding, HelperExecution
from trader_safebox.attestd.helper_client import HELPER_SOCKET, HelperClient, _request
from trader_safebox.attestd.protocol import BoundCall, bind_call, decode_call, encode_call
from trader_safebox.attestd.render import RenderedPrompt, render_prompt
from trader_safebox.attestd.runtime import LISTEN_PATH, relisten
from trader_safebox.attestd.server import AttestServer
from trader_safebox.attestd.slots import SlotPool
from trader_safebox.attestd.spawn_profile import load_profiles
from trader_safebox.vault.clock import SystemClock as SafeBoxClock

if TYPE_CHECKING:
    from trader_safebox import wire
    from trader_safebox.attestd.reply import PreSpawnCode
    from trader_safebox.attestd.signin import SignInRelay
    from trader_safebox.attestd.spawn_profile import LaunchProfile, ProfileTable


@pytest.fixture
def real_pipes() -> Iterator[tuple[int, ...]]:
    descriptors = (*os.pipe2(os.O_CLOEXEC), *os.pipe2(os.O_CLOEXEC), *os.pipe2(os.O_CLOEXEC))
    try:
        yield descriptors
    finally:
        helper._close(descriptors)


def _fd_set() -> set[int]:
    result: set[int] = set()
    for entry in Path("/proc/self/fd").iterdir():
        name = entry.name
        try:
            os.fstat(int(name))
        except OSError:
            continue
        result.add(int(name))
    return result


def test_official_nonroot_entry_refuses_before_policy_or_input() -> None:
    assert os.geteuid() == 1000, "ordinary IMAGE pytest must use the official UID1000"
    with _SocketPair() as pair, pytest.raises(helper.HelperError, match="IMAGE root required"):
        helper.serve_connection(pair[0])


class _SocketPair:
    def __init__(self) -> None:
        self.sockets = socket.socketpair()

    def __enter__(self) -> tuple[socket.socket, socket.socket]:
        return self.sockets

    def __exit__(self, *_args: object) -> None:
        for connection in self.sockets:
            connection.close()


def test_actual_three_pipe_handoff_is_directional_and_cloexec(real_pipes: tuple[int, ...]) -> None:
    stdin_read, stdin_write, stdout_read, stdout_write, stderr_read, stderr_write = real_pipes
    with _SocketPair() as (sender, receiver):
        helper._send_stdio(sender, (stdin_write, stdout_read, stderr_read))
        received = helper.receive_stdio(receiver)
        try:
            assert len(set(received)) == 3
            assert all(not os.get_inheritable(fd) for fd in received)
            os.write(received[0], b"owned input")
            assert os.read(stdin_read, 11) == b"owned input"
            os.write(stdout_write, b"owned output")
            os.write(stderr_write, b"owned error")
            assert os.read(received[1], 12) == b"owned output"
            assert os.read(received[2], 11) == b"owned error"
        finally:
            helper._close(received)


@pytest.mark.parametrize(
    "fault", ["count2", "count4", "truncated", "wrong_direction", "same_pipe", "file", "payload"]
)
def test_received_unexpected_fds_are_all_closed(
    real_pipes: tuple[int, ...], tmp_path: Path, fault: str
) -> None:
    stdin_read, stdin_write, stdout_read, _, stderr_read, _ = real_pipes
    file_fd = os.open(tmp_path / "regular", os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
    originals = (stdin_write, stdout_read, stderr_read)
    cases = {
        "count2": originals[:2],
        "count4": (*originals, file_fd),
        "truncated": originals * 20,
        "wrong_direction": (stdin_read, stdout_read, stderr_read),
        "same_pipe": (stdin_write, stdin_read, stderr_read),
        "file": (stdin_write, stdout_read, file_fd),
        "payload": originals,
    }
    try:
        with _SocketPair() as (sender, receiver):
            sender.sendmsg(
                [b"X" if fault == "payload" else b"R"],
                [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", cases[fault]))],
            )
            before = _fd_set()
            with pytest.raises(helper.HelperError):
                helper.receive_stdio(receiver)
            assert _fd_set() == before, "unexpected received rights leaked"
    finally:
        os.close(file_fd)


def test_missing_rights_refused_without_fd_change() -> None:
    with _SocketPair() as (sender, receiver):
        sender.sendall(b"R")
        before = _fd_set()
        with pytest.raises(helper.HelperError, match="descriptor message"):
            helper.receive_stdio(receiver)
        assert _fd_set() == before


@pytest.mark.parametrize(("pin", "timeout"), [(None, 100), ("a" * 64, None)])
def test_unknown_trusted_prerequisites_remain_held(pin: str | None, timeout: int | None) -> None:
    launch = helper.Launch("claude_cli", 1101, Path("/absent"), Path("/absent"), pin, timeout)
    with pytest.raises(helper.HeldError, match="release pin and timeout required"):
        helper._launch(launch)


@pytest.mark.parametrize(
    ("pin", "timeout"), [("UNKNOWN", 100), ("G" * 64, 100), ("a" * 64, 300001), ("a" * 64, True)]
)
def test_bad_trusted_prerequisites_are_not_coerced(pin: str, timeout: int) -> None:
    launch = helper.Launch("claude_cli", 1101, Path("/absent"), Path("/absent"), pin, timeout)
    with pytest.raises(helper.HelperError, match="invalid trusted launch prerequisite"):
        helper._launch(launch)


@pytest.mark.parametrize("length", [0, helper.MAX_REQUEST_BYTES + 1])
def test_request_length_is_bounded_before_body(length: int) -> None:
    with _SocketPair() as (sender, receiver):
        sender.sendall(struct.pack("!I", length))
        clock = SystemClock()
        with pytest.raises(helper.HelperError, match="invalid request length"):
            helper._receive_request(receiver, clock, clock.monotonic_ns() + helper.RSS_INTERVAL_NS)


def test_request_rights_are_refused_and_closed(real_pipes: tuple[int, ...]) -> None:
    with _SocketPair() as (sender, receiver):
        sender.sendmsg(
            [struct.pack("!I", 1)],
            [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", real_pipes))],
        )
        before = _fd_set()
        clock = SystemClock()
        with pytest.raises(helper.HelperError, match="invalid request transport"):
            helper._receive_request(receiver, clock, clock.monotonic_ns() + helper.RSS_INTERVAL_NS)
        assert _fd_set() == before


def test_control_rights_are_closed_and_never_a_valid_cancel(real_pipes: tuple[int, ...]) -> None:
    with _SocketPair() as (sender, receiver):
        sender.sendmsg(
            [b"C"], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", real_pipes))]
        )
        before = _fd_set()
        assert helper._control_reason(receiver) == "INVALID_CONTROL"
        assert _fd_set() == before


def test_private_bridge_cannot_accept_an_unsealed_caller_context(tmp_path: Path) -> None:
    context = os.open(tmp_path / "fake-context", os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
    os.write(context, b"{}")
    before = os.fstat(context)
    assert before.st_uid == 1000
    assert not stat.S_ISFIFO(before.st_mode)
    # The private bridge exits127 on failure; invoke in an isolated real child.
    pid = os.fork()
    if pid == 0:
        read_fd, notice = os.pipe()
        os.close(read_fd)
        helper._bridge_main(context, notice)
        os._exit(99)
    try:
        _, status = os.waitpid(pid, 0)
        assert os.waitstatus_to_exitcode(status) == 127
    finally:
        os.close(context)


# The following fixture functions are not pytest tests. They run only through
# the explicit root-native command and use real Linux credentials/capabilities.
_FIXTURE_TIMEOUT = 30
_ROOT_UID = 0
_CLIENT_UID = 1120
_CLI_UID = 1101


@dataclass(frozen=True)
class _Fixture:
    root: Path
    binary: Path
    home: Path
    runs: Path
    clock: SystemClock


@dataclass(frozen=True)
class _SyntheticPolicy:
    fixture: _Fixture
    mode: str
    timeout_ms: int = 10000
    change_after_render: bool = False
    unknown_pin: bool = False

    def resolve(self, request: bytes) -> helper.Launch:
        if request != b"synthetic fixture only":
            raise helper.HelperError("synthetic fixture request refused")
        return helper.Launch(
            "claude_cli",
            _CLI_UID,
            self.fixture.binary,
            self.fixture.home,
            None
            if self.unknown_pin
            else hashlib.sha256(self.fixture.binary.read_bytes()).hexdigest(),
            self.timeout_ms,
        )

    def verify_tree(self, launch: helper.Launch) -> None:
        # Single synthetic file only, not the absent production SF1 tree loader.
        actual = hashlib.sha256(self.fixture.binary.read_bytes()).hexdigest()
        if actual != launch.tree_sha256:
            raise helper.HeldError("synthetic release changed")

    def render(self, launch: helper.Launch, paths: helper.RunPaths) -> helper.Invocation:
        if self.change_after_render:
            self.fixture.binary.write_bytes(
                self.fixture.binary.read_bytes() + b"\n# fixture change\n"
            )
        return helper.Invocation(
            (self.mode, str(paths.inputs), str(paths.cwd / "target-entered")),
            (
                ("HOME", str(launch.home)),
                ("TMPDIR", str(paths.temporary)),
                ("PATH", "/usr/bin:/bin"),
                ("LANG", "C.UTF-8"),
                ("LC_ALL", "C.UTF-8"),
                ("PYTHONUTF8", "1"),
            ),
            b"synthetic charter",
            b"synthetic prompt",
            b'{"type":"object"}',
        )


def _load_protected_fixture_kernel(root: Path) -> None:
    """Import the exact source-bound bytes from a real root-protected snapshot.

    /src is only a read-only test input and need not have protected ancestors.
    This fixture snapshot proves IMAGE mechanics, never a production SF1 load.
    No module filename or permission-check implementation is mocked.
    """
    source_bytes = Path(helper.__file__).read_bytes()
    source_sha256 = hashlib.sha256(source_bytes).hexdigest()
    snapshot = root / "image" / "brain_spawn_helper.py"
    with snapshot.open("xb") as stream:
        stream.write(source_bytes)
    snapshot.chmod(0o644)
    helper._root_file(snapshot)
    assert snapshot.read_bytes() == source_bytes
    assert hashlib.sha256(snapshot.read_bytes()).hexdigest() == source_sha256
    name = "_brain_image_native_fixture"
    if name in sys.modules:
        raise RuntimeError("ROOT_NATIVE_INFRA: fixture kernel was already loaded")
    spec = importlib.util.spec_from_file_location(name, snapshot)
    if spec is None or spec.loader is None:
        raise RuntimeError("ROOT_NATIVE_INFRA: protected kernel loader unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    assert module.__file__ == str(snapshot)
    assert module.__spec__ is spec
    assert spec.origin == str(snapshot)
    assert module._spawn.__code__.co_filename == str(snapshot)
    assert module._bridge_main.__code__.co_filename == str(snapshot)
    assert module._spawn.__module__ == name
    assert snapshot.read_bytes() == source_bytes
    # All root-mode calls use this actually imported module; ordinary pytest
    # never calls this loader and retains the original source-bound module.
    globals()["helper"] = module
    helper._root_file(Path(helper.__file__).absolute())


def _root_fixture(*, composed: bool = False) -> _Fixture:
    if sys.platform != "linux" or os.geteuid() != _ROOT_UID:
        raise RuntimeError("ROOT_NATIVE_INFRA: actual Linux root required")
    helper._root_main()
    for ancestor in (Path("/"), Path("/run")):
        details = ancestor.lstat()
        if not stat.S_ISDIR(details.st_mode) or details.st_uid != 0 or details.st_mode & 0o022:
            raise RuntimeError("ROOT_NATIVE_INFRA: unsafe /run ancestor")
    for tool, required in zip(
        helper._TOOLS,
        (
            ("--pdeathsig", "--no-new-privs", "--bounding-set", "--ambient-caps"),
            ("--core", "--nofile", "--nproc", "--fsize"),
        ),
        strict=True,
    ):
        if not tool.is_file() or not os.access(tool, os.X_OK):
            raise RuntimeError("ROOT_NATIVE_INFRA: required existing tool unavailable")
        helper._root_file(tool.resolve())
        help_result = subprocess.run(
            [str(tool), "--help"],
            capture_output=True,
            check=False,
            env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
            timeout=5,
        )
        text = help_result.stdout.decode("utf-8")
        if help_result.returncode != 0 or not all(option in text for option in required):
            raise RuntimeError("ROOT_NATIVE_INFRA: required native wrapper feature missing")
    if composed:
        root = Path("/run/brain/fixture/kernel")
        root.mkdir(mode=0o755)
    else:
        root = Path(tempfile.mkdtemp(prefix="brain-image-fixture-", dir="/run"))
    root.chmod(0o755)
    for name in ("image", "bin", "home"):
        (root / name).mkdir(mode=0o755)
        (root / name).chmod(0o755)
    try:
        _load_protected_fixture_kernel(root)
        helper._root_file(Path(sys.executable).resolve())
        home = root / "home" / "fixture"
        home.mkdir(mode=0o700)
        os.chown(home, _CLI_UID, _CLI_UID)
        runs = root / "runs"
        runs.mkdir(mode=0o711)
        runs.chmod(0o711)
        binary = root / "bin" / "synthetic-cli"
        binary.write_text(_fake_cli_text(), encoding="utf-8", newline="\n")
        binary.chmod(0o755)
        return _Fixture(root, binary, home, runs, SystemClock())
    except BaseException:
        shutil.rmtree(root)
        raise


def _fake_cli_text() -> str:
    return (
        "#!" + str(Path(sys.executable).resolve()) + "\n"
        "import ctypes,json,os,resource,select,signal,sys\n"
        "from pathlib import Path\n"
        "mode,inputs,marker=sys.argv[1:]\n"
        "initial_umask=os.umask(0o077)\n"
        "Path(marker).write_text('entered',encoding='utf-8')\n"
        "if mode in ('timeout','cancel','parent-death','rss','grace-clock-fault"
        "','post-fork-fault'):\n"
        " signal.signal(signal.SIGTERM,signal.SIG_IGN)\n"
        " if mode=='grace-clock-fault':\n"
        "  def survive_term(*unused): Path(marker).write_text('term-seen '+str("
        "os.getpid()),encoding='utf-8')\n"
        "  signal.signal(signal.SIGTERM,survive_term)\n"
        " print(json.dumps({'pid':os.getpid()}),flush=True)\n"
        " if mode=='rss': memory=bytearray(1537*1024*1024)\n"
        " while True: select.select([],[],[],1)\n"
        "owned=[]\n"
        "for name in os.listdir('/proc/self/fd'):\n"
        " try: os.fstat(int(name)); owned.append(int(name))\n"
        " except OSError: pass\n"
        "blocked=False\n"
        "try: Path(inputs,'system.txt').write_bytes(b'forbidden overwrite')\n"
        "except PermissionError: blocked=True\n"
        "status=dict(x.split(':',1) for x in Path('/proc/self/status').read_tex"
        "t().splitlines() if ':' in x)\n"
        "result={'umask':initial_umask,'uid':os.getuid(),'gid':os.getgid(),'gro"
        "ups':os.getgroups(),'pgid':os.getpgrp(),\n"
        " 'pid':os.getpid(),'nnp':status['NoNewPrivs'].strip(),'caps':[status[k].strip() for k in\n"
        " ('CapInh','CapPrm','CapEff','CapBnd','CapAmb')],'fds':sorted(owned),'"
        "env':dict(os.environ),\n"
        " 'cwd':os.getcwd(),'limits':[resource.getrlimit(k) for k in\n"
        " (resource.RLIMIT_CORE,resource.RLIMIT_NOFILE,resource.RLIMIT_NPROC,re"
        "source.RLIMIT_FSIZE)],\n"
        " 'files':{p.name:[p.stat().st_uid,p.stat().st_gid,p.stat().st_mode&511"
        "] for p in Path(inputs).iterdir()},\n"
        " 'dirs':{p.name:[p.stat().st_uid,p.stat().st_gid,p.stat().st_mode&511]"
        " for name in ('in','tmp','cwd') for p in (Path(inputs).parent/name,)},\n"
        " 'blocked':blocked,'stdin':sys.stdin.buffer.read().decode('utf-8')}\n"
        "print(json.dumps(result,sort_keys=True),flush=True)\n"
    )


def _read_all(descriptor: int) -> bytes:
    result = bytearray()
    while True:
        if not select.select([descriptor], [], [], _FIXTURE_TIMEOUT)[0]:
            raise RuntimeError("ROOT_NATIVE_INFRA: fixture pipe deadline")
        block = os.read(descriptor, 65536)
        if not block:
            return bytes(result)
        result.extend(block)
        if len(result) > 1048576:
            raise RuntimeError("ROOT_NATIVE_INFRA: fixture report bound")


def _client(path: Path, report: int, uid: int, mode: str) -> None:
    stdio_received = False
    try:
        helper._close_except({0, 1, 2, report})
        os.setgroups([])
        os.setgid(uid)
        os.setuid(uid)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(_FIXTURE_TIMEOUT)
            connection.connect(str(path))
            request = (
                b'{"uid":0,"argv":["overridden"]}'
                if mode == "bad-request"
                else b"synthetic fixture only"
            )
            connection.sendall(struct.pack("!I", len(request)) + request)
            stdio = helper.receive_stdio(connection)
            stdio_received = True
            try:
                os.write(stdio[0], b"real pipe bytes")
                os.close(stdio[0])
                first = b""
                if mode in {"cancel", "grace-clock-fault"}:
                    # The actual CLI installed SIGTERM ignore before emitting this line.
                    if not select.select([stdio[1]], [], [], _FIXTURE_TIMEOUT)[0]:
                        raise RuntimeError("ROOT_NATIVE_INFRA: CLI startup report missing")
                    first = os.read(stdio[1], 1024)
                    assert first.endswith(b"\n")
                    connection.sendall(b"C")
                stdout = first + _read_all(stdio[1])
                stderr = _read_all(stdio[2])
                assert connection.recv(1) == b""
                result = {
                    "ok": True,
                    "stdio_received": stdio_received,
                    "stdout": stdout.decode("utf-8"),
                    "stderr": stderr.decode("utf-8"),
                }
            finally:
                helper._close(stdio[1:])
    except BaseException as error:  # noqa: BLE001 - isolated fixture process reports only type.
        result = {
            "ok": False,
            "error_type": type(error).__name__,
            "stdio_received": stdio_received,
        }
    os.write(report, json.dumps(result).encode("utf-8"))
    os._exit(0)


@dataclass(frozen=True)
class _Report:
    ok: bool
    stdio_received: bool
    stdout: str
    stderr: str


def _report(raw: bytes) -> _Report:
    value: object = json.loads(raw)
    assert isinstance(value, dict)
    ok, stdout, stderr = value.get("ok"), value.get("stdout", ""), value.get("stderr", "")
    stdio_received = value.get("stdio_received")
    assert type(ok) is bool
    assert type(stdio_received) is bool
    assert type(stdout) is str
    assert type(stderr) is str
    return _Report(ok, stdio_received, stdout, stderr)


class _ClockObservationError(Exception):
    """Synthetic observation failure after the real child handles TERM."""


@dataclass
class _GraceFaultClock:
    native: SystemClock
    runs: Path
    child_pid: int | None = None

    def monotonic_ns(self) -> int:
        for marker in self.runs.glob("*/cwd/target-entered"):
            value = marker.read_text(encoding="utf-8")
            if value.startswith("term-seen "):
                self.child_pid = int(value.removeprefix("term-seen "))
                raise _ClockObservationError("synthetic post-ready grace clock failure")
        return self.native.monotonic_ns()


class _ForkSetupError(Exception):
    """Synthetic failure after the actual child group and CLI drop are established."""


@dataclass
class _PostForkFault:
    fixture: _Fixture
    original: Callable[[int], None]
    child_pid: int | None = None
    saw_real_cli: bool = False

    def __call__(self, pid: int) -> None:
        self.original(pid)
        self.child_pid = pid
        assert pid > 0
        assert os.getpgid(pid) == pid
        deadline = self.fixture.clock.monotonic_ns() + 10 * helper.RSS_INTERVAL_NS
        while self.fixture.clock.monotonic_ns() < deadline:
            status = (Path("/proc") / str(pid) / "status").read_bytes()
            uid_line = next(line for line in status.splitlines() if line.startswith(b"Uid:"))
            markers = self.fixture.runs.glob("*/cwd/target-entered")
            if uid_line.split()[1:] == [b"1101"] * 4 and any(
                marker.read_text(encoding="utf-8") == "entered" for marker in markers
            ):
                self.saw_real_cli = True
                raise _ForkSetupError("synthetic post-fork setup failure")
            select.select([], [], [], 0.01)
        raise RuntimeError("ROOT_NATIVE_INFRA: actual post-fork1101 CLI did not become ready")


def _verify_post_fork_rollback(
    fixture: _Fixture, connection: socket.socket, policy: _SyntheticPolicy
) -> None:
    original = helper._own_group
    fault = _PostForkFault(fixture, original)
    helper._own_group = fault
    try:
        with pytest.raises(_ForkSetupError, match="post-fork setup failure"):
            helper.serve_connection(
                connection,
                policy=policy,
                clock=fixture.clock,
                run_root=fixture.runs,
                request_timeout_ms=5000,
            )
    finally:
        helper._own_group = original
    assert fault.saw_real_cli is True
    assert fault.child_pid is not None
    with pytest.raises(ChildProcessError):
        os.waitpid(fault.child_pid, os.WNOHANG)
    assert list(fixture.runs.iterdir()) == []


def _run_native(
    fixture: _Fixture, mode: str, *, uid: int = 1120, held: bool = False
) -> tuple[helper.Exit | None, _Report]:
    path = fixture.root / "ipc.sock"
    report_read, report_write = os.pipe2(os.O_CLOEXEC)
    result = None
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(path))
        path.chmod(0o666)
        listener.listen(1)
        listener.settimeout(_FIXTURE_TIMEOUT)
        pid = os.fork()
        if pid == 0:
            os.close(report_read)
            _client(path, report_write, uid, mode)
            os._exit(99)
        os.close(report_write)
        try:
            connection, _ = listener.accept()
            with connection:
                if held:
                    with pytest.raises(helper.HeldError, match="verified root composition"):
                        helper.serve_connection(connection)
                elif uid != _CLIENT_UID:
                    with pytest.raises(helper.HelperError, match="attestd peer required"):
                        helper.serve_connection(
                            connection,
                            policy=_SyntheticPolicy(fixture, mode),
                            clock=fixture.clock,
                            run_root=fixture.runs,
                            request_timeout_ms=5000,
                        )
                else:
                    policy = _SyntheticPolicy(
                        fixture,
                        mode,
                        2000 if mode == "timeout" else 10000,
                        change_after_render=mode == "changed-tree",
                        unknown_pin=mode == "unknown",
                    )
                    if mode == "post-fork-fault":
                        _verify_post_fork_rollback(fixture, connection, policy)
                    elif mode == "grace-clock-fault":
                        faulty_clock = _GraceFaultClock(fixture.clock, fixture.runs)
                        with pytest.raises(_ClockObservationError, match="post-ready grace clock"):
                            helper.serve_connection(
                                connection,
                                policy=policy,
                                clock=faulty_clock,
                                run_root=fixture.runs,
                                request_timeout_ms=5000,
                            )
                        assert faulty_clock.child_pid is not None
                        # Actual waitpid ownership: the same helper parent already reaped it.
                        with pytest.raises(ChildProcessError):
                            os.waitpid(faulty_clock.child_pid, os.WNOHANG)
                        assert list(fixture.runs.iterdir()) == []
                    elif mode in {"changed-tree", "unknown", "bad-request"}:
                        with pytest.raises(helper.HelperError):
                            helper.serve_connection(
                                connection,
                                policy=policy,
                                clock=fixture.clock,
                                run_root=fixture.runs,
                                request_timeout_ms=5000,
                            )
                    else:
                        result = helper.serve_connection(
                            connection,
                            policy=policy,
                            clock=fixture.clock,
                            run_root=fixture.runs,
                            request_timeout_ms=5000,
                        )
        finally:
            path.unlink()
        raw = _read_all(report_read)
        os.close(report_read)
        _, status = os.waitpid(pid, 0)
        assert status == 0
    assert result is None or isinstance(result, helper.Exit)
    return result, _report(raw)


def _inspect_native(fixture: _Fixture) -> None:
    result, report = _run_native(fixture, "inspect")
    assert result is not None
    assert result.reason == "EXITED"
    assert result.wait_status == 0
    assert report.ok is True
    assert report.stderr == ""
    data = json.loads(report.stdout)
    assert data["uid"] == _CLI_UID
    assert data["gid"] == _CLI_UID
    assert data["groups"] == []
    assert data["pid"] == data["pgid"]
    assert data["umask"] == 0o077
    assert data["nnp"] == "1"
    assert all(int(value, 16) == 0 for value in data["caps"])
    assert data["fds"] == [0, 1, 2], "CLI inherited an authority descriptor"
    assert data["stdin"] == "real pipe bytes"
    assert data["blocked"] is True, "CLI could mutate root-owned staged input"
    assert data["limits"] == [[0, 0], [1024, 1024], [512, 512], [67108864, 67108864]]
    assert set(data["env"]) == {"HOME", "TMPDIR", "PATH", "LANG", "LC_ALL", "PYTHONUTF8"}
    assert data["env"]["HOME"] == str(fixture.home)
    assert Path(data["cwd"]).name == "cwd"
    assert set(data["files"]) == {"system.txt", "prompt.txt", "schema.json"}
    assert all(value == [0, _CLI_UID, 0o640] for value in data["files"].values())
    assert data["dirs"]["in"] == [0, _CLI_UID, 0o750]
    assert data["dirs"]["tmp"] == [_CLI_UID, _CLI_UID, 0o700]
    assert data["dirs"]["cwd"] == [_CLI_UID, _CLI_UID, 0o700]
    assert list(fixture.runs.iterdir()) == []


def _reap_bounded(pid: int, fixture: _Fixture) -> int:
    deadline = fixture.clock.monotonic_ns() + 10 * helper.RSS_INTERVAL_NS
    while fixture.clock.monotonic_ns() < deadline:
        reaped, status = os.waitpid(pid, os.WNOHANG)
        if reaped:
            return status
        select.select([], [], [], 0.05)
    os.kill(pid, signal.SIGKILL)
    os.waitpid(pid, 0)
    raise RuntimeError("ROOT_NATIVE_INFRA: owned orphan did not terminate")


def _parent_death_native(fixture: _Fixture, *, race: bool) -> None:
    library = ctypes.CDLL(None, use_errno=True)
    assert library.prctl(36, 1, 0, 0, 0) == 0  # Actual root fixture becomes a subreaper.
    read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
    owner_pid = os.fork()
    if owner_pid == 0:
        os.close(read_fd)
        policy = _SyntheticPolicy(fixture, "parent-death")
        launch = policy.resolve(b"synthetic fixture only")
        paths = helper._stage(fixture.runs, _CLI_UID)
        invocation = policy.render(launch, paths)
        helper._invocation(invocation, launch, paths)
        original = helper._child_wrapper
        if race:

            def stop_before_setpriv(
                launch: helper.Launch, descriptors: tuple[int, ...], bridge: Path
            ) -> None:
                # This fixture writer must not hold the parent PID report open while stopped.
                os.close(write_fd)
                # Scheduling barrier only: actual original setpriv/bridge runs after SIGCONT.
                os.kill(os.getpid(), signal.SIGSTOP)
                original(launch, descriptors, bridge)

            helper._child_wrapper = stop_before_setpriv
        child = helper._spawn(
            launch, paths, invocation, fixture.clock.monotonic_ns() + 10 * helper.RSS_INTERVAL_NS
        )
        if race:
            _, stopped = os.waitpid(child.pid, os.WUNTRACED)
            assert os.WIFSTOPPED(stopped)
        else:
            assert _read_all(child.ready) == b"R"
        os.write(write_fd, str(child.pid).encode("utf-8"))
        os.close(write_fd)
        select.select([], [], [], _FIXTURE_TIMEOUT)
        os._exit(99)
    os.close(write_fd)
    child_pid = int(_read_all(read_fd))
    os.close(read_fd)
    try:
        os.kill(owner_pid, signal.SIGKILL)
        _, owner_status = os.waitpid(owner_pid, 0)
        assert os.waitstatus_to_exitcode(owner_status) == -signal.SIGKILL
        if race:
            os.kill(child_pid, signal.SIGCONT)
        child_status = _reap_bounded(child_pid, fixture)
        expected = 127 if race else -signal.SIGKILL
        assert os.waitstatus_to_exitcode(child_status) == expected
        if race:
            assert not any(fixture.runs.glob("*/cwd/target-entered"))
    finally:
        # Only fixture-owned run directories, after both exact children are reaped.
        for run in fixture.runs.iterdir():
            shutil.rmtree(run)
        assert library.prctl(36, 0, 0, 0, 0) == 0


def _unicode_comm_native(fixture: _Fixture) -> None:
    # Native unrelated process comm is not required to be ASCII (or valid UTF-8).
    old_name = Path("/proc/self/comm").read_bytes().rstrip(b"\n")
    name = b"image-\xc3\xa9"
    library = ctypes.CDLL(None, use_errno=True)
    if library.prctl(15, ctypes.c_char_p(name), 0, 0, 0) != 0:
        raise RuntimeError("ROOT_NATIVE_INFRA: native process rename unavailable")
    try:
        assert Path("/proc/self/comm").read_bytes().rstrip(b"\n") == name
        # The helper scans this actual unrelated comm while supervising its own CLI group.
        _inspect_native(fixture)
    finally:
        if library.prctl(15, ctypes.c_char_p(old_name), 0, 0, 0) != 0:
            raise RuntimeError("ROOT_NATIVE_INFRA: native process name restore failed")


def _native_main() -> None:
    fixture = _root_fixture()
    findings: list[str] = []
    try:
        _unicode_comm_native(fixture)
        findings.append("actual_nonASCII_unrelated_comm_does_not_break_native_RSS_scan")
        findings.append("actual1120_peer_1101_child_caps_nnp_pgid_limits_fds_directories")
        for uid in (1000, 1101, 1131):
            _, report = _run_native(fixture, "inspect", uid=uid)
            assert report.ok is False
            findings.append(f"actual_peer_{uid}_refused")
        _, held_report = _run_native(fixture, "inspect", held=True)
        assert held_report.ok is False
        findings.append("actual1120_missing_root_policy_HELD")
        for refused in ("unknown", "bad-request", "changed-tree"):
            before = fixture.binary.read_bytes()
            _, report = _run_native(fixture, refused)
            assert report.ok is False
            assert list(fixture.runs.iterdir()) == []
            fixture.binary.write_bytes(before)
            findings.append(f"actual1120_{refused}_refused")
        for mode, reason in (("timeout", "TIMEOUT"), ("cancel", "CANCELLED"), ("rss", "RSS_LIMIT")):
            before_ns = fixture.clock.monotonic_ns()
            result, report = _run_native(fixture, mode)
            elapsed_ns = fixture.clock.monotonic_ns() - before_ns
            assert elapsed_ns >= helper.TERM_GRACE_NS
            assert result is not None
            assert result.reason == reason
            assert os.waitstatus_to_exitcode(result.wait_status) == -signal.SIGKILL
            assert report.ok is True
            if mode == "rss":
                assert result.peak_rss_bytes > helper.RSS_CAP_BYTES
            assert list(fixture.runs.iterdir()) == []
            findings.append(f"actual_group_{reason}_TERM5_then_KILL")
        _, fault_report = _run_native(fixture, "grace-clock-fault")
        assert fault_report.ok is True
        findings.append("actual_post_ready_clock_failure_still_KILL_reap_stage_cleanup")
        _, rollback_report = _run_native(fixture, "post-fork-fault")
        assert rollback_report.ok is False
        assert rollback_report.stdio_received is False
        findings.append("actual_post_fork_failure_KILL_reap_stage_no_stdio_grant")
        _parent_death_native(fixture, race=False)
        findings.append("actual_post_exec_parent_death_KILL")
        _parent_death_native(fixture, race=True)
        findings.append("actual_pre_setpriv_parent_death_race_no_target_exec")
        _pty_native(fixture)
        findings.append("actual1120_PTY1101_setsid_controlling_tty_dimensions_cloexec_exit_receipt")
        print(  # noqa: T201 - explicit supplemental native report.
            json.dumps(
                {
                    "status": "ROOT_KERNEL_FIXTURE_PASS",
                    "controls": findings,
                    "production_SF1_or_IMAGE_backend_accepted": False,
                },
                sort_keys=True,
            )
        )
    finally:
        shutil.rmtree(fixture.root)


def _matrix_stat(row: dict[str, Any]) -> os.stat_result | None:
    state = row["state"]
    if state is None:
        raise AssertionError("invalid-uid rows must refuse before requesting metadata")
    if not state["exists"]:
        return None
    kind = state["kind"]
    if state["symlink"]:
        file_type = stat.S_IFLNK
    elif kind == "dir":
        file_type = stat.S_IFDIR
    elif kind == "file":
        file_type = stat.S_IFREG
    elif kind == "fifo":
        file_type = stat.S_IFIFO
    else:
        file_type = 0
    # stat_result cannot express an unknown permission value. For these abstract rows,
    # denied mode0 exercises the same refusal branch; it is not an observed/unknown stat.
    mode = 0 if state["mode"] is None else int(state["mode"], 8)
    owner = {"root": 0, "account": row["owner_uid"], "other": 999, "unknown": -1}[state["owner"]]
    return os.stat_result((file_type | mode, 0, 0, 0, owner, 0, 0, 0, 0, 0, 0))


def test_account_entry_matrix_exact() -> None:
    matrix = json.loads(
        Path("tests/unit/brain/data/account_entry_matrix.json").read_text(encoding="utf-8")
    )
    for row in matrix["rows"]:
        kind = row["entry"]
        if kind == "ancestor":
            entry = helper.AccountEntry("dir", ".", frozenset({0o711, 0o755}))
            uid = 0
        elif kind == "auth":
            entry = helper.AccountEntry("file", "auth", frozenset({0o400, 0o600}))
            uid = row["owner_uid"]
        else:
            entry = helper.AccountEntry("dir", "private", frozenset({0o700}))
            uid = row["owner_uid"]
        if kind == "account_uid":
            actual = helper._account_refusal(Path("/unobserved-account"), (), uid)
        else:
            actual = helper._entry_refusal(
                _matrix_stat(row), entry, uid, ancestor=kind == "ancestor"
            )
        assert actual == row["expect"]["helper"], row["id"]


def test_matrix_unknown_mode_is_only_a_denied_branch_representative() -> None:
    matrix = json.loads(
        Path("tests/unit/brain/data/account_entry_matrix.json").read_text(encoding="utf-8")
    )
    rows = [
        row
        for row in matrix["rows"]
        if row["state"] is not None and row["state"]["exists"] and row["state"]["mode"] is None
    ]
    assert len(rows) == 4
    for row in rows:
        details = _matrix_stat(row)
        assert details is not None
        assert stat.S_IMODE(details.st_mode) == 0
        assert details.st_uid == (0 if row["entry"] == "ancestor" else row["owner_uid"])
        assert (
            stat.S_ISDIR(details.st_mode)
            if row["entry"] == "ancestor"
            else stat.S_ISREG(details.st_mode)
        )


@pytest.mark.parametrize("uid", [0, -1, True])
def test_invalid_account_uid_refuses_without_any_metadata_observation(
    uid: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(_path: Path) -> os.stat_result:
        raise AssertionError("invalid account uid reached lstat")

    monkeypatch.setattr(Path, "lstat", forbidden)
    assert helper._account_refusal(Path("/unobserved-account"), (), uid) == "account_uid"


@pytest.mark.parametrize("entry", ["ancestor", "home", "dir", "auth"])
@pytest.mark.parametrize("error_number", [errno.EACCES, errno.EIO])
def test_owned_lstat_error_refuses_without_inventing_missing_or_opening_auth(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, entry: str, error_number: int
) -> None:
    # Unit metadata custody is real uid1000; this private judge never grants a launch.
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    private = home / ".claude"
    private.mkdir(mode=0o700)
    auth = private / ".credentials.json"
    auth.write_bytes(b"synthetic metadata marker")
    auth.chmod(0o600)
    chain = [home, private, auth]
    target = {"ancestor": Path(home.anchor), "home": home, "dir": private, "auth": auth}[entry]
    original = Path.lstat
    observed: list[Path] = []

    def lstat(path: Path) -> os.stat_result:
        observed.append(path)
        if path == target:
            raise OSError(error_number, "private metadata diagnostic")
        return original(path)

    monkeypatch.setattr(Path, "lstat", lstat)
    if entry != "ancestor":
        monkeypatch.setattr(helper, "_ancestor_refusal", lambda _path: None)
    entries = (
        helper.AccountEntry("dir", ".claude", frozenset({0o700})),
        helper.AccountEntry("file", ".claude/.credentials.json", frozenset({0o400, 0o600})),
    )
    launch = helper.Launch(
        "claude_cli", os.geteuid(), tmp_path / "unused", home, "a" * 64, 1000, entries
    )
    opened: list[str] = []
    enabled = True

    def audit(event: str, args: tuple[object, ...]) -> None:
        if enabled and event == "open" and args and Path(str(args[0])).name == auth.name:
            opened.append(str(args[0]))

    sys.addaudithook(audit)
    expected = {
        "ancestor": "ancestor_read_error",
        "home": "account_dir_read_error",
        "dir": "account_dir_read_error",
        "auth": "auth_read_error",
    }[entry]
    try:
        with pytest.raises(helper.AccountMetadataRefusedError, match="^" + expected + "$"):
            helper._require_account(launch)
    finally:
        enabled = False
    assert observed == (
        [target] if entry == "ancestor" else chain[: {"home": 1, "dir": 2, "auth": 3}[entry]]
    )
    assert opened == []


@pytest.mark.parametrize("fault", ["remove", "sweep", "both"])
def test_stage_cleanup_attempts_sweep_before_removal_and_preserves_each_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    run = tmp_path / "run"
    run.mkdir()
    paths = helper.RunPaths(run, run / "in", run / "tmp", run / "cwd")
    observed: list[str] = []
    original = shutil.rmtree

    def sweep(_uid: int, _clock: helper.ClockPort) -> None:
        observed.append("sweep")
        if fault in {"sweep", "both"}:
            raise OSError("synthetic sweep fault")

    def remove(path: Path) -> None:
        observed.append("remove")
        if fault in {"remove", "both"}:
            raise PermissionError("synthetic removal fault")
        original(path)

    monkeypatch.setattr(helper, "_sweep_orphans", sweep)
    monkeypatch.setattr(shutil, "rmtree", remove)
    if fault == "both":
        with pytest.raises(BaseExceptionGroup, match="IMAGE owned cleanup failed") as grouped:
            helper._finish_stage(
                None, paths, SystemClock(), uid=1101, completed=False, handed_off=False
            )
        assert len(grouped.value.exceptions) == 2
        assert isinstance(grouped.value.exceptions[0], OSError)
        assert isinstance(grouped.value.exceptions[1], PermissionError)
    else:
        with pytest.raises(OSError, match="synthetic"):
            helper._finish_stage(
                None, paths, SystemClock(), uid=1101, completed=False, handed_off=False
            )
    assert observed == ["sweep", "remove"]
    assert run.exists() is (fault != "sweep")


def test_uid_wait_is_bounded_even_when_a_clock_does_not_advance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Clock:
        def monotonic_ns(self) -> int:
            return 0

    waits: list[float] = []
    monkeypatch.setattr(helper, "_reap_uid", lambda _uid: None)
    monkeypatch.setattr(helper, "_orphans", lambda _uid: [(99999, 1)])
    monkeypatch.setattr(
        select, "select", lambda _read, _write, _error, timeout: waits.append(timeout)
    )
    assert helper._wait_uid(1101, Clock()) is False
    assert len(waits) == helper.TERM_GRACE_NS // helper.RSS_INTERVAL_NS
    assert sum(waits) <= helper.TERM_GRACE_NS / helper.RSS_INTERVAL_NS


def test_startup_cleanup_refusal_precedes_any_socket_advertisement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refused(_clock: helper.ClockPort) -> None:
        raise helper.HeldError("unconfirmed dedicated uid cleanup")

    def socket_forbidden(*_args: object, **_kwargs: object) -> socket.socket:
        raise AssertionError("listener advertised before confirmed cleanup")

    monkeypatch.setattr(helper, "_daemon_startup", refused)
    monkeypatch.setattr(socket, "socket", socket_forbidden)
    with pytest.raises(helper.HeldError, match="unconfirmed"):
        helper._accept_loop(tmp_path / "helper.sock", tmp_path, -1, None, SystemClock())  # type: ignore[arg-type]


def test_startup_cleanup_attempts_only_every_fixed_image_cli_uid_on_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed: list[int] = []

    def sweep(uid: int, _clock: helper.ClockPort) -> None:
        observed.append(uid)
        if uid == 1101:
            raise OSError("synthetic cleanup observation fault")

    monkeypatch.setattr(helper, "_sweep_orphans", sweep)
    with pytest.raises(helper.HeldError, match="dedicated CLI cleanup not confirmed"):
        helper._sweep_all_cli(SystemClock())
    assert observed == [1101, 1102, 1103, 1104, 1105, 1106, 1107, 1109]
    assert 0 not in observed
    assert helper.ATTESTD_UID not in observed


@pytest.mark.parametrize(
    "payload", [b"x", struct.pack("=I", 0), struct.pack("=I", 1120), struct.pack("=I", 1108)]
)
def test_worker_uid_notice_absent_or_unapproved_never_gets_an_ack(payload: bytes) -> None:
    parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    with parent, child:
        child.send(payload)
        child.shutdown(socket.SHUT_WR)
        with pytest.raises(helper.HeldError):
            helper._record_worker_uid(helper._WorkerLease(parent), acknowledge=True)
        assert select.select([child], [], [], 0)[0] == []


def test_control_eof_before_ack_is_no_launch_without_sweeping_other_providers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    with parent, child:
        child.close()
        worker = helper._WorkerLease(parent)
        helper._record_worker_uid(worker, acknowledge=True)
        assert worker.uid is None
        assert worker.phase is helper._WorkerPhase.NO_LAUNCH
        controls: dict[int, helper._WorkerLease] = {99999: worker}
        monkeypatch.setattr(os, "waitpid", lambda _pid, _flags: (99999, 78 << 8))

        def forbidden(_uid: int, _clock: helper.ClockPort) -> None:
            raise AssertionError("NO_LAUNCH swept an unrelated provider")

        monkeypatch.setattr(helper, "_sweep_orphans", forbidden)
        helper._reap_workers(controls, SystemClock())
        assert controls == {}


def test_worker_uid_is_acknowledged_before_a_root_worker_can_continue() -> None:
    read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
    parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    with parent, child:
        pid = os.fork()
        if pid == 0:
            os.close(read_fd)
            parent.close()
            try:
                helper._announce_uid(child, 1101, SystemClock())
            except helper.HelperError:
                os._exit(70)
            os.write(write_fd, b"AFTER_ACK")
            os.close(write_fd)
            os._exit(0)
        child.close()
        os.close(write_fd)
        reaped = False
        try:
            assert select.select([parent], [], [], 5)[0] == [parent]
            assert select.select([read_fd], [], [], 0)[0] == []
            worker = helper._WorkerLease(parent)
            helper._record_worker_uid(worker, acknowledge=True)
            assert worker.uid == 1101
            assert os.read(read_fd, 64) == b"AFTER_ACK"
            _, status = os.waitpid(pid, 0)
            reaped = True
            assert status == 0
        finally:
            os.close(read_fd)
            if not reaped:
                os.kill(pid, signal.SIGKILL)
                os.waitpid(pid, 0)


@pytest.mark.parametrize("auth_mode", [0o400, 0o600])
def test_account_walk_uses_lstat_and_refuses_changed_mode_and_symlink(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, auth_mode: int
) -> None:
    monkeypatch.setattr(helper, "_ancestor_refusal", lambda _path: None)
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    private = home / ".claude"
    private.mkdir(mode=0o700)
    auth = private / ".credentials.json"
    auth.write_bytes(b"fixture")
    auth.chmod(auth_mode)
    entries = (
        helper.AccountEntry("dir", ".claude", frozenset({0o700})),
        helper.AccountEntry("file", ".claude/.credentials.json", frozenset({0o400, 0o600})),
    )
    assert helper._account_refusal(home, entries, os.geteuid()) is None
    private.chmod(0o710)
    assert helper._account_refusal(home, entries, os.geteuid()) == "account_dir_mode"
    private.chmod(0o700)
    auth.chmod(0o644)
    assert helper._account_refusal(home, entries, os.geteuid()) == "auth_mode"
    auth.unlink()
    assert helper._account_refusal(home, entries, os.geteuid()) == "auth_missing"
    auth.symlink_to(private / ".credentials.json")
    assert helper._account_refusal(home, entries, os.geteuid()) == "auth_symlink"


def test_account_is_checked_twice_before_spawn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    events: list[str] = []
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    private = home / ".claude"
    private.mkdir(mode=0o700)
    auth = private / ".credentials.json"
    auth.write_bytes(b"fixture")
    auth.chmod(0o600)
    entries = (
        helper.AccountEntry("dir", ".claude", frozenset({0o700})),
        helper.AccountEntry("file", ".claude/.credentials.json", frozenset({0o400, 0o600})),
    )
    launch = helper.Launch("claude_cli", 1101, tmp_path / "binary", home, "a" * 64, 1000, entries)

    class Policy:
        def resolve(self, _request: bytes) -> helper.Launch:
            return launch

        def verify_tree(self, _launch: helper.Launch) -> None:
            events.append("verify")

        def render(self, _launch: helper.Launch, _paths: helper.RunPaths) -> helper.Invocation:
            return helper.Invocation((), (), b"", b"", b"")

    monkeypatch.setattr(helper, "_root_main", lambda: None)
    monkeypatch.setattr(helper, "_peer", lambda _connection: None)
    monkeypatch.setattr(helper, "_receive_request", lambda *_args: b"")
    monkeypatch.setattr(helper, "_root_file", lambda _path: None)
    monkeypatch.setattr(helper, "_directory", lambda *_args: None)
    monkeypatch.setattr(helper, "_ancestor_refusal", lambda _path: None)
    monkeypatch.setattr(helper, "_sweep_orphans", lambda *_args: None)
    monkeypatch.setattr(
        helper,
        "_stage",
        lambda _root, _uid: helper.RunPaths(
            tmp_path / "run", tmp_path / "in", tmp_path / "tmp", tmp_path / "cwd"
        ),
    )
    monkeypatch.setattr(helper, "_invocation", lambda *_args: None)
    monkeypatch.setattr(helper, "_finish_stage", lambda **_kwargs: None)
    original = helper._account_refusal

    def checked(
        home_path: Path,
        rows: tuple[helper.AccountEntry, ...],
        uid: int,
        *,
        custody: helper.HomeCustody | None = None,
    ) -> str | None:
        events.append("account")
        assert uid == 1101
        # Unit-only order fixture: actual temporary metadata belongs to pytest uid1000.
        # The separate root-native custody control uses genuine uid1101 without this seam.
        assert custody is None  # Original legacy DATA Launch has no native HOME lease.
        return original(home_path, rows, os.geteuid(), custody=custody)

    monkeypatch.setattr(helper, "_account_refusal", checked)

    def stop(*_args: object) -> None:
        events.append("spawn")
        raise helper.HelperError("stop")

    monkeypatch.setattr(helper, "_spawn", stop)
    with _SocketPair() as pair, pytest.raises(helper.HelperError, match="stop"):
        helper.serve_connection(
            pair[0],
            policy=Policy(),
            clock=SystemClock(),
            run_root=tmp_path,
            request_timeout_ms=1000,
        )
    assert events == ["account", "verify", "account", "verify", "account", "spawn"]


def test_account_mutation_during_sweep_refuses_before_render_or_stage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    auth = home / "auth-fixture"
    auth.write_bytes(b"synthetic account marker")
    auth.chmod(0o600)
    launch = helper.Launch(
        "claude_cli",
        1101,
        tmp_path / "binary",
        home,
        "a" * 64,
        1000,
        (helper.AccountEntry("file", "auth-fixture", frozenset({0o600})),),
    )
    events: list[str] = []

    class Policy:
        def resolve(self, _request: bytes) -> helper.Launch:
            return launch

        def verify_tree(self, _launch: helper.Launch) -> None:
            events.append("verify")

        def render(self, _launch: helper.Launch, _paths: helper.RunPaths) -> helper.Invocation:
            raise AssertionError("refused custody reached root settings render")

    original = helper._account_refusal

    def checked(
        home_path: Path,
        rows: tuple[helper.AccountEntry, ...],
        uid: int,
        *,
        custody: helper.HomeCustody | None = None,
    ) -> str | None:
        assert uid == 1101
        events.append("account")
        assert custody is None  # Original legacy DATA Launch has no native HOME lease.
        return original(home_path, rows, os.geteuid(), custody=custody)

    def sweep(_uid: int, _clock: helper.ClockPort) -> None:
        events.append("sweep")
        auth.chmod(0o644)

    def stage(_path: Path, _uid: int) -> helper.RunPaths:
        raise AssertionError("refused custody reached root staging")

    monkeypatch.setattr(helper, "_root_main", lambda: None)
    monkeypatch.setattr(helper, "_peer", lambda _connection: None)
    monkeypatch.setattr(helper, "_receive_request", lambda *_args: b"")
    monkeypatch.setattr(helper, "_root_file", lambda _path: None)
    monkeypatch.setattr(helper, "_directory", lambda *_args: None)
    monkeypatch.setattr(helper, "_ancestor_refusal", lambda _path: None)
    monkeypatch.setattr(helper, "_account_refusal", checked)
    monkeypatch.setattr(helper, "_sweep_orphans", sweep)
    monkeypatch.setattr(helper, "_stage", stage)
    with _SocketPair() as pair, pytest.raises(helper.HelperError, match="auth_mode"):
        helper.serve_connection(
            pair[0],
            policy=Policy(),
            clock=SystemClock(),
            run_root=tmp_path,
            request_timeout_ms=1000,
        )
    assert events == ["account", "verify", "sweep", "account"]


def _finish_process(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is None:
        process.kill()
    process.wait()


def test_uid_sweep_kills_a_setsid_grandchild_and_reaps_it() -> None:
    process = subprocess.Popen(
        [sys.executable, "-c", "import os,select; os.setsid(); select.select([],[],[],60)"]
    )
    try:
        helper._sweep_orphans(os.geteuid(), SystemClock())
        with pytest.raises(ChildProcessError):
            os.waitpid(process.pid, os.WNOHANG)
    finally:
        _finish_process(process)


def test_uid_sweep_does_not_touch_another_uid() -> None:
    process = subprocess.Popen([sys.executable, "-c", "import select; select.select([],[],[],60)"])
    try:
        helper._sweep_orphans(1101, SystemClock())
        os.kill(process.pid, 0)
    finally:
        _finish_process(process)


def test_uid_sweep_revalidates_identity_before_a_signal() -> None:
    process = subprocess.Popen([sys.executable, "-c", "import select; select.select([],[],[],60)"])
    try:
        identity = helper._proc_identity(process.pid)
        assert identity is not None
        assert not helper._signal_orphan(process.pid, identity[0], identity[1] + 1, signal.SIGKILL)
        os.kill(process.pid, 0)
    finally:
        _finish_process(process)


def test_actual_pty_handoff_is_master_only_and_cloexec() -> None:
    master, slave = os.openpty()
    try:
        with _SocketPair() as (sender, receiver):
            helper._send_pty(sender, master)
            received = helper.receive_pty(receiver)
            try:
                assert not os.get_inheritable(received)
                os.write(slave, b"owned PTY output")
                assert os.read(received, 64) == b"owned PTY output"
            finally:
                os.close(received)
    finally:
        helper._close((master, slave))


@pytest.mark.parametrize("fault", ["slave", "two", "pipe", "marker"])
def test_bad_pty_handoff_closes_all_received_descriptors(fault: str) -> None:
    master, slave = os.openpty()
    read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
    try:
        before = _fd_set()
        descriptors = {
            "slave": [slave],
            "two": [master, slave],
            "pipe": [read_fd],
            "marker": [master],
        }[fault]
        with _SocketPair() as (sender, receiver):
            payload = b"R" if fault == "marker" else b"P"
            sender.sendmsg(
                [payload], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", descriptors))]
            )
            with pytest.raises((helper.HelperError, OSError)):
                helper.receive_pty(receiver)
        assert _fd_set() == before
    finally:
        helper._close((master, slave, read_fd, write_fd))


def test_ancestor_union_never_widens_home_or_account_directory_modes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(helper, "_ancestor_refusal", lambda _path: None)
    home = tmp_path / "home"
    home.mkdir(mode=0o755)
    assert helper._home_refusal(home, os.geteuid()) == "account_dir_mode"
    home.chmod(0o700)
    assert helper._home_refusal(home, os.geteuid()) is None
    with pytest.raises(helper.HelperError, match="wider than the custody modes"):
        helper.AccountEntry("dir", ".claude", frozenset({0o755}))
    ancestor = helper.AccountEntry("dir", ".", frozenset({0o711, 0o755}))
    details = os.stat_result((stat.S_IFDIR | 0o755, 0, 0, 0, 0, 0, 0, 0, 0, 0))
    assert helper._entry_refusal(details, ancestor, 0, ancestor=True) is None
    assert helper._entry_refusal(details, ancestor, 0) == "account_uid"


def test_terminal_receipt_carries_only_exit_facts() -> None:
    expected = helper.Exit("EXITED", 0, 1234)
    clock = SystemClock()
    with _SocketPair() as (sender, receiver):
        helper._send_exit(sender, expected)
        assert (
            helper.receive_exit(
                receiver, clock=clock, deadline=clock.monotonic_ns() + helper.RSS_INTERVAL_NS
            )
            == expected
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [("wait_status", True), ("wait_status", -1), ("peak_rss_bytes", -1), ("reason", "OK")],
)
def test_terminal_receipt_never_converts_invalid_fields_to_success(
    field: str, value: object
) -> None:
    row: dict[str, object] = {"reason": "EXITED", "wait_status": 0, "peak_rss_bytes": 0}
    row[field] = value
    raw = json.dumps(row).encode("ascii")
    clock = SystemClock()
    with _SocketPair() as (sender, receiver):
        sender.sendall(struct.pack("!I", len(raw)) + raw)
        with pytest.raises(helper.HelperError):
            helper.receive_exit(
                receiver, clock=clock, deadline=clock.monotonic_ns() + helper.RSS_INTERVAL_NS
            )


@dataclass(frozen=True)
class _PtyPolicy:
    fixture: _Fixture
    launch_mode: str = "LOGIN"

    def resolve(self, request_bytes: bytes) -> helper.Launch:
        if request_bytes != b"synthetic PTY fixture only":
            raise helper.HelperError("synthetic PTY request refused")
        return helper.Launch(
            "claude_cli",
            _CLI_UID,
            self.fixture.binary,
            self.fixture.home,
            hashlib.sha256(self.fixture.binary.read_bytes()).hexdigest(),
            10000,
            mode=self.launch_mode,
        )

    def verify_tree(self, launch: helper.Launch) -> None:
        if hashlib.sha256(self.fixture.binary.read_bytes()).hexdigest() != launch.tree_sha256:
            raise helper.HelperError("synthetic PTY tree changed")

    def render(self, launch: helper.Launch, paths: helper.RunPaths) -> helper.Invocation:
        return helper.Invocation(
            (),
            (
                ("HOME", str(launch.home)),
                ("TMPDIR", str(paths.temporary)),
                ("TERM", "xterm-256color"),
                ("PATH", "/usr/bin:/bin"),
            ),
            b"",
            b"",
            b"",
        )


def _pty_client(
    path: Path, report_write: int, clock: SystemClock, *, cancel: bool, exit_code: int
) -> None:
    helper._close_except({0, 1, 2, report_write})
    os.setgroups([])
    os.setgid(_CLIENT_UID)
    os.setuid(_CLIENT_UID)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(_FIXTURE_TIMEOUT)
        connection.connect(str(path))
        request_bytes = b"synthetic PTY fixture only"
        connection.sendall(struct.pack("!I", len(request_bytes)) + request_bytes)
        descriptor = helper.receive_pty(connection)
        try:
            assert select.select([descriptor], [], [], _FIXTURE_TIMEOUT)[0]
            observed = bytearray()
            while b"\n" not in observed:
                observed.extend(os.read(descriptor, 4096))
            first = json.loads(bytes(observed).splitlines()[0])
            assert first["uid"] == _CLI_UID
            assert first["pid"] == first["sid"]
            assert first["tty"] == [True, True, True]
            assert first["size"] == [50, 500]
            if cancel:
                connection.sendall(b"C")
            else:
                os.write(descriptor, b"fixture-code\r")
            receipt = helper.receive_exit(
                connection,
                clock=clock,
                deadline=clock.monotonic_ns() + _FIXTURE_TIMEOUT * helper.RSS_INTERVAL_NS,
            )
            assert receipt.reason == ("CANCELLED" if cancel else "EXITED")
            assert os.waitstatus_to_exitcode(receipt.wait_status) == (
                -signal.SIGKILL if cancel else exit_code
            )
            if cancel:
                with pytest.raises(ProcessLookupError):
                    os.kill(first["grandchild"], 0)
            os.write(report_write, b"actual1120-PTY1101-PASS")
        finally:
            os.close(descriptor)
    os.close(report_write)
    os._exit(0)


def _pty_script(*, cancel: bool) -> str:
    prefix = (
        "#!" + str(Path(sys.executable).resolve()) + "\nimport json,os,sys,termios,signal,select\n"
    )
    if cancel:
        prefix += (
            "signal.signal(signal.SIGTERM,signal.SIG_IGN)\n"
            "r,w=os.pipe()\ngrandchild=os.fork()\n"
            "if grandchild==0:\n"
            " os.close(r); os.setsid(); os.write(w,b'R'); os.close(w)\n"
            " while True: select.select([],[],[],1)\n"
            "os.close(w); assert os.read(r,1)==b'R'; os.close(r)\n"
        )
    else:
        prefix += "grandchild=0\n"
    return prefix + (
        "print(json.dumps({'uid':os.getuid(),'pid':os.getpid(),'sid':os.getsid(0),"
        "'tty':[os.isatty(i) for i in range(3)],"
        "'size':list(termios.tcgetwinsize(0)),'grandchild':grandchild}),flush=True)\n"
        "assert sys.stdin.readline().strip()=='fixture-code'\n"
        "print('fixture-success',flush=True)\n"
    )


def _pty_native(
    fixture: _Fixture, *, cancel: bool = False, launch_mode: str = "LOGIN", exit_code: int = 0
) -> None:
    original = fixture.binary.read_bytes()
    fixture.binary.write_text(
        _pty_script(cancel=cancel) + f"sys.exit({exit_code})\n",
        encoding="utf-8",
        newline="\n",
    )
    path = fixture.root / "pty.sock"
    report_read, report_write = os.pipe2(os.O_CLOEXEC)
    library = ctypes.CDLL(None, use_errno=True)
    assert library.prctl(36, 1, 0, 0, 0) == 0
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(str(path))
            path.chmod(0o666)
            listener.listen(1)
            listener.settimeout(_FIXTURE_TIMEOUT)
            pid = os.fork()
            if pid == 0:
                os.close(report_read)
                _pty_client(path, report_write, fixture.clock, cancel=cancel, exit_code=exit_code)
            os.close(report_write)
            connection, _ = listener.accept()
            started = fixture.clock.monotonic_ns()
            result = helper.serve_connection(
                connection,
                policy=_PtyPolicy(fixture, launch_mode),
                clock=fixture.clock,
                run_root=fixture.runs,
                request_timeout_ms=5000,
            )
            assert isinstance(result, helper.Exit)
            assert result.reason == ("CANCELLED" if cancel else "EXITED")
            assert os.waitstatus_to_exitcode(result.wait_status) == (
                -signal.SIGKILL if cancel else exit_code
            )
            if cancel:
                assert fixture.clock.monotonic_ns() - started >= helper.TERM_GRACE_NS
            assert _read_all(report_read) == b"actual1120-PTY1101-PASS"
            assert os.waitpid(pid, 0)[1] == 0
            assert list(fixture.runs.iterdir()) == []
            if launch_mode == "REMOVE":
                assert fixture.home.exists() is (cancel or exit_code != 0)
    finally:
        os.close(report_read)
        path.unlink(missing_ok=True)
        fixture.binary.write_bytes(original)
        assert library.prctl(36, 0, 0, 0, 0) == 0


def _native_account_custody(fixture: _Fixture) -> None:
    private = fixture.home / ".claude"
    private.mkdir(mode=0o700)
    os.chown(private, _CLI_UID, _CLI_UID)
    auth = private / ".credentials.json"
    auth.write_bytes(b"synthetic account metadata marker")
    auth.chmod(0o600)
    os.chown(auth, _CLI_UID, _CLI_UID)
    entries = (
        helper.AccountEntry("dir", ".claude", frozenset({0o700})),
        helper.AccountEntry("file", ".claude/.credentials.json", frozenset({0o400, 0o600})),
    )
    launch = helper.Launch(
        "claude_cli", _CLI_UID, fixture.binary, fixture.home, "a" * 64, 1000, entries
    )
    opened: list[str] = []
    enabled = True

    def audit(event: str, args: tuple[object, ...]) -> None:
        if enabled and event == "open" and args and str(args[0]) == str(auth):
            opened.append(str(args[0]))

    sys.addaudithook(audit)
    try:
        assert helper._launch(launch) == 1000
        auth.chmod(0o644)
        with pytest.raises(helper.HelperError, match="auth_mode"):
            helper._launch(launch)
        auth.chmod(0o600)
        os.chown(auth, 0, 0)
        with pytest.raises(helper.HelperError, match="auth_owner"):
            helper._launch(launch)
        os.chown(auth, _CLI_UID, _CLI_UID)
        saved = fixture.home / "saved-private"
        private.rename(saved)
        private.symlink_to(saved, target_is_directory=True)
        try:
            with pytest.raises(helper.HelperError, match="account_dir_symlink"):
                helper._launch(launch)
        finally:
            private.unlink()
            saved.rename(private)
        assert opened == []
        assert list(fixture.runs.iterdir()) == []
    finally:
        enabled = False
        shutil.rmtree(private)


def test_v1_handoff_keeps_actual_directional_pipe_contract(real_pipes: tuple[int, ...]) -> None:
    _, stdin_write, stdout_read, stdout_write, stderr_read, _ = real_pipes
    clock = SystemClock()
    with _SocketPair() as (sender, receiver):
        helper._send_stdio(sender, (stdin_write, stdout_read, stderr_read))
        handed = helper.receive_handoff(
            receiver,
            kind="CALL",
            clock=clock,
            deadline=clock.monotonic_ns() + helper.RSS_INTERVAL_NS,
        )
        try:
            assert handed.kind == "CALL"
            assert len(handed.descriptors) == 3
            assert all(not os.get_inheritable(fd) for fd in handed.descriptors)
            os.write(stdout_write, b"actual v1 output")
            assert os.read(handed.descriptors[1], 64) == b"actual v1 output"
        finally:
            helper._close(handed.descriptors)


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (helper.NotSignedInError("private synthetic detail"), helper.RefusalCode.NOT_SIGNED_IN),
        (
            helper.AccountMetadataRefusedError("private synthetic detail"),
            helper.RefusalCode.ACCOUNT_METADATA_REFUSED,
        ),
        (helper.HeldError("private synthetic detail"), helper.RefusalCode.PROFILE_HELD),
        (OSError("private synthetic detail"), helper.RefusalCode.FAILED),
        (helper.HelperError("NOT_SIGNED_IN"), helper.RefusalCode.FAILED),
    ],
)
def test_v1_refusal_uses_error_type_and_never_transmits_error_text(
    error: BaseException, expected: helper.RefusalCode
) -> None:
    clock = SystemClock()
    with _SocketPair() as (sender, receiver):
        helper._send_error(sender, helper._Exchange(1, authenticated=True), error)
        assert b"private synthetic detail" not in receiver.recv(1024, socket.MSG_PEEK)
        with pytest.raises(helper.RemoteRefusalError) as refused:
            helper.receive_handoff(
                receiver,
                kind="CALL",
                clock=clock,
                deadline=clock.monotonic_ns() + helper.RSS_INTERVAL_NS,
            )
        assert refused.value.code is expected
        assert refused.value.cleanup == "COMPLETE"


def test_v1_cleanup_failure_cannot_be_downgraded_to_not_signed_in() -> None:
    error = helper._cleanup_group(helper.NotSignedInError("missing"), OSError("cleanup fault"))
    clock = SystemClock()
    with _SocketPair() as (sender, receiver):
        helper._send_error(sender, helper._Exchange(1, authenticated=True), error)
        with pytest.raises(helper.RemoteRefusalError) as refused:
            helper.receive_handoff(
                receiver,
                kind="CALL",
                clock=clock,
                deadline=clock.monotonic_ns() + helper.RSS_INTERVAL_NS,
            )
        assert refused.value.code is helper.RefusalCode.FAILED
        assert refused.value.cleanup == "FAILED"


@pytest.mark.parametrize("raw_status", [0, 7 << 8, int(signal.SIGKILL), signal.SIGSEGV | 0x80])
def test_v1_exit_preserves_raw_status_and_requires_complete_cleanup(raw_status: int) -> None:
    clock = SystemClock()
    with _SocketPair() as (sender, receiver):
        helper._send_exit(sender, helper.Exit("EXITED", raw_status, 1234), protocol_version=1)
        observed = helper.receive_exit(
            receiver,
            clock=clock,
            deadline=clock.monotonic_ns() + helper.RSS_INTERVAL_NS,
            protocol_version=1,
        )
        assert observed.wait_status == raw_status
        assert observed.peak_rss_bytes == 1234
        assert observed.cleanup == "COMPLETE"
        assert observed.protocol_version == 1


@pytest.mark.parametrize(
    "fault", ["legacy", "false_version", "failed_cleanup", "unknown", "duplicate", "truncated"]
)
def test_v1_never_accepts_legacy_or_incomplete_completion(fault: str) -> None:
    value: dict[str, object] = {
        "type": "helper.exit",
        "version": 1,
        "reason": "EXITED",
        "wait_status": 0,
        "peak_rss_bytes": 0,
        "cleanup": "COMPLETE",
    }
    if fault == "legacy":
        value = {key: value[key] for key in ("reason", "wait_status", "peak_rss_bytes")}
    elif fault == "false_version":
        value["version"] = True
    elif fault == "failed_cleanup":
        value["cleanup"] = "FAILED"
    elif fault == "unknown":
        value["trusted"] = True
    data = json.dumps(value).encode("ascii")
    if fault == "duplicate":
        data = data[:-1] + b',"cleanup":"COMPLETE"}'
    clock = SystemClock()
    with _SocketPair() as (sender, receiver):
        sender.sendall(struct.pack("!I", len(data)) + (data[:-1] if fault == "truncated" else data))
        sender.shutdown(socket.SHUT_WR)
        with pytest.raises(helper.HelperError):
            helper.receive_exit(
                receiver,
                clock=clock,
                deadline=clock.monotonic_ns() + helper.RSS_INTERVAL_NS,
                protocol_version=1,
            )


@pytest.mark.parametrize("cleanup_failed", [False, True])
def test_v1_terminal_failure_has_known_raw_facts_and_explicit_cleanup(cleanup_failed: bool) -> None:
    child = helper._Child(99999, -1, (), 0, wait_status=7 << 8, peak_rss_bytes=1234)
    exchange = helper._Exchange(
        1, authenticated=True, granted=True, cleanup_failed=cleanup_failed, child=child
    )
    clock = SystemClock()
    with _SocketPair() as (sender, receiver):
        helper._send_error(sender, exchange, OSError("never disclose this text"))
        with pytest.raises(helper.RemoteFailureError) as failed:
            helper.receive_exit(
                receiver,
                clock=clock,
                deadline=clock.monotonic_ns() + helper.RSS_INTERVAL_NS,
                protocol_version=1,
            )
        assert failed.value.wait_status == 7 << 8
        assert failed.value.peak_rss_bytes == 1234
        assert failed.value.cleanup == ("FAILED" if cleanup_failed else "COMPLETE")
        assert failed.value.code is (
            helper.FailureCode.CLEANUP_FAILED
            if cleanup_failed
            else helper.FailureCode.EXECUTION_FAILED
        )


def test_v1_refusal_with_a_descriptor_is_rejected_without_fd_leak(
    real_pipes: tuple[int, ...],
) -> None:
    before = _fd_set()
    clock = SystemClock()
    with _SocketPair() as (sender, receiver):
        sender.sendmsg(
            [b"F"], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [real_pipes[0]]))]
        )
        with pytest.raises(helper.HelperError, match="cannot carry authority"):
            helper.receive_handoff(
                receiver,
                kind="CALL",
                clock=clock,
                deadline=clock.monotonic_ns() + helper.RSS_INTERVAL_NS,
            )
    assert _fd_set() == before


def test_v1_error_before_kernel_peer_admission_sends_no_refusal_packet() -> None:
    clock = SystemClock()
    with _SocketPair() as (sender, receiver):
        helper._send_error(sender, helper._Exchange(1), helper.HeldError("not authenticated"))
        sender.shutdown(socket.SHUT_WR)
        assert receiver.recv(1) == b""
        with pytest.raises(helper.HelperError):
            helper.receive_handoff(
                receiver,
                kind="CALL",
                clock=clock,
                deadline=clock.monotonic_ns() + helper.RSS_INTERVAL_NS,
            )


def test_v1_policy_cannot_downgrade_a_launch_to_legacy_protocol(tmp_path: Path) -> None:
    launch = helper.Launch(
        "claude_cli", 1101, tmp_path / "binary", tmp_path / "home", "a" * 64, 1000
    )
    with pytest.raises(helper.HelperError, match="protocol differs"):
        helper._bind_launch(launch, helper._Exchange(1))


def _protocol_child(stdio: tuple[int, ...], clock: SystemClock) -> helper._Child:
    read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
    pid = os.fork()
    if pid == 0:
        os.close(read_fd)
        os.setpgid(0, 0)
        os.write(write_fd, b"R")
        os.close(write_fd)
        os._exit(7)
    os.close(write_fd)
    try:
        assert os.read(read_fd, 1) == b"R"
    finally:
        os.close(read_fd)
    return helper._Child(pid, -1, stdio, clock.monotonic_ns() + 5 * helper.RSS_INTERVAL_NS)


@pytest.mark.parametrize("fault", ["none", "execution", "cleanup"])
def test_v1_receipt_follows_cleanup_and_preserves_actual_waitpid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, real_pipes: tuple[int, ...], fault: str
) -> None:
    # Unit-only root ports; child status and staging deletion use the real kernel/filesystem.
    clock = SystemClock()
    run = tmp_path / "call"
    run.mkdir()
    paths = helper.RunPaths(run, run / "in", run / "tmp", run / "cwd")
    launch = helper.Launch(
        "claude_cli",
        1101,
        tmp_path / "unused-binary",
        tmp_path / "unused-home",
        "a" * 64,
        1000,
        protocol_version=1,
    )
    children: list[helper._Child] = []
    events: list[str] = []

    class Policy:
        protocol_version = 1

        def resolve(self, _data: bytes) -> helper.Launch:
            return launch

        def verify_tree(self, _launch: helper.Launch) -> None:
            return None

        def render(self, _launch: helper.Launch, _paths: helper.RunPaths) -> helper.Invocation:
            return helper.Invocation((), (), b"", b"", b"")

    def spawn(*_args: object) -> helper._Child:
        child = _protocol_child((real_pipes[1], real_pipes[2], real_pipes[4]), clock)
        children.append(child)
        return child

    original_finish = helper._finish_stage

    def finish(**kwargs: object) -> None:
        original_finish(**kwargs)  # type: ignore[arg-type]
        assert not run.exists()
        events.append("cleanup")
        if fault == "cleanup":
            raise OSError("synthetic cleanup port failure")

    original_send = helper._send_exit

    def send(connection: socket.socket, result: helper.Exit, *, protocol_version: int = 0) -> None:
        assert not run.exists()
        events.append("exit")
        original_send(connection, result, protocol_version=protocol_version)

    def failed_monitor(
        _child: helper._Child, _connection: socket.socket, _clock: helper.ClockPort
    ) -> helper.Exit:
        raise OSError("synthetic observation failure")

    ports: dict[str, object] = {
        "_root_main": lambda: None,
        "_peer": lambda _connection: None,
        "_receive_request": lambda *_args: b"{}",
        "_launch": lambda _launch: 1000,
        "_sweep_orphans": lambda *_args: None,
        "_stage": lambda *_args: paths,
        "_invocation": lambda *_args: None,
        "_spawn": spawn,
        "_ready": lambda *_args: None,
        "_send_stdio": lambda *_args: None,
        "_finish_stage": finish,
        "_send_exit": send,
    }
    for name, port in ports.items():
        monkeypatch.setattr(helper, name, port)
    if fault == "execution":
        monkeypatch.setattr(helper, "_monitor", failed_monitor)
    with _SocketPair() as (sender, receiver):
        if fault == "none":
            result = helper.serve_connection(
                sender, policy=Policy(), clock=clock, run_root=tmp_path, request_timeout_ms=1000
            )
            observed = helper.receive_exit(
                receiver,
                clock=clock,
                deadline=clock.monotonic_ns() + helper.RSS_INTERVAL_NS,
                protocol_version=1,
            )
            assert observed == result
            assert observed.wait_status == 7 << 8
            assert events == ["cleanup", "exit"]
        else:
            with pytest.raises(OSError, match="synthetic"):
                helper.serve_connection(
                    sender, policy=Policy(), clock=clock, run_root=tmp_path, request_timeout_ms=1000
                )
            with pytest.raises(helper.RemoteFailureError) as failed:
                helper.receive_exit(
                    receiver,
                    clock=clock,
                    deadline=clock.monotonic_ns() + helper.RSS_INTERVAL_NS,
                    protocol_version=1,
                )
            assert failed.value.wait_status == children[0].wait_status
            assert failed.value.wait_status is not None
            assert failed.value.cleanup == ("FAILED" if fault == "cleanup" else "COMPLETE")
            assert events == ["cleanup"]
    assert len(children) == 1
    with pytest.raises(ChildProcessError):
        os.waitpid(children[0].pid, os.WNOHANG)


@dataclass(frozen=True)
class _V1Policy:
    fixture: _Fixture
    mode: str

    @property
    def protocol_version(self) -> int:
        return 1

    def resolve(self, data: bytes) -> helper.Launch:
        launch = _SyntheticPolicy(self.fixture, "inspect", unknown_pin=self.mode == "held").resolve(
            data
        )
        entries: tuple[helper.AccountEntry, ...] = ()
        if self.mode in {"missing", "metadata"}:
            entries = (
                helper.AccountEntry("dir", ".claude", frozenset({0o700})),
                helper.AccountEntry("file", ".claude/.credentials.json", frozenset({0o400, 0o600})),
            )
        return replace(launch, account=entries, protocol_version=1)

    def verify_tree(self, launch: helper.Launch) -> None:
        _SyntheticPolicy(self.fixture, "inspect").verify_tree(launch)

    def render(self, launch: helper.Launch, paths: helper.RunPaths) -> helper.Invocation:
        if self.mode == "failed":
            raise OSError("synthetic root staging fault")
        return _SyntheticPolicy(self.fixture, "inspect").render(launch, paths)


def _native_protocol_client(path: Path, report: int, mode: str, clock: SystemClock) -> None:
    helper._close_except({0, 1, 2, report})
    os.setgroups([])
    os.setgid(_CLIENT_UID)
    os.setuid(_CLIENT_UID)
    outcome: dict[str, object] = {"ok": False}
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(_FIXTURE_TIMEOUT)
            connection.connect(str(path))
            _, uid, _ = struct.unpack(
                "3i",
                connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")),
            )
            assert uid == 0
            data = b"synthetic fixture only"
            connection.sendall(struct.pack("!I", len(data)) + data)
            if mode != "call":
                with pytest.raises(helper.RemoteRefusalError) as refused:
                    _native_handoff(connection, clock)
                assert (
                    refused.value.code
                    is {
                        "missing": helper.RefusalCode.NOT_SIGNED_IN,
                        "metadata": helper.RefusalCode.ACCOUNT_METADATA_REFUSED,
                        "held": helper.RefusalCode.PROFILE_HELD,
                        "failed": helper.RefusalCode.FAILED,
                    }[mode]
                )
                assert refused.value.cleanup == "COMPLETE"
            else:
                handed = _native_handoff(connection, clock)
                try:
                    assert mode == "call"
                    os.write(handed.descriptors[0], b"real pipe bytes")
                    os.close(handed.descriptors[0])
                    stdout = _read_all(handed.descriptors[1])
                    assert _read_all(handed.descriptors[2]) == b""
                    receipt = helper.receive_exit(
                        connection,
                        clock=clock,
                        deadline=clock.monotonic_ns() + _FIXTURE_TIMEOUT * helper.RSS_INTERVAL_NS,
                        protocol_version=1,
                    )
                    observed = json.loads(stdout)
                    assert observed["uid"] == _CLI_UID
                    assert observed["fds"] == [0, 1, 2]
                    assert observed["nnp"] == "1"
                    assert receipt.wait_status == 7 << 8
                    assert receipt.reason == "EXITED"
                    assert receipt.cleanup == "COMPLETE"
                    assert receipt.protocol_version == 1
                finally:
                    helper._close(handed.descriptors)
            outcome = {"ok": True, "mode": mode}
    except BaseException as error:  # noqa: BLE001 - isolated synthetic client reports only error type.
        outcome = {"ok": False, "mode": mode, "error_type": type(error).__name__}
    os.write(report, json.dumps(outcome).encode("ascii"))
    os.close(report)
    os._exit(0)


def _native_handoff(connection: socket.socket, clock: SystemClock) -> helper.Handoff:
    return helper.receive_handoff(
        connection,
        kind="CALL",
        clock=clock,
        deadline=clock.monotonic_ns() + _FIXTURE_TIMEOUT * helper.RSS_INTERVAL_NS,
    )


def _native_protocol_case(fixture: _Fixture, mode: str) -> None:
    path = fixture.root / "protocol.sock"
    report_read, report_write = os.pipe2(os.O_CLOEXEC)
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(str(path))
            path.chmod(0o666)
            listener.listen(1)
            listener.settimeout(_FIXTURE_TIMEOUT)
            pid = os.fork()
            if pid == 0:
                os.close(report_read)
                _native_protocol_client(path, report_write, mode, fixture.clock)
            os.close(report_write)
            connection, _ = listener.accept()
            policy = _V1Policy(fixture, mode)
            if mode == "call":
                result = helper.serve_connection(
                    connection,
                    policy=policy,
                    clock=fixture.clock,
                    run_root=fixture.runs,
                    request_timeout_ms=5000,
                )
                assert isinstance(result, helper.Exit)
                assert result.wait_status == 7 << 8
                assert result.protocol_version == 1
            else:
                expected = {
                    "missing": helper.NotSignedInError,
                    "metadata": helper.AccountMetadataRefusedError,
                    "held": helper.HeldError,
                    "failed": OSError,
                }[mode]
                with pytest.raises(expected):
                    helper.serve_connection(
                        connection,
                        policy=policy,
                        clock=fixture.clock,
                        run_root=fixture.runs,
                        request_timeout_ms=5000,
                    )
            observed = json.loads(_read_all(report_read))
            assert observed == {"ok": True, "mode": mode}
            assert os.waitpid(pid, 0)[1] == 0
            assert list(fixture.runs.iterdir()) == []
    finally:
        os.close(report_read)
        path.unlink(missing_ok=True)


@dataclass(frozen=True)
class _CleanupPolicy:
    fixture: _Fixture

    @property
    def protocol_version(self) -> int:
        return 1

    def resolve(self, data: bytes) -> helper.Launch:
        return replace(_PtyPolicy(self.fixture).resolve(data), protocol_version=1)

    def verify_tree(self, launch: helper.Launch) -> None:
        _PtyPolicy(self.fixture).verify_tree(launch)

    def render(self, launch: helper.Launch, paths: helper.RunPaths) -> helper.Invocation:
        return _PtyPolicy(self.fixture).render(launch, paths)


def _native_cleanup_client(path: Path, report: int, clock: SystemClock) -> None:
    helper._close_except({0, 1, 2, report})
    os.setgroups([])
    os.setgid(_CLIENT_UID)
    os.setuid(_CLIENT_UID)
    outcome: dict[str, object] = {"ok": False}
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(_FIXTURE_TIMEOUT)
            connection.connect(str(path))
            _, uid, _ = struct.unpack(
                "3i",
                connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")),
            )
            assert uid == 0
            data = b"synthetic PTY fixture only"
            connection.sendall(struct.pack("!I", len(data)) + data)
            handed = helper.receive_handoff(
                connection,
                kind="PTY",
                clock=clock,
                deadline=clock.monotonic_ns() + _FIXTURE_TIMEOUT * helper.RSS_INTERVAL_NS,
            )
            try:
                observed = bytearray()
                while b"\n" not in observed:
                    assert select.select([handed.descriptors[0]], [], [], _FIXTURE_TIMEOUT)[0]
                    observed.extend(os.read(handed.descriptors[0], 4096))
                first = json.loads(bytes(observed).splitlines()[0])
                assert first["uid"] == _CLI_UID
                assert first["pid"] == first["sid"]
                connection.sendall(b"C")
                with pytest.raises(helper.RemoteFailureError) as failed:
                    helper.receive_exit(
                        connection,
                        clock=clock,
                        deadline=clock.monotonic_ns() + _FIXTURE_TIMEOUT * helper.RSS_INTERVAL_NS,
                        protocol_version=1,
                    )
                assert failed.value.code is helper.FailureCode.CLEANUP_FAILED
                assert failed.value.cleanup == "FAILED"
                assert failed.value.wait_status == signal.SIGKILL
                with pytest.raises(ProcessLookupError):
                    os.kill(first["grandchild"], 0)
                outcome = {"ok": True, "grandchild": first["grandchild"]}
            finally:
                helper._close(handed.descriptors)
    except BaseException as error:  # noqa: BLE001 - isolated fixture reports only exception type.
        outcome = {"ok": False, "error_type": type(error).__name__}
    os.write(report, json.dumps(outcome).encode("ascii"))
    os.close(report)
    os._exit(0)


def _native_cleanup_main() -> None:
    fixture = _root_fixture()
    library = ctypes.CDLL(None, use_errno=True)
    assert library.prctl(36, 1, 0, 0, 0) == 0
    fixture.binary.write_text(_pty_script(cancel=True), encoding="utf-8", newline="\n")
    report_read, report_write = os.pipe2(os.O_CLOEXEC)
    client: int | None = None
    path = fixture.root / "cleanup.sock"
    removed: list[Path] = []

    def fail_removal(stage: Path) -> None:
        assert stage.parent == fixture.runs
        assert helper._orphans(_CLI_UID) == []
        removed.append(stage)
        raise OSError("synthetic stage removal failure")

    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(str(path))
            path.chmod(0o666)
            listener.listen(1)
            listener.settimeout(_FIXTURE_TIMEOUT)
            client = os.fork()
            if client == 0:
                os.close(report_read)
                _native_cleanup_client(path, report_write, fixture.clock)
            os.close(report_write)
            connection, _ = listener.accept()
            with pytest.MonkeyPatch.context() as patch:
                patch.setattr(shutil, "rmtree", fail_removal)
                with pytest.raises(OSError, match="synthetic stage removal failure"):
                    helper.serve_connection(
                        connection,
                        policy=_CleanupPolicy(fixture),
                        clock=fixture.clock,
                        run_root=fixture.runs,
                        request_timeout_ms=5000,
                    )
            observed = json.loads(_read_all(report_read))
            assert observed["ok"] is True
            _, client_status = os.waitpid(client, 0)
            client = None
            assert client_status == 0
            with pytest.raises(ChildProcessError):
                os.waitpid(observed["grandchild"], os.WNOHANG)
            assert len(removed) == 1
            assert helper._orphans(_CLI_UID) == []
            print(  # noqa: T201 - explicit supplemental native report.
                json.dumps(
                    {
                        "status": "ROOT_CLEANUP_FIXTURE_PASS",
                        "controls": [
                            "actual_UID1101_setsid_grandchild_KILL_reaped_before_stage_removal_fault",
                            "actual_v1_CLEANUP_FAILED_never_COMPLETE_after_removal_fault",
                        ],
                        "production_release_accepted": False,
                    }
                )
            )
    finally:
        if client is not None and client > 0:
            os.kill(client, signal.SIGKILL)
            os.waitpid(client, 0)
        if helper._orphans(_CLI_UID):
            helper._sweep_orphans(_CLI_UID, fixture.clock)
        os.close(report_read)
        assert library.prctl(36, 0, 0, 0, 0) == 0
        shutil.rmtree(fixture.root)


@dataclass(frozen=True)
class _LifecyclePolicy:
    fixture: _Fixture

    @property
    def protocol_version(self) -> int:
        return 1

    def resolve(self, data: bytes) -> helper.Launch:
        if data == b"held":
            raise helper.HeldError("synthetic held command")
        if data not in {b"claude_cli", b"agy_cli"}:
            raise helper.HelperError("synthetic malformed body")
        provider = data.decode("ascii")
        uid = helper._UIDS[provider]
        home = self.fixture.home if uid == _CLI_UID else self.fixture.root / "home/agy"
        return helper.Launch(
            provider,
            uid,
            self.fixture.binary,
            home,
            hashlib.sha256(self.fixture.binary.read_bytes()).hexdigest(),
            helper.SIGN_IN_TTL_MS,
            mode="LOGIN",
            protocol_version=1,
        )

    def verify_tree(self, launch: helper.Launch) -> None:
        _PtyPolicy(self.fixture).verify_tree(launch)

    def render(self, launch: helper.Launch, paths: helper.RunPaths) -> helper.Invocation:
        return _PtyPolicy(self.fixture).render(launch, paths)


def _lifecycle_daemon(fixture: _Fixture, endpoint: Path) -> None:
    signal.signal(signal.SIGTERM, helper._daemon_shutdown)
    lock = helper._daemon_lock(fixture.root)
    try:
        helper._accept_loop(endpoint, fixture.runs, lock, _LifecyclePolicy(fixture), fixture.clock)
    except SystemExit:
        os._exit(0)
    except BaseException:  # noqa: BLE001 - isolated synthetic daemon reports no raw diagnostics.
        os._exit(70)
    finally:
        os.close(lock)


def _lifecycle_client(endpoint: Path, mode: str, report: int, clock: SystemClock) -> None:
    helper._close_except({0, 1, 2, report})
    os.setgroups([])
    os.setgid(_CLIENT_UID)
    os.setuid(_CLIENT_UID)
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(_FIXTURE_TIMEOUT)
            connection.connect(str(endpoint))
            if mode == "disconnected":
                os.write(report, b'{"ok":true}')
            else:
                data = mode.encode("ascii")
                connection.sendall(struct.pack("!I", len(data)) + data)
                if mode in {"malformed", "held"}:
                    with pytest.raises(helper.RemoteRefusalError) as refused:
                        helper.receive_handoff(
                            connection,
                            kind="PTY",
                            clock=clock,
                            deadline=clock.monotonic_ns()
                            + _FIXTURE_TIMEOUT * helper.RSS_INTERVAL_NS,
                        )
                    assert refused.value.code is (
                        helper.RefusalCode.PROFILE_HELD
                        if mode == "held"
                        else helper.RefusalCode.FAILED
                    )
                    os.write(report, b'{"ok":true}')
                else:
                    _lifecycle_active(connection, report, clock)
                    os._exit(0)
        os.close(report)
        os._exit(0)
    except BaseException:  # noqa: BLE001 - isolated fixture signals failure without diagnostics.
        os._exit(70)


def _lifecycle_active(connection: socket.socket, report: int, clock: SystemClock) -> None:
    handed = helper.receive_handoff(
        connection,
        kind="PTY",
        clock=clock,
        deadline=clock.monotonic_ns() + _FIXTURE_TIMEOUT * helper.RSS_INTERVAL_NS,
    )
    try:
        raw = bytearray()
        while b"\n" not in raw:
            assert select.select([handed.descriptors[0]], [], [], _FIXTURE_TIMEOUT)[0]
            raw.extend(os.read(handed.descriptors[0], 4096))
        data = json.loads(bytes(raw).splitlines()[0])
        os.write(report, json.dumps(data).encode("ascii"))
        os.close(report)
        # SIGKILL of the exact owner closes the stream; EOF is a transport failure,
        # never a successful helper completion. Keep this client/PTY alive until then.
        with pytest.raises(helper.HelperError):
            helper.receive_exit(
                connection,
                clock=clock,
                deadline=clock.monotonic_ns() + 2 * _FIXTURE_TIMEOUT * helper.RSS_INTERVAL_NS,
                protocol_version=1,
            )
    finally:
        helper._close(handed.descriptors)


def _lifecycle_start_client(
    endpoint: Path, mode: str, clock: SystemClock
) -> tuple[int, dict[str, Any]]:
    read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
    pid = os.fork()
    if pid == 0:
        os.close(read_fd)
        _lifecycle_client(endpoint, mode, write_fd, clock)
    os.close(write_fd)
    try:
        return pid, json.loads(_read_all(read_fd))
    finally:
        os.close(read_fd)


def _wait_fixture_absent(pid: int, fixture: _Fixture) -> None:
    deadline = fixture.clock.monotonic_ns() + _FIXTURE_TIMEOUT * helper.RSS_INTERVAL_NS
    while helper._proc_identity(pid) is not None and fixture.clock.monotonic_ns() < deadline:
        select.select([], [], [], 0.05)
    assert helper._proc_identity(pid) is None


def _lifecycle_prelaunch_refusals(
    fixture: _Fixture,
    endpoint: Path,
    daemon: int,
    owned: set[int],
    active: tuple[dict[str, Any], ...] = (),
) -> None:
    for mode in ("malformed", "disconnected", "held"):
        pid, result = _lifecycle_start_client(endpoint, mode, fixture.clock)
        owned.add(pid)
        status = _reap_bounded(pid, fixture)
        owned.remove(pid)
        assert result == {"ok": True}
        assert status == 0
        children = Path("/proc") / str(daemon) / "task" / str(daemon) / "children"
        deadline = fixture.clock.monotonic_ns() + _FIXTURE_TIMEOUT * helper.RSS_INTERVAL_NS
        while (
            len(children.read_bytes().split()) > len(active)
            and fixture.clock.monotonic_ns() < deadline
        ):
            select.select([], [], [], 0.05)
        assert len(children.read_bytes().split()) == len(active)
        for item in active:
            identity = helper._proc_identity(item["grandchild"])
            assert identity is not None
            assert identity[0] == item["uid"]


def _lifecycle_prepare_and_worker_control(
    fixture: _Fixture, endpoint: Path, daemon: int, owned: set[int]
) -> tuple[int, dict[str, Any]]:
    deadline = fixture.clock.monotonic_ns() + _FIXTURE_TIMEOUT * helper.RSS_INTERVAL_NS
    while not endpoint.exists() and fixture.clock.monotonic_ns() < deadline:
        select.select([], [], [], 0.05)
    assert endpoint.exists()
    _lifecycle_prelaunch_refusals(fixture, endpoint, daemon, owned)
    first_pid, first = _lifecycle_start_client(endpoint, "claude_cli", fixture.clock)
    owned.add(first_pid)
    second_pid, second = _lifecycle_start_client(endpoint, "agy_cli", fixture.clock)
    owned.add(second_pid)
    assert first["uid"] == 1101
    assert second["uid"] == 1102
    _lifecycle_prelaunch_refusals(fixture, endpoint, daemon, owned, (first, second))
    os.kill(first["worker"], signal.SIGKILL)
    _wait_fixture_absent(first["grandchild"], fixture)
    identity = helper._proc_identity(second["grandchild"])
    assert identity is not None
    assert identity[0] == 1102
    status = _reap_bounded(first_pid, fixture)
    owned.remove(first_pid)
    assert status == 0
    return second_pid, second


def _native_lifecycle_main() -> None:
    fixture = _root_fixture()
    library = ctypes.CDLL(None, use_errno=True)
    assert library.prctl(36, 1, 0, 0, 0) == 0
    other_home = fixture.root / "home/agy"
    other_home.mkdir(mode=0o700)
    os.chown(other_home, 1102, 1102)
    script = _pty_script(cancel=True).replace(
        "'uid':os.getuid()", "'worker':os.getppid(),'uid':os.getuid()", 1
    )
    fixture.binary.write_text(script, encoding="utf-8", newline="\n")
    endpoint = fixture.root / "lifecycle.sock"
    owned: set[int] = set()
    daemon = os.fork()
    if daemon == 0:
        _lifecycle_daemon(fixture, endpoint)
        os._exit(70)
    owned.add(daemon)
    try:
        second_pid, second = _lifecycle_prepare_and_worker_control(fixture, endpoint, daemon, owned)
        os.kill(daemon, signal.SIGKILL)
        status = _reap_bounded(daemon, fixture)
        owned.remove(daemon)
        assert os.waitstatus_to_exitcode(status) == -signal.SIGKILL
        assert (
            os.waitstatus_to_exitcode(_reap_bounded(second["worker"], fixture)) == -signal.SIGKILL
        )
        assert os.waitstatus_to_exitcode(_reap_bounded(second["pid"], fixture)) == -signal.SIGKILL
        identity = helper._proc_identity(second["grandchild"])
        assert identity is not None
        assert identity[0] == 1102
        lock = helper._daemon_lock(fixture.root)
        try:
            helper._daemon_startup(fixture.clock)
            assert helper._proc_identity(second["grandchild"]) is None
        finally:
            os.close(lock)
        status = _reap_bounded(second_pid, fixture)
        owned.remove(second_pid)
        assert status == 0
        print(  # noqa: T201 - explicit supplemental native report.
            json.dumps(
                {
                    "status": "ROOT_LIFECYCLE_FIXTURE_PASS",
                    "controls": [
                        "actual_prelaunch_malformed_disconnect_held_then_successful_connection",
                        "actual_failed_worker_UID1101_cleaned_other_active_UID1102_untouched",
                        "actual_killed_daemon_restart_lock_startup_sweeps_escaped_UID1102_without_next_model_call",
                    ],
                    "production_release_accepted": False,
                }
            )
        )
    finally:
        for pid in owned:
            os.kill(pid, signal.SIGKILL)
            _reap_bounded(pid, fixture)
        helper._sweep_all_cli(fixture.clock)
        assert library.prctl(36, 0, 0, 0, 0) == 0
        shutil.rmtree(fixture.root)


def _native_protocol_main() -> None:
    fixture = _root_fixture()
    try:
        fixture.binary.write_text(
            _fake_cli_text() + "raise SystemExit(7)\n", encoding="utf-8", newline="\n"
        )
        _native_protocol_case(fixture, "call")
        private = fixture.home / ".claude"
        private.mkdir(mode=0o700)
        os.chown(private, _CLI_UID, _CLI_UID)
        _native_protocol_case(fixture, "missing")
        auth = private / ".credentials.json"
        auth.write_bytes(b"synthetic account metadata marker")
        os.chown(auth, _CLI_UID, _CLI_UID)
        auth.chmod(0o644)
        _native_protocol_case(fixture, "metadata")
        _native_protocol_case(fixture, "held")
        _native_protocol_case(fixture, "failed")
        print(  # noqa: T201 - explicit supplemental native report.
            json.dumps(
                {
                    "status": "ROOT_PROTOCOL_FIXTURE_PASS",
                    "controls": [
                        "actual1120_CALL1101_v1_three_pipes_raw_exit7_after_cleanup",
                        "actual_missing_auth_NOT_SIGNED_IN",
                        "actual_bad_auth_mode_ACCOUNT_METADATA_REFUSED",
                        "actual_unknown_pin_PROFILE_HELD",
                        "actual_root_staging_failure_FAILED",
                    ],
                    "production_release_accepted": False,
                }
            )
        )
    finally:
        shutil.rmtree(fixture.root)


# B6 composed lower-chain fixture: consumed ONLY by the existing owned role.
@dataclass(frozen=True, slots=True)
class CorpusCase:
    """One declared ordinary call; no arbitrary execution or mutable request knobs."""

    scenario: str
    request: BrainCallRequest
    context: CallContext
    call: BoundCall
    profiles: ProfileTable
    binding: AccountBinding
    rendered: RenderedPrompt
    observation: Path
    tree: Path
    expected: Fixture
    invocation: BrainInvocationV1 | None = None
    public_canaries: dict[str, str] = field(default_factory=dict)
    probe_target: tuple[int, int] | None = None
    log_fd: int | None = None


@dataclass(frozen=True, slots=True)
class AdmissionCase:
    request: BrainCallRequest
    profiles: ProfileTable
    home: Path
    expected: Fixture
    public_canaries: dict[str, str] = field(default_factory=dict)
    probe_target: tuple[int, int] | None = None
    log_fd: int | None = None


def _b6_stage_profile(
    scenario: str,
    profiles: ProfileTable,
    observation: Path,
    *,
    public_canaries: dict[str, str] | None = None,
) -> tuple[ProfileTable, Path]:
    base = profiles.listed_peer(1131)
    tree = Path("/data/bin/claude_cli") / base.version
    binary_dir = tree / "bin"
    assert binary_dir.is_dir()
    if scenario == "S16":
        # The finite Root loop has already staged S01. Reuse its genuine bytes;
        # local model rejection never stages a second fake or launches anything.
        launcher = binary_dir / "fake-claude_cli-s01"
        assert launcher.is_file()
    elif scenario == "S22":
        launcher = binary_dir / "fake-claude_cli-s22-exec-failure"
        with launcher.open("xb") as stream:
            stream.write(b"B6 synthetic invalid executable image\n")
    else:
        fixture_scenario = "S01" if scenario in process_controls.CONTROL_IDS else scenario
        chosen = behaviour_of(ProviderId.CLAUDE_CLI, fixture_scenario)
        if scenario in process_controls.CONTROL_IDS:
            binary_dir = binary_dir / scenario.lower()
            binary_dir.mkdir(mode=0o755)
        if scenario == process_controls.GRANDCHILD:
            chosen["grandchild_setsid"] = True
        elif scenario == process_controls.STDERR:
            chosen["stderr_flood_bytes"] = process_controls.FLOOD_BYTES
        if scenario == "S20":
            chosen.update(ignore_sigterm=True, rss_allocate_bytes=RSS_ALLOCATION_BYTES)
        elif scenario == "S21":
            chosen["hold_on_stdout_close"] = True
        launcher = write_fake(
            binary_dir,
            ProviderId.CLAUDE_CLI,
            fixture_scenario,
            observe=observation,
            behaviour=chosen,
            public_canaries=public_canaries,
            ready_path=CORE_CANCEL_NOTICE if scenario == "S19" else None,
        )
        launcher.with_name(launcher.name + ".json").chmod(0o444)
    launcher.chmod(0o555)
    pin = image_policy.tree_sha256(tree)
    profile = replace(base, binary=str(launcher), tree_sha256=pin)
    table = replace(
        profiles,
        profiles=tuple(
            profile if row.provider == base.provider else row for row in profiles.profiles
        ),
    )
    table.__post_init__()
    return table, tree


def prepare_case(
    scenario: str,
    request: BrainCallRequest,
    profiles: ProfileTable,
    home: Path,
    observation: Path,
    *,
    charter: bytes,
    public_canaries: dict[str, str] | None = None,
) -> CorpusCase:
    """Root stages only the original fake in its ALREADY owned fixed test namespace.

    The role owner supplies a native request with a fresh real-clock deadline and
    synthetic account metadata. No default deadline or all-zero authority hash is
    manufactured here. Its source archive must contain the original driver/corpus.
    """
    assert os.getresuid() == (0, 0, 0)
    assert scenario in (
        *REGULAR_CALL_SCENARIOS,
        *PROCESS_SPECIAL_SCENARIOS,
        *process_controls.CONTROL_IDS,
    )
    fixture_scenario = "S01" if scenario in process_controls.CONTROL_IDS else scenario
    expected = (
        regular_fixture(fixture_scenario)
        if scenario in (*REGULAR_CALL_SCENARIOS, *process_controls.CONTROL_IDS)
        else process_fixture(scenario)
    )
    account = request.account_id
    expected_home = Path("/home/ai/claude/accounts") / account / "home"
    assert home == expected_home
    assert home.is_dir()
    assert home.lstat().st_uid == 1101
    assert home.lstat().st_mode & 0o777 == 0o700
    assert not observation.exists()
    assert observation.parent.is_dir()
    assert observation.parent.lstat().st_uid == 1101
    table, tree = _b6_stage_profile(
        scenario, profiles, observation, public_canaries=public_canaries
    )
    profile = table.for_peer(1131)
    assert profile.outer_timeout_ms is not None
    assert request.deadline_utc_ns > SystemClock().now_utc_ns()
    context = CallContext(
        ProviderId.CLAUDE_CLI,
        profile.runner_uid,
        "cal_" + "1" * 26,
        None,
        RunKind.FORECASTER,
        request,
        schema_json='{"type":"object"}',
    )
    invocation = cancel_invocation(request, SystemClock()) if scenario == "S19" else None
    if invocation is not None:
        context = context_of(invocation)
    call = bind_call(
        decode_call(encode_call_payload(context, request)), peer_uid=1131, profiles=table
    )
    rendered = render_prompt(call, charter.decode("utf-8"))
    payload_hash = hashlib.sha256(encode_call(call.request)).hexdigest()
    # This is the hash of exact synthetic fixture DATA, not a Core journal claim.
    context_hash = hashlib.sha256(
        b"B6-composed-synthetic-account-context-v1\0" + payload_hash.encode("ascii")
    ).hexdigest()
    binding = AccountBinding(
        account,
        profile.provider,
        profile.cli_uid,
        str(home),
        f"calls/{call.request.call_id}.{payload_hash}.json",
        context_hash,
    )
    # Reuse the actual external-wire validator before workers are started.
    _request(call, rendered, binding)
    return CorpusCase(
        scenario,
        request,
        context,
        call,
        table,
        binding,
        rendered,
        observation,
        tree,
        expected,
        invocation,
        public_canaries={} if public_canaries is None else dict(public_canaries),
    )


class FixtureAccounts:
    """Explicit test DATA boundary; it is never installed as the production Core reader."""

    def __init__(self, case: CorpusCase) -> None:
        self.case = case

    async def bind(self, _profile: LaunchProfile, _account_id: str) -> AccountBinding:
        raise AssertionError("this case must never sign in or select an account")

    async def for_call(self, call: BoundCall) -> AccountBinding:
        assert call == self.case.call
        return self.case.binding

    async def revalidate(
        self, binding: AccountBinding, profile: LaunchProfile, *, call: BoundCall | None = None
    ) -> AccountBinding:
        assert call == self.case.call
        assert profile == self.case.call.profile
        assert binding == self.case.binding
        return binding


class FixtureCharter:
    def __init__(self, case: CorpusCase) -> None:
        self.case = case

    async def charter_core(self) -> bytes:
        return self.case.rendered.charter_core


class NoAttestation:
    """A FORECASTER cell must never manufacture a successful SafeBox ACK."""

    async def submit(self, _frame: wire.AttestFrame) -> bool:
        raise AssertionError("non-attested case reached the attestation receiver")


class _B6AttestServer(AttestServer):
    """Own the actual original handlers until their real cleanup/slot release ends."""

    def __init__(  # noqa: PLR0913 -- Original owners plus one bounded observation port.
        self,
        profiles: ProfileTable,
        slots: SlotPool,
        *,
        execution: ExecutionPort,
        attestation: AttestationPort,
        frame_timeout_ms: int,
        status: HelperStatusExecution | None = None,
        signin: SignInRelay | None = None,
        process_observation: dict[str, object] | None = None,
    ) -> None:
        super().__init__(
            profiles,
            slots,
            execution=execution,
            attestation=attestation,
            frame_timeout_ms=frame_timeout_ms,
            status=status,
            signin=signin,
        )
        self.connections: set[asyncio.Task[None]] = set()
        self.admission_codes: list[str] = []
        self.process_observation = process_observation

    async def _reply(self, call: BoundCall) -> tuple[bytes, int | None]:
        reply = await super()._reply(call)
        try:
            if self.process_observation is not None:
                payload, descriptor = reply
                assert descriptor is not None
                self.process_observation["call_output"] = process_controls.reply_observation(
                    payload, descriptor
                )
        except BaseException as primary:
            # Until the original caller receives the tuple, this producer owns the FD.
            descriptor = reply[1]
            if descriptor is not None:
                try:
                    os.close(descriptor)
                except OSError as cleanup:
                    raise primary from cleanup
            raise
        return reply

    async def _refuse_admission(
        self, writer: asyncio.StreamWriter, profile: LaunchProfile, code: PreSpawnCode
    ) -> None:
        await super()._refuse_admission(writer, profile, code)
        self.admission_codes.append(code.value)
        assert len(self.admission_codes) <= 1

    async def handle_connection(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        current = asyncio.current_task()
        assert current is not None
        self.connections.add(current)
        try:
            await super().handle_connection(reader, writer)
        finally:
            self.connections.discard(current)


async def attestd_worker(
    case: CorpusCase | StatusCase | signin_controls.SignInCase,
    listener: socket.socket,
    *,
    ready: asyncio.Event,
    finished: asyncio.Event,
    observation: dict[str, object],
) -> None:
    """Keep the closed TTL conversion scoped across setup, completion and all cleanup paths."""
    with signin_controls.signin_timing(case):
        await _attestd_worker_scoped(
            case, listener, ready=ready, finished=finished, observation=observation
        )


async def _attestd_worker_scoped(
    case: CorpusCase | StatusCase | signin_controls.SignInCase,
    listener: socket.socket,
    *,
    ready: asyncio.Event,
    finished: asyncio.Event,
    observation: dict[str, object],
) -> None:
    """Original UID1120 worker; real peer, pool, drain, sealed output and helper client.

    The original role owns worker launch/stop and both Events. No start_call,
    receive-descriptor, drainer, classifier, clock or peer check is replaced.
    """
    assert os.getresuid() == (1120, 1120, 1120)
    assert listener.getsockname() == str(LISTEN_PATH)
    listener.settimeout(0.0)
    await relisten(listener, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    clock = SafeBoxClock()
    helper = HelperClient(
        clock,
        frame_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        cleanup_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    slots = SlotPool(case.profiles)
    signin_port = None
    if isinstance(case, signin_controls.SignInCase):
        relay, signin_port = signin_controls.signin_backend(case, helper, slots)
        server = _B6AttestServer(
            case.profiles,
            slots,
            execution=NoLegacyStatusCall(),
            attestation=NoStatusAttestation(),
            frame_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            signin=relay,
        )
    elif isinstance(case, StatusCase):
        server = _B6AttestServer(
            case.profiles,
            slots,
            execution=NoLegacyStatusCall(),
            attestation=NoStatusAttestation(),
            frame_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            status=status_backend(case, slots, helper, clock),
        )
    else:
        execution = HelperExecution(
            case.profiles,
            helper,
            clock,
            charter=FixtureCharter(case),
            accounts=FixtureAccounts(case),
        )
        server = _B6AttestServer(
            case.profiles,
            slots,
            execution=execution,
            attestation=NoAttestation(),
            process_observation=observation if case.scenario == process_controls.STDERR else None,
            frame_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
    endpoint = await server.start(listener)
    listener.listen(16)
    try:
        ready.set()
        completion_ms = FUNCTIONAL_JOURNAL_WAIT_MS
        if (
            isinstance(case, signin_controls.SignInCase)
            and case.scenario == signin_controls.SIGNIN_TTL_SCENARIO
        ):
            profile = case.profiles.for_peer(1131)
            assert profile.login is not None
            # One subject plus four unchanged functional phases: startup/receive/close/finish.
            completion_ms += signin_controls.signin_ttl_ms(case) + 3 * FUNCTIONAL_JOURNAL_WAIT_MS
        async with asyncio.timeout(completion_ms / 1000):
            await finished.wait()
            endpoint.close()
            await endpoint.wait_closed()
            if server.connections:
                await asyncio.gather(*tuple(server.connections))
        # Owner signals only AFTER the runner exchange and helper receipt finish.
        assert slots.snapshot().total == 0
        if signin_port is not None:
            assert isinstance(case, signin_controls.SignInCase)
            expected_codes = (
                ["SLOT_BUSY"] if case.scenario in {"SIGNIN_SUCCESS", "SIGNIN_DEVICE"} else []
            )
            assert server.admission_codes == expected_codes
            observation.update(signin_port.summary())
            observation["actual_admission_codes"] = server.admission_codes
    finally:
        endpoint.close()
        await endpoint.wait_closed()
        helper.close_identity()


async def runner_worker(
    case: CorpusCase, *, clock_reads: dict[str, int], ready: tuple[int, int, int] | None = None
) -> BrainCallResult | AdmissionRefusal:
    """Original UID1131 BrainRunner with its real one-use authenticated client."""
    assert os.getresuid() == (1131, 1131, 1131)
    spec = replace(CLAUDE_SPEC, tree_sha256=case.call.profile.tree_sha256)
    clock = SystemClock()
    client = AttestCallClient(
        case.context,
        clock,
        endpoint=LISTEN_PATH,
        frame_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        cancel_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    runner = BrainRunner(
        RunnerScope(spec, case.request.account_id, Path(case.binding.home)),
        clock,
        _WorkPort(client),
    )
    await security.guarded_ready(ready)
    clock_reads["deadline_utc_ns"] = case.request.deadline_utc_ns
    clock_reads["before_run_utc_ns"] = clock.now_utc_ns()
    result = await runner.run(case.request, run_dir=Path("/run/brain/composed-b6"))
    clock_reads["after_run_utc_ns"] = clock.now_utc_ns()
    if case.scenario == process_controls.STDERR:
        expected_stop = process_fixture("S21")
        assert isinstance(result, BrainCallResult)
        assert result.reason == expected_stop.expect_reason
        assert result.detail_code == expected_stop.expect_detail
        assert result.output_json is None
        assert result.output_sha256 is None
        assert result.stderr_sha256 == process_controls.STDERR_SHA256
        assert (
            clock_reads["before_run_utc_ns"]
            <= result.started_utc_ns
            <= result.received_utc_ns
            <= clock_reads["after_run_utc_ns"]
            <= case.request.deadline_utc_ns
        )
    elif case.scenario in (*REGULAR_CALL_SCENARIOS, process_controls.GRANDCHILD):
        assert_regular_result(case.expected, result, clock_reads)
    else:
        assert_process_result(case.expected, result, clock_reads)
    assert not runner._in_flight
    return result


@dataclass(frozen=True, slots=True)
class CorpusPolicy:
    """Original IMAGE synthetic-kernel fixture policy, never SF1 or vendor approval.

    This reuses the existing root-fixture policy seam. The only accepted request
    is the actual helper-client encoding of this exact non-attested corpus call.
    """

    case: CorpusCase
    clock: SystemClock
    protocol_version: int = 1

    def resolve(self, data: bytes) -> helper.Launch:
        case = self.case
        assert data == _request(case.call, case.rendered, case.binding)
        profile = case.call.profile
        remaining_ms = (case.request.deadline_utc_ns - self.clock.now_utc_ns()) // 1_000_000
        timeout_ms = profile.timeout_budget_ms(
            category=case.call.request.kind.value, remaining_ms=remaining_ms
        )
        return helper.Launch(
            profile.provider,
            profile.cli_uid,
            Path(profile.binary),
            Path(case.binding.home),
            profile.tree_sha256,
            timeout_ms,
            kind=case.call.request.kind.value,
            model=case.call.request.model,
            system=case.rendered.system,
            prompt=case.rendered.prompt,
            schema=case.rendered.schema or b"",
            protocol_version=1,
        )

    def verify_tree(self, launch: helper.Launch) -> None:
        assert image_policy.tree_sha256(self.case.tree) == launch.tree_sha256

    def render(self, launch: helper.Launch, paths: helper.RunPaths) -> helper.Invocation:
        assert launch.timeout_ms is not None
        arguments = render_argv(
            CLAUDE_SPEC,
            {
                "schema_json": launch.schema.decode("ascii"),
                "model": launch.model,
                "system_file": str(paths.inputs / "system.txt"),
            },
        )
        environment = render_env(
            CLAUDE_SPEC,
            {
                "home": str(launch.home),
                "tmp": str(paths.temporary),
                "api_timeout_ms": str(max(1, launch.timeout_ms - 2000)),
            },
        )
        return helper.Invocation(
            arguments, environment, launch.system, launch.prompt, launch.schema
        )


def helper_connection(
    case: CorpusCase, connection: socket.socket, *, fixture: _Fixture
) -> helper.Exit | helper.SpawnFailedError:
    """One connection on the original role-owned helper listener; no new Root entry."""
    assert os.getresuid() == (0, 0, 0)
    assert connection.getsockname() == str(HELPER_SOCKET)
    assert helper.RSS_CAP_BYTES == 1_610_612_736
    failure: helper.SpawnFailedError | None = None
    result: object = None
    try:
        result = helper.serve_connection(
            connection,
            policy=CorpusPolicy(case, fixture.clock),
            clock=fixture.clock,
            run_root=fixture.runs,
            request_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
    except helper.SpawnFailedError as error:
        failure = error
    if failure is not None:
        assert case.scenario == "S22"
        assert failure.child.wait_status is not None
        assert os.waitstatus_to_exitcode(failure.child.wait_status) != 0
        assert not any(fixture.runs.iterdir())
        assert not case.observation.exists()
        return failure
    assert isinstance(result, helper.Exit)
    assert result.cleanup == "COMPLETE"
    assert result.protocol_version == 1
    expected = case.expected
    reasons = {
        "S18": {"TIMEOUT"},
        "S19": {"CANCELLED"},
        "S20": {"RSS_LIMIT"},
        "S21": {"CANCELLED"},
        process_controls.STDERR: {"CANCELLED", "EXITED"},
    }.get(case.scenario, {"EXITED", "CANCELLED"} if case.scenario == "S09" else {"EXITED"})
    assert result.reason in reasons
    if case.scenario == "S20":
        assert result.peak_rss_bytes > helper.RSS_CAP_BYTES
    if case.scenario in REGULAR_CALL_SCENARIOS and case.scenario != "S09":
        ended = os.waitstatus_to_exitcode(result.wait_status)
        assert ended == (expected.exit_code if expected.signal is None else -expected.signal)
    assert not any(fixture.runs.iterdir())
    seen = read_observation(case.observation)
    assert seen["scenario"] == (
        "S01" if case.scenario in process_controls.CONTROL_IDS else case.scenario
    )
    assert seen["fds"] == [0, 1, 2]
    assert seen["cwd_empty"] is True
    assert seen["stdin_sha256"] == hashlib.sha256(case.rendered.prompt).hexdigest()
    arguments = seen["argv"]
    assert isinstance(arguments, list)
    assert arguments[arguments.index("--tools") + 1] == ""
    assert arguments[arguments.index("--disallowedTools") + 1] == "mcp__*"
    assert "--bare" not in arguments
    assert seen["pid"] == seen["pgid"] == seen["sid"]
    assert seen["env_names"] == sorted(
        dict(
            render_env(
                CLAUDE_SPEC,
                {
                    "home": case.binding.home,
                    "tmp": "unused-name-only",
                    "api_timeout_ms": "unused-name-only",
                },
            )
        )
    )
    return result


@dataclass(frozen=True, slots=True)
class CorpusStatusPolicy:
    case: StatusCase
    clock: SystemClock
    tree: Path
    protocol_version: int = 1

    def resolve(self, data: bytes) -> helper.Launch:
        profile = self.case.profiles.for_peer(1131)
        timeout = status_helper_budget(self.case, data, self.clock)
        return helper.Launch(
            profile.provider,
            profile.cli_uid,
            Path(profile.binary),
            self.case.home,
            profile.tree_sha256,
            timeout,
            kind="STATUS",
            protocol_version=1,
        )

    def verify_tree(self, launch: helper.Launch) -> None:
        assert image_policy.tree_sha256(self.tree) == launch.tree_sha256

    def render(self, launch: helper.Launch, paths: helper.RunPaths) -> helper.Invocation:
        profile = self.case.profiles.for_peer(1131)
        command = profile.frozen_command("STATUS")
        return helper.Invocation(
            command,
            render_env(
                CLAUDE_SPEC,
                {
                    "home": str(launch.home),
                    "tmp": str(paths.temporary),
                    "api_timeout_ms": str(launch.timeout_ms),
                },
            ),
            b"",
            b"",
            b"",
        )

    def status_timeout(self, launch: helper.Launch) -> int:
        assert launch.timeout_ms is not None
        return status_remaining_budget(self.case, self.clock, launch.timeout_ms)

    def status_fence(self, _launch: helper.Launch) -> None:
        status_current(self.case, self.clock)


def _b6_status_connection(
    case: StatusCase, connection: socket.socket, fixture: _Fixture, tree: Path, observe: Path
) -> helper.Exit:
    result = helper.serve_connection(
        connection,
        policy=CorpusStatusPolicy(case, fixture.clock, tree),
        clock=fixture.clock,
        run_root=fixture.runs,
        request_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert isinstance(result, helper.Exit)
    assert result.reason == "EXITED"
    assert result.cleanup == "COMPLETE"
    assert result.protocol_version == 1
    assert os.waitstatus_to_exitcode(result.wait_status) == case.expected.exit_code
    assert not any(fixture.runs.iterdir())
    seen = read_observation(observe)
    assert seen["fds"] == [0, 1, 2]
    assert seen["cwd_empty"] is True
    assert seen["argv"] == list(case.profiles.for_peer(1131).frozen_command("STATUS"))
    assert seen["stdin_sha256"] == hashlib.sha256(b"").hexdigest()
    assert seen["pid"] == seen["pgid"] == seen["sid"]
    return result


async def _b6_read_one(descriptor: int) -> bytes:
    loop = asyncio.get_running_loop()
    future: asyncio.Future[bytes] = loop.create_future()

    def available() -> None:
        if not future.done():
            future.set_result(os.read(descriptor, 1))

    loop.add_reader(descriptor, available)
    try:
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            return await future
    finally:
        loop.remove_reader(descriptor)


_B6_FAILURE_PREFIX = b"B6-WORKER-FAILURE "


def _b6_failure_label(value: str, limit: int) -> str:
    allowed = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-<>"
    return value if 0 < len(value) <= limit and all(c in allowed for c in value) else "<unknown>"


def _b6_write_worker_failure(fd: int, role: str, failure: BaseException) -> None:
    """Best-effort metadata to an already owned private log, never exception text."""
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600:
            return
        frames: list[dict[str, object]] = []
        tb = failure.__traceback__
        visited = 0
        while tb is not None and visited < 16:
            code = tb.tb_frame.f_code
            basename = code.co_filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
            frames.append(
                {
                    "file": _b6_failure_label(basename, 96),
                    "function": _b6_failure_label(code.co_name, 96),
                    "line": tb.tb_lineno,
                }
            )
            tb = tb.tb_next
            visited += 1
        number = failure.errno if isinstance(failure, OSError) else None
        data = {
            "role": role
            if role in {"attestd", "runner", "core-cancel", "proc-attacker"}
            else "unknown",
            "exception": _b6_failure_label(type(failure).__name__, 64),
            "errno": number if type(number) is int and -4095 <= number <= 4095 else None,
            "frames": frames[-4:],
            "truncated": tb is not None,
        }
        payload = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("ascii")
        if len(payload) > 2048:
            return
        packet = b"\n" + _B6_FAILURE_PREFIX + payload + b"\n"
        offset = 0
        while offset < len(packet):
            count = os.write(fd, packet[offset:])
            if count <= 0:
                return
            offset += count
    except BaseException:  # noqa: BLE001 -- Diagnostic failure must not replace the actual worker error.
        return


def _b6_failure_metadata_valid(value: object, role: str) -> bool:  # noqa: PLR0911 -- Closed metadata schema refuses each invalid shape immediately.
    if not isinstance(value, dict) or set(value) != {
        "role",
        "exception",
        "errno",
        "frames",
        "truncated",
    }:
        return False
    if value["role"] != role or type(value["truncated"]) is not bool:
        return False
    label = value["exception"]
    if not isinstance(label, str) or _b6_failure_label(label, 64) != label:
        return False
    number = value["errno"]
    if number is not None and (type(number) is not int or not -4095 <= number <= 4095):
        return False
    frames = value["frames"]
    if not isinstance(frames, list) or not 1 <= len(frames) <= 4:
        return False
    for frame in frames:
        if not isinstance(frame, dict) or set(frame) != {"file", "function", "line"}:
            return False
        for name in ("file", "function"):
            part = frame[name]
            if not isinstance(part, str) or _b6_failure_label(part, 96) != part:
                return False
        if type(frame["line"]) is not int or not 0 < frame["line"] <= 2**31 - 1:
            return False
    return True


def _b6_emit_worker_failures(fd: int, role: str, wait_status: int | None) -> None:
    """After actual reap, print only bounded validated metadata, never raw logs."""
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600:
            return
        size = min(info.st_size, 8192)
        tail = os.pread(fd, size, info.st_size - size)
        records: list[object] = []
        for line in tail.splitlines():
            if not line.startswith(_B6_FAILURE_PREFIX):
                continue
            payload = line[len(_B6_FAILURE_PREFIX) :]
            if len(payload) > 2048:
                continue
            try:
                value: object = json.loads(payload)
            except (ValueError, RecursionError):
                continue
            if not _b6_failure_metadata_valid(value, role):
                continue
            # Canonical readback rejects duplicate fields and non-native JSON spellings.
            if json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii") != payload:
                continue
            records.append(value)
        bounded = {"role": role, "wait_status": wait_status, "errors": records[-4:]}
        print(  # noqa: T201 -- Only closed bounded metadata reaches the original Root log.
            "B6-WORKER-DIAGNOSTIC " + json.dumps(bounded, sort_keys=True, separators=(",", ":")),
            flush=True,
        )
    except (OSError, ValueError, TypeError, RecursionError):
        return


def _b6_worker(  # noqa: C901, PLR0912, PLR0915 -- Fixed original native worker/handshake/result/audit lifetime.
    role: str,
    case: CorpusCase | StatusCase | AdmissionCase | signin_controls.SignInCase,
    listener: socket.socket,
    report: int,
    proceed: int,
    finish: int,
    parent: int,
) -> None:
    assert role in {"attestd", "runner", "core-cancel", "proc-attacker"}
    custody = sys.modules["_governed_installed_role_control"]
    retained = {0, 1, 2, report, proceed}
    if role in {"attestd", "core-cancel"}:
        retained.add(listener.fileno())
    if role == "attestd":
        retained.add(finish)
    assert case.log_fd is not None
    os.dup2(case.log_fd, 1)
    os.dup2(case.log_fd, 2)
    helper._close_except(retained)
    custody._b6_worker_drop("runner" if role == "proc-attacker" else role, parent)
    os.chdir("/")
    guard_process()
    guarded_ns = SystemClock().monotonic_ns()
    assert _fd_set() == retained
    if role != "runner":
        packet = b"R" + guarded_ns.to_bytes(8, "big")
        assert os.write(report, packet) == len(packet)
        assert os.read(proceed, 1) == b"G"
        os.close(proceed)

    attester_observation: dict[str, object] = {}

    async def serve() -> None:
        assert not isinstance(case, AdmissionCase)
        ready, finished = asyncio.Event(), asyncio.Event()
        task = asyncio.create_task(
            attestd_worker(
                case, listener, ready=ready, finished=finished, observation=attester_observation
            )
        )
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await ready.wait()
            assert os.write(report, b"L") == 1
            assert await _b6_read_one(finish) == b"F"
            finished.set()
            await task
        finally:
            if not task.done():
                task.cancel()
            completed = await asyncio.gather(task, return_exceptions=True)
            for failure in completed:
                if isinstance(failure, BaseException) and not isinstance(
                    failure, asyncio.CancelledError
                ):
                    _b6_write_worker_failure(2, role, failure)
            os.close(finish)

    scenario = _b6_scenario(case)
    audit = None
    if role in {"attestd", "runner"}:
        audit = credential_audit.CredentialAudit(
            "attestd" if role == "attestd" else "runner",
            _b6_operation(case),
            Path("/run/brain/audit-public") / scenario / role,
            case.profiles,
            SystemClock(),
        )
    try:
        with security.worker_debug(), audit if audit is not None else contextlib.nullcontext():
            if role == "attestd":
                draining = (
                    process_controls.DrainObservation()
                    if isinstance(case, CorpusCase) and case.scenario == process_controls.STDERR
                    else None
                )
                with draining if draining is not None else contextlib.nullcontext():
                    asyncio.run(serve())
                if draining is not None:
                    attester_observation["drain"] = draining.report()
                result: dict[str, object] = {"retired": True, **attester_observation}
            elif role == "proc-attacker":
                assert os.getresuid() == (1131, 1131, 1131)
                assert case.probe_target is not None
                result = security.proc_open_attempts(case.probe_target[0])
            elif role == "core-cancel":
                assert isinstance(case, CorpusCase)
                assert case.invocation is not None
                result = asyncio.run(
                    core_cancel_peer(
                        case.invocation,
                        cancel_hello(case.call.profile),
                        listener,
                        report,
                        public_canaries=case.public_canaries,
                    )
                )
            else:
                clock_reads: dict[str, int] = {}
                ready_pipe = (report, proceed, guarded_ns)
                value: BrainCallResult | AdmissionRefusal
                if isinstance(case, AdmissionCase):
                    execution_observation: dict[str, bool] = {}
                    value = asyncio.run(
                        run_model_refusal(
                            case.request,
                            case.profiles.for_peer(1131),
                            case.home,
                            expected=case.expected,
                            clock_reads=clock_reads,
                            execution_observation=execution_observation,
                            ready=ready_pipe,
                        )
                    )
                    full = {"reason": value.reason.value, "detail_code": value.detail_code}
                    result_scan = security.serialize_result_read(full, case.public_canaries)
                    result = {
                        "result": regular_result_summary(value, clock_reads),
                        "execution_observation": execution_observation,
                        "result_scan": result_scan,
                    }
                elif isinstance(case, signin_controls.SignInCase):
                    result, actual_events = asyncio.run(
                        signin_controls.signin_runner(
                            case, clock_reads=clock_reads, ready=ready_pipe
                        )
                    )
                    result["result_scan"] = security.serialize_result_read(
                        actual_events, case.public_canaries
                    )
                    result["public_code_result"] = security.serialize_result_read(
                        actual_events, {"public_paste_code": signin_controls.PUBLIC_CODE}
                    )
                elif isinstance(case, StatusCase):
                    status = asyncio.run(
                        status_runner(case, clock_reads=clock_reads, ready=ready_pipe)
                    )
                    full_status = status.model_dump(mode="json")
                    result_scan = security.serialize_result_read(full_status, case.public_canaries)
                    result = {
                        "result_type": "AccountStatusReportV1",
                        "report": full_status,
                        "clock": clock_reads,
                        "result_scan": result_scan,
                    }
                elif case.scenario == "S19":
                    assert case.invocation is not None
                    result = asyncio.run(
                        cancel_runner_session(
                            case.invocation,
                            cancel_hello(case.call.profile),
                            case.call.profile,
                            Path(case.binding.home),
                            ready=ready_pipe,
                        )
                    )
                    result_scan = security.serialize_result_read(result, case.public_canaries)
                    result["result_scan"] = result_scan
                else:
                    reading = (
                        process_controls.SealedReadObservation()
                        if case.scenario == process_controls.STDERR
                        else None
                    )
                    with reading if reading is not None else contextlib.nullcontext():
                        value = asyncio.run(
                            runner_worker(case, clock_reads=clock_reads, ready=ready_pipe)
                        )
                    actual_result = (
                        value.model_dump(mode="json")
                        if isinstance(value, BrainCallResult)
                        else {"reason": value.reason.value, "detail_code": value.detail_code}
                    )
                    result_scan = security.serialize_result_read(
                        actual_result, case.public_canaries
                    )
                    result = regular_result_summary(value, clock_reads)
                    result["result_scan"] = result_scan
                    if reading is not None:
                        assert isinstance(value, BrainCallResult)
                        result["sealed_read"] = reading.report()
                        result["stderr_sha256"] = value.stderr_sha256
        if audit is not None:
            result["credential_audit"] = audit.summary()
        encoded = json.dumps(result, sort_keys=True, separators=(",", ":")).encode("ascii")
        assert len(encoded) <= min(32768, fcntl.fcntl(report, fcntl.F_GETPIPE_SZ))
        assert os.write(report, encoded) == len(encoded)
    finally:
        sys.stdout.flush()
        sys.stderr.flush()
        os.close(report)


def _b6_worker_child(
    role: str,
    case: CorpusCase | StatusCase | AdmissionCase | signin_controls.SignInCase,
    listener: socket.socket,
    report: int,
    proceed: int,
    finish: int,
    parent: int,
) -> None:
    """The original fork branch exits identically, retaining only safe failure metadata."""
    identity: tuple[int, int] | None = None
    status = 1
    try:
        try:
            if case.log_fd is not None:
                info = os.fstat(case.log_fd)
                if stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o600:
                    identity = info.st_dev, info.st_ino
        except BaseException:  # noqa: BLE001 -- Metadata failure must not prevent the original worker.
            identity = None
        _b6_worker(role, case, listener, report, proceed, finish, parent)
        status = 0
    except BaseException as failure:  # noqa: BLE001 -- Preserve the original nonzero child exit.
        if identity is not None:
            for fd in (2, case.log_fd):
                if fd is None:
                    continue
                try:
                    current = os.fstat(fd)
                except OSError:
                    continue
                if (current.st_dev, current.st_ino) == identity:
                    _b6_write_worker_failure(fd, role, failure)
                    break
    finally:
        os._exit(status)


def _b6_start_worker(
    role: str,
    case: CorpusCase | StatusCase | AdmissionCase | signin_controls.SignInCase,
    listener: socket.socket,
    finish: int,
    *,
    release: bool = True,
) -> tuple[int, int, int, int, dict[str, object], int]:
    custody = sys.modules["_governed_installed_role_control"]
    reader = writer = go_read = go_write = pidfd = -1
    parent = os.getpid()
    try:
        reader, writer = os.pipe2(os.O_CLOEXEC)
        go_read, go_write = os.pipe2(os.O_CLOEXEC)
        pid = os.fork()
        if pid == 0:
            _b6_worker_child(role, case, listener, writer, go_read, finish, parent)
        closing, writer = writer, -1
        os.close(closing)
        closing, go_read = go_read, -1
        os.close(closing)
        pidfd = os.pidfd_open(pid, 0)
        ready = select.select([reader, pidfd, 3], [], [], None)[0]
        custody._role_active(3)
        assert reader in ready
        packet = os.read(reader, 9)
        assert len(packet) == 9
        assert packet[:1] == b"R"
        guarded_ns = int.from_bytes(packet[1:], "big")
        witness = custody._release_native_child(
            pid, pidfd, "brain-runner" if role == "proc-attacker" else "brain-" + role
        )
        witness["role"] = role
        if release:
            assert os.write(go_write, b"G") == 1
        result = pid, pidfd, reader, go_write, witness, guarded_ns
        reader = pidfd = go_write = -1
        return result
    finally:
        primary = sys.exception()
        try:
            custody._role_close((reader, writer, go_read, go_write, pidfd))
        except BaseException as failure:
            if primary is not None:
                raise primary from failure
            raise


def _b6_probe_runner(
    runner: tuple[int, int, int, int, dict[str, object], int],
    case: CorpusCase | StatusCase | AdmissionCase | signin_controls.SignInCase,
    listener: socket.socket,
    children: list[tuple[int, int, int, int, dict[str, object], int]],
    log_fd: int,
) -> dict[str, object]:
    custody = sys.modules["_governed_installed_role_control"]
    target_before = _b6_target_check(runner)
    runner_birth = runner[4]["start_ticks"]
    assert type(runner_birth) is int
    attacker = _b6_start_worker(
        "proc-attacker",
        replace(case, probe_target=(runner[0], runner_birth), log_fd=log_fd),
        listener,
        -1,
    )
    children.append(attacker)
    assert custody._wait(attacker[0], 3) == 0
    attacker[4]["wait_status"] = 0
    raw_probe = json.loads(os.read(attacker[2], 4096))
    assert isinstance(raw_probe, dict)
    probe: dict[str, object] = raw_probe
    target_after = _b6_target_check(runner)
    probe.update(
        attacker=attacker[4],
        target_pid=runner[0],
        target_start_ticks=runner_birth,
        target_guarded_mono_ns=runner[5],
        target_alive_before=True,
        target_alive_after=True,
        target_checks=[target_before, target_after],
    )
    print("B6_PROC_OPEN " + json.dumps(probe, sort_keys=True), flush=True)  # noqa: T201 -- Bounded public kernel metadata only, never proc contents.
    security.require_proc_denial(probe)
    return probe


def _b6_collect_security(
    canaries: dict[str, str],
    probe: dict[str, object],
    observed: dict[str, object] | None,
    result_reads: list[dict[str, object]],
    log_fds: dict[str, int],
    children: list[tuple[int, int, int, int, dict[str, object], int]],
    *,
    root_logged: bool,
) -> dict[str, object]:
    reads: dict[str, list[dict[str, object]]] = {}
    if observed is not None:
        driver = observed["public_surface_reads"]
        assert isinstance(driver, dict)
        for surface in ("argv", "env", "stdin", "cwd"):
            row = driver[surface]
            assert isinstance(row, dict)
            reads[surface] = [row]
    reads["results"] = result_reads
    sources = [("root", os.getpid())] if root_logged else []
    sources.extend((str(child[4]["role"]), child[0]) for child in children)
    reads["logs"] = [security.read_owned_log(log_fds[role], pid, canaries) for role, pid in sources]
    absent = ("argv", "env", "stdin", "cwd") if observed is None else ()
    poison = security.summarize_reads(canaries, reads, unobserved_surfaces=absent)
    return {"poisoned_parent": poison, "proc_probe": probe}


def retire_special_public() -> None:
    """Only after original owner retirement; attempt both fixed public resources."""
    failures: list[BaseException] = []
    for retire in (credential_audit.retire_audit_public, signin_controls.retire_signin_public):
        try:
            retire()
        except BaseException as error:  # noqa: BLE001 -- Preserve every owned public cleanup failure.
            failures.append(error)
    if failures:
        raise BaseExceptionGroup("B6 public fixture retirement", failures)


def _b6_scenario(case: CorpusCase | StatusCase | AdmissionCase | signin_controls.SignInCase) -> str:
    return (
        "S16"
        if isinstance(case, AdmissionCase)
        else (case.expected.scenario if isinstance(case, StatusCase) else case.scenario)
    )


def _b6_operation(
    case: CorpusCase | StatusCase | AdmissionCase | signin_controls.SignInCase,
) -> credential_audit.Operation:
    if isinstance(case, signin_controls.SignInCase):
        return "SIGN_IN"
    return "STATUS" if isinstance(case, StatusCase) else "CALL"


@dataclass(frozen=True, slots=True)
class CorpusSignInPolicy:
    """Fixed fixture DATA on the original protected IMAGE LOGIN seam."""

    case: signin_controls.SignInCase
    protocol_version: int = 1

    def resolve(self, data: bytes) -> helper.Launch:
        assert data == signin_controls.signin_helper_request(self.case)
        profile = self.case.profiles.for_peer(1131)
        assert profile.login is not None
        return helper.Launch(
            profile.provider,
            profile.cli_uid,
            Path(profile.binary),
            Path(self.case.binding.home),
            profile.tree_sha256,
            profile.login.ttl_ms,
            mode="LOGIN",
            protocol_version=1,
        )

    def verify_tree(self, launch: helper.Launch) -> None:
        assert image_policy.tree_sha256(self.case.tree) == launch.tree_sha256

    def render(self, launch: helper.Launch, paths: helper.RunPaths) -> helper.Invocation:
        profile = self.case.profiles.for_peer(1131)
        assert profile.login is not None
        assert launch.timeout_ms is not None
        env = render_env(
            CLAUDE_SPEC,
            {
                "home": str(launch.home),
                "tmp": str(paths.temporary),
                "api_timeout_ms": str(max(1, launch.timeout_ms - 2000)),
            },
        )
        env = tuple((key, "xterm-256color" if key == "TERM" else value) for key, value in env)
        return helper.Invocation(profile.login.argv, env, b"", b"", b"")


def _b6_signin_connection(
    case: signin_controls.SignInCase, connection: socket.socket, fixture: _Fixture
) -> helper.Exit:
    image = helper.serve_connection(
        connection,
        policy=CorpusSignInPolicy(case),
        clock=fixture.clock,
        run_root=fixture.runs,
        request_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert isinstance(image, helper.Exit)
    assert image.cleanup == "COMPLETE"
    assert image.protocol_version == 1
    assert not any(fixture.runs.iterdir())
    if case.scenario in {"SIGNIN_SUCCESS", "SIGNIN_DEVICE"}:
        assert image.reason == "EXITED"
        assert os.waitstatus_to_exitcode(image.wait_status) == 0
    else:
        assert image.reason in {"EXITED", "CANCELLED", "TIMEOUT"}
    return image


def _native_composed_security_case(  # noqa: C901, PLR0912, PLR0915 -- One original Root-owned fixed cell lifetime.
    fixture: _Fixture, scenario: str, public_canaries: dict[str, str]
) -> dict[str, object]:
    """The original fixture owns each finite cell and every actual worker/receipt."""
    custody = sys.modules["_governed_installed_role_control"]
    assert scenario in (
        *REGULAR_CALL_SCENARIOS,
        *PROCESS_SPECIAL_SCENARIOS,
        *STATUS_SCENARIOS,
        *signin_controls.SIGNIN_SCENARIOS,
        signin_controls.SIGNIN_TTL_SCENARIO,
        *process_controls.CONTROL_IDS,
        "S16",
    )
    budget = S18_REQUEST_BUDGET_MS if scenario == "S18" else FUNCTIONAL_JOURNAL_WAIT_MS
    request = call_request(deadline_utc_ns=fixture.clock.now_utc_ns() + budget * 1_000_000)
    home = Path("/home/ai/claude/accounts") / request.account_id / "home"
    observe = home / (scenario + ".json")
    tree = Path("/data/bin/claude_cli/2.1.292")
    (tree / "bin").mkdir(parents=True, exist_ok=True)
    for directory in (tree.parent, tree, tree / "bin"):
        directory.chmod(0o755)
    home.mkdir(parents=True, mode=0o700, exist_ok=True)
    for directory in (home.parents[2], home.parents[1], home.parent):
        directory.chmod(0o711)
    home.chmod(0o700)
    os.chown(home, 1101, 1101)
    table = load_profiles(
        (Path(__file__).parents[3] / "src/trader_safebox/attestd/data/deciders.toml").read_bytes()
    )
    case: CorpusCase | StatusCase | AdmissionCase | signin_controls.SignInCase
    if scenario in (*signin_controls.SIGNIN_SCENARIOS, signin_controls.SIGNIN_TTL_SCENARIO):
        case = signin_controls.prepare_signin_case(
            scenario, table, home, observe, public_canaries=public_canaries
        )
    elif scenario in STATUS_SCENARIOS or scenario == "S16":
        expected = special_fixture(scenario)
        table, tree = _b6_stage_profile(scenario, table, observe, public_canaries=public_canaries)
        if scenario == "S16":
            assert expected.model is not None
            request = call_request(model_id=expected.model, deadline_utc_ns=request.deadline_utc_ns)
            case = AdmissionCase(request, table, home, expected)
        else:
            case = make_status_case(
                expected,
                table,
                home,
                clock=fixture.clock,
                boot_id=Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip(),
                time_namespace=str(Path("/proc/self/ns/time").readlink()),
            )
        case = replace(case, public_canaries=dict(public_canaries))
    else:
        if scenario == "S19":
            CORE_CANCEL_NOTICE.parent.mkdir(mode=0o733)
            CORE_CANCEL_NOTICE.parent.chmod(0o733)
        case = prepare_case(
            scenario,
            request,
            table,
            home,
            observe,
            charter=b"Synthetic B6 non-attested fixture charter",
            public_canaries=public_canaries,
        )
    resources = memory_preflight(fixture.clock) if scenario == "S20" else None
    for actor in ("root", "attestd", "runner"):
        credential_audit.prepare_public_marker(scenario, actor)
    log_root = fixture.root / "logs"
    log_root.mkdir(mode=0o700, exist_ok=True)
    log_roles = (
        ("runner", "proc-attacker")
        if scenario == "S16"
        else (
            "root",
            "attestd",
            "runner",
            "proc-attacker",
            *(("core-cancel",) if scenario == "S19" else ()),
        )
    )
    log_fds: dict[str, int] = {}
    finish_read = finish_write = -1
    children: list[tuple[int, int, int, int, dict[str, object], int]] = []
    helper_listener: socket.socket | None = None
    attest_listener: socket.socket | None = None
    core_listener: socket.socket | None = None
    sockets: list[tuple[Path, os.stat_result]] = []
    try:
        for role in log_roles:
            log_fds[role] = os.open(
                log_root / f"{scenario}-{role}.log",
                os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC,
                0o600,
            )
        finish_read, finish_write = os.pipe2(os.O_CLOEXEC)
        helper_listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        attest_listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        helper_listener.bind(str(HELPER_SOCKET))
        os.chown(HELPER_SOCKET, 0, 1120)
        HELPER_SOCKET.chmod(0o660)
        helper_listener.listen(1)
        sockets.append((HELPER_SOCKET, HELPER_SOCKET.lstat()))
        attest_listener.bind(str(LISTEN_PATH))
        os.chown(LISTEN_PATH, 0, 1110)
        LISTEN_PATH.chmod(0o660)
        attest_listener.listen(16)
        sockets.append((LISTEN_PATH, LISTEN_PATH.lstat()))
        if isinstance(case, AdmissionCase):
            runner = _b6_start_worker(
                "runner",
                replace(case, log_fd=log_fds["runner"]),
                attest_listener,
                -1,
                release=False,
            )
            children.append(runner)
            proc_probe = _b6_probe_runner(
                runner, case, attest_listener, children, log_fds["proc-attacker"]
            )
            assert os.write(runner[3], b"G") == 1
            assert custody._wait(runner[0], 3) == 0
            runner[4]["wait_status"] = 0
            assert not select.select([helper_listener, attest_listener], [], [], 0)[0]
            assert not observe.exists()
            assert not any(fixture.runs.iterdir())
            data = json.loads(os.read(runner[2], 32768))
            admission_audit = data.pop("credential_audit")
            result_read = data.pop("result_scan")
            assert isinstance(result_read, dict)
            measured_security = _b6_collect_security(
                public_canaries,
                proc_probe,
                None,
                [result_read],
                log_fds,
                children,
                root_logged=False,
            )
            return {
                "scenario": scenario,
                "runner": data["result"],
                "execution_observation": {
                    **data["execution_observation"],
                    "helper_listener_received": False,
                    "attest_listener_received": False,
                    "cli_observation_present": False,
                },
                "workers": [runner[4]],
                "security": measured_security,
                "credential_audit": [admission_audit],
            }
        attester = _b6_start_worker(
            "attestd", replace(case, log_fd=log_fds["attestd"]), attest_listener, finish_read
        )
        children.append(attester)
        closing, finish_read = finish_read, -1
        os.close(closing)
        ready = select.select([attester[2], attester[1], 3], [], [], None)[0]
        custody._role_active(3)
        assert attester[2] in ready
        try:
            assert os.read(attester[2], 1) == b"L"
        except BaseException as readiness_error:
            try:
                exited = select.select([attester[1], 3], [], [], FUNCTIONAL_JOURNAL_WAIT_MS / 1000)[
                    0
                ]
                custody._role_active(3)
                if attester[1] in exited:
                    status = custody._wait(attester[0], 3)
                    attester[4]["wait_status"] = status
                    _b6_emit_worker_failures(log_fds["attestd"], "attestd", status)
                else:
                    print(  # noqa: T201 -- Fixed exit-uncertainty metadata, never unstable worker logs.
                        'B6-WORKER-DIAGNOSTIC {"exit":"UNCONFIRMED","role":"attestd"}', flush=True
                    )
            except BaseException as secondary:
                raise readiness_error from secondary
            raise
        core = None
        if scenario == "S19":
            core_listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            core_listener.bind(str(CORE_CANCEL_ENDPOINT))
            os.chown(CORE_CANCEL_ENDPOINT, 0, 1110)
            CORE_CANCEL_ENDPOINT.chmod(0o660)
            core_listener.listen(16)
            sockets.append((CORE_CANCEL_ENDPOINT, CORE_CANCEL_ENDPOINT.lstat()))
            core = _b6_start_worker(
                "core-cancel", replace(case, log_fd=log_fds["core-cancel"]), core_listener, -1
            )
            children.append(core)
            ready = select.select([core[2], core[1], 3], [], [], None)[0]
            custody._role_active(3)
            assert core[2] in ready
            assert os.read(core[2], 1) == b"L"
        runner = _b6_start_worker(
            "runner", replace(case, log_fd=log_fds["runner"]), attest_listener, -1, release=False
        )
        children.append(runner)
        proc_probe = _b6_probe_runner(
            runner, case, attest_listener, children, log_fds["proc-attacker"]
        )
        assert os.write(runner[3], b"G") == 1
        ready = select.select([helper_listener.fileno(), runner[1], attester[1], 3], [], [], None)[
            0
        ]
        custody._role_active(3)
        assert helper_listener.fileno() in ready
        connection, _ = helper_listener.accept()
        image: helper.Exit | helper.SpawnFailedError
        image_started_ns = fixture.clock.monotonic_ns()
        root_audit = credential_audit.CredentialAudit(
            "root",
            _b6_operation(case),
            Path("/run/brain/audit-public") / scenario / "root",
            case.profiles,
            SystemClock(),
        )
        process_root = (
            process_controls.RootProcessObservation(helper, scenario)
            if scenario in {process_controls.GRANDCHILD, "S20"}
            else None
        )
        with (
            security.root_debug(log_fds["root"]),
            root_audit,
            process_root if process_root is not None else contextlib.nullcontext(),
        ):
            if isinstance(case, signin_controls.SignInCase):
                image = _b6_signin_connection(case, connection, fixture)
            elif isinstance(case, StatusCase):
                image = _b6_status_connection(case, connection, fixture, tree, observe)
            else:
                image = helper_connection(case, connection, fixture=fixture)
        image_finished_ns = fixture.clock.monotonic_ns()
        core_data = None
        if core is not None:
            assert custody._wait(core[0], 3) == 0
            core[4]["wait_status"] = 0
            core_data = json.loads(os.read(core[2], 8192))
        assert custody._wait(runner[0], 3) == 0
        runner[4]["wait_status"] = 0
        assert os.write(finish_write, b"F") == 1
        try:
            status = custody._wait(attester[0], 3)
        except BaseException:
            # Bounded validated worker metadata only; keep the original wait failure visible.
            _b6_emit_worker_failures(log_fds["attestd"], "attestd", None)
            raise
        attester[4]["wait_status"] = status
        if status != 0:
            _b6_emit_worker_failures(log_fds["attestd"], "attestd", status)
        assert status == 0
        runner_data = json.loads(os.read(runner[2], 32768))
        result_read = runner_data.pop("result_scan")
        assert isinstance(result_read, dict)
        result_reads = [result_read]
        if core_data is not None:
            core_read = core_data.pop("result_scan")
            assert isinstance(core_read, dict)
            result_reads.append(core_read)
        attester_data = json.loads(os.read(attester[2], 32768))
        assert attester_data.pop("retired") is True
        audits = [
            root_audit.summary(),
            attester_data.pop("credential_audit"),
            runner_data.pop("credential_audit"),
        ]
        if not isinstance(case, signin_controls.SignInCase) and scenario != process_controls.STDERR:
            assert attester_data == {}
        result: dict[str, object] = {
            "scenario": scenario,
            "runner": runner_data,
            "credential_audit": audits,
            "workers": [child[4] for child in children if child[4]["role"] != "proc-attacker"],
        }
        seen = None
        if isinstance(image, helper.SpawnFailedError):
            result["exec_failure"] = {
                "result_type": "SpawnFailedError",
                "pid": image.child.pid,
                "wait_status": image.child.wait_status,
                "peak_rss_bytes": image.child.peak_rss_bytes,
                "cleanup": "COMPLETE",
                "notice_sequence": "READY_THEN_EXEC_FAILED",
            }
        else:
            result["image_exit"] = {
                "reason": image.reason,
                "wait_status": image.wait_status,
                "peak_rss_bytes": image.peak_rss_bytes,
                "cleanup": image.cleanup,
                "protocol_version": image.protocol_version,
            }
            seen = read_observation(observe)
            if isinstance(case, signin_controls.SignInCase):
                assert seen["uid"] == 1101
                assert seen["tty"] == [True, True, True]
                assert seen["size"] == [50, 500]
                assert seen["fds"] == [0, 1, 2]
                assert seen["pid"] == seen["pgid"] == seen["sid"]
                assert seen["argv"] == ["auth", "login"]
                assert seen["echo_after"] is False
                if case.scenario == signin_controls.SIGNIN_TTL_SCENARIO:
                    result["ttl_image_clock"] = {
                        "started_mono_ns": image_started_ns,
                        "finished_mono_ns": image_finished_ns,
                    }
                result["signin_pty"] = attester_data
                result["observation"] = seen
            else:
                result["observation"] = {
                    key: seen[key]
                    for key in (
                        "pid",
                        "pgid",
                        "sid",
                        "fds",
                        "cwd_empty",
                        "argv",
                        "env_names",
                        "stdin_sha256",
                    )
                }
        if core_data is not None:
            assert core is not None
            assert runner_data["original_invocation_session_closed"] is True
            assert runner_data["active_call_retired"] is True
            assert runner_data["core_peer_pid"] == core[0]
            assert runner_data["core_peer_uid"] == 1001
            assert runner_data["core_peer_gid"] == 1001
            core_data["runner_link_peer"] = {
                "pid": runner_data["core_peer_pid"],
                "uid": runner_data["core_peer_uid"],
                "gid": runner_data["core_peer_gid"],
            }
            result["runner"] = core_data["result"]
            result["core_cancel"] = core_data
        if resources is not None:
            result["resource_preflight"] = resources
        if scenario == "S20":
            assert process_root is not None
            result["term_escalation"] = process_root.report()
        if scenario in process_controls.CONTROL_IDS:
            assert seen is not None
            result["control_id"] = scenario
            result["fixture_scenario"] = seen["scenario"]
            if scenario == process_controls.GRANDCHILD:
                assert process_root is not None
                grandchild = seen["grandchild"]
                assert isinstance(grandchild, dict)
                process_root.verify_final_orphan(grandchild)
                root_observation = process_root.report()
                result["grandchild_cleanup"] = root_observation
            else:
                result["stderr_flood"] = {
                    "configured_attempt_bytes": process_controls.FLOOD_BYTES,
                    "writer_total_bytes": None,
                    "writer_completion": "UNOBSERVED_NOT_CLAIMED",
                    "attestd": attester_data,
                    "runner_sealed_read": runner_data.pop("sealed_read"),
                }
        result["security"] = _b6_collect_security(
            public_canaries,
            proc_probe,
            None if isinstance(case, signin_controls.SignInCase) else seen,
            result_reads,
            log_fds,
            children,
            root_logged=True,
        )
        if isinstance(case, signin_controls.SignInCase):
            result["public_code_logs"] = [
                security.read_owned_log(
                    fd,
                    os.getpid()
                    if role == "root"
                    else next(child[0] for child in children if child[4]["role"] == role),
                    {"public_paste_code": signin_controls.PUBLIC_CODE},
                )
                for role, fd in log_fds.items()
            ]
        return result
    finally:
        # Original Root retirement still owns descendant uncertainty and prefix removal.
        # Socket identities are removed only after this successful case's real reaps.
        primary = sys.exception()
        failures: list[BaseException] = []
        if primary is None:
            for path, identity in sockets:
                try:
                    current = path.lstat()
                    assert (current.st_dev, current.st_ino) == (identity.st_dev, identity.st_ino)
                    path.unlink()
                except BaseException as error:  # noqa: BLE001 -- Retire every owned endpoint independently.
                    failures.append(error)
        for listener in (helper_listener, attest_listener, core_listener):
            if listener is not None:
                try:
                    listener.close()
                except BaseException as error:  # noqa: BLE001 -- Retire all owned listeners while preserving primary.
                    failures.append(error)
        try:
            custody._role_close(
                (
                    finish_read,
                    finish_write,
                    *log_fds.values(),
                    *(fd for child in children for fd in child[1:4]),
                )
            )
        except BaseException as error:  # noqa: BLE001 -- All descriptor retirement attempts remain independent.
            failures.append(error)
        if failures:
            if primary is not None:
                raise primary from BaseExceptionGroup("B6 endpoint retirement", failures)
            raise BaseExceptionGroup("B6 endpoint retirement", failures)


def _b6_target_check(
    runner: tuple[int, int, int, int, dict[str, object], int],
) -> dict[str, object]:
    """Fresh held-pidfd AND native birth/parent read, never a donated alive bit."""
    custody = sys.modules["_governed_installed_role_control"]
    clock = SystemClock()
    started = clock.monotonic_ns()
    assert not select.select([runner[1]], [], [], 0)[0]
    proc = os.open("/proc", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        parent, birth = custody._RoleChildren._record(proc, runner[0])
    finally:
        os.close(proc)
    assert parent == os.getpid()
    assert birth == runner[4]["start_ticks"]
    assert not select.select([runner[1]], [], [], 0)[0]
    return {
        "reader_pid": os.getpid(),
        "reader_uid": os.geteuid(),
        "target_pid": runner[0],
        "parent_pid": parent,
        "start_ticks": birth,
        "pidfd_ready": False,
        "started_mono_ns": started,
        "finished_mono_ns": clock.monotonic_ns(),
    }


def native_composed_case(fixture: _Fixture, scenario: str) -> dict[str, object]:
    """The same finite original case with an explicitly public poisoned parent."""
    with security.public_poisoned_parent() as canaries:
        return _native_composed_security_case(fixture, scenario, canaries)


if __name__ == "__main__":
    if sys.argv[1:] == ["--root-native"]:
        _native_main()
    elif sys.argv[1:] == ["--root-native-protocol"]:
        _native_protocol_main()
    elif sys.argv[1:] == ["--root-native-cleanup"]:
        _native_cleanup_main()
    elif sys.argv[1:] == ["--root-native-lifecycle"]:
        _native_lifecycle_main()
    elif sys.argv[1:] == ["--root-native-pty"]:
        pty_fixture = _root_fixture()
        try:
            _native_account_custody(pty_fixture)
            _pty_native(pty_fixture)
            _pty_native(pty_fixture, cancel=True)
            sentinel = pty_fixture.root / "outside-remove-sentinel"
            sentinel.write_bytes(b"synthetic outside home")
            (pty_fixture.home / "outside-link").symlink_to(sentinel)
            _pty_native(pty_fixture, launch_mode="REMOVE", exit_code=7)
            assert (pty_fixture.home / "outside-link").is_symlink()
            _pty_native(pty_fixture, launch_mode="REMOVE")
            assert sentinel.read_bytes() == b"synthetic outside home"
            print(  # noqa: T201 - explicit supplemental native report.
                json.dumps(
                    {
                        "status": "ROOT_PTY_FIXTURE_PASS",
                        "controls": [
                            "actual1101_account_metadata_positive_mode_owner_symlink_refusal_no_auth_open",
                            "actual1120_PTY1101_setsid_controlling_tty_dimensions_cloexec_exit_receipt",
                            "actual_PTY_cancel_TERM5_KILL_and_setsid_grandchild_uid_sweep",
                            "actual_failed_logout_keeps_home_successful_logout_then_remove_no_follow",
                        ],
                        "production_backend_accepted": False,
                    }
                )
            )
        finally:
            shutil.rmtree(pty_fixture.root)
    else:
        raise RuntimeError("explicit root-native fixture mode required")
