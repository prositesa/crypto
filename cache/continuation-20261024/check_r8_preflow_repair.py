from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import ast
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-phase4-integration'
out = root / '.cache/continuation-20261024/gate-closure-A70/r8'
out.mkdir(parents=True, exist_ok=True)
paths = ['src/trader_domain/risk_state.py', 'src/trader/risk/settlement.py', 'tests/unit/risk/test_kr12_composition.py']

def sha(data):
    return hashlib.sha256(data).hexdigest()

before, current = {}, {}
for rel in paths:
    old = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'show', 'b6997d368c65e633d2da2dea076e3f763c9d55d5:'+rel], cwd=tree)
    original = out/'before'/rel
    original.parent.mkdir(parents=True, exist_ok=True)
    if original.exists():
        assert original.read_bytes() == old
    else:
        original.write_bytes(old)
    before[rel] = sha(old)
    current[rel] = sha((tree/rel).read_bytes())

def definitions(raw):
    return {node.name: ast.dump(node, include_attributes=False) for node in ast.parse(raw).body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}

checks = {}
for rel in [paths[0], paths[2]]:
    old = definitions((out/'before'/rel).read_bytes())
    new = definitions((tree/rel).read_bytes())
    assert all(new[name] == value for name, value in old.items())
    checks[rel] = {'all_original_definition_ASTs_exact': len(old), 'added': sorted(set(new)-set(old))}
assert checks[paths[0]]['added'] == ['mark_pre_flow_equity']
assert checks[paths[2]]['added'] == ['test_r8_pre_flow_mark_preserves_working_limits_and_every_non_ledger_field']
commands = {
    'ruff': [str(root/'.venv/Scripts/ruff.exe'), 'check', *paths],
    'format': [str(root/'.venv/Scripts/ruff.exe'), 'format', '--check', *paths],
    'mypy': [str(root/'.venv/Scripts/python.exe'), '-m', 'mypy', '--strict', '--cache-dir', str(out/'mypy-cache'), *paths],
}

def run(item):
    name, command = item
    result = subprocess.run(command, cwd=tree, capture_output=True, text=True, encoding='utf-8', errors='replace')
    raw = (result.stdout+result.stderr).encode('utf-8')
    log = out/(name+'.log')
    assert not log.exists()
    log.write_bytes(raw)
    return name, {'command': command, 'exit': result.returncode, 'log_sha256': sha(raw), 'tail': raw.decode('utf-8')[-1200:]}

with ThreadPoolExecutor(max_workers=3) as pool:
    results = dict(pool.map(run, commands.items()))
assert all(sha((tree/path).read_bytes()) == current[path] for path in paths)
receipt = {'before':before, 'source_pins':current, 'AST_scope':checks, 'tools':results, 'native_tests':0, 'working_writer_allowlist_changes':0}
(out/'static-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
print(json.dumps(receipt),flush=True)
raise SystemExit(0 if all(value['exit']==0 for value in results.values()) else 1)
