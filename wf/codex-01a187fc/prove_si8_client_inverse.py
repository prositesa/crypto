from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/si8-root-pair-client'
BASE = '2ab432a65a23dc9fb0f77b55489b8b9e5380c4c8'
report = {}
for path in ('deploy/router/safebox_state.py', 'deploy/router/supervisor_image.py'):
    old_raw = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'show', BASE + ':' + path], cwd=R)
    new_raw = (W / path).read_bytes()
    old, new = ast.parse(old_raw.decode('utf-8')), ast.parse(new_raw.decode('utf-8'))
    kinds = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    previous = {n.name: n for n in old.body if isinstance(n, kinds)}
    current = {n.name: n for n in new.body if isinstance(n, kinds)}
    changed = [name for name in previous if name in current and ast.dump(previous[name], include_attributes=False) != ast.dump(current[name], include_attributes=False)]
    removed = sorted(set(previous) - set(current))
    assert not removed
    if path.endswith('safebox_state.py'):
        assert changed == [], changed
    else:
        assert changed == ['_wrapper'], changed
        wrapper = copy.deepcopy(current['_wrapper'])
        assert isinstance(wrapper, ast.FunctionDef)
        first = wrapper.body[1]
        assert isinstance(first, ast.If)
        added = first.body.pop(0)
        assert isinstance(added, ast.If) and isinstance(added.body[0], ast.Return)
        assert ast.dump(wrapper, include_attributes=False) == ast.dump(previous['_wrapper'], include_attributes=False)
    report[path] = {'old_sha256': hashlib.sha256(old_raw).hexdigest(), 'current_sha256': hashlib.sha256(new_raw).hexdigest(), 'old_nodes': len(previous), 'old_changed': changed, 'removed': removed, 'new_nodes': sorted(set(current) - set(previous)), 'inverse_old_bodies_exact': True}
kernel = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'show', BASE + ':deploy/router/supervisor.py'], cwd=R)
assert hashlib.sha256(kernel).hexdigest() == '8aa667ea63997e556461d40c191d53646afc5cff0b50d46108b363f0d3a4db53'
report['kernel'] = {'unchanged': kernel == (W / 'deploy/router/supervisor.py').read_bytes(), 'sha256': hashlib.sha256(kernel).hexdigest()}
assert report['kernel']['unchanged']
report['status'] = 'SOURCE_WIP_ORIGINAL_BODIES_HELD_NO_RUNTIME_ACCEPTANCE'
report['retained_preparation_failures'] = ['Initial owned2 Ruff ten style/shape findings, fixed without changing old bodies; mypy2 GREEN.', 'One inline shell AST proof had SyntaxError from quote encoding and did not inspect source; this file-based checked proof replaces it. No source/result readiness inferred from that failed proof.']
target = R / '.cache/claude-85437152/si8/ROOT_PAIR_CLIENT_CURRENT_INVERSE.json'
target.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8', newline='\n')
print(json.dumps(report, indent=2))
