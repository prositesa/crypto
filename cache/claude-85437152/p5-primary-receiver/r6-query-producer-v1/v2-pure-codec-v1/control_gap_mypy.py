"""Freeze current Root context and analyze ONLY original V2 source plus TEST delta."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys

E = Path(__file__).parent
C = E / 'control-gap-repair-v1'
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1')
label = sys.argv[1]
context = C / (label + '_context')
assert not context.exists()
originals = [W / 'pyproject.toml', *(W / 'src').rglob('*.py'), *(W / 'tests').rglob('*.py'), *(W / 'scripts').rglob('*.py'), *(W / 'src').rglob('py.typed')]
pins = {}
for path in originals:
    name = path.relative_to(W).as_posix()
    raw = path.read_bytes()
    pins[name] = hashlib.sha256(raw).hexdigest()
    target = context / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
source = 'src/trader/store/repos/paper_risk.py'
test = 'tests/unit/store/test_paper_primary_effect_completion_v2.py'
assert pins[source] == '91b68cb3aad9fe0c32720aaccbdb942b5964d90584cba81cd4e292f92c57c1de'
raw = (C / 'candidate' / test).read_bytes()
(context / test).write_bytes(raw)
candidate_pins = {source: pins[source], test: hashlib.sha256(raw).hexdigest()}
argv = ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe', '-I', '-B', '-m', 'mypy', '--cache-dir', str(E / 'mypy-cache'), source, test]
(C / (label + '_START.json')).write_text(json.dumps({'argv': argv, 'cwd': str(context), 'original_context_pins': pins, 'effective_pins': candidate_pins, 'runtime': 'UNRUN-PENDING-LINUX'}, indent=2) + '\n', encoding='utf-8')
result = subprocess.run(argv, cwd=context, capture_output=True, check=False)
(C / (label + '.stdout.log')).write_bytes(result.stdout)
(C / (label + '.stderr.log')).write_bytes(result.stderr)
after = {source: hashlib.sha256((W / source).read_bytes()).hexdigest(), test: hashlib.sha256((C / 'candidate' / test).read_bytes()).hexdigest()}
context_after = {name: hashlib.sha256((context / name).read_bytes()).hexdigest() for name in (source, test)}
receipt = {'exit': result.returncode, 'before': candidate_pins, 'after': after, 'context_after': context_after, 'identity_qualified': candidate_pins == after == context_after, 'context_files': len(pins), 'runtime': 'UNRUN-PENDING-LINUX', 'physical_changes_by_agent': False}
(C / (label + '_RESULT.json')).write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(result.stdout.decode('utf-8'))
print(result.stderr.decode('utf-8'))
print(json.dumps(receipt))
raise SystemExit(result.returncode or int(not receipt['identity_qualified']))
