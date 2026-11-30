# ruff: noqa: INP001 -- Existing deploy test namespace; no new package file.
"""Real tape/session/FLOCK handoff with the existing private Linux child owner."""

from __future__ import annotations

import contextlib
import errno
import fcntl
import os
import re
import select
import shlex
import signal
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, cast

import pytest
from deploy.router import restart_tape_recorder as helper
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import _owner_captures, _setup_resources, run_owned
from tests.unit.scaffold.test_public_market_startup import Workers

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence
    from typing import BinaryIO

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
XV = ("binance", "bybit", "okx", "kraken-btc-eth", "kraken-other")
PUBLIC = {
    "live-binance",
    "live-bybit",
    "live-okx",
    "ratios",
    "history",
    "archive",
    "reconcile",
    "deribit",
    "liquidations",
    "mirror",
    "venues",
    "roll",
}
START = Path(__file__).resolve().parents[3] / "deploy/router/start-recorder.sh"
PUBLIC_START = Path(__file__).resolve().parents[3] / "deploy/router/start-public-market.sh"
COMMAND = Path(__file__).resolve().parents[3] / "deploy/router/restart_tape_recorder.py"
TIMEOUT_SUBJECT_S = 0.05
STARTUP_CAPTURE_TAIL = 8192

PEER = """import fcntl,json,os,signal,socket,sys
from pathlib import Path
root=Path(os.environ['TAPE_ROOT'])
mode='tape' if Path(__file__).name=='tape_recorder.py' else 'xv-'+sys.argv[-1]
path=root/('.lock' if mode=='tape' else '.'+mode+'.lock')
def emit(event):
    with socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM) as channel:
        channel.sendto(json.dumps({'event':event,'mode':mode,'pid':os.getpid()}).encode('utf-8'),os.environ['FAKE_PUBLIC_ENDPOINT'])
if os.environ.get('TAPE_BEFORE_LOCK') and mode=='tape':
    emit('prelock')
    with open(os.environ['TAPE_BEFORE_LOCK'],'r',encoding='utf-8') as gate:
        fcntl.flock(gate,fcntl.LOCK_SH)
def stop(_signum,_frame):raise SystemExit(0)
handler=signal.SIG_IGN if os.environ.get('TAPE_IGNORE_TERM')=='1' and mode=='tape' else stop
signal.signal(signal.SIGTERM,handler)
with path.open('a',encoding='utf-8') as lock:
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    lock.truncate(0);lock.write(str(os.getpid())+'\\n');lock.flush()
    emit('ready')
    try:
        while True:signal.pause()
    finally:emit('stopped')
"""


class Rig:
    def __init__(self, root: Path) -> None:
        self.resources = contextlib.ExitStack()
        self.peers: list[Any] = []
        self.command_pids: list[int] = []
        with _setup_resources() as setup:
            self.workers = Workers(root)
            setup.callback(self.close)
            self.paths = helper.Paths(self.workers.recorder, self.workers.data / "tape")
            self.paths.tape.mkdir(parents=True)
            self.workers.install()
            self.python = self.paths.recorder / "venv/bin/python"
            self.python.parent.mkdir(parents=True)
            self.python.symlink_to(sys.executable)
            for name in ("tape_recorder.py", "xv_tops.py"):
                (self.paths.recorder / name).write_text(PEER, encoding="utf-8")
            # Only relocate the original script's volume paths; startup logic stays exact.
            startup = re.sub(
                r"/data/recorder|/data",
                lambda match: (
                    str(self.paths.recorder)
                    if match.group(0) == "/data/recorder"
                    else str(self.workers.data)
                ),
                START.read_text(encoding="utf-8"),
            )
            (self.paths.recorder / "start-recorder.sh").write_text(startup, encoding="utf-8")
            (self.paths.recorder / "start-public-market.sh").write_bytes(PUBLIC_START.read_bytes())
            self.workers.env["TAPE_ROOT"] = str(self.paths.tape)

    def spawn(self, argv: list[str], **extra: str) -> int:
        output, errors = self.resources.enter_context(_owner_captures())
        process = self.workers.owner.popen(
            [os.fsencode(arg) for arg in argv],
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=errors,
            cwd=None,
            env={
                os.fsencode(key): os.fsencode(value)
                for key, value in {**self.workers.env, **extra}.items()
            },
            start_new_session=True,
        )
        self.peers.append(process)
        return process.pid

    def tape(self, **extra: str) -> int:
        pid = self.spawn(
            [str(self.python), "-I", str(self.paths.recorder / "tape_recorder.py")], **extra
        )
        self.workers.observe(lambda rows: any(row["pid"] == pid for row in rows))
        return pid

    def siblings(self) -> dict[str, int]:
        for venue in XV:
            option = "--worker" if venue.startswith("kraken-") else "--venue"
            self.spawn(
                [str(self.python), "-I", str(self.paths.recorder / "xv_tops.py"), option, venue]
            )
        self.workers.start()
        rows = self.workers.observe(
            lambda events: (
                {row["mode"] for row in events if row["event"] == "ready"}
                >= PUBLIC | {"xv-" + venue for venue in XV}
            )
        )
        return {
            row["mode"]: row["pid"]
            for row in rows
            if row["event"] == "ready" and row["mode"] != "tape"
        }

    def popen(
        self,
        command: Sequence[str],
        *,
        stdin: int,
        stdout: BinaryIO,
        stderr: BinaryIO,
        start_new_session: bool,
    ) -> subprocess.Popen[bytes]:
        # Route the real command to the existing private subreaper. PIDs, sessions,
        # locks and pidfd readiness are real; no OS identity or ownership is mocked.
        process = self.workers.owner.popen(
            [os.fsencode(arg) for arg in command],
            stdin=stdin,
            stdout=stdout,
            stderr=stderr,
            cwd=None,
            env={os.fsencode(key): os.fsencode(value) for key, value in self.workers.env.items()},
            start_new_session=start_new_session,
        )
        self.command_pids.append(process.pid)
        return cast("subprocess.Popen[bytes]", process)

    def close(self) -> None:
        try:
            self.workers.stop()
            for process in self.peers:
                process.wait(timeout=WAIT_S)
        finally:
            try:
                self.workers.close()
            finally:
                self.resources.close()


@pytest.fixture
def rig(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Rig]:
    result = Rig(tmp_path)
    monkeypatch.setattr(subprocess, "Popen", result.popen)
    capture_number = 0

    @contextlib.contextmanager
    def startup_capture() -> Iterator[BinaryIO]:
        nonlocal capture_number
        roles = ("stdout", "stderr")
        role = roles[capture_number % len(roles)]
        capture_number += 1
        with tempfile.TemporaryFile() as stream:
            try:
                yield stream
            except BaseException as original:
                try:
                    stream.flush()
                    size = stream.seek(0, os.SEEK_END)
                    stream.seek(max(0, size - STARTUP_CAPTURE_TAIL))
                    tail = stream.read(STARTUP_CAPTURE_TAIL)
                    original.add_note(
                        f"actual startup {role}: total_bytes={size}; bounded_tail={tail!r}"
                    )
                except (OSError, ValueError) as capture_error:
                    original.add_note(f"actual startup {role} capture failed: {capture_error!r}")
                raise

    monkeypatch.setattr(helper, "tempfile", SimpleNamespace(TemporaryFile=startup_capture))
    try:
        yield result
    finally:
        result.close()


def assert_live(pids: Sequence[int]) -> None:
    for pid in pids:
        descriptor = os.pidfd_open(pid)
        try:
            assert not select.select([descriptor], [], [], 0)[0]
        finally:
            os.close(descriptor)


def test_tape_only_reload_physically_joins_old_and_preserves_five_xv_and_seven_public(
    rig: Rig,
) -> None:
    pid = rig.tape()
    siblings = rig.siblings()
    old = os.pidfd_open(pid)
    try:
        result = helper.restart(rig.paths, wait_s=WAIT_S)
        assert result.old_pid == pid
        assert result.new_pid != pid
        assert select.select([old], [], [], 0)[0]
        assert "recorder started" in result.startup_stdout.splitlines()
        assert_live([result.new_pid, *siblings.values()])
        assert len(rig.command_pids) == 1
    finally:
        os.close(old)


def test_wrong_actual_pid_in_lock_refuses_before_signalling_or_starting(rig: Rig) -> None:
    tape = rig.tape()
    wrong = rig.spawn(
        [str(rig.python), "-I", str(rig.paths.recorder / "xv_tops.py"), "--venue", "binance"]
    )
    rig.workers.observe(lambda rows: any(row["pid"] == wrong for row in rows))
    # The live tape keeps its FLOCK; only the PID line it wrote now names another live process.
    rig.paths.lock.write_text(f"{wrong}\n", encoding="utf-8")
    with pytest.raises(helper.RestartRefusedError, match="standalone tape owner"):
        helper.restart(rig.paths, wait_s=WAIT_S)
    assert_live([tape, wrong])
    assert not rig.command_pids


def test_prelock_actual_tape_refuses_without_signal_and_can_acquire_its_lock_later(
    rig: Rig,
) -> None:
    path = rig.paths.recorder / "before-tape.lock"
    with path.open("a", encoding="utf-8") as gate:
        fcntl.flock(gate, fcntl.LOCK_EX)
        pid = rig.tape(TAPE_BEFORE_LOCK=str(path))
        try:
            with pytest.raises(FileNotFoundError):
                helper.restart(rig.paths, wait_s=WAIT_S)
            assert_live([pid])
            assert not rig.command_pids
        finally:
            fcntl.flock(gate, fcntl.LOCK_UN)
        rig.workers.observe(
            lambda rows: any(row["pid"] == pid and row["event"] == "ready" for row in rows)
        )


def test_term_timeout_keeps_actual_old_tape_and_does_not_start_replacement(rig: Rig) -> None:
    pid = rig.tape(TAPE_IGNORE_TERM="1")
    descriptor = os.pidfd_open(pid)
    try:
        # The subject is this operational bound; the real peer ignores TERM.
        # Functional setup and physical fixture cleanup retain the shared wait.
        with pytest.raises(helper.RestartRefusedError, match="did not physically exit"):
            helper.restart(rig.paths, wait_s=TIMEOUT_SUBJECT_S)
        assert_live([pid])
        assert not rig.command_pids
    finally:
        try:
            signal.pidfd_send_signal(descriptor, signal.SIGKILL)
            assert select.select([descriptor], [], [], WAIT_S)[0]
        finally:
            os.close(descriptor)


def test_concurrent_reloads_produce_one_actual_new_owner(rig: Rig) -> None:
    rig.tape()
    siblings = rig.siblings()
    with ThreadPoolExecutor(max_workers=2) as executor:
        pending = [executor.submit(helper.restart, rig.paths, wait_s=WAIT_S) for _ in range(2)]
        results = []
        refusals = []
        for job in pending:
            try:
                results.append(job.result(timeout=WAIT_S))
            except (OSError, helper.RestartRefusedError) as error:
                refusals.append(error)
    assert len(results) == 1
    assert len(refusals) == 1
    assert len(rig.command_pids) == 1
    assert_live([results[0].new_pid, *siblings.values()])


def test_nonzero_original_start_with_live_same_session_child_joins_child_before_error(
    rig: Rig,
) -> None:
    rig.tape()
    script = rig.paths.recorder / "start-recorder.sh"
    child_pid = rig.paths.recorder / "held-child.pid"
    script.write_text(
        f"#!/bin/sh\nsleep 300 &\nprintf '%s' $! > '{child_pid}'\nexit 7\n", encoding="utf-8"
    )
    with pytest.raises(helper.RestartRefusedError, match="did not report"):
        helper.restart(rig.paths, wait_s=WAIT_S)
    child = int(child_pid.read_text(encoding="utf-8"))
    try:
        descriptor = os.pidfd_open(child)
    except ProcessLookupError:
        pass
    else:
        try:
            assert select.select([descriptor], [], [], 0)[0]
        finally:
            os.close(descriptor)
    assert len(rig.command_pids) == 1


def test_help_is_metadata_only_and_needs_no_runtime_pid() -> None:
    result = run_owned([sys.executable, "-I", str(COMMAND), "--help"], timeout_s=WAIT_S)
    assert result.returncode == 0, result.stderr
    assert "/data/tape/.lock" in result.stdout


def test_initial_start_pidfd_failure_joins_real_same_session_different_group_child(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig.tape()
    code = """import json,os,signal,socket
child=os.fork()
if child==0:
    os.setpgid(0,0)
    with socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM) as channel:
        channel.sendto(json.dumps({'event':'different-pgrp-ready','mode':'held',
            'pid':os.getpid()}).encode('utf-8'),os.environ['FAKE_PUBLIC_ENDPOINT'])
while True:signal.pause()
"""
    compile(code, "<actual-different-pgrp-child>", "exec")
    (rig.paths.recorder / "start-recorder.sh").write_text(
        f"#!/bin/sh\nexec {shlex.quote(str(rig.python))} -I -c {shlex.quote(code)}\n",
        encoding="utf-8",
    )
    actual_pidfd_open = os.pidfd_open
    retained: list[int] = []
    failed = False

    def refuse_initial(command_pid: int, flags: int = 0) -> int:
        nonlocal failed
        if command_pid in rig.command_pids and not failed:
            failed = True
            rows = rig.workers.observe(
                lambda events: any(row["event"] == "different-pgrp-ready" for row in events)
            )
            child = next(row["pid"] for row in rows if row["event"] == "different-pgrp-ready")
            descriptor = actual_pidfd_open(child)
            retained.append(descriptor)
            assert os.getsid(child) == command_pid
            assert os.getpgid(child) == child
            assert child != command_pid
            raise OSError(errno.EMFILE, "initial startup pidfd allocation refused")
        return actual_pidfd_open(command_pid, flags)

    monkeypatch.setattr(os, "pidfd_open", refuse_initial)
    try:
        with pytest.raises(OSError, match="initial startup pidfd allocation refused"):
            helper.restart(rig.paths, wait_s=WAIT_S)
        assert failed
        assert len(retained) == 1
        assert select.select(retained, [], [], 0)[0] == retained
    finally:
        for descriptor in retained:
            try:
                with contextlib.suppress(ProcessLookupError):
                    signal.pidfd_send_signal(descriptor, signal.SIGKILL)
                assert select.select([descriptor], [], [], WAIT_S)[0]
            finally:
                os.close(descriptor)
