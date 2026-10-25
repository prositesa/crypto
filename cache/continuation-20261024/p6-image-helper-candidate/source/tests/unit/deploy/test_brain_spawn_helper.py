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
import fcntl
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
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from deploy.router import brain_spawn_helper as helper
from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import ModuleType


@pytest.fixture
def real_pipes() -> Iterator[tuple[int, ...]]:
    descriptors = (*os.pipe2(os.O_CLOEXEC), *os.pipe2(os.O_CLOEXEC), *os.pipe2(os.O_CLOEXEC))
    try:
        yield descriptors
    finally:
        helper._close(descriptors)


def _fd_set() -> set[int]:
    result: set[int] = set()
    for name in os.listdir("/proc/self/fd"):
        try:
            os.fstat(int(name))
        except OSError:
            continue
        result.add(int(name))
    return result


def test_official_nonroot_entry_refuses_before_policy_or_input() -> None:
    assert os.geteuid() == 1000, "ordinary IMAGE pytest must use the official UID1000"
    with _socket_pair() as pair:
        with pytest.raises(helper.HelperError, match="IMAGE root required"):
            helper.serve_connection(pair[0])


class _socket_pair:
    def __init__(self) -> None:
        self.sockets = socket.socketpair()

    def __enter__(self) -> tuple[socket.socket, socket.socket]:
        return self.sockets

    def __exit__(self, *_args: object) -> None:
        for connection in self.sockets:
            connection.close()


def test_actual_three_pipe_handoff_is_directional_and_cloexec(real_pipes: tuple[int, ...]) -> None:
    stdin_read, stdin_write, stdout_read, stdout_write, stderr_read, stderr_write = real_pipes
    with _socket_pair() as (sender, receiver):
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


@pytest.mark.parametrize("fault", ["count2", "count4", "truncated", "wrong_direction", "same_pipe", "file", "payload"])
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
        with _socket_pair() as (sender, receiver):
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
    with _socket_pair() as (sender, receiver):
        sender.sendall(b"R")
        before = _fd_set()
        with pytest.raises(helper.HelperError, match="descriptor message"):
            helper.receive_stdio(receiver)
        assert _fd_set() == before


@pytest.mark.parametrize("pin,timeout", [(None, 100), ("a" * 64, None)])
def test_unknown_trusted_prerequisites_remain_held(pin: str | None, timeout: int | None) -> None:
    launch = helper.Launch("claude_cli", 1101, Path("/absent"), Path("/absent"), pin, timeout)
    with pytest.raises(helper.HeldError, match="release pin and timeout required"):
        helper._launch(launch)


@pytest.mark.parametrize("pin,timeout", [("UNKNOWN", 100), ("G" * 64, 100), ("a" * 64, 300001), ("a" * 64, True)])
def test_bad_trusted_prerequisites_are_not_coerced(pin: str, timeout: int) -> None:
    launch = helper.Launch("claude_cli", 1101, Path("/absent"), Path("/absent"), pin, timeout)
    with pytest.raises(helper.HelperError, match="invalid trusted launch prerequisite"):
        helper._launch(launch)


def test_private_bridge_cannot_accept_an_unsealed_caller_context(tmp_path: Path) -> None:
    context = os.open(tmp_path / "fake-context", os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
    os.write(context, b'{}')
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
_PR_SET_CHILD_SUBREAPER = 36


@dataclass(frozen=True)
class _Fixture:
    root: Path
    kernel: ModuleType
    binary: Path
    home: Path
    runs: Path
    clock: SystemClock


@dataclass(frozen=True)
class _SyntheticPolicy:
    fixture: _Fixture
    mode: str
    timeout_ms: int = 10000
    mutate_tree: bool = False

    def resolve(self, request: bytes) -> helper.Launch:
        if request != b"synthetic fixture only":
            raise helper.HelperError("synthetic fixture request refused")
        kernel = self.fixture.kernel
        return kernel.Launch(
            "claude_cli", _CLI_UID, self.fixture.binary, self.fixture.home,
            hashlib.sha256(self.fixture.binary.read_bytes()).hexdigest(), self.timeout_ms,
        )

    def verify_tree(self, launch: helper.Launch) -> None:
        # Single synthetic file only, not the absent production SF1 tree loader.
        actual = hashlib.sha256(self.fixture.binary.read_bytes()).hexdigest()
        if self.mutate_tree or actual != launch.tree_sha256:
            raise helper.HeldError("synthetic release changed")

    def render(self, launch: helper.Launch, paths: helper.RunPaths) -> helper.Invocation:
        return self.fixture.kernel.Invocation(
            (self.mode, str(paths.inputs), str(self.fixture.root / "target-entered")),
            (("HOME", str(launch.home)), ("TMPDIR", str(paths.temporary)),
             ("PATH", "/usr/bin:/bin"), ("LANG", "C.UTF-8"), ("PYTHONUTF8", "1")),
            b"synthetic charter", b"synthetic prompt", b'{"type":"object"}',
        )


def _root_fixture() -> _Fixture:
    if sys.platform != "linux" or os.geteuid() != _ROOT_UID:
        raise RuntimeError("ROOT_NATIVE_INFRA: actual Linux root required")
    helper._root_main()
    for ancestor in (Path("/"), Path("/run")):
        details = ancestor.lstat()
        if not stat.S_ISDIR(details.st_mode) or details.st_uid != 0 or details.st_mode & 0o022:
            raise RuntimeError("ROOT_NATIVE_INFRA: unsafe /run ancestor")
    for tool in helper._TOOLS:
        if not tool.is_file() or not os.access(tool, os.X_OK):
            raise RuntimeError("ROOT_NATIVE_INFRA: required existing tool unavailable")
    root = Path(tempfile.mkdtemp(prefix="brain-image-fixture-", dir="/run"))
    root.chmod(0o755)
    for name in ("image", "bin", "home"):
        (root / name).mkdir(mode=0o755)
    image = root / "image" / "brain_spawn_helper.py"
    data = Path(helper.__file__).read_bytes()
    image.write_bytes(data)
    image.chmod(0o644)
    assert hashlib.sha256(image.read_bytes()).digest() == hashlib.sha256(data).digest()
    spec = importlib.util.spec_from_file_location("_image_native_kernel", image)
    assert spec is not None and spec.loader is not None
    kernel = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = kernel
    spec.loader.exec_module(kernel)
    home = root / "home" / "fixture"
    home.mkdir(mode=0o700)
    os.chown(home, _CLI_UID, _CLI_UID)
    runs = root / "runs"
    runs.mkdir(mode=0o711)
    runs.chmod(0o711)
    binary = root / "bin" / "synthetic-cli"
    binary.write_text(_fake_cli_text(), encoding="utf-8", newline="\n")
    binary.chmod(0o755)
    return _Fixture(root, kernel, binary, home, runs, SystemClock())


def _fake_cli_text() -> str:
    return (
        "#!" + str(Path(sys.executable).resolve()) + "\n"
        "import ctypes,json,os,resource,select,signal,sys\n"
        "from pathlib import Path\n"
        "mode,inputs,marker=sys.argv[1:]\n"
        "Path(marker).write_text('entered',encoding='ascii')\n"
        "if mode in ('timeout','cancel','parent-death','rss'):\n"
        " signal.signal(signal.SIGTERM,signal.SIG_IGN)\n"
        " print(json.dumps({'pid':os.getpid()}),flush=True)\n"
        " if mode=='rss': memory=bytearray(1537*1024*1024)\n"
        " while True: select.select([],[],[],1)\n"
        "owned=[]\n"
        "for p in Path('/proc/self/fd').iterdir():\n"
        " try: os.fstat(int(p.name)); owned.append(int(p.name))\n"
        " except OSError: pass\n"
        "status=dict(x.split(':',1) for x in Path('/proc/self/status').read_text().splitlines() if ':' in x)\n"
        "result={'uid':os.getuid(),'gid':os.getgid(),'groups':os.getgroups(),'pgid':os.getpgrp(),\n"
        " 'pid':os.getpid(),'nnp':status['NoNewPrivs'].strip(),'caps':[status[k].strip() for k in\n"
        " ('CapInh','CapPrm','CapEff','CapBnd','CapAmb')],'fds':sorted(owned),'env':dict(os.environ),\n"
        " 'cwd':os.getcwd(),'limits':[resource.getrlimit(k) for k in\n"
        " (resource.RLIMIT_CORE,resource.RLIMIT_NOFILE,resource.RLIMIT_NPROC,resource.RLIMIT_FSIZE)],\n"
        " 'files':{p.name:[p.stat().st_uid,p.stat().st_gid,p.stat().st_mode&511] for p in Path(inputs).iterdir()},\n"
        " 'dirs':{p.name:[p.stat().st_uid,p.stat().st_gid,p.stat().st_mode&511] for p in Path(inputs).parent.iterdir()},\n"
        " 'stdin':sys.stdin.buffer.read().decode('ascii')}\n"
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
    try:
        helper._close_except({0, 1, 2, report})
        os.setgroups([])
        os.setgid(uid)
        os.setuid(uid)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(_FIXTURE_TIMEOUT)
            connection.connect(str(path))
            request = b"synthetic fixture only"
            connection.sendall(struct.pack("!I", len(request)) + request)
            stdio = helper.receive_stdio(connection)
            try:
                os.write(stdio[0], b"real pipe bytes")
                os.close(stdio[0])
                if mode == "cancel":
                    connection.sendall(b"C")
                stdout = _read_all(stdio[1])
                stderr = _read_all(stdio[2])
                assert connection.recv(1) == b""
                result = {"ok": True, "stdout": stdout.decode("ascii"), "stderr": stderr.decode("ascii")}
            finally:
                helper._close(stdio[1:])
    except BaseException as error:
        result = {"ok": False, "error_type": type(error).__name__}
    os.write(report, json.dumps(result).encode("ascii"))
    os._exit(0)


def _run_native(fixture: _Fixture, mode: str, *, uid: int = 1120, held: bool = False) -> tuple[helper.Exit | None, dict[str, object]]:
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
                kwargs = {} if held else {
                    "policy": _SyntheticPolicy(fixture, mode, 2000 if mode == "timeout" else 10000),
                    "clock": fixture.clock, "run_root": fixture.runs, "request_timeout_ms": 5000,
                }
                if held or uid != _CLIENT_UID:
                    with pytest.raises(fixture.kernel.HelperError):
                        fixture.kernel.serve_connection(connection, **kwargs)
                else:
                    result = fixture.kernel.serve_connection(connection, **kwargs)
        finally:
            path.unlink()
        raw = _read_all(report_read)
        os.close(report_read)
        _, status = os.waitpid(pid, 0)
        assert status == 0
    report = json.loads(raw)
    assert type(report) is dict
    return result, report


def _inspect_native(fixture: _Fixture) -> None:
    result, report = _run_native(fixture, "inspect")
    assert result is not None and result.reason == "EXITED" and result.wait_status == 0
    assert report["ok"] is True and report["stderr"] == ""
    data = json.loads(str(report["stdout"]))
    assert data["uid"] == _CLI_UID and data["gid"] == _CLI_UID and data["groups"] == []
    assert data["pid"] == data["pgid"]
    assert data["nnp"] == "1" and all(int(value, 16) == 0 for value in data["caps"])
    assert data["fds"] == [0, 1, 2], "CLI inherited an authority descriptor"
    assert data["stdin"] == "real pipe bytes"
    assert data["limits"] == [[0, 0], [1024, 1024], [512, 512], [67108864, 67108864]]
    assert set(data["env"]) == {"HOME", "TMPDIR", "PATH", "LANG", "PYTHONUTF8", "LC_CTYPE"}
    assert data["env"]["HOME"] == str(fixture.home)
    assert Path(data["cwd"]).name == "cwd"
    assert set(data["files"]) == {"system.txt", "prompt.txt", "schema.json"}
    assert all(value == [0, _CLI_UID, 0o640] for value in data["files"].values())
    assert data["dirs"]["in"] == [0, _CLI_UID, 0o750]
    assert data["dirs"]["tmp"] == [_CLI_UID, _CLI_UID, 0o700]
    assert data["dirs"]["cwd"] == [_CLI_UID, _CLI_UID, 0o700]
    assert list(fixture.runs.iterdir()) == []


def _native_main() -> None:
    fixture = _root_fixture()
    findings: list[str] = []
    try:
        _inspect_native(fixture)
        findings.append("actual1120_peer_1101_child_caps_nnp_pgid_limits_fds_directories")
        for uid in (1000, 1101, 1131):
            _, report = _run_native(fixture, "inspect", uid=uid)
            assert report["ok"] is False
            findings.append(f"actual_peer_{uid}_refused")
        _, held_report = _run_native(fixture, "inspect", held=True)
        assert held_report["ok"] is False
        findings.append("actual1120_missing_root_policy_HELD")
        for mode, reason in (("timeout", "TIMEOUT"), ("cancel", "CANCELLED"), ("rss", "RSS_LIMIT")):
            result, report = _run_native(fixture, mode)
            assert result is not None and result.reason == reason
            assert os.waitstatus_to_exitcode(result.wait_status) == -signal.SIGKILL
            assert report["ok"] is True
            if mode == "rss":
                assert result.peak_rss_bytes > helper.RSS_CAP_BYTES
            assert list(fixture.runs.iterdir()) == []
            findings.append(f"actual_group_{reason}_TERM5_then_KILL")
        print(json.dumps({"status": "ROOT_KERNEL_FIXTURE_PASS", "controls": findings,
                          "production_SF1_or_IMAGE_backend_accepted": False}, sort_keys=True))
    finally:
        shutil.rmtree(fixture.root)


if __name__ == "__main__":
    if sys.argv[1:] != ["--root-native"]:
        raise RuntimeError("explicit --root-native fixture mode required")
    _native_main()
