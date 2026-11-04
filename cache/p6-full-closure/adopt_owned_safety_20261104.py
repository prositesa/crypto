from pathlib import Path
import ast
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
work = Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
packet = root / '.cache/p6-full-closure/p5-owned-safety-runtime-20261104'
def run(*args):
    return subprocess.check_output(args, cwd=work, encoding='utf-8').strip()
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
assert run('git', 'rev-parse', 'HEAD') == '9ad2020e0a28669bc68027397e67ec2342edd46a'
assert not run('git', 'status', '--porcelain')
assert sha(packet / 'SOURCE_READY.json') == '43bd4b17ae7ded33cf5782a4abb7f8bec684f1c81181f8e3a0ebcb43ba6a3033'
inputs = json.loads((packet / 'readonly-inputs.json').read_text(encoding='utf-8'))
for name, expected in inputs['file_sha256'].items():
    assert sha(work / name) == expected, name
ready = json.loads((packet / 'SOURCE_READY.json').read_text(encoding='utf-8'))
for name, item in ready['files'].items():
    assert sha(packet / 'files' / name) == item['sha256'] and not (work / name).exists()
subprocess.run(['git', 'switch', '-c', 'codex/p5-owned-safety-runtime'], cwd=work, check=True)
for name in ready['files']:
    (work / name).write_bytes((packet / 'files' / name).read_bytes())
source = work / 'src/trader/sys/service/safety_runtime.py'
text = source.read_text(encoding='utf-8')
old = '        if writer.clock is not store.clock:\n'
new = '        if (\n            writer.clock is not store.clock\n            or writer.settings.path != settings.bootstrap.data_path() / "core.db"\n        ):\n'
assert text.count(old) == 1
source.write_text(text.replace(old, new), encoding='utf-8')
test = work / 'tests/unit/service/test_safety_runtime.py'
test_text = test.read_text(encoding='utf-8')
addition = '''\n\ndef test_foreign_bootstrap_store_refuses_before_owned_files(inputs: Inputs, tmp_path: Path) -> None:
    settings, original, directory = inputs
    foreign = tmp_path / "foreign-store"
    foreign.mkdir()
    store = ExecutionStoreRuntime(original.clock, journal_timeout_ms=500)
    try:
        store.open_writer(core_database_settings(foreign), wait_for_dead_holder=True)
        with pytest.raises(ValueError, match="SAFETY_STORE_BINDING_DIFFERS"):
            SafetyRuntime.provision_fresh(settings, store, directory)
        assert list(directory.iterdir()) == []
        assert store.core_writer.clock is original.clock
    finally:
        store.close()
'''
test.write_text(test_text + addition, encoding='utf-8')
old_functions = [ast.dump(item) for item in ast.parse(test_text).body if isinstance(item, ast.FunctionDef)]
new_functions = [ast.dump(item) for item in ast.parse(test.read_text(encoding='utf-8')).body if isinstance(item, ast.FunctionDef)]
assert new_functions[:len(old_functions)] == old_functions
proof = {'ready_sha256': sha(packet / 'SOURCE_READY.json'), 'all_readonly_inputs_match': True, 'all_original_test_functions_AST_held': True, 'root_companion': 'Reject different bootstrap data-path Store before any owned file; actual same Clock/budget foreign writer negative added', 'changed_source_test_lines': sum(len((work / name).read_text(encoding='utf-8').splitlines()) for name in ready['files']), 'SIZE': 'HELD: exceeds CORE400 after required foreign-store guard and meaningful negative; do not cut assertions/minify/waive; genuine goal carving before merge', 'native_acceptance': False, 'actual_app_binding': False}
(packet / 'ROOT-ADOPTION-AND-FOREIGN-STORE-GUARD.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps(proof))
