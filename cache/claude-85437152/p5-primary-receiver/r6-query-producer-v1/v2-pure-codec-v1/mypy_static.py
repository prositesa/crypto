"""Freeze an isolated static source context; run Mypy only, never product imports."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys

E = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1')
label = sys.argv[1]
context = E / (label + '_context')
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
assert pins['src/trader/store/repos/paper_risk.py'] == '22f20d3fe3ef1d53516f4386e451bdcd3c5ba9e2adc8b4563a5c50a761da477f'
paths = ['src/trader/store/repos/paper_risk.py', 'tests/unit/store/test_paper_primary_effect_completion_v2.py']
candidate_pins = {}
for name in paths:
    raw = (E / 'candidate' / name).read_bytes()
    candidate_pins[name] = hashlib.sha256(raw).hexdigest()
    target = context / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
argv = ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe', '-I', '-B', '-m', 'mypy', '--cache-dir', str(E / 'mypy-cache'), *paths]
(E / (label + '_START.json')).write_text(json.dumps({'argv': argv, 'cwd': str(context), 'original_context_pins': pins, 'candidate_pins': candidate_pins, 'runtime': 'UNRUN-PENDING-LINUX'}, indent=2) + '\n', encoding='utf-8')
result = subprocess.run(argv, cwd=context, capture_output=True, check=False)
(E / (label + '.stdout.log')).write_bytes(result.stdout)
(E / (label + '.stderr.log')).write_bytes(result.stderr)
after = {name: hashlib.sha256((E / 'candidate' / name).read_bytes()).hexdigest() for name in paths}
context_after = {name: hashlib.sha256((context / name).read_bytes()).hexdigest() for name in paths}
receipt = {'exit': result.returncode, 'candidate_before': candidate_pins, 'candidate_after': after, 'context_after': context_after, 'identity_qualified': candidate_pins == after == context_after, 'context_files': len(pins), 'runtime': 'UNRUN-PENDING-LINUX'}
(E / (label + '_RESULT.json')).write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(result.stdout.decode('utf-8'))
print(result.stderr.decode('utf-8'))
print(json.dumps(receipt))
raise SystemExit(result.returncode or int(not receipt['identity_qualified']))
