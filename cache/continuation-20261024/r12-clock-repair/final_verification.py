"""Bounded native clock proof summary; preserve original RED and unrelated completed checks."""
import hashlib
import json
import re
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
archive = root / '.cache/continuation-20261024/linux-archives/P4-R12-FINAL'
manifest = json.loads((archive / 'manifest.json').read_bytes())
run = archive / 'P4-R12-INVALIDATED-CLOCK'
result = json.loads((run / 'result.json').read_bytes())
log = (run / 'run.log').read_text(encoding='utf-8')
gate = json.loads(re.search(r'^LINUX-GATE-RESULT (.*)$', log, re.M).group(1))
report = gate['steps']['pytest-B']['report']
assert result['exit'] == 0 and result['source_unchanged'] is True
assert report['outcomes'] == {'passed': 2} and not report['failures'] and not report['skips']
assert report['deselected'] == 0
names = ['src/trader/admin/ctl/risk_wiring.py', 'tests/unit/ctl/test_risk_command.py', 'tests/unit/ctl/risk_support.py', 'src/trader/adapters/binance/budget.py']
pins = {name: manifest['files'][name] for name in names}
assert pins['src/trader/admin/ctl/risk_wiring.py'] == '8cd551c7ea01444f8a28a413f37f68ca384dc64b56ad6cef7df06aeedcf2c80b'
assert pins['src/trader/adapters/binance/budget.py'] == 'fa6773b0d5305a6834f6ec080871bcb4fffac68e4983ccd4fc8f9c369478c864'
receipt = {
    'status': 'FOCUSED_NATIVE_INVALIDATED_CLOCK_TWO_GREEN',
    'head': manifest['head'], 'source_count': len(manifest['files']),
    'manifest_sha256': hashlib.sha256((archive / 'manifest.json').read_bytes()).hexdigest(),
    'source_zip_sha256': manifest['archive_sha256'],
    'source_pins': pins,
    'native_result': str(run / 'result.json'), 'native_log_sha256': result['log_sha256'],
    'native_report': report, 'all_1278_source_files_unchanged': True,
    'selector': 'tests/unit/ctl/test_risk_command.py::test_r12_invalidated_clock_uses_a_fresh_native_probe_before_corrected_time',
    'cases': ['native-refresh', 'unavailable'],
    'success_contract': 'same exact supported SystemClock/native repository.invalidate -> real native probe -> actual ACTIVE configuration/native engine/result',
    'failed_endpoint_contract': 'no corrected time, no verdict, existing CLI4 preserved',
    'no_other_facts_or_limits_rewritten': True,
    'scoped_static': str(here / 'lifetime-consumer-static/receipt.json'),
    'post_teardown_lifetime_source_proof': str(here / 'lifetime-consumer-proposal/post-teardown-proof.json'),
    'original_expiry_fixture_raw': 'P4-R12-CLOCK-BASELINE/P4-R12-CLOCK-RED:1FAIL+1PASS; P4-R12-CLOCK-REPAIRED/P4-R12-CLOCK-GREEN:3PASS+1FAIL; original non-SystemClock fixture cannot establish full preview acceptance',
    'preserved_checks_without_replay': ['native public boundary13 GREEN', 'required clockNone and normal PAPER positive controls in earlier focused4', 'budget author native16 separately established'],
    'actual_A70_cause': 'native corrected clock unavailable; reason it became unavailable not established',
    'actual_public_A70_exit4_and_unknown_weight': 'preserved; not replaced or retroactively qualified',
    'public_network_or_limits_execution_in_this_repair': 0,
    'phase4_complete': False,
}
out = here / 'final-verification.json'
assert not out.exists()
out.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='ascii')
print(json.dumps({'path': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest()}))
