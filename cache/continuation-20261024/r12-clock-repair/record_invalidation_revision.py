"""Record native raw failure and supported fixture correction without importing project code."""
import hashlib
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
wt = root / '.claude/worktrees/codex-phase4-integration'
here = Path(__file__).resolve().parent
archive = root / '.cache/continuation-20261024/linux-archives/P4-R12-CLOCK-REPAIRED'
run = archive / 'P4-R12-CLOCK-GREEN'
log = (run / 'run.log').read_text(encoding='utf-8')
assert '1 failed, 3 passed in 18.42s' in log
assert 'unexpected PaperConfigurationUnavailable' in log
raw = json.loads((run / 'result.json').read_text(encoding='utf-8'))
assert raw['exit'] == 1 and raw['source_unchanged'] is True
paths = ['src/trader/admin/ctl/risk_wiring.py', 'tests/unit/ctl/test_risk_command.py', 'tests/unit/ctl/risk_support.py']
pins = {name: hashlib.sha256((wt / name).read_bytes()).hexdigest() for name in paths}
out = here / 'invalidation-revision'
out.mkdir(exist_ok=True)
for name in paths:
    target = out / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((wt / name).read_bytes())
receipt = {
    'status': 'SUPPORTED_NATIVE_INVALIDATION_FIXTURE_FROZEN_NATIVE_TWO_PENDING',
    'original_raw': {'archive_head': raw['head'], 'result': str(run / 'result.json'), 'log': str(run / 'run.log'), 'log_sha256': raw['log_sha256'], 'failed': 1, 'passed': 3, 'errors': 0, 'source_unchanged': True},
    'diagnosis': {
        'original_elapsed_clock_is_not_SystemClock': True,
        'native_registration': 'paper_config.py1449-1455 installs UNSUPPORTED_CLOCK for non-SystemClock',
        'runtime_factory': 'virtual_account.py2701-2705 allows unsupported test runtime without ACTIVE configuration',
        'preview_boundary': 'virtual_account.py2948-2959 requires actual ACTIVE configuration',
        'failure_contract': "PaperConfigurationUnavailable: the runtime has no active configured model",
        'source_inference_not_captured_exception_message': True,
        'no_product_clock_or_identity_policy_change': True,
        'no_actual_A70_expiry_cause_claim': True,
        'native_age_seconds_unchanged': 900,
    },
    'revision': {
        'clock': 'exact unmodified SystemClock',
        'unavailability': 'same native repository.clock_source().invalidate() after schedule response',
        'refresh': 'actual native clock_bundle.service.refresh_once and measured fake endpoint response',
        'other_facts': 'no fact timestamp rewriting or freshness relaxation',
        'selector': 'tests/unit/ctl/test_risk_command.py::test_r12_invalidated_clock_uses_a_fresh_native_probe_before_corrected_time',
        'cases': ['native-refresh', 'unavailable'],
        'native_status': 'PENDING',
        'source_pins': pins,
        'prior_successful_clockNone_and_PAPER_controls': 'reused without rerun; fixture branch unused by both',
    },
    'source_tests_network_executed_by_this_helper': 0,
}
(out / 'receipt.json').write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='ascii')
print(json.dumps({'receipt': str(out / 'receipt.json'), 'sha256': hashlib.sha256((out / 'receipt.json').read_bytes()).hexdigest(), 'pins': pins}))
