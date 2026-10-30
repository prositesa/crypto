"""UNBOUND native Root withdrawal scope; bind before executing, ROOT only."""
import errno
import hashlib
import json
import os
import runpy
import stat
import sys
from pathlib import Path
BINDING = {'format': 'p6.ir17.root-withdrawal-bound.v1', 'frozen': 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\p6-full-closure\\installed-projection-v1\\source6-ir17-renewal-failure-v1\\root-native-driver\\finalized-114dc7082558-v2\\pure-frozen', 'head': '114dc7082558629604d410261e73b3d06291af5d', 'archive_sha256': '6564a247ca63237ff480508b76075d2a31a886fd39bc784e276162967b77ac3d', 'manifest_sha256': '15c6cb0e6e003c806e5dabff8848e8b6d4e7b817b2a38f94684d855bdcae1ba1', 'owner_test_sha256': '6604594c7cf7f793bf5c45a8229ad3ad6d354ea70e093e931bc6a253c1c1d2b6', 'native_ast': {'_native_projection_value': '322b10e11b3952a3bdd10646f6d91e4f7651b201daef0efcf988fd983a71e6b6', '_native_stamp': '2642776c66bdaf7b19666fb470c999739da140d834b504efb64e85b4853cd968', '_native_publication_cycle': '436e85729fbac919ec8a952b342bd3f135563ec49f19e61078dd965763ea2786', '_native_newer_publication': 'bd24b366df50ee1c4dcc11d4b0d58d08cfcb25b78735dbbf13ae6d677fe56f5b', '_native_unsafe_targets': '4d8b1e3a734590ce3ae430b07946610114c570b07801fc40e8071297f624ae34', '_native_hold_lock': 'f6ca201d5742ded0060f223d635a5a81b6bc1c2759661c80043cb85db14c2a8c', '_native_killed_writer': '894fd67c7e54a3b86826d8f9e0ce5d6338bc6c6c615f99b9998eafe96e606c60', '_native_withdraw_controls': '62562f3f9c9c42dd41b8442d0bcbe9143a38e99e56873254f2784acc9739a8bb'}, 'file_count': 2022, 'critical_pins': {'deploy/router/brain_startup_coordinator.py': '1354689f8e0a3b00317fc172b6eb945da001b2ab5f5cd41afcd7492b8bc9041f', 'deploy/router/brain_clock_probe.py': '25e0bbd1070fd2979fe12eeac5190eb730c35ce59f3c8e78e3f37a5c2fc2dd8d', 'deploy/router/brain_account_homes.py': '55fcccbc4c4ee6122328d29d0d5586543663525d89654feab32946c8599e9c08', 'deploy/router/brain_root_policy.py': '01b2f1d8477308d577ef76c02c1bff2b5d248c8569b5bafc7d93464bf8c2b0ef', 'deploy/router/supervisor_image.py': '056fd946d7cca08e16747c5e7178e8964c3dd6a5de52539a9dd5997f276262ae', 'deploy/router/supervisor.py': '6c020c566b8fa86180d57890946a192f63883936999f05e5b8c37058e9191688', 'deploy/router/brain_spawn_helper.py': '8d14ef14c623aa941fb83135bb16ad5978c9d043be5a9905fb2435b0eae4ff8f', 'scripts/linux_gate.py': 'd51039f5b44fdb679f97dad2514e31e743c3b43f137c94e1c1e529c00b830b67', 'tests/unit/deploy/test_brain_installation_owner.py': '6604594c7cf7f793bf5c45a8229ad3ad6d354ea70e093e931bc6a253c1c1d2b6'}}
WORK = Path('/work')
MANIFEST = Path('/root-withdrawal-frozen-manifest.json')
PREFIX = 'p6-withdraw-native-'
TEST = 'tests/unit/deploy/test_brain_installation_owner.py'
OBSERVED = []
FILES = None

def closed_hook(_kind, error, _traceback):
    name = type(error).__name__
    allowed = {'AssertionError', 'RuntimeError', 'OSError', 'ValueError', 'TypeError', 'KeyError', 'ImportError', 'AttributeError', 'PermissionError', 'FileNotFoundError', 'ChildProcessError', 'TimeoutError', 'KeyboardInterrupt'}
    print(json.dumps({'status': 'WITHDRAWAL_DRIVER_EXCEPTION', 'exception_class': name if name in allowed else 'UNLISTED_EXCEPTION', 'qualified': False, 'phase_ready': False}), flush=True)

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def identity(manifest):
    assert digest(MANIFEST) == BINDING['manifest_sha256']
    for base in (Path('/src'), WORK):
        for relative, pin in manifest['files'].items():
            assert digest(base / relative) == pin
    assert os.statvfs('/src').f_flag & os.ST_RDONLY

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

def protected_source():
    result = {}
    for base in (Path('/src'), WORK):
        for relative, pin in BINDING['critical_pins'].items():
            path = base / relative
            assert path.resolve(strict=True) == path
            before = path.lstat()
            assert stat.S_ISREG(before.st_mode) and before.st_nlink == 1
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
            try:
                assert file_stamp(os.fstat(descriptor)) == file_stamp(before)
                assert digest(path) == pin
                assert file_stamp(os.fstat(descriptor)) == file_stamp(before) == file_stamp(path.lstat())
                result[str(path)] = file_stamp(before)
            finally:
                os.close(descriptor)
    return result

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

def observe_fixture(event, arguments):
    if event != 'os.chmod' or not arguments or (not isinstance(arguments[0], (str, os.PathLike))):
        return
    path = Path(arguments[0])
    if path.parent != Path('/run') or not path.name.startswith(PREFIX):
        return
    assert len(path.name) <= len(PREFIX) + 64 and len(OBSERVED) == 0
    assert arguments[1] == 493
    before = path.lstat()
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        held = os.fstat(descriptor)
        assert file_stamp(held) == file_stamp(before) == file_stamp(path.lstat())
        assert stat.S_ISDIR(held.st_mode) and held.st_uid == held.st_gid == 0
        assert held.st_dev == Path('/run').lstat().st_dev == Path('/').lstat().st_dev
        OBSERVED.append({'path': str(path), 'native_directory_stamp_before_chmod': file_stamp(held), 'requested_mode': 493, 'same_rootfs_device': True})
    finally:
        os.close(descriptor)

def source_modules():
    result = {}
    for module in tuple(sys.modules.values()):
        name = getattr(module, '__file__', None)
        if type(name) is not str:
            continue
        assert not name.startswith('/src/')
        if name.startswith('/work/'):
            relative = Path(name).relative_to(WORK).as_posix()
            assert relative in FILES
            assert digest(Path(name)) == FILES[relative]
            result[relative] = FILES[relative]
    assert 'deploy/router/brain_startup_coordinator.py' in result
    return {'count': len(result), 'module_map_sha256': hashlib.sha256(json.dumps(result, sort_keys=True, separators=(',', ':')).encode('ascii')).hexdigest()}

def main():
    global FILES
    assert type(BINDING) is dict and BINDING['format'] == 'p6.ir17.root-withdrawal-bound.v1'
    assert sys.argv[1:] == [BINDING['manifest_sha256'], BINDING['head'], BINDING['archive_sha256'], str(BINDING['file_count'])]
    sys.dont_write_bytecode = True
    sys.excepthook = closed_hook
    assert sys.version.split()[0] == '3.14.8' and os.uname().machine == 'x86_64'
    assert Path.cwd() == WORK
    sys.path[:0] = [str(WORK), str(WORK / 'src')]
    raw = MANIFEST.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == BINDING['manifest_sha256']
    manifest = json.loads(raw.decode('utf-8'))
    assert (manifest['head'], manifest['archive_sha256'], manifest['file_count']) == (BINDING['head'], BINDING['archive_sha256'], BINDING['file_count'])
    FILES = manifest['files']
    assert len(FILES) == BINDING['file_count']
    assert all((FILES[relative] == pin for relative, pin in BINDING['critical_pins'].items()))
    root_before = root_identity()
    identity(manifest)
    protected_before = protected_source()
    mount_before = _private_rootfs_view(Path('/run'))
    assert not list(Path('/run').glob(PREFIX + '*'))
    assert children() == []
    no_waitable_children()
    fd_before = descriptors()
    print(json.dumps({'status': 'WITHDRAWAL_DRIVER_PRECONDITIONS', 'root': root_before, 'source_readonly': True, 'protected_source': protected_before, 'run_mount': mount_before, 'fixture_preexisting': False, 'cwd': '/work', 'requested_controls': 12, 'phase_ready': False}), flush=True)
    sys.addaudithook(observe_fixture)
    returned = failed = False
    try:
        try:
            sys.argv[:] = [str(WORK / TEST), '--root-native-withdrawal']
            namespace = runpy.run_module('tests.unit.deploy.test_brain_installation_owner', run_name='__main__')
            control = namespace['_native_withdraw_controls']
            assert control.__code__.co_filename == str(WORK / TEST)
            assert Path(namespace['coordinator'].__file__).resolve() == WORK / 'deploy/router/brain_startup_coordinator.py'
            source_modules()
            returned = True
        except BaseException:
            failed = True
            raise
    finally:
        complete = False
        checks = {}
        try:
            identity(manifest)
            checks['source_identity_held'] = True
            checks['protected_source_held'] = protected_source() == protected_before
            checks['root_after'] = root_identity()
            checks['root_identity_held'] = checks['root_after'] == root_before
            checks['children_after'] = children()
            no_waitable_children()
            checks['fd_after'] = descriptors()
            checks['fd_identity_held'] = checks['fd_after'] == fd_before
            checks['run_mount_after'] = _private_rootfs_view(Path('/run'))
            checks['run_mount_identity_held'] = checks['run_mount_after'] == mount_before
            checks['observed_fixtures'] = OBSERVED
            checks['fixture_removed'] = not list(Path('/run').glob(PREFIX + '*'))
            assert len(OBSERVED) == 1
            assert not Path(OBSERVED[0]['path']).exists()
            assert OBSERVED[0]['same_rootfs_device']
            checks['loaded_modules'] = source_modules()
            complete = all((checks[key] for key in ('source_identity_held', 'protected_source_held', 'root_identity_held', 'fd_identity_held', 'run_mount_identity_held', 'fixture_removed'))) and checks['children_after'] == []
        except BaseException as error:
            closed_hook(type(error), error, None)
        print(json.dumps({'status': 'WITHDRAWAL_DRIVER_FINAL', 'authored_returned': returned, 'original_failure_reraised': failed, 'native_cleanup_complete': complete, 'controls_requested': 12, 'fd_before': fd_before, 'checks': checks, 'provider_or_signature_acceptance': False, 'target_or_P0_acceptance': False, 'phase_ready': False}), flush=True)
        if not failed and (not complete):
            raise RuntimeError('WITHDRAWAL_NATIVE_CLEANUP_UNCONFIRMED')
if __name__ == '__main__':
    main()
