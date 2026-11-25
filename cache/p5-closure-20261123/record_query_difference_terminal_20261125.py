from pathlib import Path
from datetime import datetime, timezone
import importlib.util
import json

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
BEFORE = '11095a203a5df6ca733a235c0c4df8ab3ef8b79d'
SOURCE = '19625064b8875e5b2e80fdce07e5a45374261770'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

g = module('query_delta_terminal_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('query_delta_terminal_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == BEFORE and not g.git(R, 'status', '--porcelain')
results = []
for suffix in ('B', 'CLOSE'):
    label = 'DIAG-P5-QUERYDIFF-196250-' + suffix
    area = A / 'writer-cost-baseline' / label
    receipt = json.loads((C / '.cache/integration/receipts' / (label + '.json')).read_text())
    cleanup = json.loads((area / 'cleanup.json').read_text())
    assert receipt['state'] == 'TERMINAL' and receipt['before']['head'] == SOURCE
    assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and cleanup['removed']
    results.append(dict(label=label, exit=receipt['exit'], summary=json.loads((area / 'terminal-summary.json').read_text()), archive=json.loads((area / 'archive.json').read_text()), cleanup=cleanup))
delta = json.loads((A / 'writer-cost-baseline/DIAG-P5-QUERYDIFF-196250-B/after-measured.json').read_text())['primary_query_whole_result']
assert delta['status'] == 'COMPLETE' and delta['pending_nodes'] == 0 and delta['snapshot_drops'] == 0
assert delta['differences'] == [dict(path='$.snapshot.average_price', actual='82759.9', expected='82759.90')]
out = A / 'query-difference-terminal-20261125'
out.mkdir(exist_ok=False)
(out / 'results.json').write_text(json.dumps(dict(results=results, actual_query_difference=delta), indent=2) + '\n')
decision = ('P5-QUERY-SEMANTIC-MONEY-COMPARISON-20261125: measured complete actual result comparison31nodes/no tail/no drops has one field difference $.snapshot.average_price actual82759.9 versus expected82759.90, equal Decimal amount. Keep strict Evidence, actual committed-Saved/current scope/SENT/core projection, outcome/ownership/default/native-code/money checks, but compare validated typed results with existing declared financial semantics/canonical money rather than raw Decimal string quantum. Same amount must agree and true changed money/nonmoney fields must refuse. Prefer actual VenueResult/domain semantic equality only after reading its actual equality/validation/transient contracts; otherwise existing durable money codec on both sides. No generic string normalization/new serializer/cache/forgery fence/schema tolerance/guard deletion, no donor tests. Reuse genuine QUERY/Fill positives and meaningful existing persisted-input/recovery/money controls; new focused proof must reach changed real boundary. Core writes only paper_risk.py::_check_primary_query, other paths need Root ACK; no author runtime.')
msg = ('Current196250 two actual diagnostics TERMINAL/archived/owned cleanup. Corrected Source.close1GREEN/26.17s/archive1c351795: original closed error/actual loan+child retirement/FAULTED raw debt and unchanged durable cursor all pass. Fill diagnostic remains original RED1/runner29.7s/archive d3ed2e1a, same fingerprint9161dd88; COMPLETE actual typed comparison31nodes/0pending/0drops, exactly one average_price text difference82759.9 versus82759.90, actualSHA96649b9a/expected1f34cdea, DTOrefs cleared. This now proves the representation cause; no actual changed amount or performance/phase acceptance claimed. Root technical ACK ' + decision + ' Previous CODEC12/NEW4four/cancel1 passes and original failures retained; positive lifecycle cases still need actual QUERY repair. Foreign QUAL-OKX native receipt now actualTERMINAL0/PROVEN_CLEAN_AND_UNCHANGED; P5test3 available for changed-source native after repair. No current runtime jobs. All18/current and prior broader gates/mutations/final merged-tree qualification/independent review/merge/release/deploy OPEN.')
p = R / 'docs/HANDOFF.md'
raw = p.read_bytes()
rows = raw.decode().splitlines(keepends=True)
replacements = {
    '- **Current P5 source:**': '- **Current P5 source:** ' + msg + '\n',
    '| Phase5 full closure |': '| Phase5 full closure | Root Codex01a20925 / win-naji | Actual close1GREEN; query delta complete proves only equal amount with different Decimal string quantum. Core declared financial semantic comparison repair next, test3 now free; all18OPEN. |\n',
    '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |': '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / win-naji; Core CACHE author | ACK ' + decision + ' |\n',
    '| P5-JOURNAL-OWN-FULL-LATENCY-CACHE |': '| P5-JOURNAL-OWN-FULL-LATENCY-CACHE | Root Codex01a20925 / win-naji | Corrected genuine close1GREEN/26.17s/archive1c351795, original cancel1GREEN reused. Two positive lifecycle cases await actual QUERY semantic-money repair; no further test-author job. |\n',
}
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
c.pipeline(R, 'docs: record actual query Decimal representation cause and repair decision', ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'], 'HEAD:claude/p5-path-merge', g.runner, expected_head=BEFORE)
head = g.git(R, 'rev-parse', 'HEAD')
p = A / 'current-v7.json'
v = json.loads(p.read_text())
assert v['p5_root_head'] == BEFORE and v['p5_current_root_code_head'] == SOURCE
v.update(p5_root_head=head, p5_current_diagnostics=dict(head=SOURCE, all_terminal=True, scope='DIAGNOSTIC_NOT_QUALIFYING', results_file=str(out / 'results.json')), p5_live_runtime_jobs=0, p5_query_actual_difference=delta, p5_current_block='Only actual average_price Decimal text quantum differs; Core declared semantic-money comparison fix next', p5_native_foreign_holder='ACTUAL_TERMINAL0_PROVEN_CLEAN_AND_UNCHANGED', next='Core exact declared semantic-money comparison CACHE source fix/meaningful real controls, Root full frozen static/SAME source review then original Fill/lifecycle x86 and P5test3. All18OPEN.', updated_utc=datetime.now(timezone.utc).isoformat())
v['p5_query_difference_runs'].update(state='ALL_TERMINAL_ARCHIVED_OWNED_CLEANUP', results_path=str(out / 'results.json'))
p.write_text(json.dumps(v, indent=2) + '\n')
(C / '.cache/p5-closure-20261123' / Path(__file__).name).write_bytes(Path(__file__).read_bytes())
print(json.dumps(dict(head=head, actual_difference=delta['differences'], all_terminal=True, phase_acceptance=False)))
