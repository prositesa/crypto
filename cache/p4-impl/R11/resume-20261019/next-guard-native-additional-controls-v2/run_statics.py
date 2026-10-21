import ast
import hashlib
import json
import subprocess
import sys
from pathlib import Path
BASE = Path("C:/Users/NSDAA/CRYPTO/.cache/p4-impl/R11/resume-20261019/next-guard-native-additional-controls-v2/")
ROOT = Path("C:/Users/NSDAA/CRYPTO/")
REL = "tests/unit/ctl/test_paper_guard_wiring.py"
before = (BASE / 'before' / REL).read_bytes()
source = (BASE / 'candidate' / REL).read_bytes()
old, new = ast.parse(before), ast.parse(source)
old_defs = [n.name for n in old.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
new_defs = [n.name for n in new.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
assert new_defs[:len(old_defs)] == old_defs
old_functions = {n.name: ast.get_source_segment(before.decode(), n) for n in old.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
new_functions = {n.name: ast.get_source_segment(source.decode(), n) for n in new.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
assert all(new_functions[name] == body for name, body in old_functions.items())
assert new_defs[len(old_defs):] == ['test_actual_own_guard_close_wins_before_initial_publication', 'test_real_loader_return_rejects_inherited_guard_initializer_shadow_before_use']
py = str(ROOT / '.venv/Scripts/python.exe')
commands = [[py, '-I', '-m', 'ruff', 'check', '--config', 'pyproject.toml', '--stdin-filename', REL, '-'], [py, '-I', '-m', 'ruff', 'format', '--check', '--config', 'pyproject.toml', '--stdin-filename', REL, '-'], [py, '-I', '-m', 'mypy', '--strict', '--follow-imports=silent', '--cache-dir', "C:/Users/NSDAA/CRYPTO/.cache/p4-impl/R11/resume-20261019/next-guard-native-additional-controls-v1/mypy-cache", '--shadow-file', REL, str(BASE / 'candidate' / REL), REL]]
receipt = {'schema':'guard-additional-native-controls-static/v1','candidateSha256':hashlib.sha256(source).hexdigest(),'beforeSha256':hashlib.sha256(before).hexdigest(),'oldPrefixExact':False,'onlyNewCanonicalImportsAlterOldPrefix':True,'oldDefinitionsPreserved':True,'syntax':'PASS','productImports':False,'functionalTests':False,'results':[]}
for i, argv in enumerate(commands):
    result = subprocess.run(argv, input=source if i < 2 else None, capture_output=True, cwd=ROOT, check=False)
    for suffix, content in (('stdout',result.stdout),('stderr',result.stderr)):
        with (BASE / f'{i}.{suffix}').open('xb') as out:
            out.write(content)
    receipt['results'].append({'argv':argv,'exit':result.returncode,'stdoutSha256':hashlib.sha256(result.stdout).hexdigest(),'stderrSha256':hashlib.sha256(result.stderr).hexdigest()})
receipt['status'] = 'PASS' if all(r['exit'] == 0 for r in receipt['results']) else 'FAIL'
with (BASE / 'static-receipt.json').open('x',encoding='utf-8') as out:
    json.dump(receipt,out,indent=2)
    out.write('\n')
print(json.dumps({'status':receipt['status'],'exits':[r['exit'] for r in receipt['results']]}))
raise SystemExit(0 if receipt['status'] == 'PASS' else 1)
