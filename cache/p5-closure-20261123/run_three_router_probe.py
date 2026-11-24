"""Run one owned member of the simultaneously launched native capacity measurement."""
import importlib.util
import json
from pathlib import Path
import sys

canon = Path('C:/Users/NSDAA/CRYPTO')
area = canon / '.cache/integration/router-three-container-20261124'
plan = json.loads((area / 'plan.json').read_bytes())
job = next(item for item in plan['jobs'] if item['phase'] == int(sys.argv[1]))
spec = importlib.util.spec_from_file_location('qualify', canon / '_wf/claude-85437152/qualify.py')
assert spec and spec.loader
qualify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qualify)
frozen, output = Path(job['frozen']), Path(job['output'])
assert qualify.receipt.unchanged(job['before'], qualify.receipt.ident(frozen))
gate_spec = importlib.util.spec_from_file_location('probe_linux_gate', frozen / 'scripts/linux_gate.py')
assert gate_spec and gate_spec.loader
gate = importlib.util.module_from_spec(gate_spec)
sys.modules[gate_spec.name] = gate
gate_spec.loader.exec_module(gate)
gate.validate_router_pytest_args(plan['selectors'])
qualify.receipt.write_json(output / 'plan.json', {'head': plan['head'], 'job': job,
    'router_reason': plan['router_reason'], 'grade': 'DIAGNOSTIC_NOT_QUALIFYING'})
print('LAUNCH', job['label'], job['target'], plan['head'], flush=True)
code, record = qualify.receipt.run_receipted(frozen, job['label'], [
    'router-pytest', '--leg', 'B', '--target', job['target'], '--label', job['label'], '--',
    *plan['selectors']], diagnostic=True, expected=job['before'])
assert record['state'] == 'TERMINAL' and record['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
summary_path = frozen / '.cache/linux-gate' / job['label'] / 'run-0001/summary.json'
if not summary_path.exists():
    qualify.receipt.write_json(output / 'terminal.json', {'status': 'REFUSED_BEFORE_RUN_SUMMARY',
        'exit': code, 'head': plan['head'], 'identity': record['identity'],
        'grade': 'DIAGNOSTIC_NOT_QUALIFYING'})
    archive, digest = qualify.archive_logs(output, frozen, job['label'])
    qualify.cleanup(frozen, frozen.parent, area, job['before'])
    qualify.receipt.write_json(output / 'result.json', {'status': 'REFUSED_BEFORE_RUN_SUMMARY',
        'exit': code, 'head': plan['head'], 'archive': str(archive), 'archive_sha256': digest,
        'worktree_removed': True, 'grade': 'DIAGNOSTIC_NOT_QUALIFYING'})
    raise SystemExit(code)
summary = json.loads(summary_path.read_bytes())
assert summary.get('complete') is True and summary.get('router', {}).get('removed') is True
qualify.receipt.write_json(output / 'summary.json', summary)
qualify.receipt.write_json(output / 'terminal.json', {'exit': code, 'head': plan['head'],
    'identity': record['identity'], 'grade': 'DIAGNOSTIC_NOT_QUALIFYING'})
archive, digest = qualify.archive_logs(output, frozen, job['label'])
qualify.cleanup(frozen, frozen.parent, area, job['before'])
result = {'phase': job['phase'], 'target': job['target'], 'label': job['label'], 'head': plan['head'],
    'exit': code, 'archive': str(archive), 'archive_sha256': digest, 'worktree_removed': True,
    'native_removed': True, 'grade': 'DIAGNOSTIC_NOT_QUALIFYING'}
qualify.receipt.write_json(output / 'result.json', result)
print(json.dumps(result), flush=True)
raise SystemExit(code)
