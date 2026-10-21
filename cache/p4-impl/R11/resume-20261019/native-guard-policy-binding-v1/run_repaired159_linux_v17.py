"""Normal immutable Linux snapshot with seven pinned cache overlays only."""
from pathlib import Path, PurePosixPath
import hashlib
import json
import subprocess
import sys

ROOT, SOURCE = Path('/work'), Path('/src')
HERE = SOURCE / '.cache/p4-impl/R11/resume-20261019/native-guard-policy-binding-v1'
FREEZE = HERE / 'prototype-before-d992815e-v1.json'
BUNDLE = HERE / 'candidate-bundle-v17-pinned.json'
FREEZE_SHA = '00fa6a2f817240963ad1b19de03a869ae86045c70e401fdee78ef912bd163b46'
BUNDLE_SHA = 'f59573c704d0dac867328f6831a02fc950fdb45276519e1c7d1f7b2e0d6205b8'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    assert sys.platform == 'linux' and sys.version_info[:2] == (3, 14)
    assert Path.cwd().resolve() == ROOT and sha(FREEZE) == FREEZE_SHA and sha(BUNDLE) == BUNDLE_SHA
    freeze, bundle = json.loads(FREEZE.read_text()), json.loads(BUNDLE.read_text())
    pins = freeze['pins']
    extras = freeze['ignored_extra_file_pins_hash_only_no_config_content']
    assert len(pins) == 968 and len(bundle['paths']) == 7
    assert all(sha(ROOT / p) == value == sha(SOURCE / p) for p, value in pins.items())
    assert all(sha(ROOT / p) == value == sha(SOURCE / p) for p, value in extras.items())
    assert not any(n == 'trader' or n.startswith('trader.') for n in sys.modules)
    expected = dict(pins)
    for name, row in bundle['paths'].items():
        rel = PurePosixPath(name)
        assert str(rel) == name and not rel.is_absolute() and '..' not in rel.parts
        target = ROOT / name
        assert target.resolve().is_relative_to(ROOT)
        if row['actual_preimage_sha256'] is None:
            assert name not in pins and not target.exists() and not (SOURCE / name).exists()
        else:
            assert sha(target) == row['actual_preimage_sha256'] == pins[name]
        candidate = HERE / 'candidates-v17' / name
        assert sha(candidate) == row['candidate_sha256']
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(candidate.read_bytes())
        expected[name] = row['candidate_sha256']
    assert len(expected) == 969 and all(sha(ROOT / p) == value for p, value in expected.items())
    probe_code = 'import json; from trader.risk import memory_store,paper_guard; from trader.admin.ctl import virtual_account; print(json.dumps({m.__name__:m.__file__ for m in (memory_store,paper_guard,virtual_account)}))'
    probe = subprocess.run([sys.executable, '-I', '-c', probe_code], cwd=ROOT, capture_output=True, text=True, timeout=120)
    print('GUARD-OVERLAY-ORIGIN ' + json.dumps({'exit': probe.returncode, 'stdout': probe.stdout, 'stderr': probe.stderr}), flush=True)
    assert probe.returncode == 0
    origins = json.loads(probe.stdout)
    assert set(origins) == {'trader.risk.memory_store', 'trader.risk.paper_guard', 'trader.admin.ctl.virtual_account'}
    assert all(Path(p).is_relative_to(ROOT / 'src') for p in origins.values())
    command = [sys.executable, '-m', 'pytest', '-p', 'scripts.linux_gate', '--linux-gate-report', '/scratch/report-guard-repaired159.json', '--basetemp=/scratch/basetemp', '--continue-on-collection-errors', '-o', 'verbosity_assertions=2', '-o', 'faulthandler_timeout=30', '-vv', '-s', '--tb=line', '--maxfail=1', 'tests/unit/ctl/test_native_guard_policy_binding.py::test_a_new_verified_positive_cannot_reuse_the_old_financial_anchor', 'tests/unit/ctl/test_native_guard_policy_binding.py::test_real_control_sibling_keeps_original_guard_financial_positive', 'tests/unit/ctl/test_native_guard_policy_binding.py::test_original_rejected_audit_stays_source_free_after_guard_close', 'tests/unit/ctl/test_native_risk_policy_binding.py', 'tests/unit/ctl/test_paper_fee_wiring.py', 'tests/unit/ctl/test_native_risk_config_source.py', 'tests/unit/ctl/test_stage_a_wiring.py', 'tests/unit/ctl/test_paper_guard_wiring.py::test_actual_publication_after_guard_prepare_preserves_the_winner_and_refuses_rebase', 'tests/unit/ctl/test_paper_guard_wiring.py::test_actual_market_only_publication_before_guard_cas_preserves_the_winner', 'tests/unit/ctl/test_paper_guard_wiring.py::test_actual_market_only_publication_after_activation_keeps_guard_current', 'tests/unit/ctl/test_paper_guard_wiring.py::test_current_financial_and_config_changes_fail_closed_without_erasing_history', 'tests/unit/ctl/test_paper_guard_wiring.py::test_historical_duplicate_and_sticky_close_use_no_current_source_or_factory']
    print('GUARD-PYTEST-COMMAND ' + json.dumps(command), flush=True)
    done = subprocess.run(command, cwd=ROOT, check=False, timeout=3600)
    report_path = Path('/scratch/report-guard-repaired159.json')
    report = json.loads(report_path.read_text()) if report_path.exists() else None
    stable = {
        'work_overlay969_exact_after': all(sha(ROOT / p) == value for p, value in expected.items()),
        'readonly_source968_exact_after': all(sha(SOURCE / p) == value for p, value in pins.items()),
        'hash_only_ignored_extra_stable': all(sha(ROOT / p) == value == sha(SOURCE / p) for p, value in extras.items()),
        'candidate7_exact_after': all(sha(HERE / 'candidates-v17' / p) == row['candidate_sha256'] for p, row in bundle['paths'].items()),
    }
    receipt = {'schema': 'native-guard-association-cache-normal-linux-repaired159-v1', 'freeze_sha256': FREEZE_SHA, 'bundle_sha256': BUNDLE_SHA, 'expected_cases': 159, 'source_stable': stable, 'normal_package_origins': origins, 'pytest_command': command, 'pytest_exit': done.returncode, 'pytest_report': report, 'actual_source_edits_or_adoption_or_gate_acceptance': False, 'tb_line_rationale': 'Preserve prior configured-binding repr OOM failures; unchanged4GiB cap. Do not use huge object repr for a first source-control diagnostic.'}
    output = Path('/scratch/guard-repaired159-inner-result-v1.json')
    output.write_text(json.dumps(receipt, indent=2) + '\n')
    print('GUARD-REPAIRED159-RESULT ' + json.dumps({'receipt': receipt, 'sha256': sha(output)}), flush=True)
    assert all(stable.values()) and sha(FREEZE) == FREEZE_SHA and sha(BUNDLE) == BUNDLE_SHA
    assert report is None or report['exit_status'] == done.returncode
    raise SystemExit(done.returncode)


if __name__ == '__main__':
    main()

