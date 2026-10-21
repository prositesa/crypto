from pathlib import Path
import hashlib
import json

HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
source = (HERE / 'run_focused211_linux_v14.py').read_text()
source = source.replace('candidate-bundle-v14-pinned.json', 'candidate-bundle-v17-pinned.json').replace('ec981488d6bb7ff50ea5fdb3fc718f8c5334a64ea8d1358793600cb2c82c3300', 'f59573c704d0dac867328f6831a02fc950fdb45276519e1c7d1f7b2e0d6205b8').replace('candidates-v14', 'candidates-v17').replace('focused211', 'repaired159').replace('FOCUSED211', 'REPAIRED159').replace("'expected_cases': 211", "'expected_cases': 159")
tests = [
    'tests/unit/ctl/test_native_guard_policy_binding.py::test_a_new_verified_positive_cannot_reuse_the_old_financial_anchor',
    'tests/unit/ctl/test_native_guard_policy_binding.py::test_real_control_sibling_keeps_original_guard_financial_positive',
    'tests/unit/ctl/test_native_guard_policy_binding.py::test_original_rejected_audit_stays_source_free_after_guard_close',
    'tests/unit/ctl/test_native_risk_policy_binding.py',
    'tests/unit/ctl/test_paper_fee_wiring.py',
    'tests/unit/ctl/test_native_risk_config_source.py',
    'tests/unit/ctl/test_stage_a_wiring.py',
    'tests/unit/ctl/test_paper_guard_wiring.py::test_actual_publication_after_guard_prepare_preserves_the_winner_and_refuses_rebase',
    'tests/unit/ctl/test_paper_guard_wiring.py::test_actual_market_only_publication_before_guard_cas_preserves_the_winner',
    'tests/unit/ctl/test_paper_guard_wiring.py::test_actual_market_only_publication_after_activation_keeps_guard_current',
    'tests/unit/ctl/test_paper_guard_wiring.py::test_current_financial_and_config_changes_fail_closed_without_erasing_history',
    'tests/unit/ctl/test_paper_guard_wiring.py::test_historical_duplicate_and_sticky_close_use_no_current_source_or_factory',
]
tail = ['-m', 'pytest', '-p', 'scripts.linux_gate', '--linux-gate-report', '/scratch/report-guard-repaired159.json', '--basetemp=/scratch/basetemp', '--continue-on-collection-errors', '-o', 'verbosity_assertions=2', '-o', 'faulthandler_timeout=30', '-vv', '-s', '--tb=line', '--maxfail=1', *tests]
start = source.index('    command = [sys.executable')
end = source.index('\n', start)
source = source[:start] + '    command = [sys.executable, ' + repr(tail)[1:] + source[end:]
inner = HERE / 'run_repaired159_linux_v17.py'
assert not inner.exists()
inner.write_text(source, encoding='utf-8')
source = (HERE / 'run_focused211_host_v14.py').read_text()
source = source.replace('candidate-bundle-v14-pinned.json', 'candidate-bundle-v17-pinned.json').replace('run_focused211_linux_v14.py', 'run_repaired159_linux_v17.py').replace('focused211', 'repaired159').replace('FOCUSED211', 'REPAIRED159')
host = HERE / 'run_repaired159_host_v17.py'
assert not host.exists()
host.write_text(source, encoding='utf-8')
print(json.dumps({'inner_sha256': sha(inner), 'host_sha256': sha(host), 'tests': tests, 'expected_cases': 159, 'executed': False}))
