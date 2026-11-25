from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
H = 'd62a92644cfe9334328df94a4fc113c4ca1370a4'
A = C / '.cache/integration/p5-continuity-20261124'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

g = module('causal_static_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('causal_static_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == H and not g.git(R, 'status', '--porcelain')
area = A / 'integrated-p5-current/PG-P5-CAUSAL-OBSERVERS-d62a92'
pg = json.loads((area / 'result.json').read_text())
archive = json.loads((area / 'archive.json').read_text())
assert pg['head'] == H and pg['exit'] == 0 and json.loads((area / 'cleanup.json').read_text())['removed']
stdout = (area / 'stdout.txt').read_text()
assert 'PREGATE-LEG-A []' in stdout
assert 'leg B on the 2 affected paths:' in stdout
path = R / '.cache/p5-closure-20261123/review/p5-financial-8314.json'
raw = path.read_bytes()
review = json.loads(raw)
digest = hashlib.sha256(raw).hexdigest()
assert review['head'] == H and review['status'] == 'CLOSED0_SOURCE_REVIEW_ONLY'
assert not review['findings'] and review['combined_source_review_complete']
assert digest == '80f43f997784479d9fd8619fe4f957380891159f762a3f16bcf0925f3a56c05a'
message = (
    'Current d62a9264 has two causal test observers only; all product/src/scripts exact b2dcca. '
    'Actual frozen full static delta GREEN0/B2/Aempty/fence0, archive ' + archive['sha256'] + ', owned frozen removed. '
    'SAME actual source C0 CLOSED0/80f43f99; earlier CACHE advisory ac9f4048 preserved separately. '
    'ROOT RUN CLAIM: fresh DIAG-P5-CAUSE-d62a92-NEW4/B/NB, diagnostic only, original scenarios and deadlines held; '
    'x86 Root4/global6 capacity measured before each dispatch; native P5 test3 only with actual readonly router load, '
    'no other target or product tests. No runtime result yet. Finite same-subject original quality/H5 returns '
    'and synchronous per-thread Profile1/6/1/top20 expose actual refusal facts/CPU, not new authority or speedup. '
    'Original5s/6s/currentness/FULL guards remain; caps/faults/unreached UNKNOWN and observer overhead NOT_ISOLATED. '
    'Prior b2 NEW4 RED4 stale/nohang, x86 accepted-protection position-verification stage expiry, '
    'native4.640346s preGuard then initial checkpoint expiry remain archived; no old GREEN replay. '
    'All18, original broader B/A obligations, full Linux/native, hardening, mutations, final integrated review, '
    'verified merge, release and deployment OPEN.'
)
prefixes = {
    '- **P5-FUNCTIONAL-SUBMIT-ACTION-BUDGET-': '- **P5-FUNCTIONAL-SUBMIT-ACTION-BUDGET-20261125:** Existing separate settings/submit budget repair held; original protection5s/SYSTEM6s and freshness unchanged. Latest actual source/results below.\n',
    '- **P5-VERIFIED-SOURCE-UNION-': '- **P5-VERIFIED-SOURCE-UNION-20261125:** Product42f4, finite observerd209, three real repairs b2dcca, and causal test observers d62a9264 are preserved as exact source layers in canonical continuity proofs. No later product bytes changed.\n',
    '- **P5-PR216-CURRENT-MAIN-DOC-UNION-': '- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Draft PR216 current actual code d62a9264, source static/C0 terminal; current diagnostics next. Required final integration with main, full gates, verified merge/release/deploy remain OPEN.\n',
    '- **P5-SYSTEM-SOURCE-REUSE-CURRENT-': '- **P5-SYSTEM-SOURCE-REUSE-CURRENT-20261124:** Earlier bounded SYSTEM reuse/race/error controls retained only on their source. Current primary-source NEW4 b2 RED4 STALE_MARKET_DATA/nohang; actual quality/H5 route unknown. Causal observerd62 static/C0 GREEN, new current directed result pending.\n',
    '- **Current P5 source:**': '- **Current P5 source:** ' + message + '\n',
}
for prefix in ('| Phase5 full closure |', '| P5-FILL-PROTECTION-20261124 |', '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |', '| P5-JOURNAL-OWN-FULL-LATENCY-CACHE |'):
    prefixes[prefix] = prefix + ' Root Codex01a20925 / NAJI | ' + message + ' |\n'
path = R / 'docs/HANDOFF.md'
lines = path.read_text().splitlines(keepends=True)
for prefix, replacement in prefixes.items():
    index, = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    lines[index] = replacement
path.write_text(''.join(lines), newline='\n')
path = R / 'docs/evidence/phase-5/report.md'
lines = path.read_text().splitlines(keepends=True)
index, = [i for i, line in enumerate(lines) if line.startswith('Current checkpoint (2026-11-24):')]
lines[index] = 'Current checkpoint (2026-11-24): ' + message + '\n'
path.write_text(''.join(lines), newline='\n')
c.pipeline(R, 'docs: record causal observer gates and exact directed-run claim', ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'], 'HEAD:claude/p5-path-merge', g.runner, expected_head=H)
head = g.git(R, 'rev-parse', 'HEAD')
path = A / 'current-v7.json'
value = json.loads(path.read_text())
value.update(p5_root_head=head, p5_causal_observer_static={'head':H, 'exit':0, 'B':2, 'A':[], 'archive_sha256':archive['sha256'], 'frozen_removed':True}, p5_causal_observer_review={'head':H, 'sha256':digest, 'status':'CLOSED0_SOURCE_REVIEW_ONLY'}, p5_causal_observer_runs={'head':H, 'state':'CLAIMED_NOT_STARTED', 'labels':['DIAG-P5-CAUSE-d62a92-' + suffix for suffix in ('NEW4', 'B', 'NB')]}, updated_utc=datetime.now(timezone.utc).isoformat())
path.write_text(json.dumps(value, indent=2) + '\n')
(C / '.cache/p5-closure-20261123/record_causal_static_20261125.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps({'root':head, 'source':H, 'static':0, 'review_sha256':digest, 'phase_acceptance':False}))
