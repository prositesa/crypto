"""UNBOUND CLOCK primitive Root driver. ROOT only, no daemon/P0 acceptance."""
import errno
import hashlib
import json
import os
import runpy
import select
import signal
import stat
import sys
import time
from pathlib import Path
BINDING = {'format': 'p6.clock.root-observer-diagnostic.bound.v1', 'frozen': 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\p6-full-closure\\clock-root-700533e4bd99', 'head': '700533e4bd996a6545085e5cdd6850e84d75d1b9', 'archive_sha256': 'e5b130adfd216dca51a6dcd165acfd85bff8ba23d3d5eef1e16986c75df5928f', 'manifest_sha256': 'b7a040a3e45a56bd71ca07e7286968fd0b03bb45b3a633efe499a8ff63b3c878', 'file_count': 2024, 'native_ast': {'tests/unit/deploy/test_brain_clock_observer.py::_native_observer_control': '4a16ec467692af8f8844f5f8ff1bce91fc6f0efbe644bc36fe25542a65fce8dc'}, 'critical_pins': {'scripts/linux_gate.py': 'd51039f5b44fdb679f97dad2514e31e743c3b43f137c94e1c1e529c00b830b67', 'deploy/router/brain_startup_coordinator.py': '1354689f8e0a3b00317fc172b6eb945da001b2ab5f5cd41afcd7492b8bc9041f', 'deploy/router/brain_clock_probe.py': 'f0669d8c86c6f592abcb79555cdbe2b472345ead3a0c5084c40cc110633fe2d0', 'deploy/router/brain_account_homes.py': '323081ace9a36ba09bc18154df349da798460662fa446168d086543c7f42de07', 'deploy/router/brain_root_policy.py': 'e5fa37a6c87022313fcae584a6b6079f3b66f739c45cf878761132558374bacd', 'deploy/router/brain_spawn_helper.py': '3bd70372d591c13aceb5db14b3ac8de74246b3f42bbf2a9030370d9616e57941', 'deploy/router/supervisor.py': '1de052f31501df0ba8c7f072e7fe916b6f9c2b16b349a609e186a2efb7b5e94c', 'deploy/router/supervisor_image.py': '405eacb67cee8602f0117f8e34329586a27b62394ca2625369c98ccc4cf7dc1f', 'tests/unit/deploy/test_brain_clock_observer.py': '12918dffa5c864cae5b9307b0fbea1fa0344c138c95cc64acfda0cc3deb770fb', 'tests/unit/deploy/test_brain_clock_observer_lifecycle.py': '815fbbd659df012752e1e661347ef5e513fe7e6f8f2b106cca8b41ef243e8a17'}}
WORK = Path('/work')
MANIFEST = Path('/root-clock-frozen-manifest.json')
STAGED = Path('/usr/local/lib/trader-vps/brain_startup_coordinator.py')
FILES = None
CONTROLS = [('tests/unit/deploy/test_brain_clock_observer.py', '_native_observer_control')]

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def root_identity():
    raw = Path('/proc/self/status').read_bytes()
    assert len(raw) <= 65536
    fields = {line.split(':', 1)[0]: line.split(':', 1)[1].strip() for line in raw.decode('ascii').splitlines() if ':' in line}
    assert os.getresuid() == os.getresgid() == (0, 0, 0)
    assert fields['CapEff'] == fields['CapBnd'] == '00000000a80425fb'
    return {'pid': os.getpid(), 'uid': list(os.getresuid()), 'gid': list(os.getresgid()), 'cap_eff': fields['CapEff'], 'cap_bnd': fields['CapBnd']}

def children():
    raw = Path(f'/proc/self/task/{os.getpid()}/children').read_bytes()
    assert len(raw) <= 4096
    return [int(value) for value in raw.split()]

def no_waitable_children():
    try:
        os.waitpid(-1, os.WNOHANG)
    except ChildProcessError:
        return
    raise AssertionError('OWNED_CHILD_REMAINS')

def descriptors():
    result = {}
    vanished = []
    names = os.listdir('/proc/self/fd')
    assert len(names) <= 1024
    for name in names:
        assert name.isascii() and name.isdecimal()
        descriptor = int(name)
        try:
            info = os.fstat(descriptor)
        except OSError as error:
            assert error.errno == errno.EBADF
            vanished.append(descriptor)
        else:
            result[name] = [info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid, info.st_nlink, info.st_rdev]
    assert len(vanished) <= 1
    return result

def file_stamp(info):
    return [info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid, info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns]

def _private_rootfs_view(path):
    descriptor = os.open('/proc/self/mountinfo', os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    chunks = []
    total = 0
    try:
        while True:
            data = os.read(descriptor, 16384)
            if not data:
                break
            total += len(data)
            assert total <= 524288
            chunks.append(data)
    finally:
        os.close(descriptor)
    raw = b''.join(chunks)
    lines = raw.decode('utf-8').splitlines()
    assert len(lines) <= 4096
    wanted = str(path)
    candidates = []
    roots = []
    for line in lines:
        fields = line.split()
        assert len(fields) >= 10 and '-' in fields
        separator = fields.index('-')
        assert separator >= 6 and len(fields) >= separator + 4
        point = fields[4]
        if not (point == '/' or wanted == point or wanted.startswith(point.rstrip('/') + '/')):
            continue
        assert fields[0].isascii() and fields[0].isdecimal() and fields[1].isascii() and fields[1].isdecimal()
        assert len(fields[0]) <= 12 and len(fields[1]) <= 12 and (len(fields[2]) <= 32)
        assert point == '/'
        filesystem = fields[separator + 1]
        assert 0 < len(filesystem) <= 64 and filesystem.isascii() and all((value.isalnum() or value in '._-' for value in filesystem))
        assert fields[3].startswith('/')
        options = fields[5].split(',')
        assert 'rw' in options and 'ro' not in options
        record = {'mount_id': int(fields[0]), 'parent_id': int(fields[1]), 'device': fields[2], 'root_path_sha256': hashlib.sha256(fields[3].encode('utf-8')).hexdigest(), 'mountpoint': '/', 'filesystem': filesystem, 'writable': True}
        candidates.append(record)
        if point == '/':
            roots.append(record)
    assert len(roots) == len(candidates) == 1 and roots[0] == candidates[0]
    root_stat = Path('/').lstat()
    path_stat = path.lstat()
    root_device = str(os.major(root_stat.st_dev)) + ':' + str(os.minor(root_stat.st_dev))
    assert roots[0]['device'] == root_device and path_stat.st_dev == root_stat.st_dev
    return {'root_mount': roots[0], 'cover_mount': candidates[0], 'root_st_dev': root_stat.st_dev, 'path_st_dev': path_stat.st_dev, 'same_root_mount': True, 'raw_mountinfo_sha256': hashlib.sha256(raw).hexdigest()}

def inventory(base):
    values = {}
    for path in base.rglob('*'):
        info = path.lstat()
        assert not path.is_symlink()
        assert stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)
        if stat.S_ISREG(info.st_mode):
            relative = path.relative_to(base).as_posix()
            values[relative] = digest(path)
        assert len(values) <= 10000
    return values

def processes():
    found = {}
    for path in Path('/proc').iterdir():
        if not path.name.isdecimal():
            continue
        try:
            raw = (path / 'stat').read_bytes()
        except FileNotFoundError:
            continue
        assert len(raw) <= 65536
        found[path.name] = int(raw.rsplit(b') ', 1)[1].split()[19])
        assert len(found) <= 4096
    return found

def directory_stamp(info):
    return [info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid]

def stage_coordinator():
    assert not STAGED.exists() and (not STAGED.is_symlink())
    made = []
    parent = Path('/')
    for name in STAGED.parent.parts[1:]:
        parent = parent / name
        try:
            before = parent.lstat()
        except FileNotFoundError:
            parent.mkdir(mode=493)
            before = parent.lstat()
            made.append((parent, directory_stamp(before)))
        assert stat.S_ISDIR(before.st_mode) and before.st_uid == before.st_gid == 0
        assert not before.st_mode & 18
    source = WORK / 'deploy/router/brain_startup_coordinator.py'
    raw = source.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == BINDING['critical_pins']['deploy/router/brain_startup_coordinator.py']
    writer = os.open(STAGED, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 384)
    try:
        os.fchmod(writer, 420)
        offset = 0
        while offset < len(raw):
            offset += os.write(writer, raw[offset:])
        os.fsync(writer)
        info = os.fstat(writer)
        assert stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 420
        assert info.st_uid == info.st_gid == 0 and info.st_nlink == 1
        assert info.st_dev == Path('/').lstat().st_dev
    finally:
        os.close(writer)
    descriptor = os.open(STAGED, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    expected = file_stamp(os.fstat(descriptor))
    assert file_stamp(STAGED.lstat()) == expected
    assert digest(STAGED) == hashlib.sha256(raw).hexdigest()
    directory = os.open(STAGED.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
    return (descriptor, expected, made)

def stage_check(held):
    descriptor, expected, made = held
    assert file_stamp(os.fstat(descriptor)) == file_stamp(STAGED.lstat()) == expected
    assert digest(STAGED) == BINDING['critical_pins']['deploy/router/brain_startup_coordinator.py']
    for parent in [Path('/'), *reversed(STAGED.parent.parents), STAGED.parent]:
        info = parent.lstat()
        assert stat.S_ISDIR(info.st_mode) and info.st_uid == info.st_gid == 0
        assert not info.st_mode & 18
    for path, stamp in made:
        assert directory_stamp(path.lstat()) == stamp
    return {'path': str(STAGED), 'stamp': expected, 'sha256': digest(STAGED), 'linux_native_rootfs': True, 'read_only_held_descriptor': True, 'filesystem_readonly': False}

def stage_remove(held):
    descriptor, expected, made = held
    try:
        stage_check(held)
        STAGED.unlink()
        after = os.fstat(descriptor)
        assert after.st_nlink == 0
        assert file_stamp(after)[:5] == expected[:5]
        assert after.st_size == expected[6] and after.st_mtime_ns == expected[7]
        post_identity = file_stamp(after)
        data = os.pread(descriptor, expected[6] + 1, 0)
        assert len(data) == expected[6]
        assert hashlib.sha256(data).hexdigest() == BINDING['critical_pins']['deploy/router/brain_startup_coordinator.py']
        assert file_stamp(os.fstat(descriptor)) == post_identity
        assert not STAGED.exists() and (not STAGED.is_symlink())
        directory = os.open(STAGED.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        os.close(descriptor)
    for path, stamp in reversed(made):
        assert directory_stamp(path.lstat()) == stamp
        path.rmdir()
        assert not path.exists()
    return True

def loaded_sources():
    found = {}
    for module in tuple(sys.modules.values()):
        name = getattr(module, '__file__', None)
        if type(name) is not str:
            continue
        if name.startswith('/src/'):
            raise AssertionError('SOURCE_BIND_IMPORT_REFUSED')
        if name.startswith('/work/'):
            relative = Path(name).relative_to(WORK).as_posix()
            assert relative in FILES and digest(Path(name)) == FILES[relative]
            found[relative] = digest(Path(name))
        if name == str(STAGED):
            assert digest(STAGED) == BINDING['critical_pins']['deploy/router/brain_startup_coordinator.py']
            found['FIXED_ROOT_COORDINATOR'] = digest(STAGED)
    return found

def sanitized_error(error):
    allowed = {'ClockProbeHeldError', 'InstallationHeldError', 'AssertionError', 'RuntimeError', 'OSError', 'PermissionError', 'FileNotFoundError', 'ProcessLookupError', 'ChildProcessError', 'BlockingIOError', 'ValueError', 'TypeError', 'AttributeError', 'ImportError', 'OverflowError', 'TimeoutError', 'KeyError'}
    chain = []
    seen = set()
    current = error
    for _index in range(8):
        if current is None or id(current) in seen:
            break
        seen.add(id(current))
        frames = []
        trace = current.__traceback__
        while trace is not None and len(frames) < 48:
            code = trace.tb_frame.f_code
            filename = code.co_filename
            if filename.startswith('/work/'):
                name = Path(filename).relative_to(WORK).as_posix()
                assert name in FILES
            elif filename == str(STAGED):
                name = 'FIXED_ROOT_COORDINATOR'
            elif filename.startswith('<') and filename.endswith('>'):
                name = 'OWNED_WRAPPER_INSTRUMENTATION'
            else:
                name = 'OTHER_PYTHON_FRAME'
            function = code.co_name
            if not function.isascii() or len(function) > 96:
                function = 'UNLISTED_FUNCTION'
            frames.append({'source': name, 'function': function, 'line': trace.tb_lineno})
            trace = trace.tb_next
        number = current.errno if isinstance(current, OSError) else None
        assert number is None or type(number) is int
        if number is not None and (not 0 <= number <= 4095):
            number = None
        cause = current.__cause__
        context = current.__context__
        linked = cause if cause is not None else context
        chain.append({'exception_class': type(current).__name__ if type(current).__name__ in allowed else 'UNLISTED_EXCEPTION', 'native_oserror_errno': number, 'frames': frames, 'traceback_truncated': trace is not None, 'link': 'cause' if cause is not None else 'context' if context is not None else None, 'context_was_suppressed': bool(current.__suppress_context__)})
        current = linked
    assert len(chain) <= 8
    return {'chain': chain, 'chain_truncated': current is not None and id(current) not in seen, 'arguments_or_locals_logged': False, 'production_source_or_guard_changed': False}

def identity_equality_trace():
    """Diagnostic-only closed equality masks, never values or arbitrary locals."""
    owner_pid = os.getpid()
    captures = 0
    expected = str(WORK / 'deploy/router/brain_clock_probe.py')

    def trace(frame, event, _arg):
        nonlocal captures
        if os.getpid() != owner_pid:
            sys.settrace(None)
            return None
        code = frame.f_code
        if code.co_filename != expected or code.co_name != '_step' or code.co_firstlineno != 755:
            return None
        if event == 'call':
            return trace
        if event != 'line' or frame.f_lineno != 764:
            return trace
        captures += 1
        assert 1 <= captures <= 2
        operation = frame.f_locals['self']
        snapshot = frame.f_locals['snapshot']
        assert type(operation) is frame.f_globals['PeerOperation']
        assert type(snapshot) is frame.f_globals['_PeerSnapshot']
        assert operation.stage in {'PRE', 'POST'}
        identities, ticks = operation.base
        observed = snapshot.identities
        assert type(identities) is tuple and type(observed) is tuple
        assert len(identities) == len(observed) == 3
        assert all((type(row) is tuple and len(row) == 6 for row in (*identities, *observed)))
        assert all((type(value) is int for row in (*identities, *observed) for value in row))
        assert type(ticks) is type(snapshot.start_ticks) is int
        mask = [[expected_value == actual_value for expected_value, actual_value in zip(a, b, strict=True)] for a, b in zip(identities, observed, strict=True)]
        print(json.dumps({'status': 'CLOCK_IDENTITY_EQUALITY_DIAGNOSTIC', 'stage': operation.stage, 'rows': ['proc_root', 'original_peer', 'original_peer_ns'], 'fields': ['dev', 'ino', 'mode', 'uid', 'gid', 'nlink'], 'identity_equal_mask': mask, 'start_ticks_equal': ticks == snapshot.start_ticks, 'guard_or_source_replaced': False, 'raw_values_messages_or_locals_logged': False, 'diagnostic_only': True}), flush=True)
        if not all((all(row) for row in mask)) or ticks != snapshot.start_ticks:
            sys.settrace(None)
            return None
        return trace
    return trace

def worker(path, function, close_fd):
    os.setsid()
    os.close(close_fd)
    assert sys.dont_write_bytecode and os.getpid() == os.getpgrp() == os.getsid(0)
    namespace = runpy.run_path(str(WORK / path), run_name='clock_root_primitive')
    control = namespace[function]
    assert control.__code__.co_filename == str(WORK / path)
    before = descriptors()
    root = root_identity()
    assert children() == []
    assert sys.gettrace() is None
    try:
        sys.settrace(identity_equality_trace())
        control()
    finally:
        sys.settrace(None)
    assert sys.gettrace() is None
    assert children() == []
    no_waitable_children()
    after = descriptors()
    assert after == before
    assert root_identity() == root
    modules = loaded_sources()
    assert path not in modules or modules[path] == FILES[path]
    print(json.dumps({'status': 'CLOCK_PRIMITIVE_WORKER_FINAL', 'function': function, 'pid': os.getpid(), 'session': os.getsid(0), 'raw_function_returned': True, 'fd_before': before, 'fd_after': after, 'children_after': [], 'root': root, 'loaded_sources': modules, 'cleanup_complete': True}), flush=True)

def run_control(path, function, stage_fd):
    read_fd, write_fd = os.pipe2(os.O_CLOEXEC | os.O_NONBLOCK)
    pid = os.fork()
    if pid == 0:
        try:
            os.close(read_fd)
            os.set_blocking(write_fd, True)
            os.dup2(write_fd, 1)
            os.dup2(write_fd, 2)
            os.close(write_fd)
            worker(path, function, stage_fd)
        except BaseException as error:
            print(json.dumps({'status': 'CLOCK_PRIMITIVE_WORKER_ERROR', 'function': function, 'error_class': type(error).__name__, 'sanitized_native_error': sanitized_error(error)}), flush=True)
            os._exit(1)
        os._exit(0)
    os.close(write_fd)
    pidfd = os.pidfd_open(pid)
    raw = bytearray()
    eof = False
    status = None
    deadline = time.monotonic() + 45
    try:
        while not eof or os.waitid(os.P_PIDFD, pidfd, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None:
            if time.monotonic() >= deadline:
                signal.pidfd_send_signal(pidfd, signal.SIGKILL)
                raise RuntimeError('CLOCK_PRIMITIVE_WORKER_TIMEOUT')
            if not eof and select.select([read_fd], [], [], 0.01)[0]:
                part = os.read(read_fd, 8192)
                if not part:
                    eof = True
                raw.extend(part)
                assert len(raw) <= 131072
            elif eof:
                select.select([], [], [], 0.001)
        actual, status = os.waitpid(pid, 0)
        assert actual == pid
    finally:
        if status is None:
            try:
                signal.pidfd_send_signal(pidfd, signal.SIGKILL)
            except ProcessLookupError:
                pass
            limit = time.monotonic() + 5
            while os.waitid(os.P_PIDFD, pidfd, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None:
                assert time.monotonic() < limit
                select.select([], [], [], 0.001)
            os.waitpid(pid, 0)
        os.close(pidfd)
        os.close(read_fd)
    text = raw.decode('utf-8', errors='strict')
    rows = [json.loads(line) for line in text.splitlines()]
    assert all((type(row) is dict for row in rows))
    finals = [row for row in rows if row.get('status') == 'CLOCK_PRIMITIVE_WORKER_FINAL']
    proof_name = 'NATIVE_CLOCK_OBSERVER_PROOF' if function == '_native_observer_control' else 'NATIVE_CLOCK_GROUP_BIRTH_PROOF'
    proofs = [row for row in rows if row.get('status') == proof_name]
    for row in rows:
        print(json.dumps(row), flush=True)
    assert status == 0 and eof and (len(finals) == len(proofs) == 1)
    assert finals[0]['pid'] == finals[0]['session'] == pid
    assert finals[0]['function'] == function and finals[0]['cleanup_complete']
    return {'function': function, 'worker_pid': pid, 'native_wait_status': status, 'eof': eof, 'pidfd_owned_and_closed': True, 'reaped': True}

def closed_hook(_kind, error, _traceback):
    print(json.dumps({'status': 'CLOCK_DRIVER_EXCEPTION', 'exception_class': type(error).__name__, 'sanitized_native_error': sanitized_error(error), 'qualified': False, 'phase_ready': False}), flush=True)

def main():
    global FILES
    sys.excepthook = closed_hook
    assert sys.dont_write_bytecode
    assert BINDING['format'] == 'p6.clock.root-observer-diagnostic.bound.v1'
    assert sys.argv[1:] == [BINDING['manifest_sha256'], BINDING['head'], BINDING['archive_sha256'], str(BINDING['file_count'])]
    assert sys.version.split()[0] == '3.14.8' and os.uname().machine == 'x86_64'
    assert Path.cwd() == WORK
    sys.path[:0] = [str(WORK), str(WORK / 'src')]
    assert digest(MANIFEST) == BINDING['manifest_sha256']
    FILES = json.loads(MANIFEST.read_text(encoding='utf-8'))['files']
    assert len(FILES) == BINDING['file_count']
    assert inventory(Path('/src')) == FILES
    assert os.statvfs('/src').f_flag & os.ST_RDONLY
    initial_work = inventory(WORK)
    assert all((initial_work[name] == pin for name, pin in FILES.items()))
    root = root_identity()
    process_before = processes()
    assert children() == []
    no_waitable_children()
    fds = descriptors()
    root_mount = _private_rootfs_view(Path('/run'))
    fixed_parent_mount = _private_rootfs_view(Path('/usr/local/lib'))
    held = None
    failed = False
    returned = []
    checks = {}
    print(json.dumps({'status': 'CLOCK_DRIVER_PRECONDITIONS', 'root': root, 'source_readonly': True, 'cwd': '/work', 'requested_controls': 1, 'run_mount': root_mount, 'fixed_parent_mount': fixed_parent_mount, 'phase_ready': False}), flush=True)
    try:
        held = stage_coordinator()
        staged_before = stage_check(held)
        for path, function in CONTROLS:
            stage_check(held)
            returned.append(run_control(path, function, held[0]))
            assert processes() == process_before
            assert children() == []
            no_waitable_children()
            assert stage_check(held) == staged_before
        checks['fixed_native_source_before_after'] = staged_before
    except BaseException:
        failed = True
        raise
    finally:
        complete = False
        try:
            if held is not None:
                checks['root_staged_source_removed'] = stage_remove(held)
            else:
                checks['root_staged_source_removed'] = not STAGED.exists() and (not STAGED.is_symlink())
            checks['source_identity_held'] = inventory(Path('/src')) == FILES
            checks['work_identity_held'] = inventory(WORK) == initial_work
            checks['root_identity_held'] = root_identity() == root
            checks['fd_identity_held'] = descriptors() == fds
            checks['process_identity_held'] = processes() == process_before
            checks['children_after'] = children()
            no_waitable_children()
            checks['run_mount_identity_held'] = _private_rootfs_view(Path('/run')) == root_mount
            checks['fixed_parent_mount_identity_held'] = _private_rootfs_view(Path('/usr/local/lib')) == fixed_parent_mount
            complete = all((value for key, value in checks.items() if key != 'children_after')) and checks['children_after'] == []
        finally:
            print(json.dumps({'status': 'CLOCK_DRIVER_FINAL', 'original_failure_reraised': failed, 'controls_requested': 1, 'returned': returned, 'native_cleanup_complete': bool(complete), 'checks': checks, 'direct_probe_and_manual_group_only': True, 'full_daemon_or_central_reaper_or_P0': False, 'phase_ready': False}), flush=True)
        if not failed and (not complete):
            raise RuntimeError('CLOCK_NATIVE_CLEANUP_UNCONFIRMED')
if __name__ == '__main__':
    main()
