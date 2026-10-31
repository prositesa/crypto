"""UNBOUND CLOCK primitive Root driver. ROOT only, no daemon/P0 acceptance."""
from __future__ import annotations
from types import FunctionType, TracebackType
import socket
import re
import stat
from typing import cast
import errno
import hashlib
import json
import os
import runpy
import select
import signal
import sys
import time
from pathlib import Path
BINDING = {'format': 'p6.clock.root-daemon-relay.bound.v1', 'frozen': 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\clock-ir23-d2', 'head': 'c0758016577324c92c0ec52c7227e5e2f858bf7f', 'archive_sha256': 'c7e6759943ae6a4f9d5a8b7e8147a84a0afac1c0619c2e6a6d65fe8e875abd01', 'manifest_sha256': '98fbc9d220e2e322e4f7f0f50acdb8edaf240dd9c9d844196a72d48d95ad1ff8', 'file_count': 2031, 'native_ast': {'tests/unit/deploy/test_brain_clock_daemon_relay.py::_native_clock_daemon_relay_control': '7b5f390a3cfa38b6f3a6c7bed15a11a1d136f6c10d09590d0101864da7417fa8'}, 'critical_pins': {'scripts/linux_gate.py': 'fc59c869f6c96145c30a36d1e9fcdc9d307f4bcf7d3db4110dd417bc6b563ab5', 'deploy/router/brain_startup_coordinator.py': '1354689f8e0a3b00317fc172b6eb945da001b2ab5f5cd41afcd7492b8bc9041f', 'deploy/router/brain_clock_probe.py': '259b6ddff0f614e0e164498865614f6230748413c074484b558af55c678e9cf3', 'deploy/router/brain_account_homes.py': '323081ace9a36ba09bc18154df349da798460662fa446168d086543c7f42de07', 'deploy/router/brain_root_policy.py': 'ae972b63524ddceb100efa19e74b6bbfd038f2e3cdbced30d04aa3893846989d', 'deploy/router/brain_spawn_helper.py': '4b0d031e77bae4399aeb0e5a95604f4833f43e9d61e32a7eae64412eca4dd096', 'deploy/router/supervisor.py': 'e9aa036273214a4932883cea8b8300589e45e9ab1b922c58ef611241e8b65594', 'deploy/router/supervisor_image.py': '76f81778225865f1ac3a1333518af6e2f06d957e8ea1de70f54c949ba07a551b', 'tests/unit/deploy/test_brain_clock_observer.py': '6dbc0da70b827a0c01b5f424805212c41f979636e96fa56899aac52429b27519', 'tests/unit/deploy/test_brain_clock_observer_lifecycle.py': '03f419044b2f2327a91a1507bfc4f97b4b07cda840ef3c3bfc6dc02da0e46ebf', 'tests/unit/deploy/test_brain_clock_proc_identity.py': 'a0947eae603b3101ef3cff8250281eb9efd21a10c57b888cf7814ea339cc4972', 'tests/unit/deploy/test_image_context.py': 'dd5ce9e293505bed0387a0a28c0c83080040e2ec34a2283eb838637457c7db73', 'tests/unit/deploy/test_brain_clock_daemon_relay.py': 'e58587f04642c587658b7df518b1476846d7a3559a463f62fd185a117b6e681e', 'deploy/router/brain_runtime_policy.py': '965ec5801a1e2a48e27971c843867e3c15dcb36c6aaa0c45c0e0dd2f6d108d59', 'src/trader_safebox/attestd/helper_client.py': '16bd6784d414e2e73e4bbced45cb9282a2581671c3632fa0c4320dc557508d43'}, 'stage_hashes': {'/usr/local/lib/trader-vps/brain_startup_coordinator.py': '1354689f8e0a3b00317fc172b6eb945da001b2ab5f5cd41afcd7492b8bc9041f', '/usr/local/lib/trader-vps/brain_clock_probe.py': '259b6ddff0f614e0e164498865614f6230748413c074484b558af55c678e9cf3', '/usr/local/lib/trader-vps/brain_account_homes.py': '323081ace9a36ba09bc18154df349da798460662fa446168d086543c7f42de07', '/usr/local/lib/trader-vps/brain_root_policy.py': 'ae972b63524ddceb100efa19e74b6bbfd038f2e3cdbced30d04aa3893846989d', '/usr/local/lib/trader-vps/brain_spawn_helper.py': '4b0d031e77bae4399aeb0e5a95604f4833f43e9d61e32a7eae64412eca4dd096', '/run/brain/runtime-policy.json': '4af79eceb5b1912a04237821a4eac9004d5d3eae5f73b8ca3cafaafa306cf739'}, 'control_kind': 'positive'}
WORK = Path('/work')
MANIFEST = Path('/root-clock-frozen-manifest.json')
STAGED = Path('/usr/local/lib/trader-vps/brain_startup_coordinator.py')
FILES = None
CONTROLS = [('tests/unit/deploy/test_brain_clock_daemon_relay.py', '_native_clock_daemon_relay_control')]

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
            assert not STAGED.exists() and (not STAGED.is_symlink())
            found['FIXED_ROOT_COORDINATOR_REMOVED'] = True
    return found

def worker(path, function, close_fd):
    os.setsid()
    if close_fd >= 0:
        os.close(close_fd)
    assert sys.dont_write_bytecode and os.getpid() == os.getpgrp() == os.getsid(0)
    assert sys.gettrace() is None and sys.getprofile() is None
    namespace = runpy.run_path(str(WORK / path), run_name='clock_root_relay')
    control = namespace[function]
    assert control.__code__.co_filename == str(WORK / path)
    before = descriptors()
    root = root_identity()
    assert children() == []
    directory_before = diagnostic_paths()
    failure = None
    cleanup_error = None
    complete = False
    modules = {}
    try:
        control()
    except BaseException as error:
        failure = error
        print(json.dumps({'status': 'CLOCK_EARLY_FAILURE_DIAGNOSTIC', 'function': function, 'failure': diagnostic_chain(error), 'paths_before': directory_before, 'paths_after': diagnostic_paths(), 'source_unchanged': digest(WORK / path) == FILES[path], 'diagnostic_only': True, 'qualified': False, 'packet_predicates': packet_predicates(error, namespace)}), flush=True)
    try:
        assert children() == []
        no_waitable_children()
        after = descriptors()
        assert after == before
        assert root_identity() == root
        assert sys.gettrace() is None and sys.getprofile() is None
        modules = loaded_sources()
        assert path not in modules or modules[path] == FILES[path]
        complete = True
    except BaseException as error:
        cleanup_error = error
        after = descriptors()
    print(json.dumps({'status': 'CLOCK_PRIMITIVE_WORKER_FINAL', 'function': function, 'pid': os.getpid(), 'session': os.getsid(0), 'raw_function_returned': failure is None, 'error_class': None if failure is None else type(failure).__name__, 'cleanup_error_class': None if cleanup_error is None else type(cleanup_error).__name__, 'fd_before': before, 'fd_after': after, 'children_after': children(), 'root': root, 'loaded_sources': modules, 'cleanup_complete': complete, 'wrapper_untraced': sys.gettrace() is None and sys.getprofile() is None}), flush=True)
    if failure is not None:
        raise failure
    if cleanup_error is not None:
        raise cleanup_error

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
            print(json.dumps({'status': 'CLOCK_PRIMITIVE_WORKER_ERROR', 'function': function, 'error_class': type(error).__name__}), flush=True)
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
    for row in rows:
        print(json.dumps(row), flush=True)
    assert status in (0, 256) and eof and (len(finals) == 1)
    assert finals[0]['pid'] == finals[0]['session'] == pid
    assert finals[0]['function'] == function and finals[0]['cleanup_complete']
    assert finals[0]['raw_function_returned'] is (status == 0)
    assert finals[0]['wrapper_untraced'] is True
    assert finals[0]['cleanup_error_class'] is None
    return {'function': function, 'worker_pid': pid, 'native_wait_status': status, 'eof': eof, 'pidfd_owned_and_closed': True, 'reaped': True}

def closed_hook(_kind, error, _traceback):
    print(json.dumps({'status': 'CLOCK_DRIVER_EXCEPTION', 'exception_class': type(error).__name__, 'qualified': False, 'phase_ready': False}), flush=True)

def main():
    global FILES
    sys.excepthook = closed_hook
    assert sys.dont_write_bytecode
    assert BINDING['format'] == 'p6.clock.root-daemon-relay.bound.v1'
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
    assert fixture_absence()
    failed = False
    returned = []
    checks = {}
    print(json.dumps({'status': 'CLOCK_DRIVER_PRECONDITIONS', 'root': root, 'source_readonly': True, 'cwd': '/work', 'requested_controls': 1, 'run_mount': root_mount, 'fixed_parent_mount': fixed_parent_mount, 'fixture_paths_absent': True, 'phase_ready': False}), flush=True)
    try:
        assert len(CONTROLS) == 1
        for path, function in CONTROLS:
            returned.append(run_control(path, function, -1))
            assert processes() == process_before and children() == []
            no_waitable_children()
            if returned[-1]['native_wait_status'] != 0:
                raise AssertionError('AUTHORED_CONTROL_RED')
    except BaseException:
        failed = True
        raise
    finally:
        complete = False
        try:
            checks['root_staged_source_removed'] = fixture_absence()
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
            print(json.dumps({'status': 'CLOCK_DRIVER_FINAL', 'original_failure_reraised': failed, 'controls_requested': 1, 'returned': returned, 'native_cleanup_complete': bool(complete), 'checks': checks, 'fixture_owns_staging': True, 'full_installed_factory_or_P0': False, 'phase_ready': False}), flush=True)
        if not failed and (not complete):
            raise RuntimeError('CLOCK_NATIVE_CLEANUP_UNCONFIRMED')

def _j_need(condition: bool) -> None:
    if not condition:
        raise ValueError('NATIVE_RECEIPT_REFUSED')

def _j_dict(value: object, keys: set[str]) -> dict[str, object]:
    _j_need(type(value) is dict and set(cast('dict[str, object]', value)) == keys)
    return cast('dict[str, object]', value)

def _j_int(value: object, *, positive: bool=False) -> int:
    _j_need(type(value) is int and value >= (1 if positive else 0))
    return cast('int', value)

def _j_bool(value: object, expected: bool) -> None:
    _j_need(type(value) is bool and value is expected)

def _j_stamp(value: object) -> list[int]:
    _j_need(type(value) is list and len(cast('list[object]', value)) == 9)
    row = cast('list[int]', value)
    for item in row:
        _j_int(item)
    _j_need(row[1] > 0)
    return row

def _j_peer(value: object, uid: int) -> dict[str, object]:
    row = _j_dict(value, {'pid', 'uids', 'gids', 'start_ticks', 'caps', 'groups', 'nnp'})
    _j_int(row['pid'], positive=True)
    _j_int(row['start_ticks'], positive=True)
    for key in ('uids', 'gids'):
        _j_need(type(row[key]) is list and len(cast('list[object]', row[key])) == 4)
        _j_need(all((type(n) is int and n == uid for n in cast('list[object]', row[key]))))
    caps = _j_dict(row['caps'], {'CapInh', 'CapPrm', 'CapEff', 'CapBnd', 'CapAmb'})
    for cap in caps.values():
        _j_int(cap)
    _j_need(type(row['groups']) is list)
    for group in cast('list[object]', row['groups']):
        _j_int(group)
    _j_need(type(row['nnp']) is int and row['nnp'] in (0, 1))
    if uid == 1120:
        _j_need(row['groups'] == [1110] and row['nnp'] == 1)
        _j_need(all((cap == 0 for cap in caps.values())))
    else:
        _j_need(caps['CapEff'] == caps['CapBnd'] == int('a80425fb', 16))
    return row

def _j_stage(value: object, expected: dict[str, str], root_device: int) -> None:
    row = _j_dict(value, {'event', 'files', 'directories', 'fixed_paths_absent', 'complete', 'fixture_evidence_only'})
    _j_need(row['event'] == 'OWNED_FIXTURE_STAGE_AUDIT')
    _j_bool(row['complete'], True)
    _j_bool(row['fixture_evidence_only'], True)
    absent = _j_dict(row['fixed_paths_absent'], {'/usr/local/lib/trader-vps', '/run/brain'})
    for answer in absent.values():
        _j_bool(answer, True)
    _j_need(type(row['files']) is list and len(cast('list[object]', row['files'])) == 6)
    seen: set[str] = set()
    for value_file in cast('list[object]', row['files']):
        file = _j_dict(value_file, {'path', 'sha256', 'mode', 'uid', 'gid', 'nlink', 'before_full_stamp', 'path_before_unlink_full_stamp', 'fd_after_unlink_full_stamp', 'post_unlink_sha256', 'removed', 'fd_closed'})
        path = file['path']
        _j_need(type(path) is str and path in expected and (path not in seen))
        path = cast('str', path)
        seen.add(path)
        _j_need(file['sha256'] == file['post_unlink_sha256'] == expected[path])
        mode = 292 if path == '/run/brain/runtime-policy.json' else 420 if path.endswith('/brain_startup_coordinator.py') else 365
        before = _j_stamp(file['before_full_stamp'])
        named = _j_stamp(file['path_before_unlink_full_stamp'])
        after = _j_stamp(file['fd_after_unlink_full_stamp'])
        _j_need(before == named and before[2] == stat.S_IFREG | mode and (before[0] == root_device))
        _j_need(before[3:6] == [0, 0, 1] and 0 < before[6] <= 1024 * 1024)
        _j_need(after[:5] == before[:5] and after[5] == 0 and (after[6:8] == before[6:8]))
        for key, expected_value in (('mode', mode), ('uid', 0), ('gid', 0), ('nlink', 1)):
            _j_need(type(file[key]) is int and file[key] == expected_value)
        _j_bool(file['removed'], True)
        _j_bool(file['fd_closed'], True)
    _j_need(seen == set(expected))
    _j_need(type(row['directories']) is list and len(cast('list[object]', row['directories'])) == 7)
    dirs: dict[str, int] = {}
    private: set[str] = set()
    for value_dir in cast('list[object]', row['directories']):
        directory = _j_dict(value_dir, {'path', 'before_full_stamp', 'fd_after_rmdir_full_stamp', 'removed', 'fd_closed'})
        path = directory['path']
        _j_need(type(path) is str and path not in dirs)
        path = cast('str', path)
        if re.fullmatch('/run/p6-clock-relay-[0-9a-f]{24}(?:/(?:run|logs|state))?', path):
            private.add(path.split('/')[2])
            mode = 448
        else:
            _j_need(path in {'/usr/local/lib/trader-vps', '/run/brain', '/run/brain/calls'})
            mode = 493 if path == '/usr/local/lib/trader-vps' else 457
        dirs[path] = mode
        before = _j_stamp(directory['before_full_stamp'])
        after = _j_stamp(directory['fd_after_rmdir_full_stamp'])
        _j_need(before[2] == stat.S_IFDIR | mode and before[3:5] == [0, 0] and (before[0] == root_device))
        _j_need(before[:5] == after[:5] and after[5] == 0)
        _j_bool(directory['removed'], True)
        _j_bool(directory['fd_closed'], True)
    _j_need(len(private) == 1)
    root = '/run/' + next(iter(private))
    _j_need(set(dirs) == {'/usr/local/lib/trader-vps', '/run/brain', '/run/brain/calls', root, root + '/run', root + '/logs', root + '/state'})

def _j_positive(value: object) -> None:
    row = _j_dict(value, {'event', 'actual_peer', 'actual_public_reply', 'observer_audit', 'original_peer_alive', 'engine_factory_DATA', 'production_from_paths_qualified', 'P0_or_phase_acceptance'})
    _j_need(row['event'] == 'NATIVE_CLOCK_DAEMON_RELAY_RESULT')
    peer = _j_peer(row['actual_peer'], 1120)
    for key in ('original_peer_alive', 'engine_factory_DATA'):
        _j_bool(row[key], True)
    for key in ('production_from_paths_qualified', 'P0_or_phase_acceptance'):
        _j_bool(row[key], False)
    public = _j_dict(row['actual_public_reply'], {'helper_reply', 'helper_version', 'nonce', 'peer_pid', 'peer_uid', 'peer_start_ticks', 'boot_id', 'time_namespace', 'measured_mono_ns', 'peer_proc_dev', 'peer_proc_ino', 'peer_ns_dev', 'peer_ns_ino'})
    _j_need(public['helper_reply'] == 'CLOCK')
    _j_need(type(public['helper_version']) is int and public['helper_version'] == 2)
    _j_need(public['peer_pid'] == peer['pid'] and public['peer_start_ticks'] == peer['start_ticks'])
    _j_need(type(public['peer_uid']) is int and public['peer_uid'] == 1120)
    for key in ('peer_pid', 'peer_start_ticks', 'measured_mono_ns', 'peer_proc_ino', 'peer_ns_ino'):
        _j_int(public[key], positive=True)
    for key in ('peer_proc_dev', 'peer_ns_dev'):
        _j_need(_j_int(public[key]) <= 2 ** 64 - 1)
    _j_need(cast('int', public['peer_pid']) <= 2 ** 31 - 1)
    _j_need(cast('int', public['measured_mono_ns']) <= 2 ** 63 - 1)
    for key in ('peer_proc_ino', 'peer_ns_ino'):
        _j_need(cast('int', public[key]) <= 2 ** 64 - 1)
    for key, pattern in (('nonce', '[0-9a-f]{64}'), ('boot_id', '[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}'), ('time_namespace', 'time:\\[[1-9][0-9]{0,19}\\]|kernel-global')):
        _j_need(type(public[key]) is str and re.fullmatch(pattern, cast('str', public[key])) is not None)
    audit = _j_dict(row['observer_audit'], {'event', 'observer', 'daemon', 'raw_wait_status', 'actual_EOF', 'native_ECHILD', 'product_closed', 'duplicate_only_audit'})
    _j_need(audit['event'] == 'DATA_OBSERVER_TERMINAL')
    _j_int(audit['observer'], positive=True)
    _j_int(audit['daemon'], positive=True)
    _j_need(len({audit['observer'], audit['daemon'], peer['pid']}) == 3)
    _j_need(type(audit['raw_wait_status']) is int and audit['raw_wait_status'] == 0)
    for key in ('actual_EOF', 'native_ECHILD', 'product_closed', 'duplicate_only_audit'):
        _j_bool(audit[key], True)

def _j_negative(value: object) -> bool:
    row = _j_dict(value, {'event', 'actual_worker', 'actual_peer', 'traced_after_real_setpgid_before_prctl', 'worker_alive', 'actual_adoption', 'helper_group_released', 'new_helper_admission', 'original_peer_alive', 'violation', 'observed_before_outer_cleanup', 'P0_or_phase_acceptance'})
    _j_need(row['event'] == 'NATIVE_CLOCK_WORKER_BIRTH_RESULT')
    worker, peer = (_j_peer(row['actual_worker'], 0), _j_peer(row['actual_peer'], 1120))
    _j_need(worker['pid'] != peer['pid'])
    for key in ('traced_after_real_setpgid_before_prctl', 'original_peer_alive', 'observed_before_outer_cleanup'):
        _j_bool(row[key], True)
    _j_bool(row['P0_or_phase_acceptance'], False)
    for key in ('worker_alive', 'actual_adoption', 'helper_group_released', 'new_helper_admission', 'violation'):
        _j_need(type(row[key]) is bool)
    _j_need(row['violation'] == (row['worker_alive'] and row['helper_group_released']))
    if row['worker_alive']:
        _j_bool(row['actual_adoption'], True)
    if not row['helper_group_released']:
        _j_bool(row['new_helper_admission'], False)
    return cast('bool', row['violation'])

def judge_authored(objects: list[object], kind: str, expected_files: dict[str, str]) -> dict[str, bool]:
    """Every missing, malformed, duplicate or contradictory fact is refused."""
    try:
        _j_need(kind in {'positive', 'negative'})
        rows = [cast('dict[str, object]', row) for row in objects if type(row) is dict and 'event' in cast('dict[str, object]', row)]
        event = 'NATIVE_CLOCK_DAEMON_RELAY_RESULT' if kind == 'positive' else 'NATIVE_CLOCK_WORKER_BIRTH_RESULT'
        _j_need([row['event'] for row in rows] == [event, 'OWNED_FIXTURE_STAGE_AUDIT', 'OWNED_OUTER_FIXTURE_CLEANUP'])
        if kind == 'positive':
            _j_positive(rows[0])
            violation = False
        else:
            violation = _j_negative(rows[0])
        pres = [cast('dict[str, object]', value) for value in objects if type(value) is dict and cast('dict[str, object]', value).get('status') == 'CLOCK_DRIVER_PRECONDITIONS']
        _j_need(len(pres) == 1)
        run_mount = cast('dict[str, object]', pres[0]['run_mount'])
        parent_mount = cast('dict[str, object]', pres[0]['fixed_parent_mount'])
        device = _j_int(run_mount['root_st_dev'])
        _j_need(type(parent_mount['root_st_dev']) is int and parent_mount['root_st_dev'] == device)
        _j_stage(rows[1], expected_files, device)
        cleanup = _j_dict(rows[2], {'event', 'complete', 'product_cleanup_authority'})
        _j_bool(cleanup['complete'], True)
        _j_bool(cleanup['product_cleanup_authority'], False)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
        return {'held': False, 'causal_violation': False}
    else:
        return {'held': True, 'causal_violation': violation}

def fixture_absence():
    for path in (Path('/usr/local/lib/trader-vps'), Path('/run/brain')):
        try:
            path.lstat()
        except FileNotFoundError:
            continue
        return False
    return True
DIAG_PATHS = ('/usr/local/lib', '/run', '/usr/local/lib/trader-vps', '/run/brain', '/run/brain/calls')
DIAG_CLASSES = {'AssertionError', 'RuntimeError', 'ValueError', 'TypeError', 'AttributeError', 'OSError', 'FileNotFoundError', 'PermissionError', 'ChildProcessError', 'ProcessLookupError', 'SupervisorError', 'HeldError', 'HelperError', 'ClockProbeHeldError', 'AccountHeldError'}
DIAG_CODES = {'ACTUAL_HELPER_READY_TIMEOUT', 'ACTUAL_PEER_EXEC_POLICY_DIFFERS', 'PUBLIC_PEER_DIFFERS', 'PROCESS_PATH_CHANGED', 'ACTUAL_STOPPED_WORKER_LINEAGE_DIFFERS', 'FIXTURE_HELPER_LOG_BOUND', 'FIXTURE_HELPER_EVENT_LIMIT', 'ADVISORY_PEER_ACK_DIFFERS_FROM_NATIVE', 'FIXTURE_HELPER_PATH_CHANGED', 'FIXTURE_MEMBER_REAP_TIMEOUT', 'PRIVATE_FIXTURE_PACKET_REFUSED', 'STAGE_FILE_READ_INCOMPLETE', 'FIXED_LOADER_MISSING', 'ACTUAL_CLOCK_ENGINE_HELD', 'AUDIT_HANDLES_MISSING', 'FIXTURE_CALLS_DIRECTORY_CHANGED', 'FROZEN_KERNEL_CHANGED', 'ACTUAL_PUBLIC_CLOCK_SCHEMA', 'INDEPENDENT_NATIVE_PEER_CREDENTIALS_DIFFER', 'AUDIT_OBSERVER_NOT_TERMINAL', 'PRODUCT_REAP_NOT_ZERO', 'PRIVATE_FIXTURE_PACKET_LIMIT', 'STAGE_DIRECTORY_REMOVAL_UNCONFIRMED', 'FIXTURE_LOG_CUSTODY_CHANGED', 'PROCESS_START_CHANGED', 'PUBLIC_PEER_START_DIFFERS', 'ORIGINAL_PEER_NOT_OWNED_ALIVE', 'ORIGINAL_PEER_DIED_AT_CAUSAL_RESULT', 'UNACKNOWLEDGED_PEER_REAP', 'STAGED_FILE_NATIVE_CUSTODY_REFUSED', 'ACTUAL_SUPERVISOR_GROUP_REAP_TIMEOUT', 'LIVE_ADOPTED_ROOT_WORKER_WITH_RELEASED_GENERATION', 'ACTUAL_WORKER_STOP_TIMEOUT', 'BYTECODE_MUST_BE_DISABLED', 'FIXTURE_PEER_REAP_IDENTITY', 'PEER_NATIVE_IDENTITY_REQUIRED', 'ACTUAL_GROUP_NOT_BOUND', 'ACTUAL_STAGE_CUSTODY_RECEIPT_INCOMPLETE', 'STAGE_FD_NOT_CLOSED', 'ACTUAL_CLIENT_PROOF_MISSING', 'PEER_COMMAND_REFUSED', 'STAGED_ACTUAL_HASH_DIFFERS', 'FROZEN_IMAGE_SOURCE_CHANGED', 'STAGE_FD_CLOSURE_UNKNOWN', 'PROCESS_FD_CHANGED', 'FIXTURE_LOG_SCHEMA', 'ACTUAL_OBSERVER_TERMINAL_AUDIT_MISSING', 'FIXTURE_DIRECTORY_CUSTODY', 'NATIVE_LINUX_REQUIRED', 'AUDIT_EOF_NOT_READY', 'STAGE_DIRECTORY_CHANGED', 'STAGE_FILE_READ_CHANGED', 'FIXTURE_ADOPTED_WORKER_REAP_TIMEOUT', 'AUDIT_CREDENTIAL_FRAMING_CHANGED', 'STAGE_HASH_INPUT_STAMP_CHANGED', 'PEER_EXIT_COMMAND_REFUSED', 'STAGE_POSTUNLINK_IDENTITY_CHANGED', 'STAGE_FILE_SIZE_REFUSED', 'STAGE_POSTUNLINK_READ_REFUSED', 'ACTUAL_PUBLIC_BYTES_MISSING', 'NATIVE_FIXTURE_DEADLINE', 'STAGE_PREUNLINK_CHANGED', 'PIDFD_GENERATION_CHANGED', 'AUDIT_PRODUCT_DID_NOT_REAP', 'AUDIT_NATIVE_BIRTH_MISSING', 'AUDIT_UNKNOWN_WAIT_ERROR', 'AUDIT_EXTRA_RECORD_NOT_EOF', 'ACTUAL_HELPER_EXITED_BEFORE_READY', 'TRACE_SOURCE_CHANGED', 'PRIVATE_FIXTURE_PACKET_SCHEMA', 'ORIGINAL_PEER_DIED_BEFORE_PRODUCT_RESULT', 'ACTUAL_WORKER_FENCE_TIMEOUT', 'REAL_HELPER_BIRTH_MISSING', 'PRIVATE_FIXTURE_PACKET_SHORT', 'NATIVE_FIXTURE_TIMEOUT', 'ACTUAL_ROOT_REQUIRED', 'STAGED_DIRECTORY_NATIVE_CUSTODY_REFUSED'}
DIAG_FRAMES = {'/work/tests/unit/deploy/test_brain_clock_daemon_relay.py': [('_require', 76, 78), ('_now', 81, 82), ('_wait', 85, 88), ('_emit', 91, 93), ('_sources', 96, 108), ('_root', 111, 114), ('_load', 117, 125), ('_dispose_rights', 128, 135), ('_worker_fence', 308, 334), ('_helper_entry', 337, 347), ('_send', 350, 353), ('_receive', 356, 365), ('_peer_entry', 368, 413), ('_credentials', 483, 510), ('_full_stamp', 513, 524), ('_absent', 527, 532), ('_closed_descriptor', 535, 542), ('_held_hash', 545, 551), ('_native_clock_daemon_relay_control', 1038, 1076), ('_native_worker_birth_gap_control', 1079, 1130), ('closed', 154, 155), ('descriptors', 156, 157), ('poll', 158, 158), ('abort', 159, 159), ('__init__', 165, 170), ('closed', 172, 174), ('descriptors', 176, 178), ('_close_duplicates', 180, 186), ('abort', 188, 192), ('_eof', 194, 206), ('poll', 208, 264), ('__init__', 275, 281), ('begin_clock_observation', 283, 289), ('resolve', 291, 292), ('verify_tree', 294, 295), ('render', 297, 298), ('prepare_account', 300, 301), ('__call__', 305, 305), ('fence', 327, 332), ('__init__', 417, 418), ('wall_ns', 420, 421), ('mono_ns', 423, 424), ('capture', 435, 453), ('check', 455, 469), ('alive', 471, 472), ('kill', 474, 476), ('close', 478, 480), ('capture', 561, 581), ('close', 583, 585), ('remove', 587, 619), ('capture', 628, 645), ('close', 647, 649), ('before', 651, 657), ('removed', 659, 675), ('remove', 677, 680), ('__init__', 684, 705), ('_directory', 707, 719), ('_file', 721, 733), ('start', 735, 804), ('peer_start', 806, 835), ('read_logs', 837, 858), ('begin_helper_death', 860, 879), ('reap_helper', 881, 889), ('_close_processes', 891, 908), ('_close_peer', 910, 927), ('_close_handles', 929, 944), ('_remove_runtime', 946, 972), ('_remove_owned', 974, 989), ('close', 991, 1035)], '/work/deploy/router/supervisor.py': [('core_service', 314, 331), ('_json_object', 552, 558), ('_object', 561, 568), ('heartbeat_fresh', 571, 580), ('_child_exec', 740, 770), ('_owned_pidfd', 773, 778), ('_proc_group_read', 788, 887), ('_proc_decode_record', 890, 905), ('_proc_group_record', 908, 909), ('_proc_identity', 921, 923), ('_proc_native_fs', 926, 934), ('_proc_open_beneath', 937, 958), ('_proc_parent', 961, 972), ('_proc_namespace', 975, 986), ('_proc_mount_id', 989, 1000), ('_proc_mount_path', 1003, 1011), ('_proc_mount_options', 1014, 1043), ('_proc_complete_mount', 1046, 1091), ('_proc_not_owned', 1094, 1104), ('_proc_fixed_limit', 1107, 1127), ('_native_children', 1267, 1278), ('_require_helper_waiter', 1389, 1391), ('_record_helper_birth', 1394, 1396), ('_rollback_spawn', 1399, 1409), ('_fork_exec', 1412, 1466), ('_signal_group', 1469, 1471), ('harden_root', 1474, 1481), ('_descendants', 1484, 1502), ('_signal_descendants', 1505, 1516), ('peer_allowed', 1519, 1524), ('_helper_file_identity', 1527, 1538), ('_helper_endpoint', 1541, 1569), ('_helper_match', 1572, 1576), ('_helper_live', 1579, 1584), ('_close_child_channels', 1637, 1642), ('_brain_ssh_shape', 1645, 1654), ('_brain_helper_shape', 1657, 1676), ('_brain_attestd_shape', 1679, 1702), ('_brain_listener_shape', 1705, 1731), ('_brain_runner_shape', 1734, 1768), ('_brain_role_shape', 1771, 1786), ('take_root_key', 2858, 2861), ('wall_ns', 149, 149), ('mono_ns', 150, 150), ('wall_ns', 156, 158), ('mono_ns', 160, 162), ('exited', 182, 197), ('ready', 212, 236), ('__post_init__', 250, 274), ('environment', 276, 283), ('command', 285, 311), ('__init__', 337, 342), ('take_fifo', 344, 361), ('pipe', 363, 381), ('patterns', 383, 412), ('byte_patterns', 414, 425), ('close', 427, 430), ('__repr__', 432, 433), ('__init__', 439, 452), ('check', 454, 464), ('target', 466, 480), ('read', 482, 510), ('write', 512, 546), ('close', 548, 549), ('__init__', 586, 596), ('clean', 598, 603), ('mask_chunk', 605, 617), ('_rotate', 619, 629), ('emit', 631, 667), ('close', 669, 671), ('__post_init__', 699, 714), ('start', 724, 726), ('accept', 728, 735), ('check', 737, 737), ('__init__', 1133, 1151), ('close', 1153, 1156), ('_root', 1158, 1165), ('_read', 1167, 1208), ('_self', 1210, 1217), ('check', 1219, 1228), ('children', 1230, 1264), ('birth', 1293, 1298), ('bind', 1300, 1308), ('observe_terminal', 1310, 1330), ('kill', 1332, 1343), ('capture', 1345, 1368), ('consumed', 1370, 1378), ('close', 1380, 1386), ('poll', 1596, 1627), ('close', 1629, 1634), ('__init__', 1821, 1909), ('_start_helper', 1911, 1924), ('start', 1926, 1961), ('_helper_consumers', 1963, 1966), ('_generation', 1968, 1981), ('_installation_retry', 1983, 1987), ('_installation_invalidate', 1989, 1996), ('_installation_cancel', 1998, 2018), ('_installation_capture', 2020, 2044), ('_installation_begin', 2046, 2077), ('_installation_check', 2079, 2089), ('_installation_finish', 2091, 2135), ('_installation_drain', 2137, 2153), ('_installation_poll', 2155, 2177), ('_installation_due', 2179, 2198), ('_installation_tick', 2200, 2227), ('_require_installation', 2229, 2250), ('_helper_deadline', 2252, 2255), ('_invalidate_helper', 2257, 2273), ('_helper_tick', 2275, 2301), ('_helper_allows', 2303, 2341), ('_require_helper_generation', 2343, 2345), ('_start_tick', 2347, 2363), ('listen', 2365, 2392), ('status', 2394, 2408), ('_terminate', 2410, 2414), ('request_restart', 2416, 2426), ('stop', 2428, 2438), ('_stop_tick', 2440, 2455), ('_consume_child', 2457, 2482), ('_reap_known_children', 2484, 2501), ('_reap_helper_group', 2503, 2538), ('_reap', 2540, 2568), ('_exited', 2570, 2588), ('_close_log', 2590, 2596), ('_feed_log', 2598, 2614), ('_drain', 2616, 2626), ('_control_request', 2628, 2654), ('_watchdog', 2656, 2670), ('tick', 2672, 2699), ('_owns_helper_group', 2701, 2702), ('_abort_helper_group', 2704, 2725), ('_abort', 2727, 2758), ('_state_owner', 2760, 2771), ('_require_directory_custody', 2773, 2778), ('serve', 2780, 2822), ('_close_finished_resources', 2824, 2827), ('_on_signal', 2829, 2831), ('close', 2833, 2855)]}

def diagnostic_paths() -> list[dict[str, object]]:
    result: list[dict[str, object]] = []
    for name in DIAG_PATHS:
        path = Path(name)
        try:
            info = path.lstat()
        except FileNotFoundError:
            row: dict[str, object] = {'path': name, 'state': 'ABSENT', 'stamp': None}
        except OSError:
            row = {'path': name, 'state': 'UNKNOWN', 'stamp': None}
        else:
            stamp = [info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid, info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns]
            row = {'path': name, 'state': 'DIRECTORY' if stat.S_ISDIR(info.st_mode) else 'OTHER', 'stamp': stamp}
        result.append(row)
    return result

def diagnostic_chain(error: BaseException) -> dict[str, object]:
    chain: list[dict[str, object]] = []
    seen: set[int] = set()
    relation = 'RAISED'
    current: BaseException | None = error
    while current is not None and len(chain) < 4 and (id(current) not in seen):
        seen.add(id(current))
        name = type(current).__name__
        reason = 'UNKNOWN'
        if isinstance(current, AssertionError) and len(current.args) == 1:
            value = current.args[0]
            if type(value) is str and value in DIAG_CODES:
                reason = value
        frames: list[dict[str, object]] = []
        omitted = 0
        scanned = 0
        traceback = current.__traceback__
        while traceback is not None and scanned < 64:
            code = traceback.tb_frame.f_code
            filename, function, line = (code.co_filename, code.co_name, traceback.tb_lineno)
            allowed = any((function == known and first <= line <= last for known, first, last in DIAG_FRAMES.get(filename, [])))
            if allowed and len(frames) < 8:
                frames.append({'path': filename, 'function': function, 'line': line})
            else:
                omitted += 1
            traceback = traceback.tb_next
            scanned += 1
        chain.append({'relation': relation, 'class': name if name in DIAG_CLASSES else 'UNKNOWN', 'reason_code': reason, 'frames': frames, 'omitted_frames': omitted, 'frames_truncated': traceback is not None})
        if current.__cause__ is not None:
            relation, current = ('CAUSE', current.__cause__)
        else:
            relation, current = ('CONTEXT', current.__context__)
    return {'chain': chain, 'chain_truncated': current is not None}

def diagnostic_judge(value: object) -> bool:
    """Pure DATA validation; never upgrades native RED or failed cleanup."""
    try:
        if type(value) is not dict:
            return False
        row = cast('dict[str, object]', value)
        if set(row) != {'status', 'function', 'failure', 'paths_before', 'paths_after', 'source_unchanged', 'diagnostic_only', 'qualified', 'packet_predicates'}:
            return False
        if row['status'] != 'CLOCK_EARLY_FAILURE_DIAGNOSTIC' or row['function'] != '_native_clock_daemon_relay_control':
            return False
        if row['source_unchanged'] is not True or row['diagnostic_only'] is not True or row['qualified'] is not False:
            return False
        for key in ('paths_before', 'paths_after'):
            paths = row[key]
            if type(paths) is not list or len(paths) != len(DIAG_PATHS):
                return False
            for path, expected in zip(cast('list[dict[str, object]]', paths), DIAG_PATHS, strict=True):
                if type(path) is not dict or set(path) != {'path', 'state', 'stamp'} or path['path'] != expected:
                    return False
                if path['state'] not in {'ABSENT', 'DIRECTORY', 'OTHER', 'UNKNOWN'}:
                    return False
                if path['state'] in {'ABSENT', 'UNKNOWN'}:
                    if path['stamp'] is not None:
                        return False
                else:
                    stamp = path['stamp']
                    if type(stamp) is not list or len(stamp) != 9 or any((type(n) is not int for n in stamp)):
                        return False
                    if path['state'] == 'DIRECTORY' and (not stat.S_ISDIR(stamp[2])):
                        return False
        failure = row['failure']
        if type(failure) is not dict or set(failure) != {'chain', 'chain_truncated'}:
            return False
        if type(failure['chain_truncated']) is not bool or type(failure['chain']) is not list or (not 1 <= len(failure['chain']) <= 4):
            return False
        for index, entry in enumerate(failure['chain']):
            if type(entry) is not dict or set(entry) != {'relation', 'class', 'reason_code', 'frames', 'omitted_frames', 'frames_truncated'}:
                return False
            if entry['relation'] not in ({'RAISED'} if index == 0 else {'CAUSE', 'CONTEXT'}):
                return False
            if entry['class'] not in DIAG_CLASSES | {'UNKNOWN'} or entry['reason_code'] not in DIAG_CODES | {'UNKNOWN'}:
                return False
            if type(entry['omitted_frames']) is not int or entry['omitted_frames'] < 0 or type(entry['frames_truncated']) is not bool:
                return False
            if type(entry['frames']) is not list or len(entry['frames']) > 8:
                return False
            for frame in entry['frames']:
                if type(frame) is not dict or set(frame) != {'path', 'function', 'line'} or type(frame['line']) is not int:
                    return False
                if not any((frame['function'] == name and first <= frame['line'] <= last for name, first, last in DIAG_FRAMES.get(frame['path'], []))):
                    return False
        if not packet_predicate_judge(row['packet_predicates']):
            return False
        return True
    except (ValueError, TypeError, KeyError, AttributeError):
        return False
_PACKET_SOURCE = '/work/tests/unit/deploy/test_brain_clock_daemon_relay.py'
_PACKET_SOURCE_SHA = 'e58587f04642c587658b7df518b1476846d7a3559a463f62fd185a117b6e681e'
_PACKET_CAP = 8192
_PACKET_FIELDS = {'ancillary_empty', 'payload_empty', 'payload_within_cap', 'flags_zero', 'flags_only_cmsg_cloexec', 'msg_trunc', 'msg_ctrunc', 'unknown_flag_bits'}

def packet_predicates(error: BaseException, namespace: dict[str, object]) -> dict[str, object]:
    """Read only raw/rights/flags from one source-pinned failing receive frame."""
    unavailable: dict[str, object] = {'state': 'UNAVAILABLE', 'predicates': None}
    try:
        target = namespace.get('_receive')
        if type(error) is not AssertionError or type(target) is not FunctionType:
            return unavailable
        receive = target
        code = receive.__code__
        if code.co_filename != _PACKET_SOURCE or code.co_firstlineno != 356 or type(namespace.get('_CAP')) is not int or (namespace['_CAP'] != _PACKET_CAP) or (hashlib.sha256(Path(_PACKET_SOURCE).read_bytes()).hexdigest() != _PACKET_SOURCE_SHA):
            return unavailable
        matching: TracebackType | None = None
        matches = 0
        scanned = 0
        traceback = error.__traceback__
        while traceback is not None and scanned < 64:
            if traceback.tb_frame.f_code is code:
                matches += 1
                if traceback.tb_lineno != 362:
                    return unavailable
                matching = traceback
            traceback = traceback.tb_next
            scanned += 1
        if traceback is not None or matches != 1 or matching is None:
            return unavailable
        local = matching.tb_frame.f_locals
        raw = local.get('raw')
        rights = local.get('rights')
        flags = local.get('flags')
        if type(raw) is not bytes or type(rights) is not list or type(flags) is not int:
            return unavailable
        raw_value = raw
        rights_value = cast('list[object]', rights)
        flags_value = flags
        if not 0 <= flags_value <= 4294967295:
            return unavailable
        cmsg = int(socket.MSG_CMSG_CLOEXEC)
        trunc = int(socket.MSG_TRUNC)
        ctrunc = int(socket.MSG_CTRUNC)
        return {'state': 'OBSERVED', 'predicates': {'ancillary_empty': not rights_value, 'payload_empty': not raw_value, 'payload_within_cap': len(raw_value) <= _PACKET_CAP, 'flags_zero': flags_value == 0, 'flags_only_cmsg_cloexec': flags_value == cmsg, 'msg_trunc': bool(flags_value & trunc), 'msg_ctrunc': bool(flags_value & ctrunc), 'unknown_flag_bits': bool(flags_value & ~(cmsg | trunc | ctrunc))}}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return unavailable

def packet_predicate_judge(value: object) -> bool:
    """Closed DATA schema only; no peer identity, success or native acceptance."""
    if type(value) is not dict:
        return False
    row = cast('dict[str, object]', value)
    if set(row) != {'state', 'predicates'}:
        return False
    if row['state'] == 'UNAVAILABLE':
        return row['predicates'] is None
    if row['state'] != 'OBSERVED' or type(row['predicates']) is not dict:
        return False
    predicates = cast('dict[str, object]', row['predicates'])
    return set(predicates) == _PACKET_FIELDS and all((type(value) is bool for value in predicates.values()))
if __name__ == '__main__':
    main()
