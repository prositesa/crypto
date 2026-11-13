"""Current-context Mypy only; no test/product module execution."""
from pathlib import Path
import hashlib
import json
import subprocess

E = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1')
context = E / 'REMEDY_MYPY1_context'
assert not context.exists()
paths = [W / 'pyproject.toml', *(W / 'src').rglob('*.py'), *(W / 'tests').rglob('*.py'), *(W / 'scripts').rglob('*.py'), *(W / 'src').rglob('py.typed')]
pins = {}
for p in paths:
    name = p.relative_to(W).as_posix()
    raw = p.read_bytes()
    pins[name] = hashlib.sha256(raw).hexdigest()
    target = context / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
name = 'tests/unit/store/test_paper_primary_effect_completion_v2.py'
risk = 'src/trader/store/repos/paper_risk.py'
assert pins[name] == '05d8fdc0f431e134a83b2924e311872f5f7f1130c376d744d92d03bd9f72fe9b'
assert pins[risk] == '91b68cb3aad9fe0c32720aaccbdb942b5964d90584cba81cd4e292f92c57c1de'
raw = (E / 'candidate' / name).read_bytes()
(context / name).write_bytes(raw)
effective = {risk: pins[risk], name: hashlib.sha256(raw).hexdigest()}
argv = ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe', '-I', '-B', '-m', 'mypy', '--cache-dir', str(E.parent / 'mypy-cache'), risk, name]
(E / 'REMEDY_MYPY1_START.json').write_text(json.dumps({'argv': argv, 'cwd': str(context), 'context_pins': pins, 'effective_pins': effective, 'root_claim': '0a6fd0cd30c1fabcb4ce7b1ac9c7160c0d97e9e4', 'runtime': 'NO_RUNTIME_RUN'}, indent=2) + '\n', encoding='utf-8')
result = subprocess.run(argv, cwd=context, capture_output=True, check=False)
(E / 'REMEDY_MYPY1.stdout.log').write_bytes(result.stdout)
(E / 'REMEDY_MYPY1.stderr.log').write_bytes(result.stderr)
after = {risk: hashlib.sha256((W / risk).read_bytes()).hexdigest(), name: hashlib.sha256((E / 'candidate' / name).read_bytes()).hexdigest()}
snapshot_after = {n: hashlib.sha256((context / n).read_bytes()).hexdigest() for n in effective}
receipt = {'exit': result.returncode, 'before': effective, 'after': after, 'snapshot_after': snapshot_after, 'identity_qualified': effective == after == snapshot_after, 'context_files': len(pins), 'runtime': 'NO_RUNTIME_RUN_ACTUAL_FAILED1_REMAINS_PENDING_ROOT', 'physical_changes': False}
(E / 'REMEDY_MYPY1_RESULT.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(result.stdout.decode('utf-8'))
print(result.stderr.decode('utf-8'))
print(json.dumps(receipt))
raise SystemExit(result.returncode or int(not receipt['identity_qualified']))
