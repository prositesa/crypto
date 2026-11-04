from pathlib import Path
import ast
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
work = Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
out = root / '.cache/p6-full-closure/p5-native-kernel-boot-20261104/procfs-custody-repair'
out.mkdir(exist_ok=False)
source = work / 'src/trader/sys/service/kernel_boot.py'
test = work / 'tests/unit/service/test_kernel_boot.py'
original = source.read_text(encoding='utf-8')
old_tests = test.read_text(encoding='utf-8')
(out / 'kernel-before.py').write_text(original, encoding='utf-8')
(out / 'test-before.py').write_text(old_tests, encoding='utf-8')
text = original.replace('import os\n', 'import ctypes\nimport os\n', 1)
anchor = '\ndef _boot_stamp('
helper = '''
_PROC_SUPER_MAGIC = 0x9FA0
_NATIVE_WORD_BYTES = 8
_STATFS_BYTES = 120


class _Statfs(ctypes.Structure):
    # Linux glibc LP64 statfs ABI, both deployed arm64 and native x86_64.
    _fields_ = (
        ("f_type", ctypes.c_long),
        ("f_bsize", ctypes.c_long),
        ("f_blocks", ctypes.c_ulong),
        ("f_bfree", ctypes.c_ulong),
        ("f_bavail", ctypes.c_ulong),
        ("f_files", ctypes.c_ulong),
        ("f_ffree", ctypes.c_ulong),
        ("f_fsid", ctypes.c_int * 2),
        ("f_namelen", ctypes.c_long),
        ("f_frsize", ctypes.c_long),
        ("f_flags", ctypes.c_long),
        ("f_spare", ctypes.c_long * 4),
    )


def _require_procfs(fd: int) -> None:
    if ctypes.sizeof(ctypes.c_long) != _NATIVE_WORD_BYTES or ctypes.sizeof(_Statfs) != _STATFS_BYTES:
        raise SinkFailureError("SAFETY_PROCFS_ABI_REFUSED")
    details = _Statfs()
    call = ctypes.CDLL(None, use_errno=True).fstatfs
    call.argtypes = (ctypes.c_int, ctypes.POINTER(_Statfs))
    call.restype = ctypes.c_int
    if call(fd, ctypes.byref(details)) != 0 or details.f_type != _PROC_SUPER_MAGIC:
        raise SinkFailureError("SAFETY_NATIVE_PROCFS_REQUIRED")

'''
assert text.count(anchor) == 1
text = text.replace(anchor, helper + anchor)
text = text.replace('    parent = os.open("/", flags | os.O_DIRECTORY)\n', '    parent = os.open("/", flags | os.O_DIRECTORY)\n    owner_uid: int | None = None\n', 1)
old = '            info = os.fstat(parent)\n            if info.st_uid != 0 or info.st_mode & 0o022:\n'
new = '            _require_procfs(parent)\n            info = os.fstat(parent)\n            if owner_uid is None:\n                owner_uid = info.st_uid\n            if info.st_uid != owner_uid or info.st_mode & 0o022:\n'
assert text.count(old) == 1
text = text.replace(old, new)
text = text.replace('            before = os.fstat(fd)\n', '            _require_procfs(fd)\n            before = os.fstat(fd)\n', 1)
assert text.count('before.st_uid != 0') == 1
text = text.replace('before.st_uid != 0', 'before.st_uid != owner_uid', 1)
text = text.replace('Native fixed no-follow root-owned proc path; no caller UUID or P6 import.', 'Native procfs FD custody; kernel UID follows its user namespace, no caller UUID.')
source.write_text(text, encoding='utf-8')
tests = old_tests.replace('def test_actual_target_kernel_walk_metadata_diagnostic()', 'def test_actual_target_kernel_walk_has_native_procfs_custody()')
old_assert = '    assert all(uid == 0 and int(mode, 8) & 0o022 == 0 for _, uid, mode in observed), observed\n'
new_assert = '''    assert len({uid for _, uid, _ in observed}) == 1, observed
    assert all(int(mode, 8) & 0o022 == 0 for _, _, mode in observed), observed
    for name in paths:
        fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC | os.O_NOFOLLOW)
        try:
            boot._require_procfs(fd)
        finally:
            os.close(fd)
'''
assert tests.count(old_assert) == 1
tests = tests.replace(old_assert, new_assert)
tests += '''

def test_native_regular_file_cannot_supply_procfs_custody(tmp_path: Path) -> None:
    path = tmp_path / "not-kernel-data"
    path.write_bytes(b"550e8400-e29b-41d4-a716-446655440000\\n")
    fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
    try:
        with pytest.raises(SinkFailureError, match="SAFETY_NATIVE_PROCFS_REQUIRED"):
            boot._require_procfs(fd)
        assert os.fstat(fd).st_size == 37  # Caller still owns this descriptor.
    finally:
        os.close(fd)


def test_closed_native_descriptor_cannot_supply_procfs_custody() -> None:
    fd = os.open("/proc", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC | os.O_NOFOLLOW)
    os.close(fd)
    with pytest.raises(SinkFailureError, match="SAFETY_NATIVE_PROCFS_REQUIRED"):
        boot._require_procfs(fd)
'''
test.write_text(tests, encoding='utf-8')
old_functions = [ast.dump(n) for n in ast.parse(old_tests).body if isinstance(n, ast.FunctionDef) and n.name != 'test_actual_target_kernel_walk_metadata_diagnostic']
new_functions = [ast.dump(n) for n in ast.parse(tests).body if isinstance(n, ast.FunctionDef)]
assert new_functions[:len(old_functions)] == old_functions
python = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe'
names = ['src/trader/sys/service/kernel_boot.py', 'tests/unit/service/test_kernel_boot.py']
for name in names:
    path = work / name
    raw = path.read_bytes()
    formatted = subprocess.run([python, '-I', '-m', 'ruff', 'format', '--no-cache', '--stdin-filename', name, '-'], cwd=work, input=raw, capture_output=True, check=True)
    assert ast.dump(ast.parse(raw.decode('utf-8'))) == ast.dump(ast.parse(formatted.stdout.decode('utf-8')))
    path.write_bytes(formatted.stdout)
checks = []
for mode in [('ruff', 'check', '--no-cache'), ('ruff', 'format', '--no-cache', '--check'), ('mypy', '--cache-dir', str(out / 'mypy-cache'))]:
    command = [python, '-I', '-m', *mode, *names]
    result = subprocess.run(command, cwd=work, capture_output=True, text=True, encoding='utf-8', check=False)
    (out / ('static-' + str(len(checks)) + '.log')).write_text(result.stdout + result.stderr, encoding='utf-8')
    checks.append({'command': command, 'exit': result.returncode, 'tail': (result.stdout + result.stderr)[-1600:]})
    if result.returncode:
        break
data = {'checks': checks, 'all_green': len(checks) == 3 and all(item['exit'] == 0 for item in checks), 'old16_case_function_AST_all_held': True, 'diagnostic_old_UID0_precondition': 'preserved beforebytes/c77Git/fcb6nativeFAIL; replaced only diagnostic oracle with actualFDprocfs/nativeownerconsistency proof', 'native_acceptance': False, 'source_test_lines': sum(len((work / name).read_text(encoding='utf-8').splitlines()) for name in names), 'reference': ['https://man7.org/linux/man-pages/man7/user_namespaces.7.html', 'https://man7.org/linux/man-pages/man2/statfs.2.html'], 'approach': 'No arbitrary65534allowlist. Require actualprocfs fstatfs on every held parent+leaf and same native kernel-proc owner across protected fixed path; all nonwriteable/mode/nlink/stamp/UUID/FD checks retained. This is not privileged mount/Root authentication.'}
(out / 'ROOT-PROCFS-CUSTODY-REPAIR.json').write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
print(json.dumps(data))
assert data['all_green']
