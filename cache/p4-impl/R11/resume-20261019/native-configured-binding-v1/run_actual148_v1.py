"""Prepared normal actual148 driver. Run only after root releases actual6 adoption."""
from pathlib import Path
import hashlib
import json
import subprocess
import time

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=ROOT).decode().strip()
EXPECTED_HEAD = 'f3470df1cbd4f9262952412d39e29b145544aa6e'
IMAGE = 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'


def main():
    adoption_path = HERE / 'actual-adoption-six-v1.json'
    adoption = json.loads(adoption_path.read_text())
    bundle_path = HERE / 'candidate-bundle-sourcev3-testv8-six.json'
    assert sha(bundle_path) == 'f7811893874c8fb8839be2c71d9754da98e4a18fbfd5f9cd0dfa26148e9f6d5e' == adoption['candidate_bundle_sha256']
    bundle = json.loads(bundle_path.read_text())
    assert len(adoption['adopted_paths']) == len(bundle['paths']) == 6
    assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == EXPECTED_HEAD == adoption['published_claim_head']
    pins = adoption['actual_expected968_pins']
    assert len(pins) == 968 and all(sha(ROOT / p) == value for p, value in pins.items())
    assert all(sha(Path(p)) == value for p, value in adoption['shared_memory_pins'].items())
    expected_existing = {p for p, row in bundle['paths'].items() if row['actual_preimage_sha256'] is not None}
    expected_new = set(bundle['paths']) - expected_existing
    assert len(expected_existing) == 5 and len(expected_new) == 1
    assert set(git('diff', '--name-only').splitlines()) == expected_existing
    assert git('diff', '--cached', '--name-only') == ''
    assert set(git('ls-files', '--others', '--exclude-standard').splitlines()) == expected_new
    tracked = set(filter(None, subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')))
    assert len(tracked) == 967 and tracked | expected_new == set(pins)
    inspected = json.loads(subprocess.check_output(['docker', 'image', 'inspect', '--format', '{{json .Id}}', IMAGE], cwd=ROOT))
    assert inspected == IMAGE
    status = git('status', '--porcelain')
    before_path = HERE / 'actual148-before-v1.json'
    assert not before_path.exists()
    before = {'schema': 'same-r11-native-configured-six-actual148-source-freeze-v1', 'head': EXPECTED_HEAD, 'origin': EXPECTED_HEAD, 'status': status, 'pins': pins, 'shared_memory_pins': adoption['shared_memory_pins'], 'candidate_bundle_sha256': sha(bundle_path), 'adoption_receipt_sha256': sha(adoption_path), 'expected_passes': 148, 'label': 'R11-CONFIGURED-BINDING-ACTUAL148', 'scope': 'Actual adopted6 focused check, not whole gate or full R11 acceptance'}
    before_path.write_text(json.dumps(before, indent=2) + '\n')
    command = ['C:/Python314/python.exe', '-I', 'scripts/linux_gate.py', 'pytest', '--label', before['label'], '--leg', 'B', '--', 'tests/unit/ctl/test_native_risk_policy_binding.py', 'tests/unit/ctl/test_paper_fee_wiring.py', 'tests/unit/ctl/test_native_risk_config_source.py', 'tests/unit/ctl/test_stage_a_wiring.py']
    started = time.monotonic()
    with (HERE / 'actual148-host-v1.stdout.txt').open('x') as output, (HERE / 'actual148-host-v1.stderr.txt').open('x') as errors:
        done = subprocess.run(command, cwd=ROOT, stdout=output, stderr=errors)
    unchanged = all(sha(ROOT / p) == value for p, value in pins.items())
    memory_unchanged = all(sha(Path(p)) == value for p, value in before['shared_memory_pins'].items())
    current_git = git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == EXPECTED_HEAD and git('status', '--porcelain') == status
    result = {'schema': 'same-r11-native-configured-actual148-terminal-host-v1', 'exit': done.returncode, 'seconds': round(time.monotonic() - started, 3), 'command': command, 'freeze_sha256': sha(before_path), 'source968_exact_before_after': unchanged, 'same_existing_memory2_exact_before_after': memory_unchanged, 'head_origin_status_unchanged': current_git, 'raw_audit_required_before_acceptance': True, 'whole_gate_or_full_R11_acceptance': False}
    out = HERE / 'actual148-host-v1-result.json'
    assert not out.exists()
    out.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'receipt': str(out), 'sha256': sha(out), **result}))
    print((HERE / 'actual148-host-v1.stdout.txt').read_text()[-4000:])
    print((HERE / 'actual148-host-v1.stderr.txt').read_text()[-1500:])
    raise SystemExit(done.returncode)


if __name__ == '__main__':
    main()
