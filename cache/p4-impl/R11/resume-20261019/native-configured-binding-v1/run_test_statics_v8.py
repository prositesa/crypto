from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
OUT = HERE / 'test-statics-v8'
assert not OUT.exists()
OUT.mkdir()
SOURCE = ('src/trader/risk/paper_config.py', 'src/trader/risk/memory_store.py', 'src/trader/admin/ctl/virtual_account.py')
NAMES = ('tests/unit/ctl/test_paper_fee_wiring.py', 'tests/unit/ctl/test_native_risk_policy_binding.py', 'tests/unit/ctl/test_stage_a_wiring.py')
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
before = {n: sha(ROOT / n) for n in (*SOURCE, NAMES[0])}
checks = []
for index, name in enumerate(NAMES):
    candidate = HERE / 'test-candidates-v8' / name
    for label, args in (('imports', ['check', '--fix', '--select', 'I001']), ('assert-format', ['check', '--fix', '--select', 'PT018']), ('format', ['format']), ('check', ['check', '--no-cache', '--output-format', 'json']), ('format-check', ['format', '--check'])):
        command = [str(ROOT / '.venv/Scripts/ruff.exe'), *args, '--config', str(ROOT / 'pyproject.toml'), '--stdin-filename', str(ROOT / name), '-']
        done = subprocess.run(command, input=candidate.read_bytes(), cwd=ROOT, capture_output=True)
        (OUT / f'{index}-{label}.stdout').write_bytes(done.stdout)
        (OUT / f'{index}-{label}.stderr').write_bytes(done.stderr)
        if label in {'imports', 'assert-format', 'format'}:
            assert done.returncode == 0 and done.stdout
            candidate.write_bytes(done.stdout)
        checks.append({'file': name, 'step': label, 'exit': done.returncode, 'diagnostics': json.loads(done.stdout) if label == 'check' else None})
    ast.parse(candidate.read_bytes())
command = [str(ROOT / '.venv/Scripts/python.exe'), '-I', '-B', '-m', 'mypy', '--strict', '--follow-imports=silent', '--cache-dir', str(OUT / 'mypy-cache')]
for name in SOURCE:
    command.extend(['--shadow-file', str(ROOT / name), str(HERE / 'candidates-v3' / name)])
command.extend(['--shadow-file', str(ROOT / NAMES[0]), str(HERE / 'test-candidates-v8' / NAMES[0])])
command.extend(['--shadow-file', str(ROOT / NAMES[2]), str(HERE / 'test-candidates-v8' / NAMES[2])])
command.extend([str(ROOT / NAMES[0]), str(HERE / 'test-candidates-v8' / NAMES[1]), str(ROOT / NAMES[2])])
done = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=300)
(OUT / 'mypy.stdout').write_bytes(done.stdout)
(OUT / 'mypy.stderr').write_bytes(done.stderr)
checks.append({'step': 'strict-mypy-three-tests', 'exit': done.returncode, 'command': command, 'stdout': done.stdout.decode(), 'stderr': done.stderr.decode()})
assert before == {n: sha(ROOT / n) for n in before}
receipt = OUT / 'receipt.json'
receipt.write_text(json.dumps({'schema': 'configured-native-binding-sourcev2-testv8-cache-statics', 'checks': checks, 'source_pins': {n: sha(HERE / 'candidates-v3' / n) for n in SOURCE}, 'test_pins': {n: sha(HERE / 'test-candidates-v8' / n) for n in NAMES}, 'actual4_unchanged': True, 'runtime_imports_or_tests': False, 'all_pass': all(r['exit'] == 0 for r in checks)}, indent=2) + '\n')
print(json.dumps({'receipt': str(receipt), 'sha256': sha(receipt), 'checks': checks, 'runtime_imports_or_tests': False}))





