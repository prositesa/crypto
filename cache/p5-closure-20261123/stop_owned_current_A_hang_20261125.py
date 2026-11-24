"""Preserve/stop only the verified owned qualifying run stuck at known consumer."""
from datetime import datetime, timezone
from pathlib import Path
import importlib.util
import json
import subprocess
import sys

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
LABEL = 'P5-CURRENT-ca81e1-A'
HEAD = 'ca81e128c7c1bef6424b0896d84cce84eaa309b0'
OUT = CANON / '.cache/integration/p5-continuity-20261124/current-required-A' / LABEL
receipt = json.loads((CANON / '.cache/integration/receipts' / (LABEL + '.json')).read_text())
assert receipt['state'] == 'RUNNING' and receipt['before']['head'] == HEAD
assert receipt['scope']['leg'] == 'A' and len(receipt['scope']['required']) == 66
original = (CANON / '.cache/integration/receipts' / (LABEL + '.stdout.txt')).read_bytes()
assert b'FILL-PROTECTION-BUDGET-PARTIAL ' in original
assert b'first_place_functional_watchdog' in original
assert json.loads((CANON / '.cache/integration/p5-continuity-20261124/writer-cost-baseline/DIAG-P5-CURRENT-ca81e1-B/qualification-refused.json').read_text())['qualified'] is False
(OUT / 'before-owned-stop.stdout.txt').write_bytes(original)

def capture(name, args):
    value = subprocess.run(args, check=True, capture_output=True, timeout=60)
    (OUT / (name + '.stdout.txt')).write_bytes(value.stdout)
    (OUT / (name + '.stderr.txt')).write_bytes(value.stderr)
    return value.stdout.decode('utf-8')

ids = capture('owned-stop-list', ['docker', 'ps', '--filter', 'label=trader.linux-gate.label=' + LABEL, '--format', '{{.ID}}']).splitlines()
assert len(ids) == 1 and ids[0].isalnum()
container = ids[0]
labels = json.loads(capture('owned-stop-labels', ['docker', 'inspect', '--format', '{{json .Config.Labels}}', container]))
assert labels['trader.linux-gate.label'] == LABEL
capture('owned-stop-state', ['docker', 'inspect', '--format', '{{json .State}}', container])
capture('owned-stop-log', ['docker', 'logs', container])
decision = {'utc':datetime.now(timezone.utc).isoformat(), 'container':container, 'label':LABEL,
    'head':HEAD, 'action':'OWNED_EARLY_STOP_KNOWN_UNRESOLVED_CONSUMER_HANG',
    'reason':'The same actual fill-protection consumer emitted its original30s functional watchdog and stopped advancing; earlier exact-source standalone run was already INFRA180s/no summary. Broad qualification should have awaited a terminal directed consumer.',
    'predeclared_early_stop_window':False, 'no_original_test_outcome_inferred':True,
    'qualifying':False, 'phase_acceptance':False}
(OUT / 'owned-stop-decision.json').write_text(json.dumps(decision, indent=2)+'\n', encoding='utf-8')
frozen = Path(receipt['worktree'])
spec = importlib.util.spec_from_file_location('frozen_A_official_owned_stop', frozen / 'scripts/linux_gate.py')
gate = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = gate
spec.loader.exec_module(gate)
gate._kill(container)
(OUT / 'owned-stop-sent.json').write_text(json.dumps({'container':container, 'sent':True})+'\n', encoding='utf-8')
print(json.dumps({'label':LABEL, 'owned_container':container, 'official_owned_stop_sent':True, 'qualified':False}))
