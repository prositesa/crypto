"""Draft additions only; do not apply while ROOT freezes the baseline test file."""

# Integration imports: fcntl, selectors, socket, stat, sys, Iterator(TYPE_CHECKING),
# brain_spawn_helper as helper. All function references to new APIs are deferred.

_BARRIER_MARKER = b"brain-helper-ready-v1\n"


def _armed(descriptor: int) -> None:
    data = bytearray()
    while len(data) < 6:
        assert select.select([descriptor], [], [], 5)[0], "fixture child did not arm signal handler"
        part = os.read(descriptor, 6 - len(data))
        assert part
        data.extend(part)
    assert data == b"ARMED\n"


def _wait_child(child: sup.Child) -> None:
    descriptor = os.pidfd_open(child.pid, 0)
    try:
        poller = select.poll()
        poller.register(descriptor, select.POLLIN)
        assert poller.poll(5000), "owned fixture process death deadline"
    finally:
        os.close(descriptor)


def _kill_child(child: sup.Child) -> None:
    try:
        os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
    except ChildProcessError:
        return
    with suppress(ProcessLookupError):
        os.killpg(child.pid, signal.SIGKILL)
    with suppress(ChildProcessError):
        os.waitpid(child.pid, 0)


@pytest.fixture
def barrier_owner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[sup.Supervisor]:
    directories = []
    for name in ("run", "logs", "state"):
        path = tmp_path / name
        path.mkdir(mode=0o700)
        directories.append(sup.SafeDirectory(path, os.geteuid()))
    run, logs, state = directories
    keys = sup.KeyPayload(bytearray())
    specs = (
        sup.ServiceSpec("sshd", ("/fixture/ssh",), Path("/")),
        sup.ServiceSpec("brain-helper", ("/fixture/helper", "--ready-fd", "4"), Path("/")),
        sup.ServiceSpec("attestd", ("/fixture/attestd",), Path("/"), (1110,)),
        sup.ServiceSpec("runner@codex_cli", ("/fixture/runner",), Path("/"), (1110,)),
    )
    owner = sup.Supervisor(
        specs, clock=Clock(), keys=keys, run=run, logs=sup.LogSink(logs, keys, io.StringIO()),
        state=state, heartbeat=None, build_utc_ns=0, watchdog_poll_s=None,
        helper_cleanup_timeout_ms=120000, jitter=lambda: 1.0,
    )
    endpoint = tmp_path / "helper.sock"
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.bind(str(endpoint))
    endpoint.chmod(0o660)
    listener.listen(1)

    def owned_test_endpoint() -> tuple[int, tuple[int, ...]]:
        # Declared DATA path/owner profile, all actual native file metadata.
        info = endpoint.lstat()
        if (
            not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.geteuid()
            or info.st_gid != os.getegid() or stat.S_IMODE(info.st_mode) != 0o660
        ):
            raise sup.SupervisorError("synthetic endpoint custody refused")
        descriptor = os.open(endpoint, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
        stamp = sup._helper_file_identity(info)
        assert sup._helper_file_identity(os.fstat(descriptor)) == stamp
        return descriptor, stamp

    monkeypatch.setattr(sup, "_helper_endpoint", owned_test_endpoint)
    try:
        yield owner
    finally:
        if owner._helper_barrier is not None:
            owner._helper_barrier.close()
            owner._helper_barrier = None
        for row in owner.services.values():
            child = row.child
            if child is not None:
                _kill_child(child)
                owner._close_log(row)
                sup._close_child_channels(child)
                row.child = None
        owner.close()
        listener.close()
        for directory in reversed(directories):
            directory.close()


def _fixture_child(
    owner: sup.Supervisor, name: str, *, payload: bytes = _BARRIER_MARKER,
    ignore_term: bool = False,
) -> sup.Child:
    # ARMED is only a test scheduling fence, never the production readiness marker.
    program = (
        "import os,signal\n"
        "def acknowledge(number,frame):\n"
        f" os.write(4,bytes.fromhex('{payload.hex()}'))\n"
        " os.close(4)\n"
        "signal.signal(signal.SIGUSR1,acknowledge)\n"
        + ("signal.signal(signal.SIGTERM,signal.SIG_IGN)\n" if ignore_term else "")
        + "print('ARMED',flush=True)\nwhile True: signal.pause()\n"
    )
    row = owner.services[name]
    arguments = ((sys.executable, "-I", "-c", program), owner.run_dir.path,
                 row.spec.environment(), None)
    child = sup._fork_exec(*arguments, ready_fd=4) if name == "brain-helper" else sup._fork_exec(*arguments)
    row.child, row.state, row.started = child, sup.State.RUNNING, owner.clock.mono_ns()
    owner.selector.register(child.log_fd, selectors.EVENT_READ, row)
    if name == "brain-helper":
        owner._helper_barrier = sup._HelperBarrier(child, owner._helper_deadline(row.started))
    _armed(child.log_fd)
    return child


def _acknowledge(owner: sup.Supervisor, child: sup.Child) -> None:
    assert child.ready_fd is not None
    os.kill(child.pid, signal.SIGUSR1)
    for _ in range(3):
        if child.ready_fd is None:
            break
        assert select.select([child.ready_fd], [], [], 5)[0], "owned marker/EOF deadline"
        owner._helper_tick(owner.clock.mono_ns())


def test_supervisor_holds_consumers_until_owned_helper_generation_ready(
    barrier_owner: sup.Supervisor,
) -> None:
    owner = barrier_owner
    child = _fixture_child(owner, "brain-helper")
    assert child.pid_fd is not None
    assert child.ready_fd is not None
    assert os.get_blocking(child.ready_fd) is False
    assert os.get_inheritable(child.ready_fd) is False
    assert owner._helper_allows("sshd", 0)
    assert not owner._helper_allows("attestd", 0)
    assert not owner._helper_allows("runner@codex_cli", 0)
    _acknowledge(owner, child)
    assert owner._helper_allows("attestd", 0)
    assert owner._helper_allows("runner@codex_cli", 0)
    assert child.ready_fd is None
    assert owner._helper_barrier is not None
    assert owner._helper_barrier.child is child
    assert owner._helper_barrier.endpoint_fd is not None


@pytest.mark.parametrize(
    ("kind", "payload"),
    [("empty", b""), ("partial", b"brain-helper-ready-v1"),
     ("wrong", b"not-ready\n"), ("extra", b"brain-helper-ready-v1\nx")],
)
def test_partial_wrong_extra_ack_never_releases_consumers(
    barrier_owner: sup.Supervisor, kind: str, payload: bytes,
) -> None:
    owner = barrier_owner
    child = _fixture_child(owner, "brain-helper", payload=payload)
    _acknowledge(owner, child)
    assert not owner._helper_allows("attestd", 0), kind
    assert owner._helper_barrier is None
    assert owner._helper_allows("sshd", 0)


def test_endpoint_mutation_revokes_actual_ack(
    barrier_owner: sup.Supervisor,
) -> None:
    owner = barrier_owner
    child = _fixture_child(owner, "brain-helper")
    _acknowledge(owner, child)
    assert owner._helper_allows("attestd", 0)
    endpoint = owner.run_dir.path.parent / "helper.sock"
    endpoint.chmod(0o600)
    assert not owner._helper_allows("attestd", 0)
    assert owner._helper_barrier is None


def test_helper_death_reaps_old_consumers_before_new_generation(
    barrier_owner: sup.Supervisor,
) -> None:
    owner = barrier_owner
    helper_child = _fixture_child(owner, "brain-helper")
    _acknowledge(owner, helper_child)
    assert owner._helper_allows("attestd", 0)
    attestd = _fixture_child(owner, "attestd")
    runner = _fixture_child(owner, "runner@codex_cli")
    ssh = _fixture_child(owner, "sshd")
    os.kill(helper_child.pid, signal.SIGKILL)
    _wait_child(helper_child)
    owner._reap(0)
    assert owner._helper_barrier is None
    assert not owner._helper_allows("brain-helper", 0)
    for child in (attestd, runner):
        _wait_child(child)
    owner._reap(0)
    assert owner._helper_allows("brain-helper", 0)
    assert owner.services["attestd"].child is None
    assert owner.services["runner@codex_cli"].child is None
    with pytest.raises(ChildProcessError):
        os.waitpid(helper_child.pid, os.WNOHANG)
    assert owner.services["sshd"].child is ssh
    assert os.waitid(os.P_PID, ssh.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None
    fresh = _fixture_child(owner, "brain-helper")
    assert fresh is not helper_child
    assert not owner._helper_allows("attestd", 0)
    _acknowledge(owner, fresh)
    assert owner._helper_allows("attestd", 0)


def test_pending_timeout_keeps_ssh_independent(
    barrier_owner: sup.Supervisor,
) -> None:
    owner = barrier_owner
    helper_child = _fixture_child(owner, "brain-helper")
    ssh = _fixture_child(owner, "sshd")
    owner._helper_tick(120 * sup.NS)
    assert owner._helper_barrier is None
    assert not owner._helper_allows("attestd", 120 * sup.NS)
    _wait_child(helper_child)
    owner._reap(120 * sup.NS)
    assert owner._helper_allows("sshd", 120 * sup.NS)
    assert owner.services["sshd"].child is ssh
    assert owner.services["attestd"].child is None


def test_cleanup_timeout_latches_held_after_real_ready_and_actual_kill_reap(
    barrier_owner: sup.Supervisor,
) -> None:
    owner = barrier_owner
    helper_child = _fixture_child(owner, "brain-helper")
    _acknowledge(owner, helper_child)
    assert owner._helper_allows("attestd", 0)
    consumer = _fixture_child(owner, "attestd", ignore_term=True)
    ssh = _fixture_child(owner, "sshd")
    (owner.run_dir.path.parent / "helper.sock").chmod(0o600)
    owner._helper_tick(0)
    _wait_child(helper_child)
    owner._reap(0)
    owner._helper_tick(120 * sup.NS)
    assert owner._helper_cleanup_held
    assert not owner._helper_allows("brain-helper", 120 * sup.NS)
    assert owner._helper_allows("sshd", 120 * sup.NS)
    assert owner.services["sshd"].child is ssh
    assert os.waitid(os.P_PID, consumer.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None
    clock = cast("Clock", owner.clock)
    clock.advance(120)
    owner.tick()
    _wait_child(consumer)
    owner._reap(120 * sup.NS)
    owner._helper_tick(120 * sup.NS)
    assert owner._helper_cleanup_held
    assert not owner._helper_allows("attestd", 120 * sup.NS)


def test_missing_protected_budget_cannot_release_any_brain_role(
    barrier_owner: sup.Supervisor,
) -> None:
    owner = barrier_owner
    owner.helper_timeout_ns = None  # Declared missing trusted-input DATA, never readiness.
    assert owner._helper_allows("sshd", 0)
    for name in ("brain-helper", "attestd", "runner@codex_cli"):
        assert not owner._helper_allows(name, 0)
        with pytest.raises(sup.SupervisorError, match="not ready"):
            owner._require_helper_generation(name, 0)


def test_exec_error_readiness_pipe_is_eof_and_never_success(tmp_path: Path) -> None:
    env = sup.ServiceSpec("sshd", ("/fixture/python",), Path("/")).environment()
    child = sup._fork_exec(("/does-not-exist/fixture-helper",), tmp_path, env, None, ready_fd=4)
    barrier = sup._HelperBarrier(child, 120 * sup.NS)
    try:
        _wait_child(child)
        assert child.ready_fd is not None
        assert os.read(child.ready_fd, 64) == b""
        with pytest.raises(sup.SupervisorError, match="not live"):
            barrier.poll(0)
        _, status = os.waitpid(child.pid, 0)
        assert os.waitstatus_to_exitcode(status) == 127
    finally:
        _kill_child(child)
        barrier.close()
        os.close(child.log_fd)
    assert child.ready_fd is None
    assert child.pid_fd is None


def test_actual_image_declares_fixed_fd4_without_changing_fd3_or_models() -> None:
    safe = image.BrainRelease(Path("/opt/brain-sb/fixture-1"), "fixture-1", 1, "a" * 64, "b" * 64)
    release = image.ActiveRelease(Path("/data/releases/1"), 0)
    table = image.brain_services(cast("image.Kernel", sup), release, safe, ("codex_cli",))
    _ssh, helper_spec, attestd, runner = table.specs
    assert helper_spec.argv[-2:] == ("--ready-fd", "4")
    assert attestd.argv[-2:] == ("--listen-fd", "3")
    assert all("--ready-fd" not in spec.argv for spec in (_ssh, attestd, runner))
    assert all("--model" not in spec.argv for spec in table.specs)
    assert sup.HELPER_READY_MARKER == helper._STARTUP_MARKER == _BARRIER_MARKER
    assert sup.HELPER_READY_FD == helper._STARTUP_FD == 4


def test_helper_notice_rejects_real_wrong_descriptor_and_closes_it(tmp_path: Path) -> None:
    path = tmp_path / "not-an-image-ready-pipe"
    path.write_bytes(b"synthetic")
    descriptor = os.open(path, os.O_WRONLY | os.O_CLOEXEC)
    # This is a genuinely owned ordinary descriptor, not fabricated fstat/uid.
    duplicate = fcntl.fcntl(descriptor, fcntl.F_DUPFD_CLOEXEC, 20)
    os.close(descriptor)
    with pytest.raises(helper.HeldError, match="pipe refused"):
        helper._StartupNotice(duplicate)
    with pytest.raises(OSError):
        os.fstat(duplicate)
    assert path.read_bytes() == b"synthetic"
