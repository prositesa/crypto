from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import re

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
H = '911f2b47e71d120d10cf99f13239b32a5f279834'

def module(name, path):
    s = importlib.util.spec_from_file_location(name, path)
    v = importlib.util.module_from_spec(s)
    s.loader.exec_module(v)
    return v

g = module('query_static_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('query_static_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == H and not g.git(R, 'status', '--porcelain')
area = A / 'integrated-p5-current/PG-P5-QER-911f2b'
pg, archive = (json.loads((area / name).read_text()) for name in ('result.json', 'archive.json'))
assert pg['head'] == H and pg['exit'] == 0 and json.loads((area / 'cleanup.json').read_text())['removed']
stdout = (area / 'stdout.txt').read_text()
paths_b = json.loads(re.search(r'PREGATE-AFFECTED (\[[^\n]*\])', stdout)[1])
paths_a = json.loads(re.search(r'PREGATE-LEG-A (\[[^\n]*\])', stdout)[1])
assert len(paths_b) == 46 and len(paths_a) == 2
raw = (R / '.cache/p5-closure-20261123/review/p5-financial-8314.json').read_bytes()
review, digest = json.loads(raw), hashlib.sha256(raw).hexdigest()
assert review['head'] == H and review['status'] == 'CLOSED0_SOURCE_REVIEW_ONLY' and review['combined_source_review_complete'] and not review['findings']
msg = ('Current911f combined QUERY codec/verified-predecessor replay plus4 real operational lifecycle controls: actual full frozen static GREEN0, tool-selected46B/2A, archive' + archive['sha256'] + ', owned freeze removed. SAME combined exact source/test review CLOSED0/' + digest + '. Current46B/2A and previous broader/full-phase acceptance scopes remain runtime debt. Original strict Evidence/default/money/FULL/physical ownership, replay/audit/effect verification, unknown/foreign/rollback fallback and cover5s remain. Root RUN CLAIM DIAG-P5-QER-911f2b CODEC/LIFE/B/NB: actual note codec controls, four genuine busy/cancel/close/startup-separation tests, original unchanged Fill x86 and P5test3. Current _sync/predecessor eligibility changed reached inputs, so rerun NEW4 own/foreign/rollback genuine controls as well; previous GREEN4 remains preserved. Broader affected coverage still required before qualification. Each run uses its own clean detached frozen source and official diagnostic receipt, capacity census, terminal archive and owned cleanup. CODEC/B host observation180s, LIFE4case window600s after actual pytest marker; these are outer observation windows, never product clocks. Native load uses bounded read-only cat during actual receipt. No current runtime/normal-cover acceptance claimed. All18/affected/broader gates/mutations/final merged-tree qualification/review/verifiedmerge/release/deploy OPEN.')
replacements = {
    '- **P5-VERIFIED-SOURCE-UNION-': '- **P5-VERIFIED-SOURCE-UNION-20261125:** Current911f QUERY codec/predecessor+4 genuine lifecycle controls full frozen static46B/2A and SAME C0 GREEN. Changed codec/lifecycle/Fill x86/test3 diagnostics next.\n',
    '- **P5-PR216-CURRENT-MAIN-DOC-UNION-': '- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Current911f static46B/2A and combined source/test C0 GREEN; Root actual changed diagnostics claimed, final merged-source/fullphase/release/deploy OPEN.\n',
    '- **Current P5 source:**': '- **Current P5 source:** ' + msg + '\n',
    '| Phase5 full closure |': '| Phase5 full closure | Root Codex01a20925 / win-naji | Current911f static46B/2A/SAME C0 GREEN. Changed codec/LIFE4/Fill x86/test3 diagnostic claim; all18/full final train OPEN. |\n',
    '| P5-FILL-PROTECTION-20261124 |': '| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / win-naji | Current911f static/C0 GREEN, original Fill x86/test3 and real codec/lifecycle diagnostics next. Cover5s held, no current protection pass. |\n',
}
p = R / 'docs/HANDOFF.md'
before = p.read_bytes()
rows = before.decode().splitlines(keepends=True)
for prefix, value in replacements.items():
    i, = [i for i, row in enumerate(rows) if row.startswith(prefix)]
    rows[i] = value
assert p.read_bytes() == before
p.write_text(''.join(rows), newline='\n')
p = R / 'docs/evidence/phase-5/report.md'
rows = p.read_text().splitlines(keepends=True)
i, = [i for i, row in enumerate(rows) if row.startswith('Current checkpoint (2026-11-24):')]
rows[i] = 'Current checkpoint (2026-11-24): ' + msg + '\n'
p.write_text(''.join(rows), newline='\n')
c.pipeline(R, 'docs: record exact query repair gates and real runtime claims', ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'], 'HEAD:claude/p5-path-merge', g.runner, expected_head=H)
head = g.git(R, 'rev-parse', 'HEAD')
p = A / 'current-v7.json'
v = json.loads(p.read_text())
assert v['p5_root_head'] == H
v.update(p5_root_head=head, p5_query_evidence_static=dict(head=H, exit=0, B=paths_b, A=paths_a, archive_sha256=archive['sha256'], frozen_removed=True), p5_query_evidence_review=dict(head=H, sha256=digest, status=review['status']), p5_query_evidence_runs=dict(head=H, state='CLAIMED_NOT_STARTED', labels=['DIAG-P5-QER-911f2b-' + s for s in ('CODEC', 'NEW4', 'LIFE', 'B', 'NB')]), updated_utc=datetime.now(timezone.utc).isoformat())
v['p5_query_evidence_lifecycle_combined']['independent_review'] = review['status']
p.write_text(json.dumps(v, indent=2) + '\n')
for name in (Path(__file__).name, 'configure_causal_observer_runs_20261125.py', 'prepare_causal_observer_runs_20261125.py', 'publish_current_p5_state_20261125.py', 'preserve_source_packet.py'):
    (C / '.cache/p5-closure-20261123' / name).write_bytes((R / '.cache/p5-closure-20261123' / name).read_bytes())
print(json.dumps(dict(head=head, source=H, B=len(paths_b), A=len(paths_a), phase_acceptance=False)))
