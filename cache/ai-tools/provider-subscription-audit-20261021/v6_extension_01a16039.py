"""Builder input only: bounded startup observation and explicit diagnostic lifecycle."""

from types import FunctionType
from threading import current_thread, main_thread

PURPOSE_DIAGNOSTIC = "startup-diagnostic"
SAMPLE_SLOTS = (0, 1, 3, 7, 12)
MAX_THREADS = 4
MAX_TASK_ENTRIES = 5
SAMPLE_BYTES = 16384
V5_RECORDS = {
    "job.json": (414, "653137f7c891a799929aebbbf4580d2fbdd333ff982499c4fd6448c9d8e50841"),
    "worker.json": (193, "f486c8daf54386e9b4b7bab2bf1e3fe1f1082862caebb2afe35e25b4a32d96aa"),
    "result.json": (2144, "38511301939072e7667f1b3739623f776149c37ffc50d55298b7aa4110eaecae"),
}
V5_SOURCE_SHA = "7188ab7141132a61a6e0c1341b84d608acc96ab46b43e737f742aa067cd97529"
WCHAN_NAMES = frozenset((
    "futex_wait", "futex_wait_queue", "futex_wait_queue_me", "do_futex", "wait_woken",
    "io_schedule", "folio_wait_bit_common", "wait_on_page_bit_common",
    "wait_on_page_locked_killable", "balance_dirty_pages", "pipe_read", "pipe_write",
    "do_wait", "do_epoll_wait", "ep_poll", "hrtimer_nanosleep",
    "schedule_hrtimeout_range_clock",
))
_EXPIRED_CODE = next(
    value for value in hard_deadline.__wrapped__.__code__.co_consts
    if isinstance(value, type(hard_deadline.__wrapped__.__code__)) and value.co_name == "expired"
)


class SampleSliceExpired(Exception):
    """One metadata slice expired; no error text is serialized."""


@contextlib.contextmanager
def sampling_slice(child_end):
    """Nest a stricter sampling timer without renewing an outer hard deadline."""
    if current_thread() is not main_thread():
        yield "unsupported-thread"
        return
    handler = signal.getsignal(signal.SIGALRM)
    started = time.monotonic()
    previous, interval = signal.getitimer(signal.ITIMER_REAL)
    if type(handler) is not FunctionType or handler.__code__ is not _EXPIRED_CODE or handler.__globals__ is not globals() or interval != 0:
        yield "unsupported-timer"
        return
    outer_end = started + previous
    if previous <= 0:
        raise DeadlineExpired("outer deadline already exhausted")
    remaining_child = child_end - time.monotonic()
    remaining_outer = outer_end - time.monotonic()
    if remaining_outer <= 0:
        raise DeadlineExpired("outer deadline already exhausted")
    if remaining_child <= 0:
        yield "child-ended"
        return
    sample_end = min(started + 0.020, child_end, outer_end)

    def expired(_signum, _frame):
        if time.monotonic() >= outer_end:
            raise DeadlineExpired("outer deadline expired during sampling")
        raise SampleSliceExpired()

    try:
        signal.signal(signal.SIGALRM, expired)
        now = time.monotonic()
        if now >= outer_end:
            raise DeadlineExpired("outer deadline expired before sampling")
        if now >= sample_end:
            raise SampleSliceExpired()
        signal.setitimer(signal.ITIMER_REAL, sample_end - now)
        now = time.monotonic()
        if now >= outer_end:
            raise DeadlineExpired("outer deadline expired before sampling")
        if now >= sample_end:
            raise SampleSliceExpired()
        yield "ready"
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, handler)
        remaining = outer_end - time.monotonic()
        if remaining <= 0:
            raise DeadlineExpired("outer deadline exhausted during sampling")
        signal.setitimer(signal.ITIMER_REAL, remaining)
        if time.monotonic() >= outer_end:
            signal.setitimer(signal.ITIMER_REAL, 0)
            raise DeadlineExpired("outer deadline exhausted during timer restoration")


@contextlib.contextmanager
def _proc_dir(name, parent=None):
    descriptor = os.open(
        name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
        dir_fd=parent,
    )
    try:
        if os.fstat(descriptor).st_uid != os.getuid():
            raise PermissionError("owned process metadata unavailable")
        yield descriptor
    finally:
        with contextlib.suppress(OSError):
            os.close(descriptor)


def _proc_bytes(directory, name, cap, token=False):
    descriptor = os.open(
        name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
        dir_fd=directory,
    )
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise ValueError("metadata is not regular")
        if not token:
            raw = os.read(descriptor, cap + 1)
            if len(raw) > cap:
                raise ValueError("metadata bound")
            return raw
        value = bytearray()
        for _index in range(cap):
            byte = os.read(descriptor, 1)
            if not byte or byte in (b" ", b"\n", b"\t"):
                return bytes(value)
            value.extend(byte)
        raise ValueError("metadata token bound")
    finally:
        with contextlib.suppress(OSError):
            os.close(descriptor)


def _native_uint(token):
    if not token or len(token) > 20 or not token.isascii() or not token.isdigit():
        raise ValueError("invalid native counter")
    value = int(token)
    if value > 2**64 - 1:
        raise ValueError("native counter overflow")
    return value


def _thread_stat(directory, tid):
    raw = _proc_bytes(directory, "stat", 8192)
    if _native_uint(raw.split(b" ", 1)[0]) != tid:
        raise ValueError("thread metadata mismatch")
    fields = raw.rsplit(b")", 1)[1].split()
    if len(fields) < 20:
        raise ValueError("short native stat")
    state = fields[0].decode("ascii")
    return {
        "tid": tid, "state": state if len(state) == 1 and state in "RSDZTtXxKWPI" else "OTHER",
        "minor_faults": _native_uint(fields[7]), "major_faults": _native_uint(fields[9]),
        "user_ticks": _native_uint(fields[11]), "system_ticks": _native_uint(fields[12]),
        "reported_threads": _native_uint(fields[17]), "start_ticks": _native_uint(fields[19]),
        "pgid": _native_uint(fields[2]), "sid": _native_uint(fields[3]),
    }


def _metadata_reason(error):
    if isinstance(error, PermissionError):
        return "denied"
    if isinstance(error, (FileNotFoundError, ProcessLookupError)):
        return "vanished"
    if isinstance(error, OSError):
        return "unavailable"
    return "malformed"


def _thread_observation(task, tid):
    with _proc_dir(str(tid), task) as directory:
        before = _thread_stat(directory, tid)
        try:
            raw = _proc_bytes(directory, "wchan", 64).strip().decode("ascii")
            before["wchan"] = "ZERO" if raw == "0" else raw if raw in WCHAN_NAMES else "OTHER"
        except (OSError, UnicodeError, ValueError) as error:
            before["wchan"] = "UNAVAILABLE"
            before["wchan_reason"] = _metadata_reason(error)
        try:
            token = _proc_bytes(directory, "syscall", 24, token=True)
            if token == b"running":
                before["syscall"] = "RUNNING"
            else:
                value = int(token)
                if not (-1 <= value <= 2**31 - 1) or token != str(value).encode():
                    raise ValueError("invalid syscall number")
                before["syscall"] = value
        except (OSError, ValueError) as error:
            before["syscall"] = "UNAVAILABLE"
            before["syscall_reason"] = _metadata_reason(error)
        after = _thread_stat(directory, tid)
        if (before["start_ticks"], before["pgid"], before["sid"]) != (after["start_ticks"], after["pgid"], after["sid"]):
            raise ValueError("thread identity changed")
        return before


class StartupSampler:
    """Five finite observations of one newly owned process, never global discovery."""
    def __init__(self, process, end, timeout, observations):
        self.process, self.end = process, end
        self.started = end - timeout
        self.observations = observations
        self.slot = 0
        self.anchor = None
        try:
            ticks = os.sysconf("SC_CLK_TCK")
            self.clock_ticks = ticks if type(ticks) is int and 0 < ticks <= 100000 else None
        except (OSError, ValueError):
            self.clock_ticks = None

    def snapshot(self):
        pid = self.process.pid
        descriptor = os.open("/proc/sys/kernel/random/boot_id", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            boot = os.read(descriptor, 65).strip().decode("ascii")
            if len(boot) != 36 or any(c not in "0123456789abcdef-" for c in boot):
                raise ValueError("invalid boot identity")
        finally:
            with contextlib.suppress(OSError):
                os.close(descriptor)
        with _proc_dir("/proc/" + str(pid)) as process_dir:
            with _proc_dir("task", process_dir) as task:
                with _proc_dir(str(pid), task) as leader:
                    first = _thread_stat(leader, pid)
                identity = (pid, os.getuid(), first["start_ticks"], first["pgid"], first["sid"], boot)
                if first["pgid"] != pid or first["sid"] != pid:
                    raise ValueError("owned process session changed")
                if self.anchor is not None and identity != self.anchor:
                    raise ValueError("owned process identity changed")
                self.anchor = identity
                tids, examined = [pid], 0
                with os.scandir(task) as entries:
                    for entry in entries:
                        examined += 1
                        name = entry.name
                        if not name.isascii() or not name.isdigit() or len(name) > 10:
                            raise ValueError("foreign task entry")
                        tid = int(name)
                        if tid != pid and len(tids) < MAX_THREADS:
                            tids.append(tid)
                        if examined == MAX_TASK_ENTRIES:
                            break
                rows = []
                for tid in tids:
                    try:
                        rows.append(_thread_observation(task, tid))
                    except (OSError, ValueError, UnicodeError, IndexError) as error:
                        rows.append({"tid": tid, "unavailable": _metadata_reason(error)})
                with _proc_dir(str(pid), task) as leader:
                    last = _thread_stat(leader, pid)
                if (last["start_ticks"], last["pgid"], last["sid"]) != (first["start_ticks"], pid, pid):
                    raise ValueError("owned process identity changed")
                return {
                    "available": True, "pid": pid, "uid": os.getuid(), "boot_id": boot,
                    "start_ticks": first["start_ticks"], "reported_threads": first["reported_threads"],
                    "directory_entries_examined": examined,
                    "directory_partial": examined == MAX_TASK_ENTRIES,
                    "threads_partial": first["reported_threads"] > len(rows) or any("unavailable" in row for row in rows),
                    "counter_scope": "observed-thread-only", "threads": rows,
                    "clock_ticks_per_second": self.clock_ticks,
                }

    def maybe(self):
        now = time.monotonic()
        if self.slot >= len(SAMPLE_SLOTS) or now >= self.end or self.process.poll() is not None:
            return
        elapsed = now - self.started
        if elapsed < SAMPLE_SLOTS[self.slot]:
            return
        slot = self.slot
        while self.slot < len(SAMPLE_SLOTS) and SAMPLE_SLOTS[self.slot] <= elapsed:
            slot, self.slot = self.slot, self.slot + 1
        try:
            with sampling_slice(self.end) as state:
                row = self.snapshot() if state == "ready" else {"available": False, "reason": state}
        except SampleSliceExpired:
            row = {"available": False, "reason": "slice-expired"}
        except (OSError, ValueError, UnicodeError, IndexError) as error:
            row = {"available": False, "reason": _metadata_reason(error)}
        row.update(slot=SAMPLE_SLOTS[slot], elapsed_seconds=round(time.monotonic() - self.started, 3))
        proposed = [*self.observations, row]
        if len(json.dumps(proposed, allow_nan=False).encode()) <= SAMPLE_BYTES:
            self.observations.append(row)
        else:
            self.slot = len(SAMPLE_SLOTS)
            tail = {"available": False, "reason": "metadata-limit", "truncated": True}
            while self.observations and len(json.dumps([*self.observations, tail]).encode()) > SAMPLE_BYTES:
                self.observations.pop()
            self.observations.append(tail)


def diagnostic_child_run(arguments, *, cwd, env, timeout, observations):
    """Original runner mechanics plus bounded metadata; outer expiry has priority."""
    started = time.monotonic()
    counts, hashes = [0, 0], [hashlib.sha256(), hashlib.sha256()]
    try:
        process = subprocess.Popen(arguments, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    except BaseException as error:
        attach_child_diagnostic(error, stage="spawn", started=started, timeout=timeout,
            counts=counts, hashes=hashes, process=None, primary=error)
        raise
    end = time.monotonic() + timeout
    sampler = StartupSampler(process, end, timeout, observations)
    buffers, primary, cleanup_error, stage = [bytearray(), bytearray()], None, None, "drain"
    try:
        with selectors.DefaultSelector() as selector:
            for index, stream in enumerate((process.stdout, process.stderr)):
                os.set_blocking(stream.fileno(), False)
                selector.register(stream, selectors.EVENT_READ, index)
            while selector.get_map():
                if process.poll() is not None:
                    with contextlib.suppress(ProcessLookupError):
                        os.killpg(process.pid, signal.SIGKILL)
                sampler.maybe()
                remaining = end - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(arguments, timeout)
                for key, _mask in selector.select(min(remaining, 0.05)):
                    buffer = buffers[key.data]
                    block = os.read(key.fd, min(4096, 16385 - len(buffer)))
                    counts[key.data] += len(block)
                    hashes[key.data].update(block)
                    if not block:
                        selector.unregister(key.fileobj)
                    elif len(buffer) + len(block) > 16384:
                        raise InstallError("version output exceeds live 16 KiB cap")
                    else:
                        buffer.extend(block)
            remaining = end - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(arguments, timeout)
            stage = "wait"
            code = process.wait(timeout=remaining)
            return code, bytes(buffers[0]), bytes(buffers[1])
    except BaseException as error:
        primary = error
        raise
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        try:
            process.wait(timeout=2)
        except BaseException as error:
            cleanup_error = error
            chosen = primary if isinstance(primary, DeadlineExpired) else error
            attach_child_diagnostic(chosen, stage="cleanup", started=started, timeout=timeout,
                counts=counts, hashes=hashes, process=process, primary=primary, cleanup=error)
            raise chosen
        finally:
            if primary is not None and cleanup_error is None:
                attach_child_diagnostic(primary, stage=stage, started=started, timeout=timeout,
                    counts=counts, hashes=hashes, process=process, primary=primary)
            with contextlib.suppress(OSError):
                process.stdout.close()
            with contextlib.suppress(OSError):
                process.stderr.close()


def recovery_preconditions(home):
    """Require both exact failed predecessors; no old-job takeover or publication."""
    setup = home / "ai-setup"
    require_directory(setup, create=False)
    groups = (
        (OLD_JOB_NAME, OLD_WORKER_NAME, OLD_SOURCE_SIZE, OLD_SOURCE_SHA, OLD_RECORDS, OLD_JOB_ID),
        ("dsh-install-job-v5-diagnostic", "install_verified_dsh_v5_diagnostic.py", 53244,
         V5_SOURCE_SHA, V5_RECORDS, "63fbbb710ec846dd93d32664aae68d6c"),
    )
    with contextlib.ExitStack() as held:
        for folder, source, size, digest_, records, job_id in groups:
            directory = setup / folder
            require_directory(directory, create=False)
            info = directory.lstat()
            if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
                raise InstallError("previous directory ownership/mode changed")
            if {p.name for p in directory.iterdir()} != {*records, "lock"}:
                raise InstallError("previous terminal content set changed")
            lock = directory / "lock"
            info = lock.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_size != 0 or stat.S_IMODE(info.st_mode) != 0o600:
                raise InstallError("previous lock changed")
            held.enter_context(job_lock(lock))
            previous_regular_bytes(setup / source, size, digest_, mode=0o644)
            values = {name: json.loads(previous_regular_bytes(directory / name, count, digest, mode=0o600)) for name, (count, digest) in records.items()}
            result = values["result.json"]
            if result.get("status") != "JOB_FAILED" or result.get("job_id") != job_id or result.get("install") is not None or result.get("verification") is not None:
                raise InstallError("previous terminal is not the pinned failed job")
        _publication_absent(home)
    return {"previous_job_ids": [row[5] for row in groups], "old_locks_free": True, "publication_absent": True}


def _publication_absent(home):
    for path in (home / ".local/opt" / PREFIX_NAME, home / ".local/bin/dsh"):
        require_directory(path.parent, create=False)
        try:
            path.lstat()
        except FileNotFoundError:
            continue
        raise InstallError("diagnostic refuses existing publication")


def diagnose_startup(home, *, spec, deadline):
    deadline.phase("platform")
    platform_check()
    setup = home / "ai-setup"
    require_directory(setup, create=False)
    with tempfile.TemporaryDirectory(prefix=".dsh-startup-", dir=setup) as temporary:
        stage = Path(temporary)
        wheel, payload, scratch = stage / "runtime.whl", stage / "payload", stage / "probe"
        payload.mkdir(mode=0o700)
        scratch.mkdir(mode=0o700)
        deadline.phase("wheel-acquire")
        copy_staged(home, spec, wheel, deadline)
        deadline.phase("wheel-extract")
        extract(spec, wheel, payload, deadline)
        env = {"PATH": "/usr/bin:/bin", "DSH_HOME": str(scratch / "dsh-home"),
            "DSH_RESOURCE_CACHE": str(scratch / "resource-cache"), "XDG_CACHE_HOME": str(scratch / "cache"),
            "TMPDIR": str(scratch / "tmp"), "DSH_TELEMETRY_DISABLED": "1"}
        for key in ("BUN_INSTALL_CACHE_DIR", "npm_config_cache", "NPM_CONFIG_CACHE", "UV_CACHE_DIR", "PIP_CACHE_DIR", "PYTHONPYCACHEPREFIX"):
            env[key] = str(scratch / "package-cache")
        if "HOME" in os.environ:
            env["HOME"] = os.environ["HOME"]
        for name in ("dsh-home", "resource-cache", "cache", "tmp", "cwd", "package-cache"):
            (scratch / name).mkdir()
        deadline.phase("vendor-version")
        observations = []
        timeout = deadline.remaining(15)
        started = time.monotonic()
        probe = {"check": "version", "cap_seconds": 15, "effective_timeout_seconds": timeout,
            "samples": observations, "resources_before": diagnostic_usage(), "status": "started"}
        deadline.probes.append(probe)
        try:
            code, output, errors = diagnostic_child_run([str(payload / BINARY), "--version"],
                cwd=scratch / "cwd", env=env, timeout=timeout, observations=observations)
        except BaseException as error:
            probe.update(status="failed", error=safe_error_class(error),
                child=safe_child_diagnostic(getattr(error, "_dsh_child_diagnostic", None)))
            raise
        else:
            probe.update(status="returned", exit=code, stdout_bytes=len(output), stderr_bytes=len(errors),
                stdout_sha256=hashlib.sha256(output).hexdigest(), stderr_sha256=hashlib.sha256(errors).hexdigest())
        finally:
            probe.update(elapsed_seconds=round(time.monotonic() - started, 3), resources_after=diagnostic_usage())
        deadline.remaining()
        if code != 0 or output.strip() != VERSION.encode():
            raise InstallError("official version diagnostic refused")
        probe["status"] = "passed"
    _publication_absent(home)
    return {"status": "version-passed", "purpose": PURPOSE_DIAGNOSTIC, "installed": False,
        "binary_sha256": spec.files[BINARY][1], "wheel_sha256": spec.sha256,
        "account_files_read": False, "model_calls": 0}


def verify_diagnostic(home, *, diagnostic, deadline):
    deadline.phase("verify-preserved-predecessors-and-absence")
    recovery_preconditions(home)
    if diagnostic.get("status") != "version-passed" or diagnostic.get("purpose") != PURPOSE_DIAGNOSTIC or diagnostic.get("installed") is not False:
        raise InstallError("diagnostic verification refused")
    deadline.remaining()
    return {"status": "diagnostic-verified", "purpose": PURPOSE_DIAGNOSTIC, "installed": False}


def terminal_valid(result, owner):
    if not isinstance(result, dict) or result.get("owner") != JOB_OWNER or result.get("job_id") != owner["job_id"] or result.get("source_sha256") != owner["source_sha256"] or result.get("wheel_sha256") != WHEEL_SHA:
        return False
    if result.get("purpose") != PURPOSE_DIAGNOSTIC or result.get("installed") is not False or result.get("install") is not None:
        return False
    if result.get("status") not in ("JOB_SUCCEEDED", "JOB_FAILED", "JOB_START_FAILED"):
        return False
    if result["status"] == "JOB_SUCCEEDED":
        first, last = result.get("diagnostic"), result.get("verification")
        return isinstance(first, dict) and first.get("status") == "version-passed" and first.get("purpose") == PURPOSE_DIAGNOSTIC and first.get("installed") is False and first.get("binary_sha256") == FILES[BINARY][1] and isinstance(last, dict) and last.get("status") == "diagnostic-verified" and last.get("purpose") == PURPOSE_DIAGNOSTIC and last.get("installed") is False
    return True


def run_staged_job(home, *, diagnose_action=None, verify_action=None,
    identity_reader=process_identity, install_budget=900, check_budget=90):
    """One owned diagnostic job: extraction/version900 then metadata-only check90."""
    if diagnose_action is None:
        diagnose_action = diagnose_startup
    if verify_action is None:
        verify_action = verify_diagnostic
    if not (0 < install_budget <= 900 and 0 < check_budget <= 90):
        raise InstallError("worker budget outside fixed maximum")
    directory, owner = owned_job(home)
    until = time.monotonic() + 5
    while not (directory / "worker.json").exists() and time.monotonic() < until:
        time.sleep(0.02)
    worker = small_json(directory / "worker.json")
    if worker != {"job_id": owner["job_id"], "identity": identity_reader(os.getpid())}:
        raise InstallError("this process is not the owned worker")
    with worker_job_lock(directory / "lock"):
        if (directory / "result.json").exists():
            raise InstallError("job already has a terminal receipt")
        first = last = None
        deadline = None
        operation = "diagnostic"
        try:
            spec = Spec(URL, WHEEL_SIZE, WHEEL_SHA, FILES)
            with hard_deadline(install_budget) as deadline:
                deadline.phase("recovery-preconditions")
                recovery_preconditions(home)
                first = diagnose_action(home, spec=spec, deadline=deadline)
            first.update(probe_diagnostics=deadline.probes, phases=deadline.phases,
                elapsed_seconds=round(deadline.clock() - deadline.started, 3))
            operation = "diagnostic-verification"
            with hard_deadline(check_budget) as deadline:
                last = verify_action(home, diagnostic=first, deadline=deadline)
            result = {"status": "JOB_SUCCEEDED", "diagnostic": first, "verification": last}
        except BaseException as error:
            result = {"status": "JOB_FAILED", "diagnostic": first, "verification": last,
                "error": safe_error_class(error), "operation": operation,
                "probe_diagnostics": deadline.probes if deadline else [],
                "phase": deadline.phase_id if deadline else operation,
                "phases": deadline.phases if deadline else []}
        result.update(owner=JOB_OWNER, job_id=owner["job_id"], source_sha256=owner["source_sha256"],
            wheel_sha256=WHEEL_SHA, install_budget_seconds=install_budget, verification_budget_seconds=check_budget,
            purpose=PURPOSE_DIAGNOSTIC, installed=False, install=None)
        if not terminal_valid(result, owner):
            result.update(status="JOB_FAILED", error="InvalidReceipt", phase="terminal-validation")
        publish_json(directory / "result.json", result)
        return result
