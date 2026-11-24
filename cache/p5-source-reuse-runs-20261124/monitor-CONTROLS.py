"""Bound one diagnostic process window; this never changes a product clock/deadline."""
from datetime import datetime, timezone
from pathlib import Path
import importlib.util
import json
import subprocess
import sys
import time

sys.dont_write_bytecode = True
canon = Path('C:/Users/NSDAA/CRYPTO')
label = 'DIAG-P5-SOURCE-ec2d3c-CONTROLS'
head = 'ec2d3cea04b76ebaba0b2b26d5803f04dc272741'
out = canon / '.cache/integration/p5-continuity-20261124/writer-cost-baseline' / label
receipt_path = canon / '.cache/integration/receipts' / (label + '.json')
stdout_path = receipt_path.with_name(label + '.stdout.txt')
phase_started = None
window_s = 180
(out / 'host-observation-policy.json').write_text(json.dumps({
    'scope': 'DIAGNOSTIC_NOT_QUALIFYING', 'head': head, 'label': label,
    'pytest_process_window_s': window_s,
    'starts_at': 'Host first observes original ===== pytest-B: marker after snapshot/install.',
    'source_subject_clock_or_deadline_changed': False,
    'on_expiry': 'Preserve logs/state; verified own exact label/CID only; frozen official Gate._kill; INFRA/unqualified, no outcome inferred.',
}, indent=2) + '\n', encoding='utf-8')

def capture(name, args):
    result = subprocess.run(args, capture_output=True, timeout=60)
    (out / (name + '.stdout.txt')).write_bytes(result.stdout)
    (out / (name + '.stderr.txt')).write_bytes(result.stderr)
    assert result.returncode == 0, (args, result.returncode)
    return result.stdout.decode('utf-8')

while True:
    receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
    assert receipt['before']['head'] == head and receipt['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING'
    text = stdout_path.read_text(encoding='utf-8', errors='replace')
    complete_lines = text.splitlines() if text.endswith('\n') else text.splitlines()[:-1]
    partial = [line for line in complete_lines if line.startswith('FILL-PROTECTION-BUDGET-PARTIAL ')]
    if partial:
        (out / 'partial-lines.live.txt').write_text('\n'.join(partial) + '\n', encoding='utf-8')
    if receipt['state'] == 'TERMINAL':
        (out / 'host-monitor-terminal.json').write_text(json.dumps({
            'utc': datetime.now(timezone.utc).isoformat(), 'receipt_exit': receipt['exit'],
            'partial_payloads': len(partial), 'source_identity': receipt['identity'],
        }) + '\n', encoding='utf-8')
        print(json.dumps({'receipt_terminal': True, 'exit': receipt['exit'], 'partial_payloads': len(partial)}))
        break
    if phase_started is None and '===== pytest-B:' in text:
        phase_started = time.monotonic()
        (out / 'host-pytest-phase-start.json').write_text(json.dumps({'utc': datetime.now(timezone.utc).isoformat()}) + '\n', encoding='utf-8')
    if phase_started is not None and time.monotonic() - phase_started >= window_s:
        ids = capture('expiry-container-list', ['docker', 'ps', '--filter', 'label=trader.linux-gate.label=' + label, '--format', '{{.ID}}']).splitlines()
        if not ids:
            time.sleep(2)
            continue
        assert len(ids) == 1 and ids[0].isalnum()
        container = ids[0]
        labels = json.loads(capture('expiry-labels', ['docker', 'inspect', '--format', '{{json .Config.Labels}}', container]))
        assert labels['trader.linux-gate.label'] == label
        capture('expiry-state', ['docker', 'inspect', '--format', '{{json .State}}', container])
        capture('expiry-live-log', ['docker', 'logs', container])
        decision = {'utc': datetime.now(timezone.utc).isoformat(), 'container': container,
                    'label': label, 'head': head, 'pytest_window_s': window_s,
                    'scope': receipt['scope'], 'action': 'OWNED_DIAGNOSTIC_WINDOW_EXPIRED_INFRA_UNQUALIFIED'}
        (out / 'cancellation-decision.json').write_text(json.dumps(decision, indent=2) + '\n', encoding='utf-8')
        frozen = Path(receipt['worktree'])
        spec = importlib.util.spec_from_file_location('frozen_gate_for_owned_stop', frozen / 'scripts/linux_gate.py')
        gate = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = gate
        spec.loader.exec_module(gate)
        gate._kill(container)
        (out / 'cancellation-sent.json').write_text(json.dumps({'container':container,'sent':True}) + '\n', encoding='utf-8')
        print(json.dumps({'owned_stop_sent': True, 'container': container, 'partial_payloads': len(partial)}))
        break
    time.sleep(2)
