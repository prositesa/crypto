"""Record actual terminal diagnostics without turning INFRA into test acceptance."""
from datetime import datetime, timezone
from pathlib import Path
import importlib.util
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
AREA = CANON / '.cache/integration/p5-continuity-20261124'
SOURCE = 'ca81e128c7c1bef6424b0896d84cce84eaa309b0'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

g = module('terminal_ca_git', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('terminal_ca_commit', CANON / '_wf/codex-01a20b61/checked_commit.py')
head = g.git(ROOT, 'rev-parse', 'HEAD')
assert head == 'aa47c6464ac28a630c2c6e4d0c612575f0ca6b62'
assert not g.git(ROOT, 'status', '--porcelain')
assert not g.git(ROOT, 'diff', '--name-only', SOURCE, head, '--', '.', ':(exclude)docs/**')
baseline = AREA / 'writer-cost-baseline'
nb = baseline / 'DIAG-P5-CURRENT-ca81e1-NB'
b = baseline / 'DIAG-P5-CURRENT-ca81e1-B'
native = json.loads((nb / 'terminal-summary.json').read_text())
measured = json.loads((nb / 'after-measured.json').read_text())
assert native['head'] == SOURCE and native['complete'] and native['router']['removed']
assert native['steps']['pytest-B']['exit'] == 1
assert measured['plan_return_probe']['success_returns'] == [1, 1, 1]
assert measured['plan_return_probe']['none_returns'] == [0, 0, 0]
assert measured['event_kinds'] == ['initial_settings']
assert json.loads((b / 'qualification-refused.json').read_text())['qualified'] is False
assert json.loads((b / 'cleanup.json').read_text())['original_gate_summary_present'] is False
for folder, digest in ((nb, 'cfb89c6839b79431eb1d18073c17ff8ff25ba40985f7df07e238f5df194b444a'), (b, '4ed8ff67fd2bf1664364150c314eb66c163e63c13a375bde2aecc066326aa172')):
    assert json.loads((folder / 'archive.json').read_text())['sha256'] == digest
    assert json.loads((folder / 'cleanup.json').read_text())['removed']

terminal = ('Exactca81 original-consumer diagnostics are TERMINAL and owned cleanup complete. '
    'Native test3 RED1/109.11s pytest (runner113.4s), archivecfb89c68: actual plans.inputs/build/prices '
    'all returned success once, PRIMARY durable ACK/OBSERVED reached, committed TRADE reception then '
    'failed PAPER_PROTECTION_PHYSICAL_READ_DEADLINE_EXPIRED at first checkpoint read entry BEFORE '
    'Guard work. Protection-prelude cost is UNMEASURED; initialSYSTEM spans are not that cost. '
    'Twenty actual readonly concurrent router-load samples retained, global load is not causal attribution. '
    'X86 INFRA/process137/receipt3 after predeclared own180s observation stop, archive4ed8ff67; '
    'no Gate summary/final first-cause JSON, no fabricated result or phase credit. Original30s '
    'watchdog partial shows two PROTECT_STOP SYSTEM jobs but no retirement attribution. '
    'Full static GREEN0/B74A66/e5085d87 and combined sourceC0196f7399 remain source-only. '
    'Root retains source lease; Core prepares ONLY a finite CACHE protection-prelude observer proposal '
    'for actual TRADE commit/read_origin/checkpoint/decode cost and bounded retirement attribution. '
    'No product fix before measured cause, no5s6s extension. All18/whole gates/mutations/final '
    'review/verified merge/release/deploy OPEN.')
path = ROOT / 'docs/HANDOFF.md'
raw = path.read_bytes()
rows = raw.decode('utf-8').splitlines(keepends=True)
replacements = {
    '- **P5-FUNCTIONAL-SUBMIT-ACTION-BUDGET-': '- **P5-FUNCTIONAL-SUBMIT-ACTION-BUDGET-20261125:** One fresh existing functional deadline at the separate submit action fixes measured fixture budget sharing; every original statement/assertion and product5s6s/expiry held. ' + terminal + '\n',
    '- **P5-VERIFIED-SOURCE-UNION-': '- **P5-VERIFIED-SOURCE-UNION-20261125:** Product0959/final SYSTEM error fixturee9 and observer02 ordinarily integrated; all src/scripts match ec2 product. Actual real reuse/race3PASS and changed error custody/cleanupGREEN1/7a04fe3f retained. Runtimeca81 adds only one separate-submit functional budget, exact inverse proves all old calls/assertions held. Combined staticGREEN74B66A/e5085d87 and SAME sourceC0196f7399; actual latest diagnostics/remaining scope in current checkpoint above. Original source02 RED archivesd4f7/0576 and measured6.931s deadline expiry remain preserved, no unchanged checks replayed. All18/final acceptance OPEN.\n',
    '- **P5-PR216-CURRENT-MAIN-DOC-UNION-': '- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Draft https://github.com/prositesa/crypto/pull/216 carries runtimeca81. Earlier ordinary mainab9d merge resolved only four documentation conflicts; all premerge non-doc bytes held and full raw stages/history retained at canonical current-main-merge-20261125. Product0959/final error fixturee9/observer02 and one functional action budget are now integrated and combined source reviewedC0/staticGREEN74B66A. Current diagnostics remain RED/INFRA; PR is draft, no whole acceptance/auto-merge/final review/merge/release/deploy credit.\n',
    '- **P5-SYSTEM-SOURCE-REUSE-CURRENT-': '- **P5-SYSTEM-SOURCE-REUSE-CURRENT-20261124:** Product0959 and final functional error fixturee9 are integrated in Root runtimeca81. Real reuse/foreigncommit/ownrollback3PASS and changed error custody/cleanupGREEN1/7a04fe3f verified; exact current source combined static/sourceC0 held. Native now reaches PRIMARY ACK and committed TRADE but real protection checkpoint deadline expires. All source-helper leases returned, no author runtime; all18/full acceptance/merge/release/deploy OPEN.\n',
    '- **Current P5 source:**': '- **Current P5 source:** Runtimeca81/product0959 + final error fixturee9 + observer02 + one separate-submit functional budget. ErrorGREEN1 and real reuse/race3PASS retained. ' + terminal + '\n',
    '| Phase5 full closure |': '| Phase5 full closure | Root Codex01a20925 / win-naji | DraftPR216/runtimeca81 full static GREEN74B66A and combined sourceC0. Native now reaches real PRIMARY ACK/TRADE; first protection checkpoint deadline expires before Guard, prelude cost unmeasured. X86 own180s stop is INFRA/no summary. Both archivedclean cfb89c68/4ed8ff67; next finite observer then measured repair. All18/full gates/mutations/merge/release/deploy OPEN. |\n',
    '| P5-FILL-PROTECTION-20261124 |': '| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / win-naji | Currentca81 native plan3success/PRIMARY ACK/TRADE then checkpoint read deadline expired; protection prelude unmeasured. X86 INFRA180s/no summary. Both terminal/archivedclean; Core CACHE-only prelude observer, Root source lease until ACK. Real5s6s and all18 OPEN. |\n',
}
for prefix, value in replacements.items():
    indices = [i for i, row in enumerate(rows) if row.startswith(prefix)]
    assert len(indices) == 1, (prefix, indices)
    rows[indices[0]] = value
assert path.read_bytes() == raw
path.write_text(''.join(rows), encoding='utf-8', newline='\n')
path = ROOT / 'docs/evidence/phase-5/report.md'
raw = path.read_bytes()
rows = raw.decode('utf-8').splitlines(keepends=True)
index, = [i for i, row in enumerate(rows) if row.startswith('Current checkpoint (2026-11-24):')]
rows[index] = ('Current checkpoint (2026-11-24): Phase5 OPEN/all18 unaccepted. '
    'DraftPR216/runtimeca81 contains product0959, final functional SYSTEM error fixturee9, '
    'observer02 and one correct separate-submit functional budget. Actual real reuse/foreigncommit/'
    'rollback3PASS and changed error caseGREEN1/7a04fe3f retained. ' + terminal + '\n')
assert path.read_bytes() == raw
path.write_text(''.join(rows), encoding='utf-8', newline='\n')
c.pipeline(ROOT, 'docs: record current PAPER diagnostics and remaining protection prelude', ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'], 'HEAD:claude/p5-path-merge', g.runner, expected_head=head)
new = g.git(ROOT, 'rev-parse', 'HEAD')
path = AREA / 'current-v7.json'
value = json.loads(path.read_text())
value.update(p5_root_head=new, p5_runtime_source=SOURCE, p5_current_diagnostics={
    'native': {'label':native['label'], 'exit':1, 'pytest_seconds':109.11, 'runner_seconds':113.4, 'failure':'PAPER_PROTECTION_PHYSICAL_READ_DEADLINE_EXPIRED', 'plan_success_returns':[1,1,1], 'primary_ack':True, 'committed_trade':True, 'guard_reached':False, 'prelude_cost':'UNMEASURED', 'load_samples':20, 'archive':'cfb89c6839b79431eb1d18073c17ff8ff25ba40985f7df07e238f5df194b444a'},
    'x86': {'label':'DIAG-P5-CURRENT-ca81e1-B', 'receipt_exit':3, 'process_exit':137, 'verdict':'INFRA_NO_GATE_SUMMARY', 'own_predeclared_stop_seconds':180, 'archive':'4ed8ff67fd2bf1664364150c314eb66c163e63c13a375bde2aecc066326aa172'},
    'all_terminal':True, 'all_owned_cleanup':True, 'qualifying':False},
    p5_live_runtime_jobs=0, next='Review finite CACHE protection-prelude observer, claim/sync source before adoption, then changed official diagnostic with actual load. Preserve 5s6s; all18/whole gates/mutations/release/deploy OPEN.', phase_acceptance=False, updated_utc=datetime.now(timezone.utc).isoformat())
value['p5_latest_runtime']['observer_x86'] = value['p5_current_diagnostics']['x86']
value['p5_latest_runtime']['observer_native'] = value['p5_current_diagnostics']['native']
value['p5_current_source_union']['head'] = new
value['p5_carrier_pr']['head'] = new
value['p5_diagnostic_preparation']['core'].update(status='CACHE_ONLY_PROTECTION_PRELUDE_PROPOSAL', base=SOURCE, runtime_launched=False)
value['p5_diagnostic_preparation']['system_error'].update(status='SOURCE_RELEASED_ACTUAL_CHANGED_ERROR_GREEN1', runtime_launched=False)
path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
(CANON / '.cache/p5-closure-20261123/record_ca81_terminal_results_20261125.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps({'head':new, 'source':SOURCE, 'diagnostics':'TERMINAL_RED_AND_INFRA', 'owned_cleanup':True, 'phase_acceptance':False}))
