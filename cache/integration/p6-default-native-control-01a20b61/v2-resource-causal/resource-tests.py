# Additional ordinary Linux controls; no Root/1010/1002 identity is simulated.

from functools import partial
import select
import sys


def _ordinary_launch_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[kernel.KeyPayload, list[int]]:
    """Original pipe/fork mechanics with physically ordinary own-UID test DATA.

    Only this unit producer gives the pipe its actual uid1000 custody. No getuid,
    setpriv, native role admission, Source17 or protected case is replaced.
    """
    script = tmp_path / "ordinary-child.py"
    script.write_text("import os\nassert os.getuid() == " + str(os.getuid()) + "\nos.close(3)\n", encoding="ascii")
    monkeypatch.setattr(control, "PYTHON", Path(sys.executable))
    monkeypatch.setattr(control, "ENTRY", script)
    keys = kernel.KeyPayload(bytearray(b"declared ordinary pipe DATA\n"))
    original = keys.pipe
    retained: list[int] = []

    def own_pipe(*, uid: int) -> int:
        assert uid == 0  # Production's fixed selector stays unchanged.
        descriptor = original(uid=os.getuid())
        assert os.fstat(descriptor).st_uid == os.getuid()
        retained.append(descriptor)
        return descriptor

    monkeypatch.setattr(keys, "pipe", own_pipe)
    return keys, retained


def test_launch_key_pipe_close_failure_retains_actual_kernel_debt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    keys, retained = _ordinary_launch_data(tmp_path, monkeypatch)
    before_debt = tuple(kernel._SPAWN_CLEANUP_DEBT)
    real_close = os.close
    parent = os.getpid()
    primary = OSError(errno.EIO, "declared retained input close failure")
    attempts: list[int] = []

    def refuse_input(descriptor: int) -> None:
        if os.getpid() == parent and retained and descriptor == retained[0]:
            attempts.append(descriptor)
            raise primary  # Deliberately before the real syscall: actual FD remains owned/live.
        real_close(descriptor)

    monkeypatch.setattr(os, "close", refuse_input)
    try:
        with pytest.raises(OSError, match="declared retained input close failure") as observed:
            control._launch("owner", keys)
        assert observed.value is primary
        assert attempts == retained
        descriptor = retained[0]
        assert os.fstat(descriptor).st_uid == os.getuid()
        assert ("fd", descriptor) in kernel._SPAWN_CLEANUP_DEBT[len(before_debt):]
        assert vars(primary).get("spawn_cleanup_unconfirmed")
    finally:
        monkeypatch.setattr(os, "close", real_close)
        # This declared injection never invoked close on this real held pipe.
        # Verify custody again before retiring only our known descriptor/debt.
        for descriptor in retained:
            assert os.fstat(descriptor).st_uid == os.getuid()
            real_close(descriptor)
        own = {("fd", descriptor) for descriptor in retained}
        kernel._SPAWN_CLEANUP_DEBT[:] = [row for row in kernel._SPAWN_CLEANUP_DEBT if row not in own]
        assert tuple(kernel._SPAWN_CLEANUP_DEBT) == before_debt
        keys.close()


def test_launch_key_pipe_real_close_healthy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    keys, retained = _ordinary_launch_data(tmp_path, monkeypatch)
    before = tuple(kernel._SPAWN_CLEANUP_DEBT)
    child = control._launch("owner", keys)
    try:
        assert len(retained) == 1
        _closed(retained[0])
        descriptor = child.child.pid_fd
        assert descriptor is not None
        assert select.select([descriptor], [], [], WAIT)[0] == [descriptor]
    finally:
        control.close_all((child.close, keys.close), sys.exception())
    assert tuple(kernel._SPAWN_CLEANUP_DEBT) == before


def test_reported_child_finishes_real_cleanup_before_wait_only_join(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    report = tmp_path / "reported"
    release = tmp_path / "release"
    cleaned = tmp_path / "cleaned"
    script = tmp_path / "reporting-child.py"
    # Real ordinary owned child and a real post-report cleanup barrier. It uses
    # its actual UID/session; there is no pretend native success or fake Child.
    script.write_text(
        "import os,pathlib,select,time\n"
        + "pathlib.Path(" + repr(str(report)) + ").write_bytes(b'reported')\n"
        + "limit=time.monotonic()+" + repr(WAIT) + "\n"
        + "while not pathlib.Path(" + repr(str(release)) + ").exists():\n"
        + " if time.monotonic()>=limit: raise SystemExit(79)\n"
        + " select.select([],[],[],0.01)\n"
        + "pathlib.Path(" + repr(str(cleaned)) + ").write_bytes(b'actual cleanup finished')\n",
        encoding="ascii",
    )
    native = kernel._fork_exec((sys.executable, "-I", "-B", str(script)), Path("/"), control.ENV, None, track_pidfd=True)
    child = control.OwnedChild(native)
    children = [child]
    monkeypatch.setattr(control, "CANCEL_REPORT", report)
    result: list[BaseException] = []
    done = threading.Event()

    def finish() -> None:
        try:
            control._finish_reported_child(child, children)
        except BaseException as failure:
            result.append(failure)
        finally:
            done.set()

    worker = threading.Thread(target=finish)
    worker.start()
    try:
        deadline = kernel.NativeClock.mono_ns() + control.WAIT_NS
        while not report.exists():
            control._sleep_tick(deadline)
        assert not done.wait(0.05)  # This short wait is the deterministic race SUBJECT.
        assert not cleaned.exists()
        release.write_bytes(b'release actual cleanup')
        assert done.wait(WAIT)
        assert not result
        assert cleaned.read_bytes() == b'actual cleanup finished'
        assert not children
    finally:
        release.touch(exist_ok=True)
        worker.join(WAIT)
        assert not worker.is_alive()
        # The helper owns retirement once started. On its initiating failure the
        # original real pidfd/log FD cleanup path must have run; never retry a
        # retired ambiguous FD number or signal a foreign/recycled numeric PID.
