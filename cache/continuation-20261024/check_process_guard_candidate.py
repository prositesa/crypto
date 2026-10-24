from pathlib import Path
import ast
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
base = root/'.cache/continuation-20261024/linux-runtime-reconciliation/process-guard-candidate'
out = base/'proof/static-1'
assert not out.exists()
out.mkdir(parents=True)
python = root/'.venv/Scripts/python.exe'
assert python.is_file()
names = ['src/trader/admin/vault/process_guard.py', 'tests/unit/vault/test_process_guard.py']
checks = []
for name in names:
    p = base/'source'/name
    raw = p.read_bytes()
    ast.parse(raw.decode('utf-8'))
    for kind, args in [('ruff', ['check']), ('format', ['format', '--check'])]:
        command = [str(python), '-I', '-m', 'ruff', *args, '--stdin-filename', name, '-']
        r = subprocess.run(command, input=raw, cwd=tree, capture_output=True)
        label = name.replace('/', '_')+'.'+kind
        (out/(label+'.stdout')).write_bytes(r.stdout)
        (out/(label+'.stderr')).write_bytes(r.stderr)
        checks.append({'path': name, 'check': kind, 'exit': r.returncode})
        if r.returncode:
            print(name, kind, r.stdout.decode('utf-8'), r.stderr.decode('utf-8'), flush=True)
result = {'files': {n: hashlib.sha256((base/'source'/n).read_bytes()).hexdigest() for n in names}, 'checks': checks, 'native_or_product_imports': 0}
(out/'receipt.json').write_text(json.dumps(result, indent=2), encoding='utf-8', newline='\n')
print(json.dumps(result), flush=True)
