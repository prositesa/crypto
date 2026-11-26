import hashlib, json, os, re, select, stat, sys, time
from typing import Any

class InfraError(ValueError):
    pass

class UsageError(ValueError):
    pass
DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
LIMIT = 4096
STATUS_LIMIT = 65536
PROC_MIN_FIELDS = 20
RUN_LIMIT = 128
ROOT_ROLE_MODE = 448
_ROOT_ROLE_RUN_RE = re.compile('^[A-Za-z0-9][A-Za-z0-9._-]{0,63}--role-[0-9a-f]{32}$')
RUN = 'DIAG-P6-SBOX-ROLE-D134-TEST-20261126--role-2b9cad1166fe96461bf8eac1cc86a6da'
HEAD = 'd13450912708bf717db7c271deeaf466a20f0134'
DEV, INO = (19, 23074765)
EXPECTED_NAMESPACE = {'format': 'linux-gate.native-namespace-view.v1', 'mandatory': {'mnt': {'dev': 4, 'ino': 4026533653}, 'pid': {'dev': 4, 'ino': 4026533655}, 'user': {'dev': 4, 'ino': 4026533305}}, 'time_interface': {'paths': ['ns/time', 'ns/time_for_children', 'timens_offsets'], 'state': 'LSTAT_ABSENT'}}
EXPECTED_BOOT = 'bf5edb1e-b251-441e-b85f-64aefc464634'
PREFIXES = ('/usr/local/lib/trader-vps', '/opt/wheels', '/opt/bootstrap', '/opt/sbox-bootstrap', '/run/sbox-local', '/run/trader-image-control')

def _native_namespace_view():
    """Fixed native self view. Metadata only; outer Root/birth/boot checks remain mandatory."""
    import ctypes
    import errno
    import os
    import re
    import stat
    held = []
    directories = []
    proc_magic, ns_magic = (40864, 1853056627)

    def refuse():
        raise ValueError('NATIVE_NAMESPACE_VIEW_REFUSED')

    def identity(meta):
        return (meta.st_dev, meta.st_ino, meta.st_mode, meta.st_uid, meta.st_gid)

    def filesystem(fd, expected):
        library = ctypes.CDLL(None, use_errno=True)
        storage = ctypes.create_string_buffer(256)
        if ctypes.sizeof(ctypes.c_long) != 8 or library.fstatfs(fd, ctypes.byref(storage)) != 0 or ctypes.c_long.from_buffer(storage).value != expected:
            refuse()

    def directory(name, parent=None):
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        fd = os.open(name, flags) if parent is None else os.open(name, flags, dir_fd=parent)
        held.append(fd)
        filesystem(fd, proc_magic)
        before = os.fstat(fd)
        named = os.stat(name, follow_symlinks=False) if parent is None else os.stat(name, dir_fd=parent, follow_symlinks=False)
        if not stat.S_ISDIR(before.st_mode) or identity(before) != identity(named):
            refuse()
        directories.append((fd, name, parent, identity(before)))
        return fd

    def check_directories():
        for fd, name, parent, expected in directories:
            named = os.stat(name, follow_symlinks=False) if parent is None else os.stat(name, dir_fd=parent, follow_symlinks=False)
            if identity(os.fstat(fd)) != expected or identity(named) != expected:
                refuse()

    def link_identity(parent, name):
        before = os.stat(name, dir_fd=parent, follow_symlinks=False)
        if not stat.S_ISLNK(before.st_mode):
            refuse()
        fd = os.open(name, os.O_RDONLY | os.O_CLOEXEC, dir_fd=parent)
        held.append(fd)
        filesystem(fd, ns_magic)
        native = os.fstat(fd)
        if not stat.S_ISREG(native.st_mode) or native.st_dev < 0 or native.st_ino <= 0:
            refuse()
        named = os.stat(name, dir_fd=parent)
        if (native.st_dev, native.st_ino) != (named.st_dev, named.st_ino) or identity(before) != identity(os.stat(name, dir_fd=parent, follow_symlinks=False)) or identity(native) != identity(os.fstat(fd)):
            refuse()
        return {'dev': native.st_dev, 'ino': native.st_ino}

    def missing(parent, name):
        try:
            os.stat(name, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError as error:
            if error.errno != errno.ENOENT:
                raise
            return True
        return False

    def offsets(parent):
        fd = os.open('timens_offsets', os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=parent)
        held.append(fd)
        filesystem(fd, proc_magic)
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            refuse()
        raw = bytearray()
        while len(raw) <= 4096:
            piece = os.read(fd, min(4097 - len(raw), 4096))
            if not piece:
                break
            raw.extend(piece)
        if len(raw) > 4096 or identity(before) != identity(os.fstat(fd)) or identity(before) != identity(os.stat('timens_offsets', dir_fd=parent, follow_symlinks=False)):
            refuse()
        result = {}
        for line in raw.decode('ascii').splitlines():
            parts = line.split()
            if len(parts) != 3 or parts[0] not in {'monotonic', 'boottime'} or parts[0] in result or (re.fullmatch('-?(?:0|[1-9][0-9]*)', parts[1]) is None) or (re.fullmatch('(?:0|[1-9][0-9]*)', parts[2]) is None):
                refuse()
            seconds, nanoseconds = (int(parts[1]), int(parts[2]))
            if not 0 <= nanoseconds < 1000000000:
                refuse()
            result[parts[0]] = {'seconds': seconds, 'nanoseconds': nanoseconds}
        if set(result) != {'monotonic', 'boottime'}:
            refuse()
        return result
    try:
        proc = directory('/proc')
        process = directory(str(os.getpid()), proc)
        ns = directory('ns', process)
        mandatory = {name: link_identity(ns, name) for name in ('pid', 'user', 'mnt')}
        absent = (missing(ns, 'time'), missing(ns, 'time_for_children'), missing(process, 'timens_offsets'))
        if all(absent):
            time_view = {'state': 'LSTAT_ABSENT', 'paths': ['ns/time', 'ns/time_for_children', 'timens_offsets']}
        elif any(absent):
            refuse()
        else:
            current, children = (link_identity(ns, 'time'), link_identity(ns, 'time_for_children'))
            if current != children:
                refuse()
            time_view = {'state': 'OBSERVED', 'time': current, 'time_for_children': children, 'offsets': offsets(process)}
        check_directories()
        if mandatory != {name: link_identity(ns, name) for name in ('pid', 'user', 'mnt')}:
            refuse()
        final_absent = (missing(ns, 'time'), missing(ns, 'time_for_children'), missing(process, 'timens_offsets'))
        if final_absent != absent:
            refuse()
        if not any(absent):
            if time_view['time'] != link_identity(ns, 'time') or time_view['time_for_children'] != link_identity(ns, 'time_for_children') or time_view['offsets'] != offsets(process):
                refuse()
        check_directories()
        result = {'format': 'linux-gate.native-namespace-view.v1', 'mandatory': mandatory, 'time_interface': time_view}
    finally:
        failure = None
        for fd in reversed(held):
            try:
                os.close(fd)
            except OSError as error:
                failure = failure or error
        if failure is not None:
            raise ValueError('NATIVE_NAMESPACE_FD_RETIREMENT_UNCONFIRMED') from failure
    return result

class ObservationRefusedError(ValueError):
    """Unobserved or unsafe state never authorizes a cleanup."""

def require(ok: object, word: str) -> None:
    if not ok:
        raise ObservationRefusedError(word)

def identity(meta: os.stat_result) -> tuple[int, ...]:
    return (meta.st_dev, meta.st_ino, meta.st_mode, meta.st_uid, meta.st_gid, meta.st_nlink, meta.st_size, meta.st_mtime_ns, meta.st_ctime_ns)

def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode('ascii')

def close_all(descriptors: tuple[int, ...], primary: BaseException | None) -> None:
    errors: list[BaseException] = []
    for descriptor in descriptors:
        if descriptor >= 0:
            try:
                os.close(descriptor)
            except OSError as error:
                errors.append(error)
    if errors:
        debt = BaseExceptionGroup('readonly observer descriptor retirement', errors)
        if primary is not None:
            primary.add_note('READONLY_OBSERVER_FD_RETIREMENT_UNCONFIRMED')
            prior = primary.__cause__
            if prior is not None:
                debt = BaseExceptionGroup('readonly observer descriptor retirement', [prior, *errors])
            raise primary from debt
        raise debt

def pairs(rows: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in rows:
        require(key not in result, 'DUPLICATE_FIELD')
        result[key] = value
    return result

def read_record(directory: int, name: str, fields: frozenset[str], *, uid: int, mode: int=292, compact: bool=True) -> dict[str, Any]:
    """Only a caller's fixed public record; real stable named/held FD checks."""
    descriptor = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory)
    try:
        before = os.fstat(descriptor)
        require(stat.S_ISREG(before.st_mode) and before.st_uid == before.st_gid == uid and (stat.S_IMODE(before.st_mode) == mode) and (before.st_nlink == 1) and (0 < before.st_size <= LIMIT), 'RECORD_CUSTODY')
        raw = os.read(descriptor, LIMIT + 1)
        require(len(raw) == before.st_size and (not os.read(descriptor, 1)), 'RECORD_SIZE')
        require(identity(os.fstat(descriptor)) == identity(before) == identity(os.stat(name, dir_fd=directory, follow_symlinks=False)), 'RECORD_CHANGED')
        body = json.loads(raw, object_pairs_hook=pairs)
        require(type(body) is dict and set(body) == fields and (not compact or raw == canonical(body)), 'RECORD_PUBLIC_FIELDS')
        if name == 'bootstrap-owner.json':
            require(body['format'] == 'linux-gate.role-bootstrap-owner.v1' and body['run'] == RUN and ((body['dev'], body['ino']) == (DEV, INO)), 'BOOTSTRAP_BINDING')
            require(all((type(body[key]) is int and body[key] > 0 for key in ('pid', 'pgid', 'session', 'start_ticks'))), 'BOOTSTRAP_PID')
            require(type(body['boot_id']) is str and re.fullmatch('[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', body['boot_id']), 'BOOTSTRAP_BOOT')
        elif name == 'owner.json':
            require(body['run'] == RUN and all((type(body[key]) is int and body[key] > 0 for key in ('pid', 'pgid', 'leader_start'))), 'OWNER_BINDING')
        elif name == 'uncertainty.json':
            require(body == {'format': 'linux-gate.role-uncertainty.v1', 'run': RUN}, 'MARKER_FIELDS')
        body = public_projection(name, body)
        return {'state': 'READ', 'stat': identity(before), 'sha256': hashlib.sha256(raw).hexdigest(), 'public': body}
    finally:
        close_all((descriptor,), sys.exception())

def optional_record(directory: int, name: str, fields: frozenset[str]) -> dict[str, Any]:
    try:
        return read_record(directory, name, fields, uid=0)
    except FileNotFoundError:
        return {'state': 'ABSENT'}
    except (OSError, ValueError, TypeError) as error:
        return {'state': 'UNOBSERVED_UNSAFE', 'error_type': type(error).__name__, 'errno': getattr(error, 'errno', None)}

def stat_leaf(path: str) -> dict[str, Any]:
    """Closed literal path metadata only: no following links, no file content."""
    opened: list[int] = []
    try:
        current = os.open('/', DIRECTORY)
        opened.append(current)
        parts = path.removeprefix('/').split('/')
        for name in parts[:-1]:
            child = os.open(name, DIRECTORY, dir_fd=current)
            opened.append(child)
            require(identity(os.fstat(child))[:5] == identity(os.stat(name, dir_fd=current, follow_symlinks=False))[:5], 'PREFIX_PARENT_CHANGED')
            current = child
        before = os.stat(parts[-1], dir_fd=current, follow_symlinks=False)
        after = os.stat(parts[-1], dir_fd=current, follow_symlinks=False)
        require(identity(before) == identity(after), 'PREFIX_CHANGED')
        return {'state': 'PRESENT', 'stat': identity(before), 'symlink': stat.S_ISLNK(before.st_mode)}
    except FileNotFoundError:
        return {'state': 'ABSENT'}
    except (OSError, ValueError) as error:
        return {'state': 'UNOBSERVED_UNSAFE', 'error_type': type(error).__name__, 'errno': getattr(error, 'errno', None)}
    finally:
        close_all(tuple(reversed(opened)), sys.exception())

def runner_lock() -> dict[str, Any]:
    opened: list[int] = []
    try:
        parent = os.open('/data', DIRECTORY)
        opened.append(parent)
        directory = os.open('test-runs', DIRECTORY, dir_fd=parent)
        opened.append(directory)
        meta = os.stat('.runner.lock', dir_fd=directory, follow_symlinks=False)
        require((meta.st_uid, meta.st_gid) in {(0, 0), (1000, 1000)}, 'LOCK_METADATA')
        record = read_record(directory, '.runner.lock', frozenset({'run', 'pid', 'pgid', 'leader_start'}), uid=meta.st_uid, mode=384, compact=False)
        require(type(record['public']['run']) is str and record['public']['run'].isascii() and (len(record['public']['run']) <= RUN_LIMIT), 'LOCK_FIELDS')
        record['record_run_is_incident'] = record['public']['run'] == RUN
        return record
    except FileNotFoundError:
        return {'state': 'ABSENT'}
    except (OSError, ValueError, TypeError) as error:
        return {'state': 'UNOBSERVED_UNSAFE', 'error_type': type(error).__name__, 'errno': getattr(error, 'errno', None)}
    finally:
        close_all(tuple(reversed(opened)), sys.exception())

def proc_numbers(raw: bytes) -> dict[str, int]:
    """Discard process comm; output only actual numeric custody fields."""
    end = raw.rfind(b')')
    require(end > 0 and len(raw) <= LIMIT, 'PROC_STAT')
    tail = raw[end + 1:].split()
    require(len(tail) >= PROC_MIN_FIELDS, 'PROC_STAT')
    return {'pid': int(raw.split(b' ', 1)[0]), 'ppid': int(tail[1]), 'pgid': int(tail[2]), 'session': int(tail[3]), 'start_ticks': int(tail[19])}

def pidfd_number(pidfd: int) -> int:
    descriptor = os.open(f'/proc/self/fdinfo/{pidfd}', os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        raw = os.read(descriptor, LIMIT + 1)
        require(len(raw) <= LIMIT, 'PIDFD_INFO_LIMIT')
        rows = [line.partition(b':')[2].strip() for line in raw.splitlines() if line.startswith(b'Pid:')]
        require(len(rows) == 1, 'PIDFD_INFO')
        return int(rows[0])
    finally:
        close_all((descriptor,), sys.exception())

def process_from_held(pid: int, pidfd: int, directory: int) -> dict[str, Any]:
    """The real held pidfd and proc directory must still refer to one live PID."""
    if select.select([pidfd], [], [], 0)[0] or pidfd_number(pidfd) != pid:
        return {'state': 'UNOBSERVED_CHANGED', 'pid': pid, 'reason': 'PIDFD_TERMINAL_OR_REASSOCIATED'}
    descriptor = os.open('stat', os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory)
    try:
        before = proc_numbers(os.read(descriptor, LIMIT + 1))
    finally:
        close_all((descriptor,), sys.exception())
    descriptor = os.open('status', os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory)
    try:
        raw = os.read(descriptor, STATUS_LIMIT + 1)
        require(len(raw) <= STATUS_LIMIT, 'PROC_STATUS_LIMIT')
    finally:
        close_all((descriptor,), sys.exception())
    credentials: dict[str, list[int]] = {}
    for line in raw.splitlines():
        key, separator, value = line.partition(b':')
        if key in {b'Uid', b'Gid', b'Groups'}:
            require(bool(separator) and key.decode() not in credentials, 'PROC_STATUS')
            credentials[key.decode()] = [int(item) for item in value.split()]
    require(set(credentials) == {'Uid', 'Gid', 'Groups'}, 'PROC_STATUS')
    descriptor = os.open('stat', os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory)
    try:
        after = proc_numbers(os.read(descriptor, LIMIT + 1))
    finally:
        close_all((descriptor,), sys.exception())
    if before != after or before['pid'] != pid or select.select([pidfd], [], [], 0)[0] or (pidfd_number(pidfd) != pid):
        return {'state': 'UNOBSERVED_CHANGED', 'pid': pid, 'reason': 'PROCESS_CHANGED_DURING_STATUS'}
    return {'state': 'OBSERVED', **before, 'credentials': credentials, 'pidfd_terminal': False}

def proc_record(pid: int) -> dict[str, Any]:
    require(type(pid) is int and pid > 1, 'PID')
    descriptor = pidfd = -1
    try:
        pidfd = os.pidfd_open(pid)
        descriptor = os.open(f'/proc/{pid}', DIRECTORY)
        return process_from_held(pid, pidfd, descriptor)
    except (ProcessLookupError, FileNotFoundError):
        return {'state': 'ABSENT_AT_READ', 'pid': pid}
    except (OSError, ValueError, IndexError) as error:
        return {'state': 'UNOBSERVED_CHANGED', 'pid': pid, 'error_type': type(error).__name__, 'errno': getattr(error, 'errno', None)}
    finally:
        close_all((descriptor, pidfd), sys.exception())

def active(timer: int | tuple[int, int]) -> None:
    require(not select.select([timer] if isinstance(timer, int) else list(timer), [], [], 0)[0], 'READ_TIMER')

def observer_ancestry(timer: int | tuple[int, int]) -> dict[str, Any]:
    """Numeric at-read self/parent chain, each linked to its real held pidfd."""
    pid = os.getpid()
    records: list[dict[str, Any]] = []
    seen: set[int] = set()
    for _ in range(64):
        active(timer)
        if pid == 1:
            return {'state': 'OBSERVED_AT_READ', 'pid1_boundary': 1, 'processes': records}
        if pid <= 1 or pid in seen:
            return {'state': 'UNOBSERVED_CHAIN', 'processes': records, 'next_pid': pid}
        seen.add(pid)
        item = proc_record(pid)
        records.append(item)
        if item['state'] != 'OBSERVED':
            return {'state': 'UNOBSERVED_CHAIN', 'processes': records, 'next_pid': pid}
        pid = item['ppid']
    return {'state': 'UNOBSERVED_CHAIN_LIMIT', 'processes': records, 'next_pid': pid}

def begin_capture_timer(parent_timer: int | None=None) -> int:
    """Borrow the actual outer timer unchanged, or own the original standalone2s timer."""
    if parent_timer is not None:
        require(type(parent_timer) is int and parent_timer >= 0, 'READ_TIMER_DESCRIPTOR')
        active(parent_timer)
        return parent_timer
    timer = -1
    try:
        timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
        os.timerfd_settime_ns(timer, initial=2000000000, interval=0)
    except BaseException:
        close_all((timer,), sys.exception())
        raise
    return timer

def validate_root_role_run(run: str) -> str:
    """Only the closed installed-role courier uses a nonce-named protected directory."""
    if _ROOT_ROLE_RUN_RE.fullmatch(run) is None:
        raise UsageError('invalid installed-role run name')
    return run

class _RootRoleScope:
    """Read-only native custody of the fixed protected nonce namespace."""

    def __init__(self, run: str) -> None:
        validate_root_role_run(run)
        self.run = run
        self.fds: list[int] = []
        self.edges: list[tuple[int, str, int]] = []
        self.directory: int | None = None
        try:
            current = os.open('/', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
            self.fds.append(current)
            for name in (None, 'scratch', 'linux-gate-installed-role', run):
                if name is not None:
                    try:
                        child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=current)
                    except FileNotFoundError:
                        if name == 'scratch':
                            raise InfraError('installed-role native ancestor is absent') from None
                        self.verify()
                        return
                    self.fds.append(child)
                    self.edges.append((current, name, child))
                    current = child
                self.check_directory(current, private=name in ('linux-gate-installed-role', run))
            self.directory = current
            self.verify()
        except BaseException:
            self.close()
            raise

    @staticmethod
    def check_directory(fd: int, *, private: bool) -> None:
        meta = os.fstat(fd)
        if not stat.S_ISDIR(meta.st_mode) or (meta.st_uid, meta.st_gid) != (0, 0) or meta.st_mode & 18:
            raise InfraError('installed-role native ancestor is unsafe')
        if private and stat.S_IMODE(meta.st_mode) != ROOT_ROLE_MODE:
            raise InfraError('installed-role private ancestor mode is unsafe')

    def verify(self) -> None:
        if not self.fds:
            raise InfraError('installed-role ancestor scope is retired')
        self.check_directory(self.fds[0], private=False)
        for parent, name, child in self.edges:
            self.check_directory(child, private=name in ('linux-gate-installed-role', self.run))
            before = os.fstat(child)
            after = os.stat(name, dir_fd=parent, follow_symlinks=False)
            fields = ('st_dev', 'st_ino', 'st_mode', 'st_uid', 'st_gid')
            if any((getattr(before, key) != getattr(after, key) for key in fields)):
                raise InfraError('installed-role native ancestor changed')

    def close(self) -> None:
        closing, self.fds = (self.fds, [])
        self.directory = None
        failure: OSError | None = None
        for fd in reversed(closing):
            try:
                os.close(fd)
            except OSError as error:
                failure = failure or error
        if failure is not None:
            raise InfraError('installed-role ancestor retirement is unconfirmed') from failure

def public_projection(name, body):
    if name == 'bootstrap-owner.json':
        require(body['namespaces'] == EXPECTED_NAMESPACE, 'BOOTSTRAP_NAMESPACE_CHANGED')
        require(body['boot_id'] == EXPECTED_BOOT, 'BOOTSTRAP_BOOT_CHANGED')
        require(body['pid'] == body['pgid'] == body['session'], 'BOOTSTRAP_SESSION')
    elif name.startswith('prefix-'):
        n = int(name.removeprefix('prefix-').removesuffix('.json'))
        require(body['format'] == 'linux-gate.role-created-prefix.v1' and body['path'] == PREFIXES[n], 'PREFIX_BINDING')
        require(type(body['identity']) is list and len(body['identity']) == 2 and all((type(v) is int and v >= 0 for v in body['identity'])), 'PREFIX_IDENTITY')
    elif name == 'prefixes.json':
        require(body['format'] == 'linux-gate.role-prefix-ownership.v1' and type(body['prefixes']) is dict and (set(body['prefixes']) == set(PREFIXES)), 'PREFIX_SET')
        for value in body['prefixes'].values():
            require(type(value) is dict and set(value) == {'dev', 'ino'} and all((type(v) is int and v >= 0 for v in value.values())), 'PREFIX_MAP')
    elif name == '.runner.lock':
        require(type(body['run']) is str and body['run'].isascii() and (len(body['run']) <= RUN_LIMIT) and all((type(body[k]) is int and body[k] >= 0 for k in ('pid', 'pgid', 'leader_start'))), 'LOCK_TYPES')
    return body

def observe():
    require(sys.platform == 'linux' and os.uname().machine == 'aarch64' and (os.uname().nodename == 'trader-test') and (sys.version_info[:3] == (3, 14, 8)), 'NATIVE_PROFILE')
    require(os.getresuid() == os.getresgid() == (0, 0, 0), 'ACTUAL_ROOT')
    timer = begin_capture_timer()
    scope = None
    try:
        scope = _RootRoleScope(RUN)
        require(scope.directory is not None, 'CASE_NAMESPACE_ABSENT')
        directory = scope.directory
        require((os.fstat(directory).st_dev, os.fstat(directory).st_ino) == (DEV, INO), 'CREATION_IDENTITY')
        active(timer)
        require(_native_namespace_view() == EXPECTED_NAMESPACE, 'CURRENT_NAMESPACE_CHANGED')
        fd = os.open('/proc/sys/kernel/random/boot_id', os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            boot = os.read(fd, 129).decode('ascii').strip()
        finally:
            close_all((fd,), sys.exception())
        require(boot == EXPECTED_BOOT, 'CURRENT_BOOT_CHANGED')
        ancestry_before = observer_ancestry(timer)
        records = {}
        records['bootstrap-owner.json'] = optional_record(directory, 'bootstrap-owner.json', frozenset({'format', 'run', 'dev', 'ino', 'pid', 'pgid', 'session', 'start_ticks', 'boot_id', 'namespaces'}))
        records['owner.json'] = optional_record(directory, 'owner.json', frozenset({'run', 'pid', 'pgid', 'leader_start'}))
        records['uncertainty.json'] = optional_record(directory, 'uncertainty.json', frozenset({'format', 'run'}))
        records['prefixes.json'] = optional_record(directory, 'prefixes.json', frozenset({'format', 'prefixes'}))
        for n in range(6):
            active(timer)
            scope.verify()
            name = f'prefix-{n}.json'
            records[name] = optional_record(directory, name, frozenset({'format', 'path', 'identity'}))
        active(timer)
        prefixes = {path: stat_leaf(path) for path in (*PREFIXES, '/run/trader-sbox-channel')}
        data = stat_leaf('/data')
        lock = runner_lock()
        bootstrap = records['bootstrap-owner.json'].get('public', {})
        owner = records['owner.json'].get('public', {})
        pids = {v for v in (bootstrap.get('pid'), owner.get('pid')) if type(v) is int and v > 1}
        process_before = {str(pid): proc_record(pid) for pid in sorted(pids)}
        all_processes = []
        unobserved = []
        names = sorted((int(n) for n in os.listdir('/proc') if n.isdecimal() and int(n) > 1))
        require(len(names) <= 4096, 'PROCESS_LIMIT')
        for pid in names:
            active(timer)
            item = proc_record(pid)
            if item['state'] == 'UNOBSERVED_CHANGED':
                unobserved.append(item)
            uid = item.get('credentials', {}).get('Uid', [])
            if set(uid) & {1000, 1010} or item.get('pgid') in {bootstrap.get('pgid'), owner.get('pgid')} or item.get('session') == bootstrap.get('session'):
                all_processes.append(item)
        process_after = {str(pid): proc_record(pid) for pid in sorted(pids)}
        ancestry_after = observer_ancestry(timer)
        active(timer)
        scope.verify()
        require((os.fstat(directory).st_dev, os.fstat(directory).st_ino) == (DEV, INO), 'FINAL_CREATION_IDENTITY')
        return {'format': 'p6.installed-role-public-observation.v1', 'run': RUN, 'source_head': HEAD, 'staging_dev': DEV, 'staging_ino': INO, 'boot_id': boot, 'namespaces': EXPECTED_NAMESPACE, 'records': records, 'prefix_metadata': prefixes, 'data_metadata': data, 'data_before_provenance': 'original precondition-census: directory1000:1000:0750/ACLabsent; historical dev/ino UNRECORDED', 'lock_record_metadata': lock, 'case_owner_before': process_before, 'case_owner_after': process_after, 'case_or_actor_processes': all_processes, 'unobserved_processes': unobserved, 'observer_ancestry_before': ancestry_before, 'observer_ancestry_after': ancestry_after, 'effects': False, 'lock_acquired': False}
    finally:
        try:
            if scope is not None:
                scope.close()
        finally:
            close_all((timer,), sys.exception())
result = observe()
print('P6_INSTALLED_ROLE_PUBLIC ' + json.dumps(result, sort_keys=True, separators=(',', ':')))
