"""Normal immutable Linux snapshot with seven pinned cache overlays only."""
from pathlib import Path, PurePosixPath
import hashlib
import json
import subprocess
import sys

ROOT, SOURCE = Path('/work'), Path('/src')
HERE = SOURCE / '.cache/p4-impl/R11/resume-20261019/native-quality-producer-v1'
FREEZE = HERE.parent / 'native-guard-policy-binding-v1/whole-before-01a16039.json'
BUNDLE = HERE / 'draft-v3-probe-bundle.json'
FREEZE_SHA = 'dcd5cdd634bab806f55234b897441a01c94212f370bacc6fe3e8cd14e56650fd'
BUNDLE_SHA = 'da93418ea7a2c08550c672ed82feaf229acdc4f6cad6509415be9ee8c4965b09'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    assert sys.platform == 'linux' and sys.version_info[:2] == (3, 14)
    assert Path.cwd().resolve() == ROOT and sha(FREEZE) == FREEZE_SHA and sha(BUNDLE) == BUNDLE_SHA
    freeze, bundle = json.loads(FREEZE.read_text()), json.loads(BUNDLE.read_text())
    pins = freeze['pins']
    extras = freeze['ignored_extra_file_pins_hash_only_no_config_content']
    assert len(pins) == 969 and len(bundle['paths']) == 7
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
        candidate = HERE / 'candidates-v3' / name
        assert sha(candidate) == row['candidate_sha256']
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(candidate.read_bytes())
        expected[name] = row['candidate_sha256']
    assert len(expected) == 971 and all(sha(ROOT / p) == value for p, value in expected.items())
    probe_code = 'import json; from trader.risk import market_source; from trader.admin.ctl import market_source as bridge; from trader_domain import quality_publication; print(json.dumps({m.__name__:m.__file__ for m in (market_source,bridge,quality_publication)}))'
    probe = subprocess.run([sys.executable, '-I', '-c', probe_code], cwd=ROOT, capture_output=True, text=True, timeout=120)
    print('QUALITY-OVERLAY-ORIGIN ' + json.dumps({'exit':probe.returncode,'stdout':probe.stdout,'stderr':probe.stderr}),flush=True)
    assert probe.returncode == 0
    origins=json.loads(probe.stdout)
    assert all(Path(path).is_relative_to(ROOT/'src') for path in origins.values())
    command = [sys.executable, '-m', 'pytest', '-p', 'scripts.linux_gate', '--linux-gate-report', '/scratch/report-quality-probe2.json', '--basetemp=/scratch/basetemp', '-o', 'verbosity_assertions=2', '-o', 'faulthandler_timeout=30', '-vv', '-s', '--tb=line', '--maxfail=1', *['tests/unit/ctl/test_native_quality_producer.py::test_original_nonempty_native_producer_and_second_history_winner', 'tests/unit/ctl/test_native_quality_producer.py::test_actual_reset_blocks_native_continuation_without_erasing_winner']]
    print('QUALITY-PYTEST-COMMAND ' + json.dumps(command), flush=True)
    done = subprocess.run(command, cwd=ROOT, check=False, timeout=180)
    report_path = Path('/scratch/report-quality-probe2.json')
    report = json.loads(report_path.read_text()) if report_path.exists() else None
    stable = {
        'work_overlay971_exact_after': all(sha(ROOT / p) == value for p, value in expected.items()),
        'readonly_source969_exact_after': all(sha(SOURCE / p) == value for p, value in pins.items()),
        'hash_only_ignored_extra_stable': all(sha(ROOT / p) == value == sha(SOURCE / p) for p, value in extras.items()),
        'candidate7_exact_after': all(sha(HERE / 'candidates-v3' / p) == row['candidate_sha256'] for p, row in bundle['paths'].items()),
    }
    receipt = {'schema': 'native-quality-producer-cache-normal-linux-probe2-v1', 'freeze_sha256': FREEZE_SHA, 'bundle_sha256': BUNDLE_SHA, 'expected_cases': 2, 'source_stable': stable, 'normal_package_origins': origins, 'pytest_command': command, 'pytest_exit': done.returncode, 'pytest_report': report, 'actual_source_edits_or_adoption_or_gate_acceptance': False, 'tb_line_rationale': 'Preserve prior configured-binding repr OOM failures; unchanged4GiB cap. Do not use huge object repr for a first source-control diagnostic.'}
    output = Path('/scratch/quality-probe2-inner-result-v3.json')
    output.write_text(json.dumps(receipt, indent=2) + '\n')
    print('QUALITY-PROBE2-RESULT ' + json.dumps({'receipt': receipt, 'sha256': sha(output)}), flush=True)
    assert all(stable.values()) and sha(FREEZE) == FREEZE_SHA and sha(BUNDLE) == BUNDLE_SHA
    assert report is None or report['exit_status'] == done.returncode
    raise SystemExit(done.returncode)


if __name__ == '__main__':
    main()

