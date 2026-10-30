from pathlib import Path
import errno, hashlib, json, os, runpy, shutil, stat, sys, tempfile
sys.dont_write_bytecode = True

def closed_hook(_kind, error, _tb):
    import ast
    known_classes = {('builtins', name): name for name in ('AssertionError', 'RuntimeError', 'OSError', 'PermissionError', 'FileNotFoundError', 'ValueError', 'TypeError', 'KeyError', 'ImportError', 'ModuleNotFoundError', 'AttributeError', 'KeyboardInterrupt', 'TimeoutError', 'ChildProcessError', 'ProcessLookupError', 'BrokenPipeError', 'ConnectionResetError', 'EOFError')}
    known_classes.update({('json.decoder', 'JSONDecodeError'): 'JSONDecodeError', ('_pytest.outcomes', 'Failed'): 'PytestFailed', ('_pytest.outcomes', 'Skipped'): 'PytestSkipped', ('subprocess', 'CalledProcessError'): 'CalledProcessError', ('subprocess', 'TimeoutExpired'): 'TimeoutExpired', ('struct', 'error'): 'StructError', ('tomllib', 'TOMLDecodeError'): 'TOMLDecodeError', ('tomllib._parser', 'TOMLDecodeError'): 'TOMLDecodeError', ('deploy.router.brain_startup', 'StartupHeldError'): 'StartupHeldError', ('deploy.router.supervisor_image', 'ImageError'): 'ImageError'})
    for name in ('HelperError', 'HeldError', 'NotSignedInError', 'AccountMetadataRefusedError', 'CleanupFailedError', 'WorkerShutdownError', 'RemoteRefusalError', 'RemoteFailureError'):
        known_classes['deploy.router.brain_spawn_helper', name] = name
    known_pins = {'deploy/router/brain_clock_probe.py': '2d6ea58a91e03fb6a45d9b0b7eefd9885876b53f640680d5c32cb3200bd829cc', 'deploy/router/brain_root_policy.py': '529876db8b24548e957274ad4b2cf1de73110e0ad2c7cbcd06b9713b75f07ca3', 'deploy/router/brain_runtime_policy.py': '965ec5801a1e2a48e27971c843867e3c15dcb36c6aaa0c45c0e0dd2f6d108d59', 'deploy/router/brain_spawn_helper.py': '8d14ef14c623aa941fb83135bb16ad5978c9d043be5a9905fb2435b0eae4ff8f', 'deploy/router/brain_startup.py': '7e031c05610546e5cdf60039a04887d46a4248d0bf8aace80aa4fc1d633abe68', 'deploy/router/brain_startup_coordinator.py': '92857db2ffa058a6bb980681b6aaeab7baa8f68f3c86b53b2943459d5a3ad210', 'deploy/router/supervisor.py': '6c020c566b8fa86180d57890946a192f63883936999f05e5b8c37058e9191688', 'deploy/router/supervisor_image.py': '568090c3641cca80238d87661238363fd82358c3580187655e48b3e9ca877396', 'scripts/linux_gate.py': 'd51039f5b44fdb679f97dad2514e31e743c3b43f137c94e1c1e529c00b830b67', 'src/trader_safebox/attestd/data/deciders.toml': '6a217613c8f3e212a9d10ab005da95a42b156436f14e6946bc025c35f1ff7cea', 'tests/unit/deploy/test_brain_version_startup.py': 'fd362bc61dab4cd38a0881eec18543f3083d4e36d593d22cc8c3066318f2c68c'}
    catalog = {}

    def known_frame(frame, line):
        filename = frame.f_code.co_filename
        if filename == '<string>' and frame.f_globals is globals():
            pin = globals().get('expected_inner_sha256')
            limit = globals().get('expected_inner_line_count')
            allowed = {'<module>', 'closed_hook', 'known_frame', 'digest', 'identity', 'root_identity', 'children', 'no_owned_waitable_children', 'descriptor_identity', 'protected_identity', '_entry_identity', '_ancestry', '_safe_root_directory', '_write_stage_file', '_stage_snapshot', '_stage_modules', 'directory_security_identity', 'ancestry_security_contract', '_private_rootfs_view', '_remove_owned_stage'}
            name = frame.f_code.co_name
            if type(pin) is str and len(pin) == 64 and (set(pin) <= set('0123456789abcdef')) and (type(limit) is int) and (1 <= line <= limit <= 2000) and (name in allowed):
                return {'file': 'OWNED_CONTAINER_DRIVER', 'function': name, 'line': line, 'source_sha256': pin, 'owned_wrapper': True}
        relative = None
        for candidate in known_pins:
            if filename in ('/work/' + candidate, '/src/' + candidate) or (globals().get('STAGE') is not None and filename == str(STAGE / candidate)):
                relative = candidate
                break
        if relative is None:
            return None
        if relative not in catalog:
            raw = (Path('/src') / relative).read_bytes()
            if hashlib.sha256(raw).hexdigest() != known_pins[relative]:
                return None
            tree = ast.parse(raw.decode('utf-8'))
            definitions = [(node.name, node.lineno, node.end_lineno) for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
            catalog[relative] = (definitions, len(raw.splitlines()))
        definitions, total = catalog[relative]
        name = frame.f_code.co_name
        if name == '<module>' and 1 <= line <= total:
            return {'file': relative, 'function': '<module>', 'line': line, 'source_sha256': known_pins[relative]}
        matches = [entry for entry in definitions if entry[0] == name and entry[1] <= line <= entry[2]]
        if not matches:
            return None
        match = min(matches, key=lambda entry: entry[2] - entry[1])
        return {'file': relative, 'function': match[0], 'line': line, 'source_sha256': known_pins[relative]}
    queue = [error]
    seen = {id(error): 0}
    nodes = []
    index = 0
    while index < len(queue) and index < 8:
        current = queue[index]
        cls = type(current)
        row = {'index': index, 'exception_class': known_classes.get((cls.__module__, cls.__name__), 'UNLISTED_EXCEPTION'), 'frames': [], 'unknown_frames': 0, 'trace_truncated': False, 'context_suppressed': current.__suppress_context__ is True}
        for label, linked in (('cause', current.__cause__), ('context', current.__context__)):
            if linked is None:
                row[label] = None
            elif id(linked) in seen:
                row[label] = seen[id(linked)]
            elif len(queue) < 8:
                seen[id(linked)] = len(queue)
                row[label] = len(queue)
                queue.append(linked)
            else:
                row[label] = 'CHAIN_LIMIT'
        trace = current.__traceback__
        count = 0
        while trace is not None and count < 32:
            try:
                metadata = known_frame(trace.tb_frame, trace.tb_lineno)
            except BaseException:
                metadata = None
            if metadata is None:
                row['unknown_frames'] += 1
            else:
                row['frames'].append(metadata)
            trace = trace.tb_next
            count += 1
        row['trace_truncated'] = trace is not None
        nodes.append(row)
        index += 1
    print(json.dumps({'status': 'ROOT_VERSION_DRIVER_EXCEPTION_DIAGNOSTIC', 'exception_chain': nodes, 'chain_limit': 8, 'frame_limit_per_exception': 32, 'diagnostic_only': True, 'qualified': False, 'provider_calls': 0, 'phase_ready': False, 'target_or_P0_acceptance': False}), flush=True)
sys.excepthook = closed_hook
expected_manifest, expected_head, expected_archive, expected_count, expected_inner_sha256, _expected_line_count = sys.argv[1:]
assert _expected_line_count.isascii() and _expected_line_count.isdecimal()
expected_inner_line_count = int(_expected_line_count)
assert len(expected_inner_sha256) == 64 and set(expected_inner_sha256) <= set('0123456789abcdef') and (1 <= expected_inner_line_count <= 2000)
manifest_path = Path('/root-version-frozen-manifest.json')
manifest_raw = manifest_path.read_bytes()
assert hashlib.sha256(manifest_raw).hexdigest() == expected_manifest
manifest = json.loads(manifest_raw.decode('utf-8'))
assert manifest['head'] == expected_head and manifest['archive_sha256'] == expected_archive and (manifest['file_count'] == int(expected_count))
assert sys.version.split()[0] == '3.14.8' and os.uname().machine == 'x86_64'
work = Path('/work')
PINS = {'deploy/router/brain_clock_probe.py': '2d6ea58a91e03fb6a45d9b0b7eefd9885876b53f640680d5c32cb3200bd829cc', 'deploy/router/brain_root_policy.py': '529876db8b24548e957274ad4b2cf1de73110e0ad2c7cbcd06b9713b75f07ca3', 'deploy/router/brain_runtime_policy.py': '965ec5801a1e2a48e27971c843867e3c15dcb36c6aaa0c45c0e0dd2f6d108d59', 'deploy/router/brain_spawn_helper.py': '8d14ef14c623aa941fb83135bb16ad5978c9d043be5a9905fb2435b0eae4ff8f', 'deploy/router/brain_startup.py': '7e031c05610546e5cdf60039a04887d46a4248d0bf8aace80aa4fc1d633abe68', 'deploy/router/brain_startup_coordinator.py': '92857db2ffa058a6bb980681b6aaeab7baa8f68f3c86b53b2943459d5a3ad210', 'deploy/router/supervisor.py': '6c020c566b8fa86180d57890946a192f63883936999f05e5b8c37058e9191688', 'deploy/router/supervisor_image.py': '568090c3641cca80238d87661238363fd82358c3580187655e48b3e9ca877396', 'scripts/linux_gate.py': 'd51039f5b44fdb679f97dad2514e31e743c3b43f137c94e1c1e529c00b830b67', 'src/trader_safebox/attestd/data/deciders.toml': '6a217613c8f3e212a9d10ab005da95a42b156436f14e6946bc025c35f1ff7cea', 'tests/unit/deploy/test_brain_version_startup.py': 'fd362bc61dab4cd38a0881eec18543f3083d4e36d593d22cc8c3066318f2c68c'}

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def identity():
    changed = [name for name, pin in manifest['files'].items() if digest(work / name) != pin]
    assert not changed
    assert hashlib.sha256(manifest_path.read_bytes()).hexdigest() == expected_manifest
    for name, pin in PINS.items():
        assert digest(work / name) == pin and digest(Path('/src') / name) == pin

def root_identity():
    fields = {line.split(':', 1)[0]: line.split(':', 1)[1].strip() for line in Path('/proc/self/status').read_text(encoding='ascii').splitlines() if ':' in line}
    assert os.getresuid() == (0, 0, 0) and os.getresgid() == (0, 0, 0)
    assert fields.get('CapEff') == fields.get('CapBnd') == '00000000a80425fb'
    return {'pid': os.getpid(), 'uid': list(os.getresuid()), 'gid': list(os.getresgid()), 'cap_eff': fields['CapEff'], 'cap_bnd': fields['CapBnd']}

def children():
    raw = Path(f'/proc/self/task/{os.getpid()}/children').read_text(encoding='ascii')
    return tuple((int(value) for value in raw.split()))

def no_owned_waitable_children():
    try:
        observed = os.waitpid(-1, os.WNOHANG)
    except ChildProcessError:
        return
    raise AssertionError('owned waitable child remains')

def descriptor_identity():
    result = {}
    vanished = []
    for name in os.listdir('/proc/self/fd'):
        assert name.isascii() and name.isdecimal()
        fd = int(name)
        try:
            info = os.fstat(fd)
        except OSError as error:
            assert error.errno == errno.EBADF
            vanished.append(fd)
        else:
            result[str(fd)] = [info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid, info.st_nlink, info.st_rdev]
    assert len(vanished) <= 1
    return result

def protected_identity():
    assert os.statvfs('/src').f_flag & os.ST_RDONLY
    result = {}
    for top in (Path('/src'), work):
        for name, pin in PINS.items():
            path = top / name
            assert path.resolve(strict=True) == path
            before = path.lstat()
            assert stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and (0 < before.st_size <= 1024 * 1024)
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
            try:
                held = os.fstat(fd)
                key = lambda info: [info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid, info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns]
                assert key(held) == key(before)
                chunks = []
                remaining = before.st_size
                while remaining:
                    part = os.read(fd, min(8192, remaining))
                    assert part
                    chunks.append(part)
                    remaining -= len(part)
                assert not os.read(fd, 1)
                assert hashlib.sha256(b''.join(chunks)).hexdigest() == pin
                assert key(os.fstat(fd)) == key(before) == key(path.lstat())
                result[str(path)] = key(before)
            finally:
                os.close(fd)
    return result
STAGE = None
STAGE_ID = None
STAGE_BEFORE = None
STAGE_MODULES_BEFORE = None
STAGE_READY = False
STAGE_WORK_BEFORE = None
STAGE_MOUNT_BEFORE = None
CWD_BEFORE = os.getcwd()
SYSPATH_BEFORE = tuple(sys.path)
_STAGE_PREFIX = 'p6-root-version-stage-'

def _entry_identity(info):
    return [info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid, info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_rdev]

def _ancestry(path):
    return [{'path': str(parent), 'identity': _entry_identity(parent.lstat())} for parent in (*reversed(path.parents), path)]

def directory_security_identity(identity):
    assert type(identity) is list and len(identity) == 10 and all((type(value) is int for value in identity))
    assert stat.S_ISDIR(identity[2])
    return tuple((identity[index] for index in (0, 1, 2, 3, 4, 9)))

def ancestry_security_contract(before, after):
    if type(before) is not list or type(after) is not list or len(before) != len(after):
        return (False, [])
    deltas = []
    for old, new in zip(before, after, strict=True):
        if type(old) is not dict or type(new) is not dict or set(old) != {'path', 'identity'} or (set(new) != {'path', 'identity'}):
            return (False, [])
        if old['path'] != new['path']:
            return (False, [])
        left, right = (old['identity'], new['identity'])
        if not (type(left) is list and type(right) is list and (len(left) == len(right) == 10)):
            return (False, [])
        if not all((type(value) is int for value in left + right)):
            return (False, [])
        if stat.S_ISDIR(left[2]) and stat.S_ISDIR(right[2]):
            if directory_security_identity(left) != directory_security_identity(right):
                return (False, [])
            changed = [name for index, name in ((5, 'st_nlink'), (6, 'st_size'), (7, 'st_mtime_ns'), (8, 'st_ctime_ns')) if left[index] != right[index]]
            if changed:
                deltas.append({'path': old['path'], 'allowed_directory_metadata_fields': changed})
        elif stat.S_ISREG(left[2]) and stat.S_ISREG(right[2]):
            if left != right:
                return (False, [])
        else:
            return (False, [])
    return (True, deltas)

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

def _remove_owned_stage():
    if STAGE is None:
        return False
    assert STAGE.parent == Path('/run') and STAGE.name.startswith(_STAGE_PREFIX)
    root = STAGE.lstat()
    assert (root.st_dev, root.st_ino) == STAGE_ID
    assert stat.S_ISDIR(root.st_mode) and root.st_uid == root.st_gid == 0 and (stat.S_IMODE(root.st_mode) == 493)
    assert children() == ()
    no_owned_waitable_children()
    for item in STAGE.rglob('*'):
        info = item.lstat()
        assert info.st_uid == info.st_gid == 0
        assert item.resolve(strict=True) == item and STAGE in item.parents
        if stat.S_ISDIR(info.st_mode):
            assert stat.S_IMODE(info.st_mode) == 493
        else:
            assert stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 420 and (info.st_nlink == 1)
    shutil.rmtree(STAGE)
    return not STAGE.exists() and (not tuple(Path('/run').glob(_STAGE_PREFIX + '*')))

def _safe_root_directory(path):
    entry = path.lstat()
    assert stat.S_ISDIR(entry.st_mode) and entry.st_uid == entry.st_gid == 0
    assert stat.S_IMODE(entry.st_mode) in (457, 493)
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        assert _entry_identity(os.fstat(descriptor)) == _entry_identity(entry) == _entry_identity(path.lstat())
    finally:
        os.close(descriptor)
    return entry

def _write_stage_file(relative):
    parts = relative.split('/')
    assert parts and all((part not in ('', '.', '..') and '\x00' not in part for part in parts))
    destination = STAGE
    for part in parts[:-1]:
        destination = destination / part
        try:
            destination.mkdir(mode=493)
        except FileExistsError:
            pass
        else:
            destination.chmod(493)
        _safe_root_directory(destination)
    source = Path('/src') / relative
    assert source.resolve(strict=True) == source
    before = source.lstat()
    assert stat.S_ISREG(before.st_mode) and before.st_nlink == 1
    read_fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    write_fd = None
    try:
        assert _entry_identity(os.fstat(read_fd)) == _entry_identity(before)
        write_fd = os.open(STAGE / relative, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 420)
        os.fchmod(write_fd, 420)
        copied = hashlib.sha256()
        while True:
            chunk = os.read(read_fd, 65536)
            if not chunk:
                break
            copied.update(chunk)
            view = memoryview(chunk)
            while view:
                count = os.write(write_fd, view)
                assert count > 0
                view = view[count:]
        assert copied.hexdigest() == manifest['files'][relative]
        os.fsync(write_fd)
        info = os.fstat(write_fd)
        assert stat.S_ISREG(info.st_mode) and info.st_uid == info.st_gid == 0
        assert stat.S_IMODE(info.st_mode) == 420 and info.st_nlink == 1 and (info.st_size == before.st_size)
        assert _entry_identity(os.fstat(read_fd)) == _entry_identity(before) == _entry_identity(source.lstat())
    finally:
        os.close(read_fd)
        if write_fd is not None:
            os.close(write_fd)

def _stage_snapshot():
    assert STAGE is not None and STAGE.parent == Path('/run') and STAGE.name.startswith(_STAGE_PREFIX)
    assert (STAGE.lstat().st_dev, STAGE.lstat().st_ino) == STAGE_ID
    assert stat.S_IMODE(STAGE.lstat().st_mode) == 493
    for parent in (*reversed(STAGE.parents), STAGE):
        _safe_root_directory(parent)
    actual_files = set()
    actual_directories = {'.'}
    inventory = {'.': _entry_identity(STAGE.lstat())}
    for path in sorted(STAGE.rglob('*')):
        relative = path.relative_to(STAGE).as_posix()
        info = path.lstat()
        assert info.st_uid == info.st_gid == 0
        if stat.S_ISDIR(info.st_mode):
            assert stat.S_IMODE(info.st_mode) == 493
            actual_directories.add(relative)
            inventory[relative] = _entry_identity(info)
        else:
            assert stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 420 and (info.st_nlink == 1)
            assert relative in manifest['files'] and path.resolve(strict=True) == path
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
            try:
                assert _entry_identity(os.fstat(descriptor)) == _entry_identity(info)
                digest = hashlib.sha256()
                while True:
                    chunk = os.read(descriptor, 65536)
                    if not chunk:
                        break
                    digest.update(chunk)
                assert digest.hexdigest() == manifest['files'][relative]
                assert _entry_identity(os.fstat(descriptor)) == _entry_identity(info) == _entry_identity(path.lstat())
            finally:
                os.close(descriptor)
            actual_files.add(relative)
            inventory[relative] = _entry_identity(info)
    expected_directories = {'.'}
    for relative in manifest['files']:
        expected_directories.update((parent.as_posix() for parent in Path(relative).parents if parent.as_posix() != '.'))
    assert actual_files == set(manifest['files']) and len(actual_files) == int(expected_count)
    assert actual_directories == expected_directories
    encoded = json.dumps(inventory, sort_keys=True, separators=(',', ':')).encode('ascii')
    return {'files': len(actual_files), 'directories': len(actual_directories), 'inventory_sha256': hashlib.sha256(encoded).hexdigest(), 'all_file_hashes_exact': True, 'all_files_root0644_nlink1': True, 'all_directories_root0755': True, 'stage_identity': _entry_identity(STAGE.lstat())}

def _stage_modules():
    measured = {}
    for module in tuple(sys.modules.values()):
        filename = getattr(module, '__file__', None)
        if type(filename) is not str:
            continue
        assert not filename.startswith(('/work/', '/src/'))
        if filename.startswith(str(STAGE) + '/'):
            path = Path(filename)
            assert path.resolve(strict=True) == path
            relative = path.relative_to(STAGE).as_posix()
            assert relative in manifest['files'] and digest(path) == manifest['files'][relative]
            measured[relative] = manifest['files'][relative]
    encoded = json.dumps(measured, sort_keys=True, separators=(',', ':')).encode('ascii')
    return {'count': len(measured), 'module_source_sha256': hashlib.sha256(encoded).hexdigest()}
identity()
root_before = root_identity()
protected_before = protected_identity()
assert children() == ()
no_owned_waitable_children()

def fixture_paths():
    return tuple(sorted((str(path) for path in Path('/run').glob('brain-version-fixture-*'))))
assert fixture_paths() == ()
fd_before = descriptor_identity()
print(json.dumps({'status': 'ROOT_VERSION_PRECONDITIONS', 'root': root_before, 'python': sys.version.split()[0], 'machine': os.uname().machine, 'source_head': expected_head, 'source_archive': expected_archive, 'test_sha256': PINS['tests/unit/deploy/test_brain_version_startup.py'], 'helper_sha256': PINS['deploy/router/brain_spawn_helper.py'], 'source_readonly': bool(os.statvfs('/src').f_flag & os.ST_RDONLY), 'protected_source_identity': protected_before, 'fixture_paths_before': [], 'fixture_preexisting': False, 'official_provider_calls': 0, 'synthetic_cli_cases_requested': 2}), flush=True)
authored_returned = False
had_failure = False
module = 'tests.unit.deploy.test_brain_version_startup'
try:
    try:
        assert not tuple(Path('/run').glob(_STAGE_PREFIX + '*'))
        original_bridge = work / 'deploy/router/brain_spawn_helper.py'
        STAGE_WORK_BEFORE = _ancestry(original_bridge)
        print(json.dumps({'status': 'ROOT_VERSION_WORK_CUSTODY_OBSERVATION', 'actual_root': root_identity(), 'original_work_ancestry': STAGE_WORK_BEFORE, 'helper_source_sha256': PINS['deploy/router/brain_spawn_helper.py'], 'guard_called_yet': False, 'native_measurement_only': True, 'phase_ready': False}), flush=True)
        original_work = work.lstat()
        assert stat.S_ISDIR(original_work.st_mode) and original_work.st_uid == 1000
        assert stat.S_IMODE(original_work.st_mode) == 493
        for entry in STAGE_WORK_BEFORE[:-1]:
            mode, uid = entry['identity'][2:4]
            assert stat.S_ISDIR(mode) and stat.S_IMODE(mode) in (457, 493)
            assert uid == (1000 if entry['path'] == '/work' else 0)
        bridge_info = original_bridge.lstat()
        assert stat.S_ISREG(bridge_info.st_mode) and bridge_info.st_uid == 0
        assert stat.S_IMODE(bridge_info.st_mode) == 420 and bridge_info.st_nlink == 1
        root_identity()
        _safe_root_directory(Path('/'))
        _safe_root_directory(Path('/run'))
        _private_rootfs_view(Path('/run'))
        STAGE = Path(tempfile.mkdtemp(prefix=_STAGE_PREFIX, dir='/run'))
        STAGE.chmod(493)
        STAGE_ID = (STAGE.lstat().st_dev, STAGE.lstat().st_ino)
        _safe_root_directory(STAGE)
        for relative in sorted(manifest['files']):
            _write_stage_file(relative)
        STAGE_BEFORE = _stage_snapshot()
        STAGE_MOUNT_BEFORE = _private_rootfs_view(STAGE)
        print(json.dumps({'status': 'ROOT_VERSION_STAGE_MOUNT_PROOF', 'point': 'before', 'stage': str(STAGE), 'proof': STAGE_MOUNT_BEFORE, 'actual_root': root_identity(), 'no_foreign_mount_sources_or_superoptions_logged': True, 'phase_ready': False}), flush=True)
        os.chdir(STAGE)
        sys.path[:] = [str(STAGE), str(STAGE / 'src'), *(path for path in SYSPATH_BEFORE if path not in ('/work', '/work/src', '/src', '/src/src'))]
        namespace = runpy.run_module(module, run_name='p6_frozen_model_free_version_control')
        control = namespace['_native_model_free_version_control']
        assert callable(control) and control.__code__.co_filename == str(STAGE / 'tests/unit/deploy/test_brain_version_startup.py')
        assert Path(namespace['startup'].__file__).resolve() == STAGE / 'deploy/router/brain_startup.py'
        assert Path(namespace['helper'].__file__).resolve() == STAGE / 'deploy/router/brain_spawn_helper.py'
        assert Path(namespace['policy'].__file__).resolve() == STAGE / 'deploy/router/brain_root_policy.py'
        actual_helper = namespace['helper']
        work_refused = False
        try:
            actual_helper._root_file(original_bridge)
        except actual_helper.HelperError:
            work_refused = True
        assert work_refused
        actual_helper._root_file(STAGE / 'deploy/router/brain_spawn_helper.py')
        STAGE_MODULES_BEFORE = _stage_modules()
        identity()
        STAGE_READY = True
        print(json.dumps({'status': 'ROOT_VERSION_STAGING_PRECONDITIONS', 'actual_root': root_identity(), 'original_work_ancestry': STAGE_WORK_BEFORE, 'original_work_actual_uid': original_work.st_uid, 'actual_unchanged_work_bridge_guard_refused': work_refused, 'actual_unchanged_staged_bridge_guard_admitted': True, 'stage': str(STAGE), 'snapshot': STAGE_BEFORE, 'modules': STAGE_MODULES_BEFORE, 'cwd_is_stage': Path.cwd() == STAGE, 'syspath_stage_first': sys.path[:2] == [str(STAGE), str(STAGE / 'src')], 'no_work_or_input_metadata_mutation': True, 'synthetic_cli_only': True, 'phase_ready': False}), flush=True)
        control()
        authored_returned = True
    except BaseException:
        had_failure = True
        raise
finally:
    stage_after = None
    stage_modules_after = None
    stage_work_after = None
    stage_metadata_deltas = []
    stage_mount_after = None
    stage_removed = False
    stage_work_security_held = False
    stage_checks_held = False
    stage_held = False
    try:
        if STAGE_READY:
            assert children() == ()
            no_owned_waitable_children()
            stage_after = _stage_snapshot()
            stage_modules_after = _stage_modules()
            assert stage_after == STAGE_BEFORE
            actual_helper._root_file(STAGE / 'deploy/router/brain_spawn_helper.py')
            stage_work_after = _ancestry(work / 'deploy/router/brain_spawn_helper.py')
            stage_work_security_held, stage_metadata_deltas = ancestry_security_contract(STAGE_WORK_BEFORE, stage_work_after)
            stage_mount_after = _private_rootfs_view(STAGE)
            print(json.dumps({'status': 'ROOT_VERSION_STAGE_MOUNT_PROOF', 'point': 'after', 'stage': str(STAGE), 'proof': stage_mount_after, 'actual_root': root_identity(), 'no_foreign_mount_sources_or_superoptions_logged': True, 'phase_ready': False}), flush=True)
            assert stage_mount_after['root_mount'] == STAGE_MOUNT_BEFORE['root_mount']
            assert stage_mount_after['cover_mount'] == STAGE_MOUNT_BEFORE['cover_mount']
            assert stage_mount_after['root_st_dev'] == STAGE_MOUNT_BEFORE['root_st_dev']
            assert stage_mount_after['path_st_dev'] == STAGE_MOUNT_BEFORE['path_st_dev']
            assert stage_work_security_held
            stage_checks_held = True
    except BaseException as stage_error:
        closed_hook(type(stage_error), stage_error, None)
    finally:
        restored = False
        try:
            os.chdir(CWD_BEFORE)
            sys.path[:] = SYSPATH_BEFORE
            restored = True
        except BaseException as restore_error:
            closed_hook(type(restore_error), restore_error, None)
        try:
            stage_removed = _remove_owned_stage()
        except BaseException as stage_cleanup_error:
            closed_hook(type(stage_cleanup_error), stage_cleanup_error, None)
    stage_held = stage_checks_held and stage_removed and restored
    print(json.dumps({'status': 'ROOT_VERSION_STAGING_FINAL', 'stage_ready': STAGE_READY, 'snapshot_before': STAGE_BEFORE, 'snapshot_after': stage_after, 'snapshot_identity_held': stage_after == STAGE_BEFORE and STAGE_BEFORE is not None, 'modules_before': STAGE_MODULES_BEFORE, 'modules_after': stage_modules_after, 'original_work_ancestry_before': STAGE_WORK_BEFORE, 'original_work_ancestry_after': stage_work_after, 'directory_metadata_deltas': stage_metadata_deltas, 'original_work_security_identity_held': stage_work_security_held, 'original_work_full_metadata_equal': stage_work_after == STAGE_WORK_BEFORE and STAGE_WORK_BEFORE is not None, 'mount_proof_before': STAGE_MOUNT_BEFORE, 'mount_proof_after': stage_mount_after, 'stage_checks_held': stage_checks_held, 'cwd_syspath_restored': restored, 'stage_removed': stage_removed, 'stage_cleanup_complete': stage_held, 'source_readonly_unchanged': True, 'phase_ready': False}), flush=True)
    complete = False
    after_children = None
    fd_after = None
    root_after = None
    protected_after = None
    source_held = False
    fixture_absent = False
    try:
        after_children = children()
        no_owned_waitable_children()
        fixture_absent = fixture_paths() == ()
        identity()
        source_held = True
        protected_after = protected_identity()
        root_after = root_identity()
        fd_after = descriptor_identity()
        complete = after_children == () and fixture_absent and source_held and (protected_after == protected_before) and (root_after == root_before) and (fd_after == fd_before) and stage_held
    except BaseException as cleanup_error:
        closed_hook(type(cleanup_error), cleanup_error, None)
    print(json.dumps({'status': 'ROOT_VERSION_DRIVER_FINAL', 'authored_returned': authored_returned, 'original_failure_reraised': had_failure, 'controls_requested': 2, 'root_before': root_before, 'root_after': root_after, 'children_before': [], 'children_after': None if after_children is None else list(after_children), 'actual_child_wait_complete': complete, 'fd_before': fd_before, 'fd_after': fd_after, 'fd_identity_held': fd_before == fd_after, 'source_identity_held': source_held, 'protected_source_identity_before': protected_before, 'protected_source_identity_after': protected_after, 'protected_source_identity_held': protected_after == protected_before, 'fixture_removed': fixture_absent, 'native_cleanup_complete': complete, 'official_provider_calls': 0, 'synthetic_cli_only': True, 'phase_ready': False, 'target_or_P0_acceptance': False}), flush=True)
    if not had_failure and (not complete):
        raise RuntimeError('ROOT_VERSION_CLEANUP_UNCONFIRMED')
