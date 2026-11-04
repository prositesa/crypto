from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
out = root / '.cache/p6-full-closure/p5-financial-async-owner-20261104'
source = out / 'files/src/trader/sys/service/financial_owner.py'
text = source.read_text(encoding='utf-8')
text = text.replace('from trader.risk.durable_repository import native_method_matches\n', 'from trader.risk.durable_repository import (\n    DurableRiskRepository, NativeFinancialStore, native_method_matches,\n)\nfrom trader.store.repos.risk_publication import RiskPublicationRepository\n')
text = text.replace('        self._operations = (publication.fill, publication.outcome)\n', '        self._financial_store, self._native_store = financial._store, self._repository._store\n        self._operations = (publication.fill, publication.outcome)\n')
text = text.replace('            or self._financial.repository is not self._repository\n', '            or type(self._repository) is not DurableRiskRepository\n            or type(self._native_store) is not NativeFinancialStore\n            or type(self._financial_store) is not RiskPublicationRepository\n            or self._financial.repository is not self._repository\n            or self._financial._store is not self._financial_store\n            or self._repository._store is not self._native_store\n            or self._native_store._source is not self._financial_store\n')
source.write_bytes(text.encode('utf-8'))
test = out / 'files/tests/unit/service/test_financial_owner.py'
text = test.read_text(encoding='utf-8')
anchor = '\n\n@pytest.mark.parametrize("action", ["fill", "outcome"])\n'
helper = '''

def native_directory(tmp_path: Path) -> Path:
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    return directory
'''
assert text.count(anchor) == 1
text = text.replace(anchor, helper + anchor)
text = text.replace('native_fill_rig(tmp_path / "native")', 'native_fill_rig(native_directory(tmp_path))')
test.write_bytes(text.encode('utf-8'))
dependency = root / '.cache/p6-full-closure/p5-report-wait-key-20261104'
dependency_ready = json.loads((dependency / 'SOURCE_READY.json').read_text(encoding='utf-8'))
for name in ['src/trader/config/keys.py', 'src/trader/config/deferred.py']:
    original = dependency / 'files' / name
    assert hashlib.sha256(original.read_bytes()).hexdigest() == dependency_ready['files'][name]['sha256']
    target = out / 'dependency-files' / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(original.read_bytes())
(out / 'report-key-dependency.json').write_bytes((json.dumps({'head': dependency_ready['head'], 'SOURCE_READY_sha256': hashlib.sha256((dependency / 'SOURCE_READY.json').read_bytes()).hexdigest(), 'files': {name: dependency_ready['files'][name]['sha256'] for name in ['src/trader/config/keys.py', 'src/trader/config/deferred.py']}, 'status': 'Exact genuine unmerged registration source; static overlay only, native/gates not accepted', 'owned_by': 'ROOT config lease, not this agent'}, indent=2) + '\n').encode('utf-8'))
python = str(root / '.venv/Scripts/python.exe')
names = ['src/trader/sys/service/financial_owner.py', 'tests/unit/service/test_financial_owner.py']
results = []
for name in names:
    path = out / 'files' / name
    raw = path.read_bytes()
    command = [python, '-I', '-m', 'ruff', 'format', '--no-cache', '--config', str(root / 'pyproject.toml'), '--stdin-filename', name, '-']
    result = subprocess.run(command, input=raw, capture_output=True, check=True)
    assert ast.dump(ast.parse(raw.decode('utf-8'))) == ast.dump(ast.parse(result.stdout.decode('utf-8')))
    path.write_bytes(result.stdout)
    for mode in [('check',), ('format', '--check')]:
        command = [python, '-I', '-m', 'ruff', *mode, '--no-cache', '--config', str(root / 'pyproject.toml'), '--stdin-filename', name, '-']
        result = subprocess.run(command, input=path.read_bytes(), capture_output=True, check=False)
        results.append({'name': name, 'mode': mode, 'exit': result.returncode, 'stdout': result.stdout.decode('utf-8'), 'stderr': result.stderr.decode('utf-8')})
(out / 'ruff-first.json').write_bytes((json.dumps(results, indent=2) + '\n').encode('utf-8'))
print(json.dumps(results))
env = dict(os.environ)
env['MYPYPATH'] = ';'.join(str(path) for path in (out / 'files/src', out / 'files', out / 'dependency-files/src', root / 'src', root))
command = [python, '-I', '-B', '-m', 'mypy', '--strict', '--explicit-package-bases', '--config-file', str(root / 'pyproject.toml'), '--cache-dir', str(out / 'mypy-cache'), *(str(out / 'files' / name) for name in names)]
result = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True, encoding='utf-8', check=False)
(out / 'mypy-first.log').write_bytes((result.stdout + result.stderr).encode('utf-8'))
(out / 'mypy-first.json').write_bytes((json.dumps({'argv': command, 'MYPYPATH': env['MYPYPATH'], 'exit': result.returncode}, indent=2) + '\n').encode('utf-8'))
print(json.dumps({'mypy_exit': result.returncode, 'tail': (result.stdout + result.stderr)[-2700:]}))
