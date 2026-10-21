"""Prepare CACHE ONLY v5 diagnostic source/tests; never arm, deploy or run it."""
import ast
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent
target = root / "candidates-v5-diagnostic"
assert not target.exists()
old = root / "candidates-v4f"
source = (old / "install_verified_dsh.py").read_text()
tests = (old / "test_install_verified_dsh.py").read_text()
identity = json.loads((root / "router-v1-terminal-identity-01a16039.json").read_text())
records = identity["result"]["records"]
assert identity["exit"] == 0 and not identity["job_launch"]
assert identity["result"]["old_lock_free"] and identity["result"]["prefix_absent"]
assert identity["result"]["launcher_absent"]
sha = lambda value: hashlib.sha256(value).hexdigest()
assert sha((old / "install_verified_dsh.py").read_bytes()) == "fe6ef143bb4bc8df9f7eab175fa9b013b73e90b40caa0b6a2440bc0d5420bedf"

def once(needle, replacement):
    global source
    assert source.count(needle) == 1, needle
    source = source.replace(needle, replacement)

def function(name, replacement):
    global source
    tree = ast.parse(source)
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    lines = source.splitlines(keepends=True)
    source = "".join(lines[:node.lineno-1]) + replacement.strip() + "\n" + "".join(lines[node.end_lineno:])

once('WORKER_NAME = "install_verified_dsh_v4.py"', 'WORKER_NAME = "install_verified_dsh_v5_diagnostic.py"')
once('JOB_NAME = "dsh-install-job-v1"', 'JOB_NAME = "dsh-install-job-v5-diagnostic"')
once('JOB_OWNER = "verified-dsh-install-job-v1"', 'JOB_OWNER = "verified-dsh-install-job-v5-diagnostic-v1"')
once('        self.phases = []', '        self.phases = []\n        self.probes = []')

helpers = '''
OLD_WORKER_NAME = "install_verified_dsh_v4.py"
OLD_JOB_NAME = "dsh-install-job-v1"
OLD_JOB_ID = "51bc48a6232e4cc1b2776b5346326a0e"
OLD_SOURCE_SHA = "fe6ef143bb4bc8df9f7eab175fa9b013b73e90b40caa0b6a2440bc0d5420bedf"
OLD_SOURCE_SIZE = SOURCE_SIZE_PLACEHOLDER
OLD_RECORDS = RECORDS_PLACEHOLDER


def diagnostic_usage():
    """Fixed best-effort kernel counters only; no proc/account/environment/file read."""
    try:
        import resource

        fields = ("ru_utime", "ru_stime", "ru_maxrss", "ru_minflt", "ru_majflt",
                  "ru_inblock", "ru_oublock", "ru_nvcsw", "ru_nivcsw")
        result = {}
        for name, kind in (("self", resource.RUSAGE_SELF), ("children", resource.RUSAGE_CHILDREN)):
            value = resource.getrusage(kind)
            row = {field: getattr(value, field) for field in fields}
            if any(type(item) not in (int, float) or not math.isfinite(item) for item in row.values()):
                return {"available": False, "error": "InvalidCounters"}
            result[name] = row
        return {"available": True, "counters": result}
    except Exception:
        return {"available": False, "error": "CountersUnavailable"}


def safe_error_class(error):
    """Never serialize exception arguments, text or arbitrary donated type names."""
    names = ("TimeoutExpired", "DeadlineExpired", "InstallError", "OSError", "ValueError",
             "TypeError", "FileNotFoundError", "PermissionError", "BlockingIOError", "RuntimeError")
    name = type(error).__name__
    return name if name in names else "OtherError"


def safe_child_diagnostic(value):
    """Closed primitive metadata only; donated keys/text never reach a receipt."""
    if type(value) is not dict:
        return {"stage": "unavailable"}
    result = {}
    if value.get("stage") in ("spawn", "drain", "wait", "cleanup"):
        result["stage"] = value["stage"]
    for key in ("elapsed_seconds", "timeout_seconds"):
        item = value.get(key)
        if type(item) in (int, float) and math.isfinite(item) and 0 <= item <= 10000:
            result[key] = item
    for key in ("stdout_bytes", "stderr_bytes"):
        item = value.get(key)
        if type(item) is int and 0 <= item <= 16385:
            result[key] = item
    for key in ("stdout_sha256", "stderr_sha256"):
        item = value.get(key)
        if type(item) is str and len(item) == 64 and all(c in "0123456789abcdef" for c in item):
            result[key] = item
    for key in ("primary_error", "cleanup_error"):
        item = value.get(key)
        if item in ("TimeoutExpired", "DeadlineExpired", "InstallError", "OSError", "ValueError",
                    "TypeError", "FileNotFoundError", "PermissionError", "BlockingIOError",
                    "RuntimeError", "OtherError", None):
            result[key] = item
    item = value.get("returncode")
    if item is None or type(item) is int:
        result["returncode"] = item
    if type(value.get("reaped")) is bool:
        result["reaped"] = value["reaped"]
    return result


def attach_child_diagnostic(error, *, stage, started, timeout, counts, hashes, process,
                            primary=None, cleanup=None):
    """Diagnostics cannot replace the original exception or leak child text."""
    try:
        error._dsh_child_diagnostic = safe_child_diagnostic({
            "stage": stage, "elapsed_seconds": round(time.monotonic() - started, 3),
            "timeout_seconds": timeout, "stdout_bytes": counts[0], "stderr_bytes": counts[1],
            "stdout_sha256": hashes[0].hexdigest(), "stderr_sha256": hashes[1].hexdigest(),
            "returncode": None if process is None else process.returncode,
            "reaped": process is not None and process.returncode is not None,
            "primary_error": None if primary is None else safe_error_class(primary),
            "cleanup_error": None if cleanup is None else safe_error_class(cleanup),
        })
    except Exception:
        pass


def previous_regular_bytes(path, size, expected, *, mode):
    """One fixed regular descriptor, exact bytes/owner/mode; never follow a link."""
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        before = os.fstat(stream.fileno())
        if (not stat.S_ISREG(before.st_mode) or before.st_uid != os.getuid()
                or stat.S_IMODE(before.st_mode) != mode or before.st_size != size):
            raise InstallError("previous diagnostic evidence has a foreign file shape")
        raw = stream.read(size + 1)
        after = os.fstat(stream.fileno())
    if (len(raw) != size or not os.path.samestat(before, after)
            or before.st_mtime_ns != after.st_mtime_ns or before.st_size != after.st_size
            or hashlib.sha256(raw).hexdigest() != expected):
        raise InstallError("previous diagnostic evidence bytes changed")
    return raw


def recovery_preconditions(home):
    """One exact failed v1 only; preserve it, require free old lock and no publication."""
    setup = home / "ai-setup"
    directory = setup / OLD_JOB_NAME
    require_directory(setup, create=False)
    require_directory(directory, create=False)
    info = directory.lstat()
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise InstallError("previous job directory has foreign ownership or mode")
    if {path.name for path in directory.iterdir()} != {*OLD_RECORDS, "lock"}:
        raise InstallError("previous job is not the exact terminal evidence set")
    lock = directory / "lock"
    info = lock.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or info.st_size != 0 or stat.S_IMODE(info.st_mode) != 0o600):
        raise InstallError("previous job lock is foreign")
    with job_lock(lock):
        previous_regular_bytes(setup / OLD_WORKER_NAME, OLD_SOURCE_SIZE, OLD_SOURCE_SHA, mode=0o644)
        records = {}
        for name, (size, expected) in OLD_RECORDS.items():
            records[name] = json.loads(previous_regular_bytes(directory / name, size, expected, mode=0o600))
        result, owner = records["result.json"], records["job.json"]
        if (result.get("status") != "JOB_FAILED" or result.get("job_id") != OLD_JOB_ID
                or owner.get("job_id") != OLD_JOB_ID
                or result.get("source_sha256") != OLD_SOURCE_SHA
                or result.get("wheel_sha256") != WHEEL_SHA
                or result.get("install") is not None or result.get("verification") is not None):
            raise InstallError("previous job is not the pinned failed installation")
        for path in (home / ".local/opt" / PREFIX_NAME, home / ".local/bin/dsh"):
            require_directory(path.parent, create=False)
            try:
                path.lstat()
            except FileNotFoundError:
                pass
            else:
                raise InstallError("diagnostic recovery refuses any existing publication")
    return {"previous_job_id": OLD_JOB_ID, "previous_source_sha256": OLD_SOURCE_SHA,
            "previous_result_sha256": OLD_RECORDS["result.json"][1],
            "old_lock_free": True, "publication_absent": True}
'''
helpers = helpers.replace("SOURCE_SIZE_PLACEHOLDER", str((old / "install_verified_dsh.py").stat().st_size))
helpers = helpers.replace("RECORDS_PLACEHOLDER", repr({name: (row["size"], row["sha256"]) for name, row in records.items()}))
once('\ndef child_run(', '\n' + helpers.strip() + '\n\n\ndef child_run(')

function("child_run", '''
def child_run(arguments, *, cwd, env, timeout):
    """Original live pipe bounds/group cleanup, with closed timeout-origin diagnostics."""
    started = time.monotonic()
    counts = [0, 0]
    hashes = [hashlib.sha256(), hashlib.sha256()]
    try:
        process = subprocess.Popen(arguments, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   start_new_session=True)
    except BaseException as error:
        attach_child_diagnostic(error, stage="spawn", started=started, timeout=timeout,
                                counts=counts, hashes=hashes, process=None, primary=error)
        raise
    end = time.monotonic() + timeout
    buffers = [bytearray(), bytearray()]
    stage = "drain"
    primary = None
    try:
        with selectors.DefaultSelector() as selector:
            for index, stream in enumerate((process.stdout, process.stderr)):
                os.set_blocking(stream.fileno(), False)
                selector.register(stream, selectors.EVENT_READ, index)
            while selector.get_map():
                if process.poll() is not None:
                    with contextlib.suppress(ProcessLookupError):
                        os.killpg(process.pid, signal.SIGKILL)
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
                        raise InstallError("version/help output exceeds live 16 KiB cap")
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
        except BaseException as cleanup:
            attach_child_diagnostic(cleanup, stage="cleanup", started=started, timeout=timeout,
                                    counts=counts, hashes=hashes, process=process,
                                    primary=primary, cleanup=cleanup)
            raise
        finally:
            if primary is not None:
                attach_child_diagnostic(primary, stage=stage, started=started, timeout=timeout,
                                        counts=counts, hashes=hashes, process=process,
                                        primary=primary)
            process.stdout.close()
            process.stderr.close()
''')

once('''        code, output, errors = runner(
            [str(prefix / BINARY), *args],
            cwd=scratch / "cwd",
            env=env,
            timeout=deadline.remaining(cap),
        )''', '''        effective_timeout = deadline.remaining(cap)
        started = time.monotonic()
        probe = {"check": name, "cap_seconds": cap,
                 "effective_timeout_seconds": effective_timeout,
                 "resources_before": diagnostic_usage(), "status": "started"}
        if len(deadline.probes) >= 2:
            raise InstallError("diagnostic check record limit exceeded")
        deadline.probes.append(probe)
        try:
            code, output, errors = runner(
                [str(prefix / BINARY), *args], cwd=scratch / "cwd", env=env,
                timeout=effective_timeout,
            )
        except BaseException as error:
            probe.update(status="failed", error=safe_error_class(error),
                         child=safe_child_diagnostic(getattr(error, "_dsh_child_diagnostic", None)))
            raise
        else:
            probe.update(status="returned", exit=code, stdout_bytes=len(output),
                         stderr_bytes=len(errors), stdout_sha256=hashlib.sha256(output).hexdigest(),
                         stderr_sha256=hashlib.sha256(errors).hexdigest())
        finally:
            probe.update(elapsed_seconds=round(time.monotonic() - started, 3),
                         resources_after=diagnostic_usage())''')
once('''        results[name] = {
            "exit": code,''', '''        probe["status"] = "passed"
        results[name] = {
            "exit": code,''')
once('''    source_sha = source_identity(home)
    directory = home / "ai-setup" / JOB_NAME
    try:
        directory.mkdir(mode=0o700)''', '''    source_sha = source_identity(home)
    directory = home / "ai-setup" / JOB_NAME
    if directory.exists() or directory.is_symlink():
        return staged_job_status(home, identity_reader=identity_reader)
    recovery_preconditions(home)
    try:
        directory.mkdir(mode=0o700)''')
once('''            with hard_deadline(install_budget) as deadline:
                first = install_action(''', '''            with hard_deadline(install_budget) as deadline:
                deadline.phase("recovery-preconditions")
                recovery = recovery_preconditions(home)
                first = install_action(''')
once('''            first["phases"] = deadline.phases''', '''            first["probe_diagnostics"] = deadline.probes
            first["recovery"] = recovery
            first["phases"] = deadline.phases''')
once('''            last["phases"] = deadline.phases''', '''            last["probe_diagnostics"] = deadline.probes
            last["phases"] = deadline.phases''')
once('''                "operation": phase,
                "phase": deadline.phase_id''', '''                "operation": phase,
                "probe_diagnostics": deadline.probes if deadline is not None else [],
                "phase": deadline.phase_id''')
once('''    try:
        if arguments.run_staged_install_job:''', '''    try:
        if arguments.install or arguments.install_staged:
            raise InstallError("v5 diagnostics require the guarded one-shot staged job")
        if arguments.run_staged_install_job:''')

fixture_helper = '''
def seed_previous_v1(home):
    """Explicit public historical fixture, never a claim of router ownership."""
    setup = home / "ai-setup"
    setup.mkdir(exist_ok=True)
    previous_source = MODULE_PATH.parent.parent / "candidates-v4f/install_verified_dsh.py"
    assert hashlib.sha256(previous_source.read_bytes()).hexdigest() == installer.OLD_SOURCE_SHA
    old_source = setup / installer.OLD_WORKER_NAME
    old_source.write_bytes(previous_source.read_bytes())
    old_source.chmod(0o644)
    directory = setup / installer.OLD_JOB_NAME
    directory.mkdir(mode=0o700)
    records = json.loads(MODULE_PATH.with_name("previous-v1-records.json").read_text())
    for name, row in records.items():
        path = directory / name
        path.write_bytes((json.dumps(row["value"], sort_keys=True, allow_nan=False) + "\\n").encode())
        path.chmod(0o600)
    lock = directory / "lock"
    lock.write_bytes(b"")
    lock.chmod(0o600)


'''
needle = '@unittest.skipUnless(os.name == "posix", "async job metadata and flock are Linux/POSIX-only")'
assert tests.count(needle) == 1
tests = tests.replace(needle, fixture_helper + needle)
needle = '        self.setup.mkdir()\n        self.script = self.setup / installer.WORKER_NAME'
assert tests.count(needle) == 1
tests = tests.replace(needle, '        self.setup.mkdir()\n        seed_previous_v1(self.home)\n        self.script = self.setup / installer.WORKER_NAME')
target.mkdir()
(target / "install_verified_dsh.py").write_text(source, newline="\n")
(target / "test_install_verified_dsh.py").write_text(tests, newline="\n")
(target / "previous-v1-records.json").write_text(json.dumps(records, indent=2) + "\n", newline="\n")
print(json.dumps({"candidate": str(target), "status": "CACHE_ONLY_UNEXECUTED",
                  "original_async_setup_delta": "One explicit seed_previous_v1(self.home) call; all original test assertions retained."}))
