"""Normal immutable Linux snapshot with seven pinned cache overlays only."""
from pathlib import Path, PurePosixPath
import hashlib
import json
import subprocess
import sys

ROOT, SOURCE = Path('/work'), Path('/src')
HERE = SOURCE / '.cache/p4-impl/R11/resume-20261019/native-quality-producer-v1'
FREEZE = HERE / 'quality-runtime76-fresh-root-v21.json'
BUNDLE = HERE / 'candidate-bundle-source20-test24-pinned.json'
FREEZE_SHA = 'eb5ef382bbba60dbc639538bab30dbd0101e72e416a7c0c75fc66764e57b1dd6'
BUNDLE_SHA = 'f19ca78a34276e74da4c98de9bbbc258f404a8be88c2c450b9f98590d6d1225e'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    assert sys.platform == 'linux' and sys.version_info[:2] == (3, 14)
    assert Path.cwd().resolve() == ROOT and sha(FREEZE) == FREEZE_SHA and sha(BUNDLE) == BUNDLE_SHA
    freeze, bundle = json.loads(FREEZE.read_bytes()), json.loads(BUNDLE.read_bytes())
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
        candidate = HERE / 'candidates-v24' / name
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
    command = [sys.executable, '-m', 'pytest', '-p', 'scripts.linux_gate', '--linux-gate-report', '/scratch/report-quality-affected202.json', '--basetemp=/scratch/basetemp', '-o', 'verbosity_assertions=2', '-o', 'faulthandler_timeout=30', '-vv', '-s', '--tb=line', 'tests/unit/marketdata/test_quality_publication.py', 'tests/unit/marketdata/test_publisher.py', 'tests/unit/risk/test_market_source.py', 'tests/unit/ctl/test_market_source_wiring.py']
    print('QUALITY-PYTEST-COMMAND ' + json.dumps(command), flush=True)
    done = subprocess.run(command, cwd=ROOT, check=False, timeout=480)
    report_path = Path('/scratch/report-quality-affected202.json')
    report = json.loads(report_path.read_bytes()) if report_path.exists() else None
    stable = {
        'work_overlay971_exact_after': all(sha(ROOT / p) == value for p, value in expected.items()),
        'readonly_source969_exact_after': all(sha(SOURCE / p) == value for p, value in pins.items()),
        'hash_only_ignored_extra_stable': all(sha(ROOT / p) == value == sha(SOURCE / p) for p, value in extras.items()),
        'candidate7_exact_after': all(sha(HERE / 'candidates-v24' / p) == row['candidate_sha256'] for p, row in bundle['paths'].items()),
    }
    receipt = {'schema': 'native-quality-producer-cache-normal-linux-affected202-source20-test24', 'freeze_sha256': FREEZE_SHA, 'bundle_sha256': BUNDLE_SHA, 'expected_cases': 202, 'source_stable': stable, 'normal_package_origins': origins, 'pytest_command': command, 'pytest_exit': done.returncode, 'pytest_report': report, 'actual_source_edits_or_adoption_or_gate_acceptance': False, 'tb_line_rationale': 'Preserve prior configured-binding repr OOM failures; unchanged4GiB cap. Do not use huge object repr for a first source-control diagnostic.'}
    output = Path('/scratch/quality-affected202-inner-result-test24.json')
    output.write_text(json.dumps(receipt, indent=2) + '\n')
    print('QUALITY-AFFECTED202-RESULT ' + json.dumps({'receipt': receipt, 'sha256': sha(output)}), flush=True)
    assert all(stable.values()) and sha(FREEZE) == FREEZE_SHA and sha(BUNDLE) == BUNDLE_SHA
    assert report is None or report['exit_status'] == done.returncode
    raise SystemExit(done.returncode)


if __name__ == '__main__':
    main()

