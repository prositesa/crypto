from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import importlib.util
import json

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
D = A / 'store-invalidation-currentness-20261125/core'
BASE = '36bd8beda58923e756033f625fb96e0abd87dc32'
BEFORE = 'ada5749f20a3e58de2329464cb067fd0e4f01a1e'
def mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj
g = mod('invalidation_adopt_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = mod('invalidation_adopt_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == BEFORE
assert not g.git(R, 'status', '--porcelain')
assert not g.git(R, 'diff', '--name-only', BASE, BEFORE, '--', '.', ':(exclude)docs/**')
raw = (D / 'MANIFEST.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == 'ce943a86630730d2a86b556ff81b99c25f6ff85d852a4aa6afbdec99f0f20c1d'
m = json.loads(raw)
assert m['base'] == BASE
pending = {}
for name in [*m['source_paths'], m['new_test']]:
    new = (D / 'candidate' / name).read_bytes()
    assert hashlib.sha256(new).hexdigest() == m['members']['candidate/' + name]['sha256']
    ast.parse(new)
    if name == m['new_test']:
        assert not (R / name).exists()
    else:
        old = (D / 'before' / name).read_bytes()
        assert g.runner(['git', '-C', str(R), 'show', BASE + ':' + name]).stdout == old
        assert (R / name).read_bytes() == old
    pending[name] = new
oracle = 'tests/unit/service/test_native_paper_economic_currentness.py'
assert hashlib.sha256((R / oracle).read_bytes()).hexdigest() == '1be6e1d3b836cbc99775e592c794de65c1e2f7c3c2cbb3b3564cce34d11b8461'
assert len(pending) == 5
for name, new in pending.items():
    (R / name).write_bytes(new)
status = 'Root adopts the actual Store invalidation producer/currentness repair on code36: four source paths plus three new genuine lifecycle controls in one new test. invalidate_all now publishes its actual receipt immediately; that metadata and later QUALITY do not reopen invalidated INSTRUMENT data. A genuine per-symbol row repairs only that symbol; routine mark/book/QUALITY movement remains allowed, and an old verdict stays invalidated. Original economic-currentness and real feed-recovery oracles are byte-held. Combined delta since002 is23 paths (6 src/17 tests). Earlier exact36 fullPG GREEN B30/A0/archivef683555d remains source-bound preparation only; changed current fullPG/runtime and SAME integrated review are pending. PAPER-local decision is recorded and published on main abaf95b5; Core is implementing real local producers with actual brain evidence, unknown facts still refuse. Original native5s protection RED and all18 phase exits/hardening/mutations/whole V/merge/release/officialdeploy remain OPEN. Latest normal sync24623 ended with GitHub sync-state Internal Server Error and refused large deletion propagation; no override. Direct docs push initially hit server500 and then succeeded unchanged.'
p = R / 'docs/HANDOFF.md'
original = p.read_text(encoding='utf-8')
rows = original.splitlines(keepends=True)
for prefix, text in {
    '- **Current P5 source:**': '- **Current P5 source:** ' + status + '\n',
    '| Phase5 full closure |': '| Phase5 full closure | Root Codex01a20925 / win-naji | Actual invalidation5 adopted on B55union18; new fullPG/runtime/SAME review pending. PAPER local producers in progress; native5s protection and all18 full phase exits still OPEN. |\n',
    '| P5-INVALIDATION-PRODUCER-CACHE-20261125 |': '| P5-INVALIDATION-PRODUCER-CACHE-20261125 | Root coordinator / Codex01a20925 / win-naji | Returned exact manifestce943a86 source4/newtest3 controls adopted. Root read patch/contracts; original admission/feed recovery controls byte-held. Actual current official static/runtime and integrated review pending. |\n',
}.items():
    i, = [i for i, row in enumerate(rows) if row.startswith(prefix)]
    rows[i] = text
assert p.read_text(encoding='utf-8') == original
p.write_text(''.join(rows), encoding='utf-8', newline='\n')
p = R / 'docs/evidence/phase-5/report.md'
rows = p.read_text(encoding='utf-8').splitlines(keepends=True)
i, = [i for i, row in enumerate(rows) if row.startswith('Current checkpoint (')]
rows[i] = 'Current checkpoint (2026-11-25): ' + status + '\n'
p.write_text(''.join(rows), encoding='utf-8', newline='\n')
p = R / 'docs/spec/mistakes-ledger.md'
old = p.read_text(encoding='utf-8')
marker = '### P5-INVALIDATION-METADATA-IS-NOT-RECOVERY-20261125'
assert marker not in old
p.write_text(old + '\n\n' + marker + '\n\nThe real Store invalidate_all cleared feed data and recorded its epoch/time locally, but its native completion was omitted; the admission Root only learned the receipt during a later QUALITY pass. Complete the existing native operation after the actual receipt and publish that same receipt immediately. Metadata completion must preserve the wildcard INSTRUMENT closure; only a genuinely accepted later symbol row repairs its symbol. Commit admission observes the actual unresolved instrument scope and invalidation time, allowing ordinary price movement and fresh verdict recovery by content. New lifecycle controls cover immediate publication, QUALITY isolation, per-symbol and repeated repair and routine ticks; original TX2 and real whole-feed recovery oracles remain unchanged. Current runtime remains pending.\n', encoding='utf-8', newline='\n')
files = [*pending, 'docs/HANDOFF.md', 'docs/evidence/phase-5/report.md', 'docs/spec/mistakes-ledger.md']
c.pipeline(R, 'fix: publish Store invalidation before subsequent market passes', files, 'HEAD:claude/p5-path-merge', g.runner, expected_head=BEFORE)
head = g.git(R, 'rev-parse', 'HEAD')
proof = {'base': BASE, 'head': head, 'before': BEFORE, 'clean': not g.git(R, 'status', '--porcelain'), 'paths': [{'path':name, 'sha256':hashlib.sha256(raw).hexdigest()} for name,raw in pending.items()], 'manifest':str(D / 'MANIFEST.json'), 'manifest_sha256':hashlib.sha256((D / 'MANIFEST.json').read_bytes()).hexdigest(), 'source_paths':4, 'new_test_cases':3, 'runtime':False, 'phase_acceptance':False}
assert set(g.git(R, 'diff', '--name-only', BASE, head, '--', '.', ':(exclude)docs/**').splitlines()) == set(pending)
(D.parent / 'adopted-union-source-proof.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
p = A / 'current-v7.json'
v = json.loads(p.read_text())
assert v['p5_root_head'] == BEFORE and v['p5_current_root_code_head'] == BASE
v.update(p5_root_head=head, p5_current_root_code_head=head, p5_store_invalidation_union=proof, main_pointer_head='abaf95b57b278abcaa1c584fdb8ead11eb18684c', p5_current_block='Actual local operating/brain producer gaps and native5s protection; invalidation source adopted, current qualification pending', updated_utc=datetime.now(timezone.utc).isoformat())
v['p5_current_source_review'].update(current_head=head, status='OPEN_CURRENT_UNION_DELTA_REVIEW_DEBT')
v['p5_carrier_pr'].update(head=head, draft=True, merged=False)
p.write_text(json.dumps(v, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'head':head, 'paths':5, 'runtime':False, 'phase_acceptance':False}))
