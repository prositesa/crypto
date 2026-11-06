import ast
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = ROOT / '.claude/worktrees/p5-native-order-machine'
BASE = ROOT / '.cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2'
OLD = BASE / 'native-peer-driver-v1'
OUT = BASE / 'native-peer-driver-v2'
ARCHIVE = ROOT / '.cache/continuation-20261024/linux-archives/P5-E2-PEER-2B473-20261106'
HEAD = '2b4735be835ab089fdf76d779a091f199842a6ea'
OLD_HEAD = 'c4601f2e9aca07c202f03bc6922437314741bb1b'

def sha(data):
    return hashlib.sha256(data).hexdigest()

def git(*args):
    return subprocess.check_output(['git', *args], cwd=WORK, encoding='utf-8').strip()

assert git('rev-parse', 'HEAD') == HEAD
assert not git('status', '--porcelain')
manifest_bytes = (ARCHIVE / 'manifest.json').read_bytes()
manifest = json.loads(manifest_bytes)
assert manifest['head'] == HEAD and len(manifest['files']) == 2147
assert sha((ARCHIVE / 'source.zip').read_bytes()) == manifest['archive_sha256']
physical = {}
for path in (ARCHIVE / 'source').rglob('*'):
    assert not path.is_symlink()
    if path.is_file():
        assert path.stat().st_nlink == 1
        relative = path.relative_to(ARCHIVE / 'source').as_posix()
        physical[relative] = sha(path.read_bytes())
        assert sha((WORK / relative).read_bytes()) == physical[relative]
assert physical == manifest['files']
changes = set(git('diff', '--name-only', OLD_HEAD, HEAD).splitlines())
assert changes == {'docs/HANDOFF.md', 'src/trader/sys/service/app.py',
                   'tests/unit/service/test_app.py', 'tests/architecture/test_tripwires.py'}
assert sha((WORK / 'src/trader/sys/service/app.py').read_bytes()) == 'f3f19147a287a78924d529698910cecc7e2637cdbe66b04e8cbb851bb22fb2db'
assert sha((WORK / 'tests/unit/adapters/test_gate_face_send_window.py').read_bytes()) == '579fb38f09533db17274f8f9ae87e6c7610a0407daf7daf75f05103014ff6bf2'
OUT.mkdir(exist_ok=False)
old = (OLD / 'run_peer_checked.py').read_text(encoding='utf-8')
assert sha((OLD / 'run_peer_checked.py').read_bytes()) == 'ff0d8c77fe6b865cd51c33dfeaa26194f30bfa26705a1606b4ef49b4ba8cc05f'
changes_text = {
    'native-peer-driver-v1': 'native-peer-driver-v2',
    'P5-E2-V2-PEER-C460-20261106': 'P5-E2-PEER-2B473-20261106',
    OLD_HEAD: HEAD,
    '8e81b350f6d9a39b6dbb17239a98e4a0c530b1be7f065733a838d91f72612e87': manifest['archive_sha256'],
    '42415c1b95fc21d7c410f64c01c6da5344dbce1c1e263a48b40ce522481ee8f5': sha(manifest_bytes),
    'P5-E2-NATIVE-PEER5-X86-V1': 'P5-E2-NATIVE-PEER5-X86-V2',
    'import importlib.util': 'from types import ModuleType',
}
new = old
for before, after in changes_text.items():
    assert new.count(before) == 1, before
    new = new.replace(before, after)
loader_old = '''    spec = importlib.util.spec_from_file_location(
        "peer_original_frozen_gate", source / "scripts/linux_gate.py"
    )
    assert spec is not None and spec.loader is not None
    gate = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = gate
    spec.loader.exec_module(gate)
'''
loader_new = '''    # Compile the exact captured and hashed bytes; never reopen a loader path or read pyc.
    gate_name = "peer_original_frozen_gate"
    assert gate_name not in sys.modules
    gate_path = source / "scripts/linux_gate.py"
    gate_bytes = gate_path.read_bytes()
    assert hashlib.sha256(gate_bytes).hexdigest() == manifest["files"]["scripts/linux_gate.py"]
    gate_tree = ast.parse(gate_bytes)
    for node in ast.walk(gate_tree):
        if isinstance(node, ast.Import):
            assert all(alias.name.split(".")[0] in sys.stdlib_module_names for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0 and node.module is not None
            assert node.module.split(".")[0] in sys.stdlib_module_names
    gate = ModuleType(gate_name)
    gate.__file__ = str(gate_path)
    sys.modules[gate_name] = gate
    try:
        exec(compile(gate_bytes, str(gate_path), "exec"), gate.__dict__)
    except BaseException:
        del sys.modules[gate_name]
        raise
'''
assert new.count(loader_old) == 1
new = new.replace(loader_old, loader_new)
inverse = new.replace(loader_new, loader_old)
for before, after in reversed(list(changes_text.items())):
    assert inverse.count(after) == 1, after
    inverse = inverse.replace(after, before)
assert ast.dump(ast.parse(inverse), include_attributes=False) == ast.dump(ast.parse(old), include_attributes=False)
(OUT / 'run_peer_checked.py').write_text(new, encoding='utf-8', newline='\n')
(OUT / 'peer_inner.py').write_bytes((OLD / 'peer_inner.py').read_bytes())
proof = {
    'state': 'FROZEN_SOURCE_REBOUND_CAPTURED_HOST_LOADER_AWAITS_NONAUTHOR_DELTA_REVIEW',
    'source_head': HEAD, 'source_files': len(physical),
    'source_zip_sha256': manifest['archive_sha256'], 'manifest_sha256': sha(manifest_bytes),
    'exact_changed_source_files_from_prior_reviewed_source': sorted(changes),
    'unchanged_all_other_inputs_and_peer_source': True,
    'driver_only_delta': 'Six fixed source/output literals; import ModuleType; compile exact captured gate bytes with stdlib-only static imports. No container, purpose, budget, report or cleanup changes.',
    'inverse_whole_ast_exact': True,
    'original_driver_sha256': sha((OLD / 'run_peer_checked.py').read_bytes()),
    'driver_sha256': sha((OUT / 'run_peer_checked.py').read_bytes()),
    'inner_sha256': sha((OUT / 'peer_inner.py').read_bytes()),
    'native_executed': False,
}
(OUT / 'SOURCE_READY.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps(proof), flush=True)
