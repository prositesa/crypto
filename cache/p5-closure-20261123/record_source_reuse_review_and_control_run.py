"""Publish exact current source review and Root's existing run ownership."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import importlib.util
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
COORD = ROOT / '.cache/market-data-recorder-20261124'
HEAD = 'ec2d3cea04b76ebaba0b2b26d5803f04dc272741'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

g = module('source_run_git', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('source_run_commit', CANON / '_wf/codex-01a20b61/checked_commit.py')
review_path = ROOT / '.cache/p5-closure-20261123/review/p5-financial-8314.json'
review = json.loads(review_path.read_text(encoding='utf-8'))
assert review['head'] == HEAD and not review['findings']
assert hashlib.sha256(review_path.read_bytes()).hexdigest() == 'fc2a6b26b24e4d4436f88f79f74161df8ec13b4d27986fca2fb1b743cefaac68'
pg = json.loads((CANON / '.cache/integration/p5-system-source-reuse-20261124/PG-P5-SOURCE-ec2d3c/result.json').read_text(encoding='utf-8'))
assert pg['head'] == HEAD and pg['exit'] == 0
label = 'DIAG-P5-SOURCE-ec2d3c-CONTROLS'
receipt = json.loads((CANON / '.cache/integration/receipts' / (label + '.json')).read_text(encoding='utf-8'))
assert receipt['before']['head'] == HEAD and receipt['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING'
note = ('- **P5-SYSTEM-SOURCE-REUSE-CURRENT-20261124:** Root owns actual runtime checks on '
    'reviewed source ec2d3cea04 (product 0959cfda, docs release 3b91ef01). Same independent review '
    'CLOSED0 fc2a6b26; full official static GREEN0 B15/Aempty, archive 108ab69f. Two Store files '
    'reuse validated source DATA only after the same Writer confirmed FULL and unchanged original '
    'post-sync/current financial coordinates; original fallback and all real safety remain. '
    'Two leased control files are released to Root. New behavioral controls register only their '
    'functional gate waits at 30000ms through actual audited configuration history; their explicit '
    'canonical byte oracle runs INSIDE the functional Writer job, so they are not performance evidence. '
    'Original timed consumer and product 5s/6s remain unchanged. Root started frozen Linux x86 '
    + label + '; actual result pending. Next: preserve terminal controls, then original consumer '
    'x86 and P5 test3 with actual router load against exact7e before archives 10c2c5c1/15e38339. '
    'Current import contracts 32 kept/0 broken and qualifying A23 are reused; no replay. '
    'Source remains separate from Root carrier until ordinary verified integration. All18 exits, '
    'whole affected gates, PAPER cover/emergency/FULL money, mutations, final merge/release/deploy OPEN.\n\n')
checkpoint = ('Current checkpoint (2026-11-24): Phase5 OPEN; all18 exits unaccepted. '
    'Root carrier source7e has full static GREEN B67/A66 (6613aea7), combined source review '
    'CLOSED0 (607f7db5), actual Linux import contracts32 kept/0 broken (d97480f7), and '
    'qualifying architecture A23 (ffc7470b); these bounded results remain reusable. '
    'Original exact7e before baselines failed on x86 (10c2c5c1) and native test3 (15e38339), '
    'with clean owned cleanup and12 actual router-load samples. Native initial SYSTEM TX2 '
    'exhausted the original6s; source capture ran twice per job. Separate sourceec2d3cea '
    '(product0959cfda) implements bounded same-Writer own-FULL source DATA reuse while preserving '
    'original post-sync/new-row verification, fallback, real safety and product5s/6s. '
    'Its exact full static B15/Aempty is GREEN (108ab69f) and same independent source review '
    'CLOSED0 (fc2a6b26). Root owns the frozen changed behavioral controls now running; their '
    'registered functional waits and in-job byte oracle are excluded from performance evidence. '
    'Original-consumer after measurement x86/native with load, whole required gates, mutations, '
    'final integration/review/verified merge/release/deployment and delegated closure approval remain OPEN.')

def update(repo):
    path = repo / 'docs/HANDOFF.md'
    before = path.read_bytes()
    text = before.decode('utf-8')
    obsolete = ('- **P5-CURRENT7E-BEFORE-TERMINAL-', '- **P5-CURRENT7E-FULL-STATIC-', '- **P5-CURRENT-CYCLE-AND-INITIAL-OBSERVER-UNION-')
    text = ''.join(line for line in text.splitlines(keepends=True) if not line.startswith(obsolete))
    assert '**P5-SYSTEM-SOURCE-REUSE-CURRENT-' not in text
    text = text.replace('# HANDOFF: current work\n\n', '# HANDOFF: current work\n\n' + note, 1)
    rows = text.splitlines(keepends=True)
    indices = [i for i, row in enumerate(rows) if row.startswith('| P5-FILL-PROTECTION-20261124 |')]
    assert len(indices) == 1
    rows[indices[0]] = '| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / win-naji | Separate reviewed source ec2d3c/product0959, full static0 B15/Aempty 108ab69f and C0 fc2a6b26. Frozen changed controls ec2d3c-CONTROLS running; original5s6s retained. Next original consumer x86/test3 plus load, actual causal controls, then ordinary integration/full gates. Before7e RED10c2/15e3 retained. All18 OPEN. |\n'
    assert path.read_bytes() == before
    path.write_text(''.join(rows), encoding='utf-8', newline='\n')
    path = repo / 'docs/evidence/phase-5/report.md'
    before = path.read_bytes()
    rows = before.decode('utf-8').splitlines(keepends=True)
    indices = [i for i, row in enumerate(rows) if row.startswith('Current checkpoint (2026-11-24):')]
    assert len(indices) == 1
    rows[indices[0]] = checkpoint + '\n'
    assert path.read_bytes() == before
    path.write_text(''.join(rows), encoding='utf-8', newline='\n')

assert not g.git(ROOT, 'status', '--porcelain')
before = g.git(ROOT, 'rev-parse', 'HEAD')
update(ROOT)
c.pipeline(ROOT, 'docs: record reviewed source reuse and current Linux controls', ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'], 'HEAD:claude/p5-path-merge', g.runner, expected_head=before)
root_head = g.git(ROOT, 'rev-parse', 'HEAD')
assert not g.git(COORD, 'status', '--porcelain')
g.git(COORD, 'fetch', 'origin', 'main')
g.git(COORD, 'merge', '--ff-only', 'origin/main')
before = g.git(COORD, 'rev-parse', 'HEAD')
update(COORD)
c.pipeline(COORD, 'docs: share P5 source reuse delivery and actual control run', ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'], 'HEAD:main', g.runner, expected_head=before)
main = g.git(COORD, 'rev-parse', 'HEAD')
path = CANON / '.cache/integration/p5-continuity-20261124/current-v7.json'
value = json.loads(path.read_text(encoding='utf-8'))
value.update(p5_root_head=root_head, main_pointer_head=main, p5_source_reuse={'owner':'Root', 'source_head':HEAD, 'product_head':'0959cfdaa493e63b5fed248ef076b3b6b8840f4c', 'status':'SOURCE_REVIEW_AND_STATIC_GREEN_RUNTIME_PENDING', 'review_sha256':'fc2a6b26b24e4d4436f88f79f74161df8ec13b4d27986fca2fb1b743cefaac68', 'controls_label':label, 'implemented':True, 'integrated_into_root_carrier':False}, next='Preserve ec2d functional controls terminal, then original x86/native consumer with actual router load; all18/full gates/mutations/merge/release/deploy remain OPEN.', phase_acceptance=False, updated_utc=datetime.now(timezone.utc).isoformat())
path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
for name in ('configure_source_reuse_ec2d_runs.py', 'record_source_reuse_review_and_control_run.py'):
    (CANON / '.cache/p5-closure-20261123' / name).write_bytes((ROOT / '.cache/p5-closure-20261123' / name).read_bytes())
print(json.dumps({'root_head':root_head, 'main_pointer':main, 'source_head':HEAD, 'controls':label, 'phase_acceptance':False}))
