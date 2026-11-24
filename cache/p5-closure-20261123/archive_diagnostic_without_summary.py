"""Archive only an actual terminal owned-window diagnostic with no Gate summary."""
from pathlib import Path
import importlib.util
import json
import re
import subprocess
import sys

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
label, = sys.argv[1:]
assert re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]{1,119}', label)
spec = importlib.util.spec_from_file_location('owned_diagnostic_archive_wf', ROOT / '.cache/p5-closure-20261123/workflow_protection_cost_baseline.py')
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)
out = CANON / '.cache/integration/p5-continuity-20261124/writer-cost-baseline' / label
assert not (out / 'archive.json').exists()
plan = json.loads((out / 'plan.json').read_text())
receipt = json.loads((CANON / '.cache/integration/receipts' / (label + '.json')).read_text())
frozen = Path(plan['frozen'])
assert receipt['state'] == 'TERMINAL' and receipt['exit'] == 3
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and receipt['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING'
assert w.wf.receipt.unchanged(plan['before'], receipt['after'])
assert not list((frozen / '.cache/linux-gate' / label).glob('run-*/summary.json'))
decision = json.loads((out / 'cancellation-decision.json').read_text())
assert decision['label'] == label and decision['head'] == plan['head'] and decision['pytest_window_s'] == 180
actual = subprocess.run(['docker','ps','-a','--filter','label=trader.linux-gate.label='+label,'--format','{{json .}}'],capture_output=True,check=True)
(out / 'owned-docker-after.stdout.txt').write_bytes(actual.stdout)
(out / 'owned-docker-after.stderr.txt').write_bytes(actual.stderr)
assert not actual.stdout.strip()
w.save(out / 'qualification-refused.json', {'reason':'Original Gate no-result after own predeclared180s host-window stop; process137/receipt3. No summary fabricated.', 'qualified':False, 'identity':receipt['identity'], 'phase_acceptance':False})
archive, digest = w.wf.archive_logs(out, frozen, label)
w.save(out / 'archive.json', {'path':str(archive), 'sha256':digest})
w.wf.cleanup(frozen, w.PARENT, Path(plan['source']), plan['before'])
assert not w.wf.receipt.present(frozen)
w.save(out / 'cleanup.json', {'removed':True, 'terminal_exit':3, 'target':'x86', 'qualified':False, 'original_gate_summary_present':False, 'owned_container_absent':True})
print(json.dumps({'label':label,'head':plan['head'],'exit':3,'archive':digest,'owned_cleanup':True,'qualified':False}))
