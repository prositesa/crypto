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

import pytest

from tests.support import owned_subprocess as owned
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
TIMEOUT_SUBJECT_S = 1.0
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


def test_real_two_term_reentrancy_inside_event_condition_captures_native_stack() -> None:
    code = """import faulthandler,os,signal,sys,threading
critical=threading.Event();notify=critical.set;count=0
def controlled(_signum,_frame):
    global count
    count+=1
    os.write(int(sys.argv[1]),b't')
    if count==1:os.read(int(sys.argv[2]),1)
    notify()
signal.signal(signal.SIGTERM,controlled)
faulthandler.register(signal.SIGUSR1,all_threads=True)
with critical._cond:
    os.write(int(sys.argv[1]),b'r')
    while count<2:signal.pause()
"""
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
                    # Deliver TERM1 after ready and TERM2 after its handler's ACK.
                    signal.pidfd_send_signal(descriptor, signal.SIGTERM)
            os.write(release_write, b"x")
            assert not select.select([descriptor], [], [], 0)[0]
            signal.pidfd_send_signal(descriptor, signal.SIGUSR1)
            trace = ""
            with (
                owned._timer(WAIT_S) as deadline,
                owned._timer(owned.HANDOFF_TICK_S, interval=owned.HANDOFF_TICK_S) as tick,
            ):
                poller = select.poll()
                poller.register(deadline, select.POLLIN)
                poller.register(tick, select.POLLIN)
                while True:
                    errors.seek(0)
                    trace = errors.read().decode("utf-8", errors="replace")
                    if (
                        "in set" in trace
                        and "in __enter__" in trace
                        and trace.count("in controlled") >= 2
                    ):
                        break
                    events = poller.poll()
                    if any(fd == deadline for fd, _event in events):
                        break
                    os.read(tick, owned.TIMER_BYTES)
            # Raw evidence precedes assertions and cleanup; pytest cannot prune it.
            sys.stdout.write("REENTRANT-STACK " + json.dumps({"trace": trace}) + "\n")
            sys.stdout.flush()
            assert "in set" in trace
            assert "in __enter__" in trace
            assert trace.count("in controlled") >= 2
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
