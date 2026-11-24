"""CACHE-only original Root owner staged setup → fully retired child → fresh start."""

from pathlib import Path

SOURCE = Path(__file__).parent / "source"

def edit(name, old, new, count=1):
    path = SOURCE / name
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == count, (name, old, text.count(old))
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")

name = "deploy/router/sbox_release.py"
edit(name, 'def __init__(self, kernel: object, timing: Timing) -> None:', 'def __init__(self, kernel: object, timing: Timing | None) -> None:')
edit(name, '        self.timing = timing\n', '        self._timing = timing\n        self.setup_only = True\n        self.restart_requested = False\n        self.metadata: tuple[int, int, int] | None = None\n        self.setup_inputs: tuple[tuple[int, ...] | None, ...] | None = None\n        self.setup_reason = "SBOX_SETUP_UNQUALIFIED"\n')
edit(name, '    def retirement_deadline(self, now: int) -> int:\n        return now + self.timing.retire_ms * NS', '    @property\n    def timing(self) -> Timing:\n        if self._timing is None:\n            raise SboxReleaseError("SBOX_ACTIVATION_TIMING_UNQUALIFIED")\n        return self._timing\n\n    def retirement_deadline(self, now: int) -> int:\n        # The setup stage owns no web/helper job; original child retirement stays\n        # with the original supervisor purpose-specific grace.\n        return now if self._timing is None else now + self._timing.retire_ms * NS')
edit(name, '    def command(self) -> tuple[str, ...]:\n        return (', '    def command(self) -> tuple[str, ...]:\n        if self.setup_only:\n            return (str(IMAGE / "venv/bin/python"), "-I", "-B", "-m", "trader_safebox.bootstrap", "--tls-setup")\n        return (')
edit(name, '''    def prepare(self) -> None:
        _root()
        web_setup = _module("safebox_web")
        web_setup.validate_setup(web_setup.TlsFiles())
        raw_mounts''', '''    def _close_metadata(self) -> None:
        held, self.metadata = self.metadata, None
        failure: OSError | None = None
        for descriptor in held or ():
            try:
                os.close(descriptor)
            except OSError as error:
                failure = failure or error
        if failure is not None:
            raise failure

    def _setup_snapshot(self) -> tuple[tuple[int, ...] | None, ...]:
        # Cheap actual configuration identities. Expensive TLS/ledger setup is
        # never retried until a real input changes or a fresh Root start occurs.
        paths = tuple(Path("/data/sb/trust/sbweb-tls") / name for name in ("key.pem", "cert.pem", "ca.pem", "setup.json")) + tuple(ROOT / name for name in ("INIT_RESULT", "INIT_INTENT", "INIT_BASIS", "pins.json"))
        rows = []
        for path in paths:
            try:
                rows.append(_snapshot(path.lstat()))
            except FileNotFoundError:
                rows.append(None)
        return tuple(rows)

    def _eligible(self) -> bool:
        self._close_metadata()
        held = None
        try:
            web_setup = _module("safebox_web")
            web_setup.validate_setup(web_setup.TlsFiles())
            state = _module("safebox_state")
            held = state.open_init_metadata()
            if held is None:
                raise SboxReleaseError("SBOX_SETUP_BINDING_UNFINALIZED")
            if self._timing is None:
                self._timing = Timing.production()
        except (OSError, ValueError, RuntimeError) as error:
            text = str(error)
            self.setup_reason = text if re.fullmatch(r"SBOX_[A-Z0-9_]+", text) else "SBOX_SETUP_CONFIGURATION_UNQUALIFIED"
            sys.stderr.write(self.setup_reason + "\\n")
            return False
        else:
            self.metadata = cast("tuple[int, int, int]", held)
            held = None
            return True
        finally:
            for descriptor in held or ():
                os.close(descriptor)

    def prepare(self) -> None:
        _root()
        self.restart_requested = False
        self.setup_inputs = self._setup_snapshot()
        if not self._eligible():
            self.setup_only = True
            return
        # This invocation starts AFTER the old setup group was fully retired.
        # Fresh preflight/metadata precede every STATE/slot effect and capture a
        # new startup deadline; an operator's idle setup time is never borrowed.
        self.setup_only = False
        self.began = None
        self._prepare_active()

    def _prepare_active(self) -> None:
        raw_mounts''')
edit(name, '''        if not self.owner_written:
''', '''        if self.setup_only:
            inputs = self._setup_snapshot()
            if inputs != self.setup_inputs:
                self.setup_inputs = inputs
                if self._eligible():
                    self.restart_requested = True
            return
        if not self.owner_written:
''')
edit(name, '        if self.lock >= 0:\n            os.close(self.lock)\n            self.lock = -1\n', '        if self.lock >= 0:\n            os.close(self.lock)\n            self.lock = -1\n        self._close_metadata()\n')
edit(name, '    return Activation(kernel, Timing.production() if timing is None else timing)', '    return Activation(kernel, timing)')

image = "deploy/router/supervisor_image.py"
edit(image, '''        metadata = _sbox_metadata(k, mounted=mounted)
        if metadata is None:
            return k.run_sbox_bootstrap(keys)
        release_owner = _image_module(LIB / "sbox_release.py", "_trader_sbox_release")
        activation = release_owner.prepare(k)
        return k.run_sbox_bootstrap(keys, metadata, activation=activation)''', '''        # The same Root/key owner stays in root-only technical setup until
        # explicit InitOwner/TLS actions and real preflight permit a fresh start.
        release_owner = _image_module(LIB / "sbox_release.py", "_trader_sbox_release")
        activation = release_owner.prepare(k)
        return k.run_sbox_bootstrap(keys, activation=activation)''')

supervisor = "deploy/router/supervisor.py"
edit(supervisor, '    def fds(self) -> tuple[int, ...]: ...\n    def prepare(self) -> None: ...', '    def fds(self) -> tuple[int, ...]: ...\n    @property\n    def metadata(self) -> tuple[int, int, int] | None: ...\n    @property\n    def restart_requested(self) -> bool: ...\n    def prepare(self) -> None: ...')
path = SOURCE / supervisor
text = path.read_text()
start = text.index('def run_sbox_bootstrap(')
end = text.index('\ndef take_root_key(', start)
replacement = '''def run_sbox_bootstrap(  # noqa: C901, PLR0912, PLR0915 -- One original native child/key owner; each setup child fully retires before the next run.
    keys: KeyPayload,
    metadata: tuple[int, ...] | None = None,
    *,
    activation: SboxActivation | None = None,
) -> int:
    """One Root/key owner across technical setup and a fresh normal child start.

    No setup reply confirms a slot. The actual old child/session/pidfd retires
    before fresh TLS preflight, STATE or a new key-pipe/normal child exists.
    """
    if os.geteuid() != 0:
        raise SupervisorError("sbox supervisor root required")
    stopping = _SboxStop()
    previous: dict[int, Callable[[int, FrameType | None], object] | int | None] = {}
    last_clock = NativeClock.mono_ns()
    all_retired = True

    def stop(_signum: int, _frame: object) -> None:
        stopping.requested = True
        if activation is not None:
            activation.request_stop()

    try:
        old_metadata = _sbox_metadata(metadata)
        for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            previous[signum] = signal.signal(signum, stop)
        while not stopping.is_requested():
            if activation is not None:
                activation.prepare()
            if stopping.is_requested():
                return EXIT_CONFIG
            command = ("/opt/sbox-bootstrap/venv/bin/python", "-I", "-B", "-m", "trader_safebox.bootstrap") if activation is None else activation.command
            held = old_metadata if activation is None else _sbox_metadata(activation.metadata)
            spec = ServiceSpec("sbox", command, Path("/"))
            group = _HelperGroup()
            child = None
            until = None
            restarting = False
            retired = False
            try:
                incoming = keys.pipe(uid=1010)
                try:
                    child = _fork_exec(spec.command(), spec.cwd, spec.environment(), incoming, helper_group=group, metadata=held)
                finally:
                    os.close(incoming)
                while not group.observe_terminal():
                    last_clock = _sbox_now(last_clock)
                    if group.pid is None:
                        raise SupervisorError("sbox child ownership unavailable")
                    record = _proc_group_record(group.pid)
                    if record[1:3] == (group.pid, group.pid):
                        group.bind()
                    if activation is not None and group.bound and not stopping.is_requested() and until is None:
                        if group.start is None:
                            raise SupervisorError("sbox activation birth unavailable")
                        activation.tick(last_clock, group.pid, group.start, group.pidfd)
                        restarting = activation.restart_requested
                    if (stopping.is_requested() or restarting) and until is None:
                        if group.bound:
                            _signal_group(group.pid, signal.SIGTERM)
                        elif group.pidfd is not None:
                            signal.pidfd_send_signal(group.pidfd, signal.SIGTERM)
                        # This is the original native sbox child retirement purpose.
                        until = last_clock + APPLICATION_GRACE * NS
                    if until is not None and last_clock >= until:
                        group.kill()
                        raise SupervisorError("sbox cleanup unconfirmed")
                    ready, _, _ = select.select([child.log_fd, *(() if activation is None else activation.fds)], [], [], 0.1)
                    if child.log_fd in ready:
                        os.read(child.log_fd, READ_BYTES)
            finally:
                primary = sys.exception()
                try:
                    if group.pid is not None:
                        _sbox_group_reap(group, child, until, last_clock)
                    retired = True
                except BaseException:
                    all_retired = False
                    if primary is None:
                        raise
                    primary.add_note("SBOX_CHILD_RETIREMENT_FAILED")
                finally:
                    if child is not None and retired:
                        try:
                            os.close(child.log_fd)
                        except BaseException:
                            if primary is None:
                                raise
                            primary.add_note("SBOX_LOG_RETIREMENT_FAILED")
            if not restarting or stopping.is_requested():
                return 0 if activation is not None and stopping.is_requested() else EXIT_CONFIG
        return 0
    finally:
        primary = sys.exception()
        try:
            if activation is not None and all_retired:
                try:
                    activation.close(activation.retirement_deadline(_sbox_now(last_clock)))
                except BaseException:
                    if primary is None:
                        raise
                    primary.add_note("SBOX_ACTIVATION_RETIREMENT_FAILED")
        finally:
            try:
                keys.close()
            finally:
                for number, handler in previous.items():
                    signal.signal(number, handler)

'''
path.write_text(text[:start] + replacement + text[end:], encoding="utf-8", newline="\n")
