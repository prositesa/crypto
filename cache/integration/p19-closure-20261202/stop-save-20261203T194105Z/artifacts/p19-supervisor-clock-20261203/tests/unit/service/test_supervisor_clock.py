"""UNRUN actual parent/child Unix/pidfd controls; ordinary role UID values are DATA.

The positive channel uses the original Supervisor and its real _fork_exec child.
No installed IMAGE/UID1001/PID1, BootClockGate completion or S11 is qualified.
"""

from __future__ import annotations

import json
import os
import select
import selectors
import signal
import socket
import sys
from contextlib import closing, suppress
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import supervisor as sup

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import DescendantOwner, run_owned
from tests.unit.deploy.test_supervisor import runtime as runtime  # noqa: PLC0414 -- Existing fixture.
from trader.sys.service import supervisor_clock as subject
from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Iterator

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original Linux Unix and pidfd")
_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
_ROOT = Path(__file__).resolve().parents[3]
_CLIENT = r"""import asyncio,errno,json,os,sys
from pathlib import Path
sys.path[:0]=[sys.argv[1],str(Path(sys.argv[1])/'src')]
from trader.sys.service import supervisor_clock as subject
from trader_domain.clock import SystemClock
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
subject._RUN=Path(sys.argv[2])
subject._SUPERVISOR_UID=os.geteuid()
subject._CORE_GID=os.getegid()
mode=sys.argv[3]
class Clock:
    def __init__(self): self.original=SystemClock();self.extra=0
    def now_utc(self): return self.original.now_utc()
    def now_utc_ns(self): return self.original.now_utc_ns()
    def monotonic_ns(self): return self.original.monotonic_ns()+self.extra
clock=Clock()
if mode=='late':
    decode=subject._decode
    def after_actual_decode(raw,now):
        result=decode(raw,now)
        clock.extra=FUNCTIONAL_JOURNAL_WAIT_MS*1_000_000+1
        return result
    subject._decode=after_actual_decode
if mode=='cancel-close':
    reply=subject.NativeSupervisorClock._reply
    async def cancel_after_connection(self,*args):
        task=asyncio.current_task()
        asyncio.get_running_loop().call_soon(task.cancel)
        await asyncio.sleep(0)
        return await reply(self,*args)
    subject.NativeSupervisorClock._reply=cancel_after_connection
    close=subject._Endpoint.close
    def actual_close_then_report(self):
        close(self)
        raise OSError(errno.EIO,'actual directory close report')
    subject._Endpoint.close=actual_close_then_report
def leaves(error):
    if isinstance(error,BaseExceptionGroup):
        return [item for child in error.exceptions for item in leaves(child)]
    return [type(error).__name__]
async def main():
    before=set(os.listdir('/proc/self/fd'))
    source=subject.NativeSupervisorClock(clock)
    deadline=clock.monotonic_ns()+FUNCTIONAL_JOURNAL_WAIT_MS*1_000_000
    try:
        if mode=='foreign-purpose':
            reader,writer=await asyncio.open_unix_connection(str(subject._RUN/'clock.sock'))
            try:
                writer.write(b'{"verb":"restart","service":"core"}\n')
                await writer.drain();writer.write_eof()
                assert await asyncio.wait_for(reader.read(),FUNCTIONAL_JOURNAL_WAIT_MS/1000)==b''
                result={'foreign':'refused'}
            finally:
                writer.close();await writer.wait_closed()
        else:
            value=await source.read(deadline_ns=deadline)
            result={'floor':value.floor_utc_ns,'status':value.clock_mark}
    except BaseException as error:
        result={'errors':leaves(error)}
    assert set(os.listdir('/proc/self/fd'))==before
    print(json.dumps(result,separators=(',',':')),flush=True)
asyncio.run(main())
"""


@pytest.fixture
def clock_owner(
    runtime: sup.Supervisor, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[sup.Supervisor]:
    # Expected roles/path DATA only. Kernel credentials, waitid/pidfd and I/O stay real.
    assert os.geteuid() == os.getegid()
    directory = tmp_path / "clock-read"
    directory.mkdir(mode=0o750)
    directory.chmod(0o750)
    monkeypatch.setattr(sup, "CLOCK_RUN", directory)
    monkeypatch.setattr(sup, "CLOCK_ROOT_UID", os.geteuid())
    monkeypatch.setattr(sup, "CORE_UID", os.geteuid())
    owner = sup.SafeDirectory(directory, os.geteuid())
    runtime.clock = sup.NativeClock()
    runtime.listen_clock(owner)
    try:
        yield runtime
    finally:
        try:
            runtime._close_clock_channel()
        finally:
            owner.close()


def _child_result(owner: sup.Supervisor, mode: str) -> dict[str, object]:  # noqa: PLR0912, PLR0915 -- One real child, selector, capture and unconditional bounded reap.
    compile(_CLIENT, "<original-clock-client>", "exec")
    child = sup._fork_exec(
        (sys.executable, "-I", "-X", "utf8", "-c", _CLIENT, str(_ROOT), str(sup.CLOCK_RUN), mode),
        _ROOT,
        {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
        None,
        track_pidfd=True,
    )
    assert child.pid_fd is not None
    row = owner.services["core"]
    row.child, row.state = child, sup.State.RUNNING
    clock = SystemClock()
    deadline = clock.monotonic_ns() + _WAIT_NS
    ended, reaped, output = False, False, bytearray()
    log, terminal = object(), object()
    try:
        owner.selector.register(child.log_fd, selectors.EVENT_READ, log)
        owner.selector.register(child.pid_fd, selectors.EVENT_READ, terminal)
        while not ended:
            remaining = deadline - clock.monotonic_ns()
            assert remaining > 0, "original clock child exceeded the functional wait"
            for key, _events in owner.selector.select(remaining / 1_000_000_000):
                if key.data is log:
                    piece = os.read(child.log_fd, 65536)
                    output.extend(piece)
                    if not piece:
                        owner.selector.unregister(child.log_fd)
                elif key.data is terminal:
                    ended = True
                else:
                    owner._dispatch_event(key.data)
            assert len(output) <= 65536
        while True:
            try:
                piece = os.read(child.log_fd, 65536)
            except BlockingIOError:
                break
            if not piece:
                break
            output.extend(piece)
        assert os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is not None
        _pid, status = os.waitpid(child.pid, 0)
        reaped = True
        assert os.waitstatus_to_exitcode(status) == 0, output.decode("utf-8", errors="replace")
        owner._clock_prune()
        assert not owner._clock_reads
        assert row.kill_at is None
        assert owner.stopping_at is None
        value: object = json.loads(output)
        assert type(value) is dict
        return cast("dict[str, object]", value)
    finally:
        if not reaped:
            if not ended:
                signal.pidfd_send_signal(child.pid_fd, signal.SIGKILL)
                assert select.select([child.pid_fd], [], [], FUNCTIONAL_JOURNAL_WAIT_MS / 1000)[0]
            os.waitpid(child.pid, 0)
        row.child = None
        for descriptor in (child.log_fd, child.pid_fd):
            with suppress(KeyError):
                owner.selector.unregister(descriptor)
            os.close(descriptor)


@pytest.mark.parametrize("floor", [None, 0, 1234567890123456789])
def test_original_supervisor_and_real_owned_client_distinguish_confirmed_floor(
    clock_owner: sup.Supervisor, floor: int | None
) -> None:
    if floor is not None:
        clock_owner._persist(clock_owner.clock.mono_ns(), floor)
    assert _child_result(clock_owner, "read") == {"floor": floor, "status": "OK"}


def test_original_read_channel_cannot_restart_owned_core(clock_owner: sup.Supervisor) -> None:
    assert _child_result(clock_owner, "foreign-purpose") == {"foreign": "refused"}


def test_actual_reply_decode_cannot_outlive_original_caller_deadline(
    clock_owner: sup.Supervisor,
) -> None:
    assert _child_result(clock_owner, "late") == {"errors": ["SupervisorClockUnavailableError"]}


def test_actual_connection_cancel_and_actual_close_error_are_both_retained(
    clock_owner: sup.Supervisor,
) -> None:
    result = _child_result(clock_owner, "cancel-close")
    assert result == {"errors": ["CancelledError", "OSError"]}


def test_native_peer_with_wrong_parent_pid_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "clock.sock"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(path))
        listener.listen(1)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.connect(str(path))
            peer, _address = listener.accept()
            try:
                monkeypatch.setattr(subject, "_RUN", tmp_path)
                monkeypatch.setattr(subject, "_SUPERVISOR_UID", os.geteuid())
                with pytest.raises(ValueError, match="parent peer"):
                    subject.NativeSupervisorClock._peer(connection, os.getpid() + 1)
            finally:
                peer.close()


@pytest.mark.parametrize("floor", [True, "OK", -1])
def test_closed_reply_never_casts_status_or_boolean_into_floor(floor: object) -> None:
    raw = (
        json.dumps(
            {"schema": 1, "ts_mono_ns": 0, "clock_mark": "OK", "clock_floor_utc_ns": floor}
        ).encode()
        + b"\n"
    )
    with pytest.raises(ValueError, match="confirmed clock floor"):
        subject._decode(raw, 0)


_PARENT_EXIT = r'''import os,sys,io,json,selectors
from pathlib import Path
sys.path[:0]=[sys.argv[1],str(Path(sys.argv[1])/'src')]
from deploy.router import supervisor as sup
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_domain.clock import SystemClock
root=Path(sys.argv[2])
sup.CLOCK_RUN=root/'clock-read'
sup.CLOCK_ROOT_UID=sup.CORE_UID=os.geteuid()
dirs=[]
for name in ('run','logs','state','heartbeat','clock-read'):
    path=root/name;path.mkdir(mode=0o750 if name=='clock-read' else 0o700)
    path.chmod(0o750 if name=='clock-read' else 0o700)
    dirs.append(sup.SafeDirectory(path,os.geteuid()))
run,logs,state,heartbeat,channel=dirs
keys=sup.KeyPayload(bytearray())
owner=sup.Supervisor((sup.ServiceSpec('sshd',('/usr/bin/true',),root),
    sup.core_service(root,root/'unused-DATA',())),clock=sup.NativeClock(),keys=keys,
    run=run,logs=sup.LogSink(logs,keys,io.StringIO()),state=state,heartbeat=heartbeat,
    build_utc_ns=0,watchdog_poll_s=None)
owner.listen_clock(channel)
_WITNESS = r"""import asyncio,json,os,socket,sys
from pathlib import Path
sys.path[:0]=[sys.argv[1],str(Path(sys.argv[1])/'src')]
from trader.sys.service import supervisor_clock as subject
from trader_domain.clock import SystemClock
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
subject._RUN=Path(sys.argv[2]);subject._SUPERVISOR_UID=os.geteuid();subject._CORE_GID=os.getegid()
control=socket.socket(socket.AF_UNIX,socket.SOCK_SEQPACKET)
control.settimeout(FUNCTIONAL_JOURNAL_WAIT_MS/1000);control.connect(sys.argv[3])
reply=subject.NativeSupervisorClock._reply
async def connected(self,*args):
    print('CONNECTED',flush=True)
    return await reply(self,*args)
subject.NativeSupervisorClock._reply=connected
async def main():
    before=set(os.listdir('/proc/self/fd'));clock=SystemClock()
    try:
        deadline=clock.monotonic_ns()+FUNCTIONAL_JOURNAL_WAIT_MS*1_000_000
        await subject.NativeSupervisorClock(clock).read(deadline_ns=deadline)
    except subject.SupervisorClockUnavailableError as error:
        cause=error.__cause__
        assert isinstance(cause,ValueError) and 'parent retired' in str(cause)
    else:raise AssertionError('dead original parent returned a clock fact')
    assert set(os.listdir('/proc/self/fd'))==before
asyncio.run(main())
control.sendall(b'PARENT_RETIRED_NO_FD_LEAK');control.close()
"""
compile(_WITNESS,'<clock-parent-retirement-witness>','exec')
command=(sys.executable,'-I','-X','utf8','-c',_WITNESS,sys.argv[1],
         str(sup.CLOCK_RUN),sys.argv[3])
child=sup._fork_exec(command,root,{'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'},
                     None,track_pidfd=True)
owner.services['core'].child=child
owner.services['core'].state=sup.State.RUNNING
log=object();owner.selector.register(child.log_fd,selectors.EVENT_READ,log)
clock=SystemClock();deadline=clock.monotonic_ns()+FUNCTIONAL_JOURNAL_WAIT_MS*1_000_000
capture=bytearray()
while b'CONNECTED\n' not in capture:
    left=deadline-clock.monotonic_ns();assert left>0
    for key,_ in owner.selector.select(left/1_000_000_000):
        if key.data is log:
            piece=os.read(child.log_fd,8192);assert piece
            capture.extend(piece);assert len(capture)<=8192
        elif isinstance(key.data,sup._ClockRead) and key.data.response is not None:
            owner.selector.unregister(key.fileobj) # Hold without a writable-FD busy spin.
        else:owner._dispatch_event(key.data)
os._exit(0) # Deliberate real parent exit; original DescendantOwner retains the orphan.
'''


def test_actual_launch_parent_exit_wakes_held_pidfd_and_refuses_fact(tmp_path: Path) -> None:
    import ast  # noqa: PLC0415 -- Compile both selected child programs before their Linux execution.

    compile(_PARENT_EXIT, "<clock-original-parent-exit>", "exec")
    tree = ast.parse(_PARENT_EXIT)
    witness = next(
        node.value.value
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "_WITNESS" for target in node.targets)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    )
    compile(witness, "<clock-parent-retirement-witness>", "exec")
    root = tmp_path / "parent-case"
    root.mkdir(mode=0o700)
    control = tmp_path / "parent-result.sock"
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as listener:
        listener.bind(str(control))
        listener.listen(1)
        listener.settimeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        with closing(DescendantOwner()) as owner:
            result = run_owned(
                [
                    sys.executable,
                    "-I",
                    "-X",
                    "utf8",
                    "-c",
                    _PARENT_EXIT,
                    str(_ROOT),
                    str(root),
                    str(control),
                ],
                owner=owner,
                timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
            )
            assert result.returncode == 0, result.stderr
            connection, _address = listener.accept()
            with connection:
                connection.settimeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                assert connection.recv(1024) == b"PARENT_RETIRED_NO_FD_LEAK"
