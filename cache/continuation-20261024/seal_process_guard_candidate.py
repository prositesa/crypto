from pathlib import Path
import ast
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
base = root/'.cache/continuation-20261024/linux-runtime-reconciliation/process-guard-candidate'
out = base/'proof/static-2'
assert not out.exists()
out.mkdir()
python = root/'.venv/Scripts/python.exe'
name = 'tests/unit/vault/test_process_guard.py'
p = base/'source'/name
raw = p.read_bytes()
(out/'test.before-format.py').write_bytes(raw)
r = subprocess.run([str(python), '-I', '-m', 'ruff', 'format', '--stdin-filename', name, '-'], input=raw, cwd=tree, capture_output=True)
assert r.returncode == 0, r.stderr
assert ast.dump(ast.parse(raw), include_attributes=False) == ast.dump(ast.parse(r.stdout), include_attributes=False)
p.write_bytes(r.stdout)
checks = []
for kind, args in [('ruff', ['check']), ('format', ['format', '--check'])]:
    r = subprocess.run([str(python), '-I', '-m', 'ruff', *args, '--stdin-filename', name, '-'], input=p.read_bytes(), cwd=tree, capture_output=True)
    (out/(kind+'.stdout')).write_bytes(r.stdout)
    (out/(kind+'.stderr')).write_bytes(r.stderr)
    assert r.returncode == 0, r.stdout+r.stderr
    checks.append({'path': name, 'check': kind, 'exit': r.returncode})
production = base/'source/src/trader/admin/vault/process_guard.py'
assert hashlib.sha256(production.read_bytes()).hexdigest() == 'd0fb9498e96f6ef498b02ce1cc878649c9cbca244188017fc566dee22ee256e7'
ast.parse(production.read_text(encoding='utf-8'))
receipt = {'status': 'FROZEN_ROOT_GUARD_TWO_SOURCE_ONLY_PEER_AND_ACTUAL_NATIVE_PENDING', 'source': str(base/'source'), 'files': {n: hashlib.sha256((base/'source'/n).read_bytes()).hexdigest() for n in ['src/trader/admin/vault/process_guard.py', name]}, 'style': {'new_test_checks': checks, 'production_two_checks_retained': 'proof/static-1/receipt.json, production source d0fb9498 unchanged'}, 'initial_test_style_RED_retained': True, 'test_ast_exact_across_format': True, 'meaningful_native_cases_planned': 11, 'mypy_native_imports_tests_Git': 0, 'implementation': 'native umask077 verified, RLIMIT_CORE(0,0) verified, Linux PR_SET_DUMPABLE0/GET verified, fixed refusal with no foreign context; all native settings only in child tests', 'API': 'guard_process()->None; ProcessGuardError on refusal; protected roots before secret/backend intake, public paths remain Vault-cold'}
(base/'proof/source-ready.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8', newline='\n')
print(json.dumps({'source_ready_sha256': hashlib.sha256((base/'proof/source-ready.json').read_bytes()).hexdigest(), **receipt}), flush=True)
