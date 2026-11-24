"""Preserve the failed broad attempt and its measured automated workflow repair."""
from datetime import datetime, timezone
from pathlib import Path
import importlib.util
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
AREA = CANON / '.cache/integration/p5-continuity-20261124'
def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
g = module('A_terminal_git', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('A_terminal_commit', CANON / '_wf/codex-01a20b61/checked_commit.py')
head = g.git(ROOT, 'rev-parse', 'HEAD')
assert head == '04759646e33bc9a295fd161429615ec1bff716a3' and not g.git(ROOT, 'status', '--porcelain')
out = AREA / 'current-required-A/P5-CURRENT-ca81e1-A'
receipt = json.loads((CANON / '.cache/integration/receipts/P5-CURRENT-ca81e1-A.json').read_text())
assert receipt['state'] == 'TERMINAL' and receipt['exit'] == 3 and receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert json.loads((out / 'cleanup.json').read_text())['removed']
assert json.loads((out / 'known-hang-guard-control.json').read_text())['refusal'] == 'KNOWN_CONSUMER_HANG'
archive = json.loads((out / 'archive.json').read_text())['sha256']
assert archive == '76c49c6fb6b4876942f55cc3c857bac91bb61953e308b3e93199d64f0730aed7'
interval = (datetime.fromisoformat(receipt['after']['utc'].replace('Z','+00:00')) - datetime.fromisoformat(receipt['before']['utc'].replace('Z','+00:00'))).total_seconds()
result = ('Current qualifying A66 attempt P5-CURRENT-ca81e1-A is TERMINAL INFRA/receipt3/'
    'process137/archive76c49c6f, clean unchanged/owned container absent/frozen removed. '
    'It reached original fill-protection30s watchdog, then120s faulthandler; main loop waited '
    'inside same original consumer and Store worker stacks were idle. This is NOT a proven '
    'root cause. Own official Gate stop preserved original logs; early stop was NOT '
    'predeclared. No pytest/Gate summary, individual failures/outcomes unqualified. '
    'Root should not have launched broad scope containing an already-known hanging '
    'current consumer. Workflow now mechanically refuses such same-product broad scope '
    'until a directed consumer terminates or actual product input changes; no selector '
    'dropping or diagnostic-only escape. Actual refusal control preserved old receipt/'
    'no worktree/no runtime. New exact observer984f full official delta staticGREEN0/B1/'
    'Aempty/e0dba240; same source review/release pending, no new runtime yet. '
    'Next directed x86/test3+load before whole qualifying scope. All18 OPEN.')
path = ROOT / 'docs/HANDOFF.md'
raw = path.read_bytes()
rows = raw.decode('utf-8').splitlines(keepends=True)
replacements = {
    '- **P5-FUNCTIONAL-SUBMIT-ACTION-BUDGET-':'- **P5-FUNCTIONAL-SUBMIT-ACTION-BUDGET-20261125:** Separate prepare/submit functional budget corrected on runtimeca81; native plans3success/PRIMARY ACK/committed TRADE then first protection checkpoint deadline expired, archivecfb89c68/20 actual load samples. X86 original diagnostic INFRA180s/archive4ed8ff67. Original5s6s and all permanent calls/assertions intact. ' + result + '\n',
    '- **Current P5 source:**':'- **Current P5 source:** Root codeca81/product0959 +final error fixturee9/observer02 +one separate-submit functional deadline. Existing real reuse/race3PASS and changed errorGREEN1 retained. New author source984f (Core sole fill-test/coordination lease from Root047596) adds exact finite candidateca2aaa0e, all17 old non-observer defs held, no src/scripts/other-test change. Full official delta staticGREEN0/e0dba240; same combined source review/release pending, not Root-integrated yet. ' + result + '\n',
    '| Phase5 full closure |':'| Phase5 full closure | Root Codex01a20925 / win-naji | DraftPR216/rootcodeca81. Native first protection checkpoint deadline expires; x86 original and broad A66 attempts INFRA/no summary, all archivedclean. A66 archive76c49c6f and measured known-hang workflow refusal control retained; fullA acceptance OPEN. New finite observer984f delta staticGREEN/e0dba240; SAME review/release then directed current x86/test3+load before broad qualification. All18/full gates/mutations/merge/release/deploy OPEN. |\n',
}
for prefix, value in replacements.items():
    index, = [i for i, row in enumerate(rows) if row.startswith(prefix)]
    rows[index] = value
assert path.read_bytes() == raw
path.write_text(''.join(rows), encoding='utf-8', newline='\n')
path = ROOT / 'docs/evidence/phase-5/report.md'
raw = path.read_bytes()
rows = raw.decode('utf-8').splitlines(keepends=True)
index, = [i for i, row in enumerate(rows) if row.startswith('Current checkpoint (2026-11-24):')]
rows[index] = rows[index].rstrip('\n') + ' ' + result + '\n'
assert path.read_bytes() == raw
path.write_text(''.join(rows), encoding='utf-8', newline='\n')
path = ROOT / 'docs/spec/mistakes-ledger.md'
raw = path.read_bytes()
addition = ('\n\n### KNOWN-CONSUMER-HANG-BEFORE-BROAD-QUALIFICATION-20261125\n\n'
    'Root launched current full tool-selected A66 even though its same-product original '
    'fill-protection consumer had already ended INFRA after the standalone180s window. '
    'The broad attempt advanced into that exact consumer, emitted its original30s watchdog '
    'and120s faulthandler, then remained incomplete. The receipt source-observation '
    f'interval was {interval:.0f}s (not pure pytest or CPU duration); one owned Docker '
    'container was eventually stopped through the frozen official Gate after preserving '
    'its exact label/CID/state/logs. Early stop was not predeclared; receipt3/process137/'
    'archive76c49c6f and all original partial failures are retained, with NO fabricated '
    'summary or individual/whole qualification. Frozen/container cleanup is verified. '
    'The workflow now checks the recorded current INFRA consumer and actual src/scripts '
    'equality BEFORE creating a frozen tree: if its required scope includes that consumer '
    'and product inputs are unchanged, it refuses KNOWN_CONSUMER_HANG until a directed '
    'current consumer terminates. It never drops selectors or substitutes a diagnostic '
    'for qualification. Actual refusal control left the original receipt byte-identical '
    'and created no tree or runtime. Reuse this guard rather than another broad attempt '
    'before the actual hanging path is repaired/measured. This is a workflow resource '
    'guard, not in-process code/DATA authentication or a product safety waiver.\n')
assert path.read_bytes() == raw
path.write_text(raw.decode('utf-8') + addition, encoding='utf-8', newline='\n')
c.pipeline(ROOT, 'docs: preserve stalled A66 and prevent broad reruns of known hanging consumer', ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md', 'docs/spec/mistakes-ledger.md'], 'HEAD:claude/p5-path-merge', g.runner, expected_head=head)
new = g.git(ROOT, 'rev-parse', 'HEAD')
path = AREA / 'current-v7.json'
value = json.loads(path.read_text())
value.update(p5_root_head=new, p5_live_runtime_jobs=0, p5_current_A66={'label':'P5-CURRENT-ca81e1-A', 'head':'ca81e128c7c1bef6424b0896d84cce84eaa309b0', 'state':'TERMINAL_INFRA_KNOWN_CONSUMER_HANG', 'receipt_exit':3, 'process_exit':137, 'source_observation_interval_s':interval, 'archive':archive, 'owned_cleanup':True, 'original_gate_summary_present':False, 'known_hang_guard_control':'ACTUAL_REFUSAL_NO_NEW_RUNTIME'}, root_latest_sync={'session':3451,'terminal':True,'exit':1,'result':'LOCK_HELD_NO_OVERRIDE'}, next='Source984f SAME review/release, then one changed directed original consumer x86/test3+load before broad qualification. Full scope/all18 unchanged.', updated_utc=datetime.now(timezone.utc).isoformat())
path.write_text(json.dumps(value, indent=2)+'\n', encoding='utf-8')
for name in ('record_A_infra_and_guard_20261125.py','workflow_current_ca81_A_20261125.py','stop_owned_current_A_hang_20261125.py','configure_prelude_runs_20261125.py'):
    (CANON / '.cache/p5-closure-20261123' / name).write_bytes((ROOT / '.cache/p5-closure-20261123' / name).read_bytes())
print(json.dumps({'head':new, 'A66':'TERMINAL_INFRA', 'archive':archive, 'guard':'ACTUAL_REFUSAL', 'receipt_interval_s':interval, 'phase_acceptance':False}))
