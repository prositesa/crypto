"""Current frozen context, Mypy only; no product imports/tests/runtime."""
from pathlib import Path
import hashlib
import json
import subprocess

E = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1')
context = E / 'CYCLE_MYPY1_context'
assert not context.exists()
files = [W / 'pyproject.toml', *(W / 'src').rglob('*.py'), *(W / 'tests').rglob('*.py'), *(W / 'scripts').rglob('*.py'), *(W / 'src').rglob('py.typed')]
pins = {}
for path in files:
    name = path.relative_to(W).as_posix()
    raw = path.read_bytes()
    pins[name] = hashlib.sha256(raw).hexdigest()
    target = context / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
source = 'src/trader/store/repos/paper.py'
consumer = 'src/trader/sys/service/paper_financial_source.py'
assert pins[source] == 'f8ef49fc1425a061750d0dcbf32a3f8cf5ec25115c5f02040ad8ee45a2be5965'
raw = (E / 'candidate' / source).read_bytes()
(context / source).write_bytes(raw)
effective = {source: hashlib.sha256(raw).hexdigest(), consumer: pins[consumer]}
argv = ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe', '-I', '-B', '-m', 'mypy', '--cache-dir', str(E / 'mypy-cache'), source, consumer]
(E / 'CYCLE_MYPY1_START.json').write_text(json.dumps({'argv': argv, 'cwd': str(context), 'original_context_pins': pins, 'effective_pins': effective, 'runtime': 'NO_PRODUCT_IMPORT_OR_EXECUTION'}, indent=2) + '\n', encoding='utf-8')
result = subprocess.run(argv, cwd=context, capture_output=True, check=False)
(E / 'CYCLE_MYPY1.stdout.log').write_bytes(result.stdout)
(E / 'CYCLE_MYPY1.stderr.log').write_bytes(result.stderr)
after = {source: hashlib.sha256((E / 'candidate' / source).read_bytes()).hexdigest(), consumer: hashlib.sha256((W / consumer).read_bytes()).hexdigest()}
snapshot_after = {name: hashlib.sha256((context / name).read_bytes()).hexdigest() for name in effective}
receipt = {'exit': result.returncode, 'before': effective, 'after': after, 'snapshot_after': snapshot_after, 'identity_qualified': effective == after == snapshot_after, 'context_files': len(pins), 'physical_source_unchanged': hashlib.sha256((W / source).read_bytes()).hexdigest() == pins[source], 'runtime': 'NO_TEST_OR_PRODUCT_EXECUTION_ACTUAL_ARCHITECTURE_RERUN_PENDING_ROOT'}
(E / 'CYCLE_MYPY1_RESULT.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(result.stdout.decode('utf-8'))
print(result.stderr.decode('utf-8'))
print(json.dumps(receipt))
raise SystemExit(result.returncode or int(not receipt['identity_qualified']) or int(not receipt['physical_source_unchanged']))
