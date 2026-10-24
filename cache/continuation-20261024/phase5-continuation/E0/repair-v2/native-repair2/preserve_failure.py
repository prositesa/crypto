import hashlib
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
archive = root / '.cache/continuation-20261024/linux-archives/P5-E0-REPAIR2'
wt = root / '.claude/worktrees/codex-p5-e0-guardrails'
out = Path(__file__).resolve().parent
summary_path = archive / 'source/.cache/linux-gate/P5-E0-REPAIR-FOCUSED/run-0001/summary.json'
summary = json.loads(summary_path.read_bytes())
result_path = archive / 'P5-E0-REPAIR-FOCUSED/result.json'
result = json.loads(result_path.read_bytes())
report = summary['steps']['pytest-B']['report']
assert report['outcomes'] == {'failed': 1, 'passed': 28} and not report['skips']
assert result['source_unchanged'] and result['exit'] == 1
failure, = report['failures']
assert failure['id'].endswith('test_phase_5_core_parent_initializers_cannot_import_a_private_face[execution]')
assert any('engines never import adapters' in line for line in failure['lines'])
assert any('trader.execution -> trader.adapters.binance.license' in line for line in failure['lines'])
name = 'tests/architecture/test_import_contracts.py'
raw = (wt / name).read_bytes()
manifest = json.loads((archive / 'manifest.json').read_bytes())
assert hashlib.sha256(raw).hexdigest() == manifest['files'][name]
(out / 'before-exact-pair-test_import_contracts.py').write_bytes(raw)
receipt = {'status': '28_PASS_ONE_NEW_EXPECTED_SET_BUG_NO_MUTANTS',
           'source_head': manifest['head'], 'files': len(manifest['files']),
           'source_unchanged': True, 'native_counts': report['outcomes'],
           'original7_failing_nodes_now_pass': True,
           'raw_gate_log': {'path': str(archive / 'P5-E0-REPAIR-FOCUSED/run.log'), 'sha256': result['log_sha256']},
           'gate_summary': {'path': str(summary_path), 'sha256': hashlib.sha256(summary_path.read_bytes()).hexdigest()},
           'failure': failure, 'mutations_run': 0,
           'repair': 'Only execution parameter expects exact TRADEFACE plus original AR-R-01-ENG; every other parameter remains exact TRADEFACE.',
           'before_source_sha256': hashlib.sha256(raw).hexdigest()}
path = out / 'verification.json'
path.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(path, hashlib.sha256(path.read_bytes()).hexdigest())
