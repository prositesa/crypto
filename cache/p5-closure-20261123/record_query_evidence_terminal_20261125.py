from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import importlib.util
import json

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
SOURCE = '911f2b47e71d120d10cf99f13239b32a5f279834'
BEFORE = '97af1fd430ef904b4a5aad6479354000d7da358b'
TARGET = 'tests/unit/service/test_native_paper_query_lifecycle.py'

def module(name, path):
    s = importlib.util.spec_from_file_location(name, path)
    v = importlib.util.module_from_spec(s)
    s.loader.exec_module(v)
    return v

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

g = module('query_terminal_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('query_terminal_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == BEFORE
assert g.git(R, 'diff', '--name-only').splitlines() == [TARGET]
ast.parse((R / TARGET).read_bytes())
results = []
for suffix in ('CODEC', 'NEW4', 'LIFE', 'B', 'NB'):
    label = 'DIAG-P5-QER-911f2b-' + suffix
    area = A / 'writer-cost-baseline' / label
    receipt = json.loads((C / '.cache/integration/receipts' / (label + '.json')).read_text())
    cleanup = json.loads((area / 'cleanup.json').read_text())
    assert receipt['state'] == 'TERMINAL' and receipt['before']['head'] == SOURCE
    assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and cleanup['removed']
    row = dict(label=label, exit=receipt['exit'], archive=json.loads((area / 'archive.json').read_text()), cleanup=cleanup)
    if suffix == 'NB':
        row['busy'] = json.loads((area / 'busy-refusal-proof.json').read_text())
        assert not row['busy']['pytest_started']
    else:
        row['summary'] = json.loads((area / 'terminal-summary.json').read_text())
    results.append(row)
out = A / 'query-evidence-terminal-20261125'
out.mkdir(exist_ok=False)
(out / 'results.json').write_text(json.dumps(results, indent=2) + '\n')
msg = ('Current911f diagnostics all TERMINAL/archived/owned cleanup: CODEC12GREEN/.78s/archivebfbea35f, NEW4 own/foreign/rollback4GREEN/105.81s/archive084baa1b. Original Fill x86RED1/31.92s/archivec7e594eb: prior canonical Evidence error passed, actual _check_primary_query2893 now refuses non-None actual result versus selected committed Saved canonical whole-result; fingerprint9161dd88. Protection returned2.01383s, later trade/query failed3.40112s; not whole-cover/QUERY acceptance or isolated speedup. LIFE1GREEN(actual caller cancel/join/debt)+3RED/95.02s/archive5d898957: two positive cases same whole-result mismatch; Source.close passed expected closed error/join/reaped assertions then test helper reopened plans._owned afterclose at775, PAPER_PLAN_OWNERS_CHANGED. Root fixes ONLY test cursor scope retention: capture genuine VenueScope beforeclose and use original Paper.cursor with that DATA afterward; no Source authority reacquisition, no weakened assertion. Static/full qualifying runtime for this test repair still OPEN. Native attempt INFRA BUSY/no pytest/archive90b95cd4, foreign holder QUAL-OKX-4344AD-NATIVE-B-20261125T091402Z/pid4136/pgid4133/start33204122 preserved; no borrow/kill/lock change. Three load samples span this refused attempt, NOT a native pytest or causal native performance proof. Core CACHE claim paper.py/paper_risk.py for actual producer/served-Saved result cause; only if source cannot prove field delta, bounded failure-only Fill-test capture, original call/error/money/FULL/concurrency/deadlines held, no profiler/fake data/validator tolerance. Root sole runtime. All18/46B2A/previous broader gates/mutations/final merged-tree qualification/review/merge/release/deploy OPEN.')
replacements = {
    '- **Current P5 source:**': '- **Current P5 source:** ' + msg + '\n',
    '- **P5-VERIFIED-SOURCE-UNION-': '- **P5-VERIFIED-SOURCE-UNION-20261125:** Current911f actual CODEC12/NEW4four GREEN, Fill actual whole-result compare RED, LIFE1GREEN3RED with one test cursor-scope repair; nativeBUSY no pytest. All archives/ownedcleanup complete, Core actual difference measurement next, all18OPEN.\n',
    '- **P5-PR216-CURRENT-MAIN-DOC-UNION-': '- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Current911f diagnostics archived; actual canonical result mismatch remains, nativeBUSY no run. Root small test scope fix, Core disjoint measured result repair claim. Final merged-tree train/all18/merge/release/deploy OPEN.\n',
    '| Phase5 full closure |': '| Phase5 full closure | Root Codex01a20925 / win-naji | CODEC12/NEW4four GREEN; Fill result mismatch RED, LIFE1GREEN3RED, native BUSY no test. Root test cursor-scope repair, Core actual difference measurement next; all18OPEN. |\n',
    '| P5-FILL-PROTECTION-20261124 |': '| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / win-naji | All911f runs terminal/archived; actual x86 protection2.01383s but QUERY whole-result comparison RED. Nativetest3 busy foreign QUAL-OKX; no native acceptance. |\n',
    '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |': '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / win-naji; Core CACHE author | Claim actual QUERY canonical whole-result mismatch at paper_risk2893 after new journal codec passes. Lease paper.py/paper_risk.py; optional failure-only Fill-test measurement if actual difference not source-proven. No weakening real committed-Saved/currentness/money/ownership/deadlines; no author runtime. |\n',
    '| P5-JOURNAL-OWN-FULL-LATENCY-CACHE |': '| P5-JOURNAL-OWN-FULL-LATENCY-CACHE | Root Codex01a20925 / win-naji | SourceReuse4cases adopted and actual LIFE run archived5d898957: cancel1GREEN, positives2 same QUERY mismatch, close1 fixture failure after physical cleanup from reopening closed plans owner. Root genuine preclose scope retention fixes test only; runtime proof OPEN. |\n',
}
p = R / 'docs/HANDOFF.md'
raw = p.read_bytes()
rows = raw.decode().splitlines(keepends=True)
for prefix, value in replacements.items():
    i, = [i for i, row in enumerate(rows) if row.startswith(prefix)]
    rows[i] = value
assert p.read_bytes() == raw
p.write_text(''.join(rows), newline='\n')
p = R / 'docs/evidence/phase-5/report.md'
rows = p.read_text().splitlines(keepends=True)
i, = [i for i, row in enumerate(rows) if row.startswith('Current checkpoint (2026-11-24):')]
rows[i] = 'Current checkpoint (2026-11-24): ' + msg + '\n'
p.write_text(''.join(rows), newline='\n')
p = R / 'docs/spec/mistakes-ledger.md'
p.write_text(p.read_text() + '\n\n### 2026-11-25 — Observe retained durable DATA after closing its Source\n\nThe real Source.close control correctly reached its closed read error and physically joined/reaped its operational child, but its final cursor assertion called plans._owned after Source.close. The original owner lifetime refusal was correct; the fixture caused PAPER_PLAN_OWNERS_CHANGED before observing the durable cursor. Retain the genuine VenueScope DATA obtained before close and read the original Paper.cursor with it afterward. Keep the same cursor/raw debt/FAULTED/resource assertions, closed error and real owner guards. The existing close case is the regression; its runtime result remains OPEN until rerun. Original RED log and source location are archived with the repair.\n', newline='\n')
files = [TARGET, 'docs/HANDOFF.md', 'docs/evidence/phase-5/report.md', 'docs/spec/mistakes-ledger.md']
assert set(g.git(R, 'diff', '--name-only').splitlines()) == set(files)
c.pipeline(R, 'test: retain real scope for cursor checks after source close', files, 'HEAD:claude/p5-path-merge', g.runner, expected_head=BEFORE)
head = g.git(R, 'rev-parse', 'HEAD')
proof = dict(base=SOURCE, head=head, clean=not bool(g.git(R, 'status', '--porcelain')), paths=[dict(path=TARGET, sha256=sha((R / TARGET).read_bytes()))], root_direct_review='Small actual test lifetime fixture correction; original functional assertions in close case retained, no source change; runtime OPEN', runtime=False)
(out / 'scope-fixture-proof.json').write_text(json.dumps(proof, indent=2) + '\n')
p = A / 'current-v7.json'
v = json.loads(p.read_text())
assert v['p5_root_head'] == BEFORE and v['p5_current_root_code_head'] == SOURCE
v.update(p5_root_head=head, p5_current_root_code_head=head, p5_delivery_scope_fixture_union=proof, p5_current_diagnostics=dict(head=SOURCE, all_terminal=True, scope='DIAGNOSTIC_NOT_QUALIFYING', results_file=str(out / 'results.json')), p5_live_runtime_jobs=0, p5_current_block='Actual query canonical whole-result mismatch; native attempt busy no pytest, test cursor preclose DATA repair runtime OPEN', next='Core exact actual result-difference capture/source repair, Root small close-fixture static and actual close regression; retry native only after actual foreign holder terminal. All18OPEN.', updated_utc=datetime.now(timezone.utc).isoformat())
v['p5_query_evidence_runs'].update(state='ALL_TERMINAL_ARCHIVED_OWNED_CLEANUP', results_path=str(out / 'results.json'))
p.write_text(json.dumps(v, indent=2) + '\n')
(C / '.cache/p5-closure-20261123' / Path(__file__).name).write_bytes(Path(__file__).read_bytes())
print(json.dumps(dict(head=head, previous_source=SOURCE, all_terminal=True, phase_acceptance=False)))
