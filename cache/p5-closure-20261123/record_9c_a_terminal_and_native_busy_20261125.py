from pathlib import Path
from datetime import datetime, timezone
import importlib.util
import json

root = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
canon = Path('C:/Users/NSDAA/CRYPTO')
area = canon / '.cache/integration/p5-continuity-20261124'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj

g = module('terminal_git', root / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('terminal_commit', canon / '_wf/codex-01a20b61/checked_commit.py')
before = g.git(root, 'rev-parse', 'HEAD')
assert before == '457f8303e64f3a3b3242d93d8c32518df53abee0'
assert not g.git(root, 'status', '--porcelain')
summary = json.loads((area / 'tool-selected-current/P5-REPAIRS-9c614f-A/terminal-summary.json').read_text())
assert summary['head'] == '9c614fce2f3dd4319f690b6e49d44a4327081050'
assert summary['steps']['pytest-A']['report']['outcomes'] == {'failed': 3, 'passed': 276}
busy = json.loads((canon / '.cache/integration/receipts/DIAG-P5-REPAIRS-9c614f-NB.json').read_text())
assert busy['state'] == 'TERMINAL' and busy['exit'] == 3
assert busy['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
text = 'Current9c614f exact-source fullstatic GREEN B77/A5 (archive5ab8d1a9), SAME integrated20-path source review CLOSED0 (42391d73). Actual qualifying x86A terminal276PASS3FAIL/557.82s, runner560.2s, archive84a5240a; source clean unchanged and owned cleanup complete. Three actual failures: terminal-delivery rollback issued debt, cancelled market-observer terminal debt, and receiver READY versus HELD; original failure evidence retained, no cause guessed. Full qualifying x86B77 remains RUNNING via81255. Original unmodified native protection attempt DIAG-P5-REPAIRS-9c614f-NB ended INFRA3 before tests: test3 lock is held by recorder QUAL-CONTINUITY-6BACA-NATIVE-B-20261125. Its frozen tree/evidence are preserved; no native failure/pass or cleanup fabricated, no lock bypass/target borrowing. Router capacity handover requested from recorder owner; wait actual terminal/cleanup before one fresh attempt. Core is sole CACHE author for the three current failed test bodies in market_delivery.py/receiver_reads.py on exact9c; must prove contract/cause before repairs, preserve real debt/FULL/rollback/cancellation oracles, and request a source lease if a real product defect needs source edits. Original protection5s/SYSTEM6s unchanged. All18/fullphase hardening/mutations/final merge/release/deploy remain OPEN.'
claim = '| P5-CURRENT-A3-REPAIR-20261125 | Root coordinator; p5_waveb_core CACHE author / win-naji | Exact9c actualA276PASS3FAIL. Sole two-test-file CACHE lease for three named failed bodies, no runtime or product source edits. Read actual contract and original evidence, preserve real rollback/debt/ownership/cancellation oracles; source defect returns measured gap for lease. Root retains source integration and gates. |\n'
path = root / 'docs/HANDOFF.md'
raw = path.read_bytes()
rows = raw.decode('utf-8').splitlines(keepends=True)
replacements = {
    '- **Current P5 source:**': '- **Current P5 source:** ' + text + '\n',
    '| Phase5 full closure |': '| Phase5 full closure | Root Codex01a20925 / win-naji | Current9c static/sourceC0 done; qualifyingA276PASS3FAIL/84a5240a, B77 running. Native original protection blocked before tests by recorder test3 run; capacity handover requested. Three measured test failures now claimed; all18/fullhardening/mutations/merge/release/deploy OPEN. |\n',
}
for prefix, value in replacements.items():
    index, = [i for i, row in enumerate(rows) if row.startswith(prefix)]
    rows[index] = value
assert not any(row.startswith('| P5-CURRENT-A3-REPAIR-20261125 |') for row in rows)
index, = [i for i, row in enumerate(rows) if row.startswith('| Phase5 full closure |')]
rows.insert(index + 1, claim)
assert path.read_bytes() == raw
path.write_text(''.join(rows), encoding='utf-8', newline='\n')
path = root / 'docs/evidence/phase-5/report.md'
raw = path.read_bytes()
rows = raw.decode('utf-8').splitlines(keepends=True)
index, = [i for i, row in enumerate(rows) if row.startswith('Current checkpoint (')]
rows[index] = 'Current checkpoint (2026-11-25): ' + text + '\n'
assert path.read_bytes() == raw
path.write_text(''.join(rows), encoding='utf-8', newline='\n')
c.pipeline(root, 'docs: record current P5 A failures and native busy handover', ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'], 'HEAD:claude/p5-path-merge', g.runner, expected_head=before)
head = g.git(root, 'rev-parse', 'HEAD')
path = area / 'current-v7.json'
value = json.loads(path.read_text())
value.update(p5_root_head=head, p5_current_block='Actual current9c A3 failures; B77 running; native pre-test BUSY recorder handover', next='Core returns contract-bound CACHE repair for three A failures; Root polls B81255 and actual recorder native terminal/cleanup before fresh original FILL attempt on test3.', updated_utc=datetime.now(timezone.utc).isoformat())
value['p5_current_repair_qualification'].update(state='A_TERMINAL_RED_B_RUNNING', A={'label':summary['label'], 'exit':1, 'outcomes':summary['steps']['pytest-A']['report']['outcomes'], 'archive_sha256':'84a5240aad7ebc8662dae83ce7a30fed3414fa42dcd9516dd09b7574d9c40e93', 'owned_cleanup':True})
value['p5_current_diagnostics']={'head':summary['head'], 'all_terminal':True, 'scope':'DIAGNOSTIC_NOT_QUALIFYING', 'label':busy['label'], 'exit':3, 'state':'INFRA_BUSY_BEFORE_TESTS_FROZEN_PRESERVED', 'busy_run':'QUAL-CONTINUITY-6BACA-NATIVE-B-20261125', 'run_session':44925, 'observer_session':45704, 'phase_acceptance':False}
value['p5_current_source_review']={'head':summary['head'], 'status':'CLOSED0_SOURCE_REVIEW_ONLY', 'sha256':'42391d73ba291cbd732486a4a868c1c8276198d4b0260aab3f69f71fc5e9b86c', 'findings':[]}
path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'head':head,'A':'276PASS3FAIL','B':'RUNNING','native':'INFRA_BUSY_BEFORE_TESTS','phase_acceptance':False}))
