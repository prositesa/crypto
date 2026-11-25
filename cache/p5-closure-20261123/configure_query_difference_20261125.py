from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import importlib.util
import json
import re
import sys

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
H = '19625064b8875e5b2e80fdce07e5a45374261770'
PRODUCT = '911f2b47e71d120d10cf99f13239b32a5f279834'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

g = module('difference_config_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('difference_config_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == H and not g.git(R, 'status', '--porcelain')
assert not g.git(R, 'diff', '--name-only', PRODUCT, H, '--', 'src', 'scripts')
area = A / 'integrated-p5-current/PG-P5-QUERYDIFF-196250'
pg = json.loads((area / 'result.json').read_text())
assert pg['head'] == H and pg['exit'] == 0 and json.loads((area / 'cleanup.json').read_text())['removed']
archive = json.loads((area / 'archive.json').read_text())
stdout = (area / 'stdout.txt').read_text()
b = json.loads(re.search(r'PREGATE-AFFECTED (\[[^\n]*\])', stdout)[1])
a = json.loads(re.search(r'PREGATE-LEG-A (\[[^\n]*\])', stdout)[1])
proof = json.loads((A / 'query-difference-observer-20261125/source-proof.json').read_text())
assert proof['head'] == H and proof['clean']
review_path = A / 'query-difference-observer-20261125/root-direct-review.json'
review_raw = review_path.read_bytes()
review = json.loads(review_raw)
assert review['head'] == H and review['product_head'] == PRODUCT and not review['findings']
config = json.loads((R / '.cache/p5-query-evidence-runs-911f2b-20261125/B.json').read_text())
old_review_raw = Path(config['review_path']).read_bytes()
assert hashlib.sha256(old_review_raw).hexdigest() == review['unchanged_product_review_sha256']
assert json.loads(old_review_raw)['head'] == PRODUCT
config.update(head=H, source=str(R), context_reference=PRODUCT, pg_result=str(area / 'result.json'), review_path=str(review_path), review_sha256=hashlib.sha256(review_raw).hexdigest(), expected_source_changes=[], expected_test_changes=sorted(row['path'] for row in proof['paths']), test_sha256=hashlib.sha256((R / 'tests/unit/service/test_native_paper_fill_protection.py').read_bytes()).hexdigest())
out = R / '.cache/p5-query-difference-runs-196250-20261125'
out.mkdir(exist_ok=False)
monitor = (R / '.cache/p5-prelude-runs-984f1fa5/monitor-B.py').read_text()
old_head, = [s for s in monitor.splitlines() if s.startswith('head = ')]
labels = []
for suffix, nodes in (
    ('B', ['tests/unit/service/test_native_paper_fill_protection.py::test_delayed_fill_reaches_durable_cover_or_flat']),
    ('CLOSE', ['tests/unit/service/test_native_paper_query_lifecycle.py::test_source_close_joins_the_real_delivery_read_loan_without_clearing_debt']),
):
    label = 'DIAG-P5-QUERYDIFF-196250-' + suffix
    labels.append(label)
    value = dict(config, target='x86', label=label, nodes=nodes)
    (out / (suffix + '.json')).write_text(json.dumps(value, indent=2) + '\n')
    code = monitor.replace("label = 'DIAG-P5-PRELUDE-984f1fa5-B'", 'label = ' + repr(label)).replace(old_head, 'head = ' + repr(H))
    ast.parse(code)
    (out / ('monitor-' + suffix + '.py')).write_text(code, newline='\n')
msg = ('Current196250 test-only observer/corrected close fixture full frozen static GREEN0, affected B' + str(len(b)) + '/A' + str(len(a)) + '/archive' + archive['sha256'] + ', owned freeze removed. Root direct test-diagnostic review pins196250 and unchanged product source911f/SAME C0262f2ba5; final independent integrated review remains OPEN. Root claims TWO actual x86 diagnostics ' + ','.join(labels) + ': original Fill produces the first actual bounded typed-result field difference after horizon, and corrected genuine Source.close case observes original cursor/raw debt using preclose VenueScope DATA. Each own detached clean tree/official diagnostic receipt/capacity/180s process observation/terminal archive/owned cleanup; original product clocks5s6s unchanged. Previous CODEC12/NEW4four/cancel1 GREEN and original REDs retained, no unchanged product regression replay. Normal sync automatic19 COMPLETE0 at09:42:21UTC/up286/down0/conflicts0/main e970179a, original refused174329 deletions/drift5 retained; no deletion override/deploy/alignment claim. Native foreign holder still requires actual terminal before retry. All18/current and prior broader gates/mutations/final source integration/review/merge/release/deploy OPEN.')
p = R / 'docs/HANDOFF.md'
raw = p.read_bytes()
rows = raw.decode().splitlines(keepends=True)
for prefix, value in {
    '- **Current P5 source:**': '- **Current P5 source:** ' + msg + '\n',
    '| Phase5 full closure |': '| Phase5 full closure | Root Codex01a20925 / win-naji | Current196250 test-only static GREEN; actual field-difference/Source.close x86 diagnostics claimed, product911f unchanged; all18OPEN. |\n',
}.items():
    i, = [i for i, row in enumerate(rows) if row.startswith(prefix)]
    rows[i] = value
assert p.read_bytes() == raw
p.write_text(''.join(rows), newline='\n')
p = R / 'docs/evidence/phase-5/report.md'
rows = p.read_text().splitlines(keepends=True)
i, = [i for i, row in enumerate(rows) if row.startswith('Current checkpoint (2026-11-24):')]
rows[i] = 'Current checkpoint (2026-11-24): ' + msg + '\n'
p.write_text(''.join(rows), newline='\n')
c.pipeline(R, 'docs: bind actual query difference and close regression to frozen source', ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'], 'HEAD:claude/p5-path-merge', g.runner, expected_head=H)
head = g.git(R, 'rev-parse', 'HEAD')
p = A / 'current-v7.json'
v = json.loads(p.read_text())
assert v['p5_root_head'] == H
v.update(p5_root_head=head, p5_query_difference_static=dict(head=H, exit=0, B=b, A=a, archive_sha256=archive['sha256'], frozen_removed=True), p5_query_difference_runs=dict(head=H, state='CLAIMED_NOT_STARTED', labels=labels, configs=str(out)), p5_result_sync=dict(session=68743, terminal=True, exit=0, actual_attempt=19, progress_path=str(A / 'sync-history-delivery-terminal-20261125/progress.json'), full_alignment_or_deployment=False), updated_utc=datetime.now(timezone.utc).isoformat())
p.write_text(json.dumps(v, indent=2) + '\n')
for name in (Path(__file__).name, 'extract_source_reuse_after.py', 'publish_current_p5_state_20261125.py'):
    (C / '.cache/p5-closure-20261123' / name).write_bytes((R / '.cache/p5-closure-20261123' / name).read_bytes())
print(json.dumps(dict(head=head, source=H, B=len(b), A=len(a), configs=str(out), phase_acceptance=False)))
