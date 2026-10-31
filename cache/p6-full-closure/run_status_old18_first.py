from pathlib import Path
import hashlib
import json
import subprocess
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
BASE = ROOT / '.cache/p6-full-closure/r12-codex-completion-preflight-20261031/status-contract-v1/core-transport-preflight-v1/runtime-source-v1/affected-old-inputs-v1'
EXPORT = ROOT / '.cache/p6-coreold1'
TOOL = ROOT / '.cache/p6-full-closure/frozen_native.py'
LABEL = 'P6-R12-OLD18-REGRESSION26-4f24'
SELECTORS = BASE / 'author-ready-v2/selectors.json'
assert hashlib.sha256(SELECTORS.read_bytes()).hexdigest() == 'b23c8cdfc9604060afdc0ff1eb36fe77f21b0de534bb823a4c40de769a6eb7ad'
selectors = json.loads(SELECTORS.read_text(encoding='utf-8'))['functions']
assert len(selectors) == len(set(selectors)) == 18
assert all(isinstance(value, str) and '::test_' in value and '[' not in value for value in selectors)
subprocess.run([sys.executable, '-I', '-B', str(TOOL), 'freeze', str(WORK), str(EXPORT)], cwd=ROOT, check=True)
manifest = json.loads((EXPORT / 'manifest.json').read_text(encoding='utf-8'))
assert manifest['head'] == '4f24ef2218914830da669f65460270d1326a52e3'
assert manifest['file_count'] == 2029
assert manifest['worktree_status_at_freeze'] == ''
completed = subprocess.run([sys.executable, '-I', '-B', str(TOOL), 'pytest', str(EXPORT), LABEL, 'B', *selectors], cwd=ROOT)
result_path = EXPORT / (LABEL + '-result.json')
result = json.loads(result_path.read_text(encoding='utf-8'))
report = result.get('summary', {}).get('steps', {}).get('pytest-B', {}).get('report', {})
qualified = completed.returncode == 0 and result['qualified'] is True and report.get('outcomes') == {'passed': 26}
verdict = {'state': 'BOUNDED_AFFECTED18_NATIVE26_PASS_ONLY' if qualified else 'RED_OR_UNQUALIFIED_AFFECTED18_NATIVE26',
           'qualified': qualified, 'native_exit': completed.returncode, 'expected_functions': 18, 'expected_cases': 26,
           'actual_outcomes': report.get('outcomes'), 'result_sha256': hashlib.sha256(result_path.read_bytes()).hexdigest(),
           'source_head': manifest['head'], 'zip_sha256': manifest['archive_sha256'], 'file_count': manifest['file_count'],
           'remaining': 'Same integrated review, full impacted transitive classification, SIZE actualsplit/manualflags/SI925/coupledproducers/nativeCore1001/target/P0/gates/phase/merge/release/deployOPEN.'}
path = BASE / 'ROOT-first-native26-verdict.json'
assert not path.exists()
path.write_text(json.dumps(verdict, indent=2) + '\n', encoding='utf-8')
print(json.dumps(verdict), flush=True)
raise SystemExit(0 if qualified else 1)
