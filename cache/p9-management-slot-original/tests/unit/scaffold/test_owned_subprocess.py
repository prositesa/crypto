"""Actual Linux child, descendant, output descriptor and unrelated-session controls."""

from __future__ import annotations

import contextlib
import json
import os
import select
import signal
import socket
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from typing import TYPE_CHECKING, Any

import pytest

from tests.support import owned_subprocess as owned
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from typing import BinaryIO

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
TIMEOUT_SUBJECT_S = 1.0
DETACHED = """import json,os,signal,socket,sys
child=os.fork()
if child:
    print(json.dumps({'root':os.getpid(),'child':child}),flush=True)
    raise SystemExit(0)
os.setsid()
if sys.argv[2]=='kill':signal.signal(signal.SIGTERM,signal.SIG_IGN)
with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as peer:
    peer.connect(sys.argv[1]);peer.sendall(b'r')
    signal.pause()
"""
NO_TASK_CHILDREN = """from pathlib import Path
_actual_read_text=Path.read_text
def _without_task_children(self,*args,**kwargs):
    if str(self).startswith('/proc/') and self.name=='children':
        raise FileNotFoundError(2,'task children interface unavailable',str(self))
    return _actual_read_text(self,*args,**kwargs)
Path.read_text=_without_task_children
"""
FORKING = """import json,os,signal,sys
read,write=os.pipe()
child=os.fork()
if child == 0:
    os.close(read)
    if sys.argv[1] == 'new-group': os.setpgid(0,0)
    os.write(write,b'x');os.close(write)
    signal.pause()
    os._exit(0)
os.close(write);assert os.read(read,1)==b'x';os.close(read)
print(json.dumps({'leader':os.getpid(),'child':child,'sid':os.getsid(0)}),flush=True)
print('original stderr retained',file=sys.stderr,flush=True)
if sys.argv[2] == 'exit': raise SystemExit(7)
signal.pause()
"""


class _FaultSocket(socket.socket):
    """Real native socket whose one allocation-boundary method can refuse."""


def test_two_real_terms_during_notification_critical_section_exit_cleanly() -> None:
    code = (
        """import json,os,signal,sys,threading
critical=threading.Event();count=0;depth=0;maximum=0
"""
        + owned.SIGNAL_NOTIFICATION
        + """
def controlled(signum,frame):
    global count,depth,maximum
    count+=1;depth+=1;maximum=max(maximum,depth)
    os.write(int(sys.argv[1]),b't')
    if count==1:os.read(int(sys.argv[2]),1)
    notify(signum,frame)
    depth-=1
signal.signal(signal.SIGTERM,controlled)
with critical._cond:
    os.write(int(sys.argv[1]),b'r')
    while count<2:signal.pause()
print(json.dumps({'count':count,'depth':maximum,'stopped':stopped}),flush=True)
"""
    )
    ready_read, ready_write = os.pipe()
    release_read, release_write = os.pipe()
    with tempfile.TemporaryFile(mode="w+b") as output, tempfile.TemporaryFile(mode="w+b") as errors:
        process = subprocess.Popen(
            [sys.executable, "-I", "-c", code, str(ready_write), str(release_read)],
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=errors,
            pass_fds=(ready_write, release_read),
            start_new_session=True,
        )
        descriptor = os.pidfd_open(process.pid)
        os.close(ready_write)
        os.close(release_read)
        try:
            for index, expected in enumerate((b"r", b"t", b"t")):
                assert select.select([ready_read], [], [], WAIT_S)[0]
                assert os.read(ready_read, 1) == expected
                if index < 2:
                    signal.pidfd_send_signal(descriptor, signal.SIGTERM)
            os.write(release_write, b"x")
            assert select.select([descriptor], [], [], WAIT_S)[0]
            assert process.wait(timeout=WAIT_S) == 0
            output.seek(0)
            assert json.loads(output.read()) == {"count": 2, "depth": 2, "stopped": True}
        finally:
            with contextlib.suppress(ProcessLookupError):
                signal.pidfd_send_signal(descriptor, signal.SIGKILL)
            assert select.select([descriptor], [], [], WAIT_S)[0]
            process.wait(timeout=WAIT_S)
            os.close(descriptor)
            os.close(ready_read)
            os.close(release_write)


def exited(pid: int) -> bool:
    try:
        descriptor = os.pidfd_open(pid)
    except ProcessLookupError:
        return True
    try:
        poller = select.poll()
        poller.register(descriptor, select.POLLIN)
        return bool(poller.poll(0))
    finally:
        os.close(descriptor)


def test_private_owner_preserves_real_command_capture_utf8_and_explicit_unreaped_root(
    tmp_path: Path,
) -> None:
    command = [
        sys.executable,
        "-I",
        "-X",
        "utf8",
        "-c",
        "import sys;print(sys.argv[1]);raise SystemExit(7)",
        "قيمة",
    ]
    with contextlib.closing(owned.DescendantOwner()) as owner:
        result = owned.run_owned(command, owner=owner, cwd=tmp_path)
        assert result.args == command
        assert result.returncode == 7
        assert result.stdout == "قيمة\n"
        assert not owner.handles()
        with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
            process = owner.popen(
                [sys.executable.encode("utf-8"), b"-I", b"-c", b"raise SystemExit(9)"],
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=errors,
                cwd=None,
                env=None,
                start_new_session=True,
            )
            descriptor = os.pidfd_open(process.pid)
            try:
                assert select.select([descriptor], [], [], WAIT_S)[0]
                retained = owner.handles()
                try:
                    assert len(retained) == 1
                    assert select.select(retained, [], [], 0)[0] == retained
                    assert "State:\tZ" in Path(f"/proc/{process.pid}/status").read_text(
                        encoding="utf-8"
                    )
                    assert process.wait(timeout=WAIT_S) == 9
                    assert not owner.handles()
                finally:
                    for fd in retained:
                        os.close(fd)
            finally:
                os.close(descriptor)
    assert owner.process.returncode == 0


@pytest.mark.parametrize("terminal", ["close", "eof", "kill"])
@pytest.mark.parametrize("missing_children", [False, True])
def test_private_owner_reaps_multiple_detached_roots_and_preserves_foreign_session(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    terminal: str,
    missing_children: bool,
) -> None:
    if missing_children:
        monkeypatch.setattr(owned, "_OWNER_BOOTSTRAP", NO_TASK_CHILDREN + owned._OWNER_BOOTSTRAP)
    foreign = subprocess.Popen(
        [sys.executable, "-I", "-c", "import signal;signal.pause()"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    foreign_fd = os.pidfd_open(foreign.pid)
    owner = owned.DescendantOwner()
    retained: list[int] = []
    path = tmp_path / "adopt.sock"
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
            server.settimeout(WAIT_S)
            server.bind(str(path))
            server.listen(2)
            for _root in range(2):
                with ThreadPoolExecutor(max_workers=1) as executor:
                    future = executor.submit(
                        owned.run_owned,
                        [sys.executable, "-I", "-c", DETACHED, str(path), terminal],
                        owner=owner,
                        wait_for_handoff=True,
                    )
                    peer, _address = server.accept()
                    with peer:
                        assert peer.recv(1) == b"r"
                    assert future.result(timeout=WAIT_S).returncode == 0
            retained = owner.handles()
            assert len(retained) == 2
            assert not select.select(retained, [], [], 0)[0]
            if terminal in {"close", "kill"}:
                owner.close()
            else:
                owner.abort()  # Parent-control EOF, with the broker still holding its descendants.
            assert all(select.select([fd], [], [], 0)[0] for fd in retained)
            assert owner.process.returncode == 0
            assert foreign.poll() is None
            assert not select.select([foreign_fd], [], [], 0)[0]
    finally:
        owner.close()
        for fd in retained:
            os.close(fd)
        with contextlib.suppress(ProcessLookupError):
            signal.pidfd_send_signal(foreign_fd, signal.SIGKILL)
        foreign.wait(timeout=WAIT_S)
        os.close(foreign_fd)


def test_root_exit_during_discovery_rescans_its_new_actual_adopted_child(  # noqa: PLR0915 -- One genuine fork/adoption race retains all peers and native identities through cleanup.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    gate_path, worker_path = tmp_path / "census.sock", tmp_path / "fork.sock"
    gate = """import socket
_actual_iterdir=Path.iterdir
_census_paused=False
def _gated_entries(self):
    global _census_paused
    entries=list(_actual_iterdir(self))
    if str(self)=='/proc' and not _census_paused:
        _census_paused=True
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as peer:
            peer.settimeout(GATE_WAIT)
            peer.connect(GATE_PATH)
            peer.sendall(b's')
            assert peer.recv(1)==b'r'
    return iter(entries)
Path.iterdir=_gated_entries
""".replace("GATE_PATH", json.dumps(str(gate_path), ensure_ascii=True)).replace(
        "GATE_WAIT", repr(WAIT_S)
    )
    monkeypatch.setattr(owned, "_OWNER_BOOTSTRAP", NO_TASK_CHILDREN + gate + owned._OWNER_BOOTSTRAP)
    command = """import json,os,signal,socket,sys
with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as peer:
    peer.connect(sys.argv[1])
    peer.sendall((json.dumps({'root':os.getpid()})+'\\n').encode('utf-8'))
    assert peer.recv(1)==b'f'
    child=os.fork()
    if child:os._exit(0)
    os.setsid()
    peer.sendall((json.dumps({'child':os.getpid()})+'\\n').encode('utf-8'))
    signal.pause()
"""
    foreign = subprocess.Popen(
        [sys.executable, "-I", "-c", "import signal;signal.pause()"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    foreign_fd = os.pidfd_open(foreign.pid)
    owner = owned.DescendantOwner()
    retained: list[int] = []
    try:
        with (
            socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as gate_server,
            socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as worker_server,
            ThreadPoolExecutor(max_workers=2) as executor,
        ):
            for server, path in ((gate_server, gate_path), (worker_server, worker_path)):
                server.settimeout(WAIT_S)
                server.bind(str(path))
                server.listen(1)
            launch = executor.submit(
                owned.run_owned,
                [sys.executable, "-I", "-c", command, str(worker_path)],
                owner=owner,
                wait_for_handoff=True,
            )
            worker, _address = worker_server.accept()
            with worker:
                worker.settimeout(WAIT_S)
                with worker.makefile("rb") as reader:
                    root = json.loads(reader.readline())
                    root_fd = os.pidfd_open(root["root"])
                    retained.append(root_fd)
                    stopping = executor.submit(owner.stop)
                    census, _address = gate_server.accept()
                    with census:
                        census.settimeout(WAIT_S)
                        try:
                            assert census.recv(1) == b"s"
                            worker.sendall(b"f")
                            child = json.loads(reader.readline())
                            child_fd = os.pidfd_open(child["child"])
                            retained.append(child_fd)
                            assert select.select([root_fd], [], [], WAIT_S)[0]
                            assert not select.select([child_fd], [], [], 0)[0]
                        finally:
                            census.sendall(b"r")
                    stopping.result(timeout=WAIT_S)
                    assert launch.result(timeout=WAIT_S).returncode == 0
                    # The child was absent from the first /proc snapshot, while
                    # its retained root was already a zombie before readiness.
                    assert select.select([child_fd], [], [], 0)[0] == [child_fd]
                    assert not owner.handles()
                    assert foreign.poll() is None
                    assert not select.select([foreign_fd], [], [], 0)[0]
    finally:
        try:
            owner.close()
        finally:
            for descriptor in retained:
                os.close(descriptor)
            with contextlib.suppress(ProcessLookupError):
                signal.pidfd_send_signal(foreign_fd, signal.SIGKILL)
            foreign.wait(timeout=WAIT_S)
            os.close(foreign_fd)


def test_direct_child_discovery_permission_refusal_is_not_empty_ownership(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    refused = PermissionError(13, "kernel child inspection refused")

    def unavailable(_kind: int, _pid: int, _options: int) -> None:
        raise refused

    monkeypatch.setattr(os, "waitid", unavailable)
    with pytest.raises(PermissionError) as failure, owned._direct_children():
        pytest.fail("refused child discovery was accepted")
    assert failure.value is refused


def test_partial_direct_child_native_binding_refusal_closes_acquired_handles(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    children: list[tuple[subprocess.Popen[bytes], int]] = []
    acquired: list[int] = []
    refused = PermissionError(13, "kernel child binding refused")
    actual_pidfd_open = os.pidfd_open
    try:
        for _index in range(2):
            process = subprocess.Popen(
                [sys.executable, "-I", "-c", "import signal;signal.pause()"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            children.append((process, actual_pidfd_open(process.pid)))
        actual_children = {process.pid for process, _descriptor in children}

        def bind(pid: int, flags: int = 0) -> int:
            if pid in actual_children and acquired:
                raise refused
            descriptor = actual_pidfd_open(pid, flags)
            if pid in actual_children:
                acquired.append(descriptor)
            return descriptor

        monkeypatch.setattr(os, "pidfd_open", bind)
        with pytest.raises(PermissionError) as failure, owned._direct_children():
            pytest.fail("refused native child binding was accepted")
        assert failure.value is refused
        assert len(acquired) == 1
        for descriptor in acquired:
            with pytest.raises(OSError, match=r"\[Errno 9\]") as closed:
                os.fstat(descriptor)
            assert closed.value.errno == 9
    finally:
        for process, descriptor in children:
            try:
                with contextlib.suppress(ProcessLookupError):
                    signal.pidfd_send_signal(descriptor, signal.SIGKILL)
                process.wait(timeout=WAIT_S)
            finally:
                os.close(descriptor)


def test_private_owner_eof_cleans_actual_spawn_cancelled_before_reply(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner = owned.DescendantOwner()
    receive = owned._receive
    retained: list[int] = []

    def cancel(channel: socket.socket) -> tuple[dict[str, object] | None, list[int]]:
        row, fds = receive(channel)
        if row is not None and "pid" in row:
            assert not fds
            retained.append(os.pidfd_open(int(str(row["pid"]))))
            raise KeyboardInterrupt("actual spawn reply canceled")
        return row, fds

    monkeypatch.setattr(owned, "_receive", cancel)
    try:
        with pytest.raises(KeyboardInterrupt, match="actual spawn reply canceled"):
            owned.run_owned(
                [sys.executable, "-I", "-c", "import signal;signal.pause()"], owner=owner
            )
        assert owner.closed
        assert owner.process.returncode == 0
        assert len(retained) == 1
        assert select.select(retained, [], [], 0)[0] == retained
    finally:
        owner.close()
        for fd in retained:
            os.close(fd)


@pytest.mark.parametrize("stage", ["capture-second", "socketpair", "settimeout"])
def test_private_owner_allocation_refusal_closes_every_previously_acquired_fd(
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
) -> None:
    original_file = tempfile.TemporaryFile
    original_pair = socket.socketpair
    created: list[BinaryIO] = []
    channels: list[socket.socket] = []

    def capture(*, mode: str) -> BinaryIO:
        assert mode == "w+b"
        if stage == "capture-second" and created:
            raise OSError(24, "capture allocation refused")
        file = original_file(mode="w+b")
        created.append(file)
        return file

    def refuse_timeout(_value: float | None) -> None:
        raise OSError(24, "channel allocation refused")

    def pair(*args: Any, **kwargs: Any) -> tuple[socket.socket, socket.socket]:
        if stage == "socketpair":
            raise OSError(24, "channel allocation refused")
        first, second = original_pair(*args, **kwargs)
        wrapped = _FaultSocket(fileno=first.detach())
        channels.extend((wrapped, second))
        monkeypatch.setattr(wrapped, "settimeout", refuse_timeout)
        return wrapped, second

    monkeypatch.setattr(tempfile, "TemporaryFile", capture)
    monkeypatch.setattr(socket, "socketpair", pair)
    with pytest.raises(OSError, match="allocation refused") as failure:
        owned.DescendantOwner()
    assert failure.value.__traceback__ is not None  # Keep failed self/cycles alive; no GC credit.
    assert len(created) == (1 if stage == "capture-second" else 2)
    for file in created:
        assert file.closed
        with pytest.raises(ValueError, match="closed"):
            file.fileno()
    assert all(channel.fileno() == -1 for channel in channels)


def test_close_waits_for_admitted_spawn_before_drain_and_preserves_foreign_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner = owned.DescendantOwner()
    admitted, release, waiting, stopped = (Event() for _event in range(4))
    actual_request = owner._request
    actual_wait = owner.condition.wait
    retained: list[int] = []

    def request(
        row: dict[str, object], fds: tuple[int, ...] | list[int] = ()
    ) -> tuple[dict[str, object], list[int]]:
        if row["op"] == "spawn":
            admitted.set()
            assert release.wait(WAIT_S)
        elif row["op"] == "stop":
            stopped.set()
        reply, received = actual_request(row, fds)
        if row["op"] == "spawn":
            retained.append(os.pidfd_open(int(str(reply["pid"]))))
        return reply, received

    def condition_wait(timeout: float | None = None) -> bool:
        waiting.set()
        return actual_wait(timeout)

    monkeypatch.setattr(owner, "_request", request)
    monkeypatch.setattr(owner.condition, "wait", condition_wait)
    foreign = subprocess.Popen(
        [sys.executable, "-I", "-c", "import signal;signal.pause()"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    foreign_fd = os.pidfd_open(foreign.pid)
    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            launch = executor.submit(
                owned.run_owned,
                [sys.executable, "-I", "-c", "import signal;signal.pause()"],
                owner=owner,
            )
            try:
                assert admitted.wait(WAIT_S)
                closing = executor.submit(owner.close)
                assert waiting.wait(WAIT_S)
                assert owner.closing
                assert owner.inflight == 1
                # The old order deterministically drains before this real wait.
                assert not stopped.is_set()
                release.set()
                assert launch.result(timeout=WAIT_S).returncode == -signal.SIGTERM
                closing.result(timeout=WAIT_S)
            finally:
                release.set()
        assert owner.closed
        assert owner.process.returncode == 0
        assert len(retained) == 1
        assert select.select(retained, [], [], 0)[0] == retained
        assert foreign.poll() is None
        assert not select.select([foreign_fd], [], [], 0)[0]
    finally:
        owner.close()
        for descriptor in retained:
            os.close(descriptor)
        with contextlib.suppress(ProcessLookupError):
            signal.pidfd_send_signal(foreign_fd, signal.SIGKILL)
        foreign.wait(timeout=WAIT_S)
        os.close(foreign_fd)


def test_ordinary_exit_captures_utf8_cwd_environment_private_regular_files_and_original_argv(
    tmp_path: Path,
) -> None:
    program = """import json,os,stat,sys
row={'pid':os.getpid(),'sid':os.getsid(0),'pgid':os.getpgid(0),'cwd':os.getcwd(),'arg':sys.argv[1],
'env':os.environ['OWNED_SUBPROCESS_VALUE'],
'modes':[stat.S_IMODE(os.fstat(fd).st_mode) for fd in (1,2)],
'regular':[stat.S_ISREG(os.fstat(fd).st_mode) for fd in (1,2)]}
print(json.dumps(row,ensure_ascii=False),flush=True)
print('خطأ محفوظ',file=sys.stderr,flush=True)
raise SystemExit(7)
"""
    command = [sys.executable, "-I", "-X", "utf8", "-c", program, "وسيط"]
    directory = tmp_path / "مسار"
    Path(os.fsdecode(str(directory).encode("utf-8"))).mkdir()
    result = owned.run_owned(
        command, cwd=directory, env={**os.environ, "OWNED_SUBPROCESS_VALUE": "قيمة"}
    )
    assert result.args == command
    assert result.returncode == 7
    assert result.stderr == "خطأ محفوظ\n"
    row = json.loads(result.stdout)
    assert row["pid"] == row["sid"] == row["pgid"]
    assert row["cwd"] == str(directory)
    assert row["arg"] == "وسيط"
    assert row["env"] == "قيمة"
    assert row["modes"] == [0o600, 0o600]
    assert row["regular"] == [True, True]
    with pytest.raises(ChildProcessError):
        os.waitpid(row["pid"], os.WNOHANG)


def test_nonleader_command_preserves_real_nonleader_state_and_original_argv() -> None:
    command = [
        sys.executable,
        "-I",
        "-c",
        "import json,os;print(json.dumps([os.getpid(),os.getsid(0),os.getpgid(0)]))",
    ]
    result = owned.run_owned(command, as_session_leader=False)
    assert result.args == command
    assert result.returncode == 0
    pid, sid, pgid = json.loads(result.stdout)
    assert pid != sid
    assert sid == pgid
    assert exited(pid)


@pytest.mark.parametrize("group", ["inherited-group", "new-group"])
def test_timeout_retires_leader_and_output_retaining_descendant_in_its_actual_session(
    group: str,
) -> None:
    command = [sys.executable, "-I", "-c", FORKING, group, "pause"]
    with pytest.raises(subprocess.TimeoutExpired) as failure:
        owned.run_owned(command, timeout_s=TIMEOUT_SUBJECT_S)
    assert failure.value.cmd == command
    assert failure.value.timeout == TIMEOUT_SUBJECT_S
    assert failure.value.stdout is not None
    row = json.loads(failure.value.stdout)
    assert row["leader"] == row["sid"]
    assert failure.value.stderr == b"original stderr retained\n"
    assert exited(row["leader"])
    assert exited(row["child"])
    with pytest.raises(ChildProcessError):
        os.waitpid(row["leader"], os.WNOHANG)


def test_normal_leader_exit_cleans_lingering_descendant_without_waiting_for_output_eof() -> None:
    command = [sys.executable, "-I", "-c", FORKING, "new-group", "exit"]
    result = owned.run_owned(command)
    assert result.returncode == 7
    row = json.loads(result.stdout)
    assert result.stderr == "original stderr retained\n"
    assert exited(row["child"])
    with pytest.raises(ChildProcessError):
        os.waitpid(row["leader"], os.WNOHANG)


def test_stubborn_session_escalates_to_kill_after_the_cleanup_budget_subject(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The cleanup deadline/escalation itself is the subject, so this test gives
    # that relative timer a short budget rather than waiting a functional30s.
    monkeypatch.setattr(owned, "WAIT_S", TIMEOUT_SUBJECT_S)
    stubborn = FORKING.replace(
        "read,write=os.pipe()", "signal.signal(signal.SIGTERM,signal.SIG_IGN)\nread,write=os.pipe()"
    )
    with pytest.raises(subprocess.TimeoutExpired) as failure:
        owned.run_owned(
            [sys.executable, "-I", "-c", stubborn, "new-group", "pause"],
            timeout_s=TIMEOUT_SUBJECT_S,
        )
    assert failure.value.stdout is not None
    row = json.loads(failure.value.stdout)
    assert exited(row["leader"])
    assert exited(row["child"])


def test_async_handoff_waits_for_actual_setsid_and_preserves_the_transferred_child(
    tmp_path: Path,
) -> None:
    path = tmp_path / "handoff.sock"
    code = """import json,os,socket,sys
leader=os.getpid();child=os.fork()
if child:
    print(json.dumps({'leader':leader,'child':child}),flush=True)
    raise SystemExit(0)
peer=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);peer.connect(sys.argv[1])
peer.sendall((json.dumps({'leader':leader,'child':os.getpid(),'sid':os.getsid(0)})+'\\n').encode())
assert peer.recv(1)==b'd'
os.setsid()
peer.sendall((json.dumps({'child':os.getpid(),'sid':os.getsid(0)})+'\\n').encode())
assert peer.recv(1)==b'q'
peer.close()
"""
    command = [sys.executable, "-I", "-c", code, str(path)]
    child_fd: int | None = None
    leader_fd: int | None = None
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
        server.settimeout(WAIT_S)
        server.bind(str(path))
        server.listen(1)
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(owned.run_owned, command, wait_for_handoff=True)
            try:
                peer, _address = server.accept()
                with peer:
                    peer.settimeout(WAIT_S)
                    with peer.makefile("rb") as reader:
                        before = json.loads(reader.readline())
                        child_fd = os.pidfd_open(before["child"])
                        leader_fd = os.pidfd_open(before["leader"])
                        poller = select.poll()
                        poller.register(leader_fd, select.POLLIN)
                        assert poller.poll(FUNCTIONAL_JOURNAL_WAIT_MS)
                        assert before["sid"] == before["leader"]
                        assert os.getsid(before["child"]) == before["leader"]
                        assert not future.done()
                        peer.sendall(b"d")
                        after = json.loads(reader.readline())
                        assert after["sid"] == after["child"] == before["child"]
                        result = future.result(timeout=WAIT_S)
                        assert result.args == command
                        assert result.returncode == 0
                        assert json.loads(result.stdout) == {
                            "leader": before["leader"],
                            "child": before["child"],
                        }
                        assert not exited(before["child"])
                        peer.sendall(b"q")
                        poller.register(child_fd, select.POLLIN)
                        poller.unregister(leader_fd)
                        assert poller.poll(FUNCTIONAL_JOURNAL_WAIT_MS)
            finally:
                if child_fd is not None:
                    with contextlib.suppress(ProcessLookupError):
                        signal.pidfd_send_signal(child_fd, signal.SIGKILL)
                    os.close(child_fd)
                if leader_fd is not None:
                    os.close(leader_fd)


def test_requested_handoff_that_never_occurs_times_out_and_cleans_the_own_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The handoff deadline itself is the subject, not a worker's production wait.
    monkeypatch.setattr(owned, "WAIT_S", TIMEOUT_SUBJECT_S)
    command = [sys.executable, "-I", "-c", FORKING, "new-group", "exit"]
    with pytest.raises(subprocess.TimeoutExpired) as failure:
        owned.run_owned(command, wait_for_handoff=True)
    assert failure.value.stdout is not None
    row = json.loads(failure.value.stdout)
    assert any("session handoff" in note for note in failure.value.__notes__)
    assert exited(row["child"])
    with pytest.raises(ChildProcessError):
        os.waitpid(row["leader"], os.WNOHANG)


def test_timeout_never_signals_an_unrelated_live_session(tmp_path: Path) -> None:
    marked = tmp_path / "unrelated-was-signalled"
    ready_read, ready_write = os.pipe()
    program = """import os,signal,sys
from pathlib import Path
def stopped(_number,_frame):
    Path(sys.argv[1]).write_text('unexpected signal',encoding='utf-8')
    raise SystemExit(9)
signal.signal(signal.SIGTERM,stopped)
os.write(int(sys.argv[2]),b'x');os.close(int(sys.argv[2]))
signal.pause()
"""
    with tempfile.TemporaryFile(mode="w+b") as output:
        foreign = subprocess.Popen(
            [sys.executable, "-I", "-c", program, str(marked), str(ready_write)],
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=output,
            pass_fds=(ready_write,),
            start_new_session=True,
        )
        descriptor = os.pidfd_open(foreign.pid)
        os.close(ready_write)
        try:
            poller = select.poll()
            poller.register(ready_read, select.POLLIN)
            assert poller.poll(FUNCTIONAL_JOURNAL_WAIT_MS)
            assert os.read(ready_read, 1) == b"x"
            with pytest.raises(subprocess.TimeoutExpired):
                owned.run_owned(
                    [sys.executable, "-I", "-c", FORKING, "new-group", "pause"],
                    timeout_s=TIMEOUT_SUBJECT_S,
                )
            assert foreign.poll() is None
            assert not exited(foreign.pid)
            assert not marked.exists()
        finally:
            with contextlib.suppress(ProcessLookupError):
                signal.pidfd_send_signal(descriptor, signal.SIGKILL)
            foreign.wait(timeout=WAIT_S)
            os.close(descriptor)
            os.close(ready_read)


def test_session_inspection_permission_refusal_is_propagated_and_direct_child_is_reaped(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    marker = tmp_path / "actual-child-pid"

    def denied(_pid: int) -> int:
        raise PermissionError("session inspection denied")

    monkeypatch.setattr(os, "getsid", denied)
    code = """import os,sys
from pathlib import Path
Path(sys.argv[1]).write_text(str(os.getpid()),encoding='utf-8')
"""
    with pytest.raises(PermissionError, match="session inspection denied"):
        owned.run_owned([sys.executable, "-I", "-c", code, str(marker)])
    pid = int(marker.read_text(encoding="utf-8"))
    assert exited(pid)
    with pytest.raises(ChildProcessError):
        os.waitpid(pid, os.WNOHANG)


@pytest.mark.parametrize("timeout", [0.0, -1.0, float("inf"), float("nan")])
def test_invalid_timeout_is_rejected_before_any_process_is_started(timeout: float) -> None:
    with pytest.raises(ValueError, match="finite positive"):
        owned.run_owned([sys.executable, "-I", "-c", "raise SystemExit(0)"], timeout_s=timeout)
