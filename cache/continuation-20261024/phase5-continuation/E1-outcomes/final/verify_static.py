"""The same owned six-file static cohort after its last Ruff-only correction."""
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT/'.claude/worktrees/codex-p5-e1-vocabulary'
HERE = ROOT/'.cache/continuation-20261024/phase5-continuation/E1-outcomes/final'
receipt = json.loads((HERE/'source-ready.json').read_text(encoding='utf-8'))
files = list(receipt['paths'])

def sha(data):
    return hashlib.sha256(data).hexdigest()

def pincheck():
    return all(sha((WT/name).read_bytes()) == pin for name, pin in receipt['paths'].items())

assert pincheck()
commands = [
    ('ruff-format', [str(ROOT/'.venv/Scripts/ruff.exe'), 'format', '--check', *files]),
    ('ruff-check', [str(ROOT/'.venv/Scripts/ruff.exe'), 'check', *files]),
    ('mypy-strict', [str(ROOT/'.venv/Scripts/mypy.exe'), '--strict', '--cache-dir',
                     str(HERE.parent/'mypy-cache'), *files]),
]
results = []
for label, command in commands:
    result = subprocess.run(command, cwd=WT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    log = HERE/(label+'.log')
    log.write_bytes(result.stdout)
    results.append({'label': label, 'argv': command, 'exit_code': result.returncode,
                    'stdout': str(log), 'stdout_sha256': sha(result.stdout)})
    print(label, result.returncode, result.stdout.decode('utf-8', errors='replace').strip())
    if result.returncode:
        break
assert pincheck()
patch = []
for name in files:
    before = HERE.parent/'before'/name
    a = before.read_text(encoding='utf-8').splitlines(keepends=True) if before.exists() else []
    b = (WT/name).read_text(encoding='utf-8').splitlines(keepends=True)
    patch.extend(difflib.unified_diff(a,b,fromfile='a/'+name,tofile='b/'+name))
(HERE/'source-and-tests.patch').write_text(''.join(patch),encoding='utf-8')
evidence = {
    'status': 'STATIC_SIX_GREEN_NATIVE_ZERO' if len(results)==3 and all(r['exit_code']==0 for r in results) else 'STATIC_RED',
    'source_receipt': {'path':str(HERE/'source-ready.json'),'sha256':sha((HERE/'source-ready.json').read_bytes())},
    'results': results,
    'source_pins': receipt['paths'], 'source_unchanged':True,
    'patch': {'path':str(HERE/'source-and-tests.patch'),'sha256':sha((HERE/'source-and-tests.patch').read_bytes())},
    'new_pytest_or_native_executions':0,
    'prior_static_failures_preserved_in_session': ['initialRuff6diagnostics','initialmypy12','finalpropertyFBTst.just(False)'],
    'no_gate_or_formal_E1_acceptance': True,
}
(HERE/'static-verification.json').write_text(json.dumps(evidence,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(HERE/'static-verification.json'),'sha256':sha((HERE/'static-verification.json').read_bytes())}))
raise SystemExit(0 if evidence['status']=='STATIC_SIX_GREEN_NATIVE_ZERO' else 1)
