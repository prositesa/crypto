"""Inactive threshold-only cleanup through the unchanged official linux_gate API."""
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import os
import stat
import sys

ROOT = Path(__file__).parent
F = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-target206-default-41a7dcedf')
O = ROOT.parent / 'router-target-selector-formal7-preparation-v1/formal-v2/current26e-preparation-v1/b-legs-preparation-v1/actual-b-full7-b-v1'
RUN = 'FORMAL206-armB-41a7dcedf-20261117T103747Z'
GATE_SHA = '589348cda3576975d39c8f3353e5a8be073bffdc6e3a7c48bfe1951f6a05d8dc'

def main(evidence):
    assert evidence == O.parent.parent / 'USAGE_STOP98.json'
    info = os.lstat(evidence)
    assert stat.S_ISREG(info.st_mode) and not (getattr(info, 'st_file_attributes', 0) & 0x400)
    observed = json.loads(evidence.read_text(encoding='utf-8'))
    assert observed['source'] == 'codex-app get_usage_limits actual read'
    assert 98 <= observed['usedPercent'] <= 100 and observed['remainingPercent'] <= 2
    terminal = O / 'armB/PROCESS_TERMINAL.json'
    if terminal.exists():
        assert json.loads(terminal.read_text(encoding='utf-8'))['exit'] is not None
        print('Native B is already terminal; no stop action needed. Let existing controller drain.')
        return 0
    gate = F / 'scripts/linux_gate.py'
    assert hashlib.sha256(gate.read_bytes()).hexdigest() == GATE_SHA
    sample_raw = (O / 'samples/armB/0098-armB.json').read_bytes()
    assert hashlib.sha256(sample_raw).hexdigest() == '44c3c449994688d562cc1ce79be6d260a56f28c8bb1ad4a1af41e17551e898d5'
    sample = json.loads(sample_raw)
    assert sample['hostname'] == 'trader-test3'
    assert set(sample['runs']['names']) == {'.runner.lock', RUN}
    assert all(row['cwd'].startswith('/data/test-runs/' + RUN + '/') for row in sample['owned_pytest_processes'])
    spec = importlib.util.spec_from_file_location('official206_stop', gate)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    assert module.validate_run(RUN) == RUN
    link = module.RouterLink.default(name='test3')
    assert link.target.host == 'root@172.31.0.5' and link.target.port == 22
    module.check_target(link, F)
    okay = module._clean(link, RUN, F)
    output = ROOT / 'STOP_RESULT.json'
    assert not output.exists()
    output.write_text(json.dumps({'status': 'OFFICIAL_CLEAN_COMPLETE' if okay else 'OFFICIAL_CLEAN_FAILED',
        'run': RUN, 'target': 'test3', 'gate_sha256': GATE_SHA,
        'next': 'Let the existing owned wrapper/controller drain and preserve all results; no test restart.'}, indent=2)+'\n', encoding='utf-8')
    return 0 if okay else 1

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--threshold-evidence', type=Path)
    args = parser.parse_args()
    if not args.execute or args.threshold_evidence is None:
        raise SystemExit('PREPARATION ONLY: actual >=98% usage evidence and explicit execution required')
    raise SystemExit(main(args.threshold_evidence))
