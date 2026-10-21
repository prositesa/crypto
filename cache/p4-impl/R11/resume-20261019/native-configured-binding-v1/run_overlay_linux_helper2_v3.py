"""Test five pinned cache candidates only in the ordinary disposable /work snapshot."""
from pathlib import Path, PurePosixPath
import hashlib
import json
import subprocess
import sys

ROOT = Path('/work')
SOURCE = Path('/src')
HERE = SOURCE / '.cache/p4-impl/R11/resume-20261019/native-configured-binding-v1'
FREEZE = HERE / 'prototype-before-ac2fe0dd.json'
BUNDLE = HERE / 'candidate-bundle-sourcev3-testv7.json'
EXPECTED_FREEZE = 'c3ae3ab2b0cc2848b2d88642782919be04a34c7817c3fd486d3b96d72c6b6cbf'
EXPECTED_BUNDLE = 'cb52a2049a326036bb3077ac4571f19c65ef9cba904eede59cef78ac8444657b'
TESTS = (
    'tests/unit/ctl/test_native_risk_policy_binding.py',
    'tests/unit/ctl/test_paper_fee_wiring.py',
    'tests/unit/ctl/test_native_risk_config_source.py',
    'tests/unit/ctl/test_stage_a_wiring.py',
)
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    assert sys.platform == 'linux' and sys.version_info[:2] == (3, 14)
    assert Path.cwd().resolve() == ROOT and sha(FREEZE) == EXPECTED_FREEZE
    assert sha(BUNDLE) == EXPECTED_BUNDLE
    freeze, bundle = json.loads(FREEZE.read_text()), json.loads(BUNDLE.read_text())
    pins = freeze['pins']
    assert len(pins) == 967 and len(bundle['paths']) == 5
    assert all(sha(ROOT / p) == value == sha(SOURCE / p) for p, value in pins.items())
    assert not any(n == 'trader' or n.startswith('trader.') for n in sys.modules)
    expected = dict(pins)
    for name, row in bundle['paths'].items():
        rel = PurePosixPath(name)
        assert str(rel) == name and not rel.is_absolute() and '..' not in rel.parts
        target = ROOT / name
        assert target.resolve().is_relative_to(ROOT)
        if row['actual_preimage_sha256'] is None:
            assert not target.exists() and name not in pins and not (SOURCE / name).exists()
        else:
            assert sha(target) == row['actual_preimage_sha256'] == pins[name]
        directory = 'candidates-v3' if name.startswith('src/') else 'test-candidates-v7'
        candidate = HERE / directory / name
        assert sha(candidate) == row['candidate_sha256']
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(candidate.read_bytes())
        expected[name] = row['candidate_sha256']
    assert len(expected) == 968
    assert all(sha(ROOT / p) == value for p, value in expected.items())
    # Probe normal editable-install resolution in a separate fresh interpreter;
    # no sys.path injection, module replacement or donated product class.
    probe_code = 'import json; from trader.risk import memory_store,paper_config; from trader.admin.ctl import virtual_account; print(json.dumps({m.__name__:m.__file__ for m in (memory_store,paper_config,virtual_account)}))'
    probe = subprocess.run([sys.executable, '-I', '-c', probe_code], cwd=ROOT, capture_output=True, text=True, timeout=120)
    print('OVERLAY-ORIGIN-PROBE ' + json.dumps({'exit': probe.returncode, 'stdout': probe.stdout, 'stderr': probe.stderr}), flush=True)
    assert probe.returncode == 0
    origins = json.loads(probe.stdout)
    assert set(origins) == {'trader.risk.memory_store', 'trader.risk.paper_config', 'trader.admin.ctl.virtual_account'}
    assert all(Path(p).is_relative_to(ROOT / 'src') for p in origins.values())
    command = [sys.executable, '-m', 'pytest', '-p', 'scripts.linux_gate', '--linux-gate-report', '/scratch/report-configured-prototype.json', '--basetemp=/scratch/basetemp', '--continue-on-collection-errors', '-o', 'verbosity_assertions=2', '-q', 'tests/unit/ctl/test_native_risk_policy_binding.py::test_original_held_risk_operations_refuse_substitution_without_calling_it[False-_same_context_risk_value]', 'tests/unit/ctl/test_native_risk_policy_binding.py::test_original_held_risk_operations_refuse_substitution_without_calling_it[True-_same_context_risk_value]']
    print('OVERLAY-PYTEST-COMMAND ' + json.dumps(command), flush=True)
    done = subprocess.run(command, cwd=ROOT, check=False, timeout=3600)
    report_path = Path('/scratch/report-configured-prototype.json')
    report = json.loads(report_path.read_text()) if report_path.exists() else None
    work_exact = all(sha(ROOT / p) == value for p, value in expected.items())
    source_exact = all(sha(SOURCE / p) == value for p, value in pins.items())
    candidate_exact = all(sha(HERE / ('candidates-v3' if p.startswith('src/') else 'test-candidates-v7') / p) == row['candidate_sha256'] for p, row in bundle['paths'].items())
    receipt = {'schema': 'configured-native-binding-isolated-overlay-linux-new-helper2-sourcev3-testv7', 'actual_source_freeze_sha256': EXPECTED_FREEZE, 'candidate_bundle_sha256': EXPECTED_BUNDLE, 'base_source967_exact_before': True, 'work_overlay968_exact_after': work_exact, 'readonly_source967_exact_after': source_exact, 'candidate_bytes_unchanged': candidate_exact, 'origin_probe': origins, 'origin_scope': 'Fresh pre-pytest normal editable-import probe; pytest separately uses the same normal installed package and cwd.', 'pytest_command': command, 'pytest_exit': done.returncode, 'pytest_report': report, 'expected_cases': 2, 'no_product_module_substitution_or_sys_path_injection': True, 'scope': 'Cache prototype only, not actual source adoption, authoritative full gate or native ENTRY.'}
    result = Path('/scratch/configured-binding-prototype-receipt.json')
    result.write_text(json.dumps(receipt, indent=2) + '\n')
    print('CONFIGURED-BINDING-PROTOTYPE-RESULT ' + json.dumps({'receipt': receipt, 'receipt_sha256': sha(result)}), flush=True)
    assert work_exact and source_exact and candidate_exact
    assert sha(FREEZE) == EXPECTED_FREEZE and sha(BUNDLE) == EXPECTED_BUNDLE
    assert report is None or report['exit_status'] == done.returncode
    raise SystemExit(done.returncode)


if __name__ == '__main__':
    main()






