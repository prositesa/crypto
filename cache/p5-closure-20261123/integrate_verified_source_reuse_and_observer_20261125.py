"""Ordinary WIP integration, with exact code union and preserved helper lessons."""
from pathlib import Path
import importlib.util
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
OUT = CANON / '.cache/integration/p5-continuity-20261124/verified-source-union-20261125'
def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
g = module('verified_union_git', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('verified_union_commit', CANON / '_wf/codex-01a20b61/checked_commit.py')
def blob(ref, path):
    return g.runner(['git', '-C', str(ROOT), 'show', ref + ':' + path]).stdout
initial = g.git(ROOT, 'rev-parse', 'HEAD')
assert initial == 'd0827b70245efd794836b18439e7fb9dc435f326'
assert not g.git(ROOT, 'status', '--porcelain')
assert not g.git(ROOT, 'diff', '--name-only', '7e2838cc6e33be51d3b06f397e8c8be823f7d04d', initial, '--', '.', ':(exclude)docs/**')
OUT.mkdir(exist_ok=False)
steps = (
    ('source-reuse', '3aee1d8b0188b3a6e1691082bf3cb9a5468035f6', '7e2838cc6e33be51d3b06f397e8c8be823f7d04d'),
    ('plan-observer', 'a32f7b0085d153d5ae97ddc83d94594805ba6ce8', 'ec2d3cea04b76ebaba0b2b26d5803f04dc272741'),
)
completed = []
for name, incoming, base in steps:
    before = g.git(ROOT, 'rev-parse', 'HEAD')
    assert not g.git(ROOT, 'status', '--porcelain')
    area = OUT / name
    area.mkdir()
    ours_hf = (ROOT / 'docs/HANDOFF.md').read_bytes()
    ours_ledger = (ROOT / 'docs/spec/mistakes-ledger.md').read_bytes()
    for side, ref in (('ours', before), ('incoming', incoming), ('base', base)):
        for path in ('docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'):
            (area / (side + '-' + Path(path).name)).write_bytes(blob(ref, path))
    base_ledger = blob(base, 'docs/spec/mistakes-ledger.md')
    incoming_ledger = blob(incoming, 'docs/spec/mistakes-ledger.md')
    assert incoming_ledger.startswith(base_ledger), 'Incoming historical ledger changed its base; inspect instead of whole-copying'
    addition = incoming_ledger[len(base_ledger):]
    assert addition and addition not in ours_ledger
    result = g.runner(['git', '-C', str(ROOT), 'merge', '--no-commit', '--no-ff', incoming], check=False)
    (area / 'merge.stdout.txt').write_bytes(result.stdout)
    (area / 'merge.stderr.txt').write_bytes(result.stderr)
    assert result.returncode in (0, 1)
    assert g.git(ROOT, 'rev-parse', 'MERGE_HEAD') == incoming
    conflicts = g.git(ROOT, 'diff', '--name-only', '--diff-filter=U').splitlines()
    assert set(conflicts) <= {'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'}, conflicts
    # Both delivered tasks are complete and released. Keep current shared Now/rows;
    # complete incoming evidence remains in raw stages and the new consolidated note.
    text = ours_hf.decode('utf-8')
    note = ('- **P5-VERIFIED-SOURCE-UNION-20261125:** Root ordinarily integrates product0959/sourcee9 '
        'and diagnostic source02f238. Product reuse/race controls3PASS are reused with exact inputs; '
        'the changed functional SYSTEM error/cleanup case e9 is actual GREEN1/15.66s/archive7a04fe3f, '
        'clean/owned cleanup complete. Source reviews fc2a6b26/d643 and observerd413, component '
        'official statics108ab69f/3fec8cc6/361cd630 remain bounded. Actual observer02 diagnostics '
        'remain RED: x8630.21s/d4f7df09 protection cover debt; native81.40s/05762421 generic plan '
        'refusal. Native observed EXACT original plans.inputs return250: now exceeds passed '
        'deadline by6.931147773s. Actual production _prepare_settings and _submit are separate '
        'public actions; fixture _actual_primary incorrectly carries one30s functional deadline '
        'from preparation into separate submit. ROOT DECISION P5-FUNCTIONAL-SUBMIT-ACTION-BUDGET-20261125: '
        'Root claims ONLY _actual_primary in test_native_paper_market_refresh.py for ONE fresh '
        'existing FUNCTIONAL_JOURNAL_WAIT budget at start of that separate submit, after settingREADY. '
        'Preserve every existing call/assert, approval/intent expiry/reservation and product5s6s; '
        'no renewal inside either action. Claim commit and normal sync precede this edit. '
        'All source-helper leases returned; no remaining author runtime. Verify-cost measurements '
        'are inclusive/nonadditive/overheadNOT_ISOLATED; native verify509/551ms, from_bytes265/347ms '
        'but x86 protection verify35/55ms versus consume419/509ms, so do not assume verify is the '
        'protection bottleneck. Current code union is WIP; next combined static/review/changed '
        'diagnostics then full authoritative gates. All18/mutations/final merge/release/deploy OPEN.\n\n')
    if name == 'plan-observer':
        text = text.replace('# HANDOFF: current work\n\n', '# HANDOFF: current work\n\n' + note, 1)
    prefix = '- **P5-SYSTEM-SOURCE-REUSE-CURRENT-'
    rows = text.splitlines(keepends=True)
    for i, row in enumerate(rows):
        if row.startswith(prefix):
            rows[i] = '- **P5-SYSTEM-SOURCE-REUSE-CURRENT-20261124:** Product0959 and final functional error fixturee9 are now in the Root WIP carrier; source-only C0fc2/d643 and component static proofs retained. Actual real reuse/foreigncommit/ownrollback controls3PASS plus changed error case GREEN1/7a04 prove these bounded behaviors. Native entry and verified protection remain RED; all18 and full acceptance/merge/release/deploy remain OPEN.\n'
        elif name == 'plan-observer' and row.startswith('| P5-FILL-PROTECTION-20261124 |'):
            rows[i] = '| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / win-naji | Product0959/e9 controls and observer02 now ordinarily integrated; error case GREEN1/7a04 and3reuse/race PASS. Original source02 x86/native remain REDd4f7/0576; native plan first guard sees functional deadline expired6.931s after sharing30s across two actions. Root sole claim market_refresh._actual_primary: fresh functional deadline at separate submit boundary only, then current combined static/review/x86/test3+load. Real5s6s/TTL/money/concurrency intact; all18 OPEN. |\n'
        elif name == 'plan-observer' and row.startswith('- **Current P5 source:**'):
            rows[i] = '- **Current P5 source:** Ordinary exact union of e9 product/functional fixture and02 diagnostic observer. Source helper leases returned. Root alone claims market_refresh._actual_primary one functional-action deadline capture after measured native6.931s expiry; all calls/assertions and actual5s6s remain. Combined full static/review and changed consumer x86/test3+load next; all18/full acceptance/release/deploy OPEN.\n'
    (ROOT / 'docs/HANDOFF.md').write_text(''.join(rows), encoding='utf-8', newline='\n')
    (ROOT / 'docs/spec/mistakes-ledger.md').write_bytes(ours_ledger + addition)
    g.git(ROOT, 'add', '--', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md')
    assert not g.git(ROOT, 'diff', '--name-only', '--diff-filter=U')
    if name == 'source-reuse':
        assert not g.git(ROOT, 'diff', '--name-only', incoming, '--', '.', ':(exclude)docs/**')
    else:
        assert g.git(ROOT, 'diff', '--name-only', 'e9bc2c027613fd8de95976f004ea70d20537808b', '--', '.', ':(exclude)docs/**').splitlines() == ['tests/unit/service/test_native_paper_fill_protection.py']
        assert (ROOT / 'tests/unit/service/test_native_paper_fill_protection.py').read_bytes() == blob('02f238356a415f211f2aa0e16f1eea0af86df4fe', 'tests/unit/service/test_native_paper_fill_protection.py')
    files = g.git(ROOT, 'diff', '--cached', '--name-only', before).splitlines()
    assert set(files) <= {'src/trader/store/repos/paper.py', 'src/trader/store/repos/paper_risk.py', 'tests/unit/service/test_native_paper_system_journal.py', 'tests/unit/store/test_system_incremental_after_own_full.py', 'tests/unit/service/test_native_paper_fill_protection.py', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'}
    c.pipeline(ROOT, 'merge: integrate verified P5 ' + name + ' into current carrier', files, 'HEAD:claude/p5-path-merge', g.runner, expected_head=before)
    after = g.git(ROOT, 'rev-parse', 'HEAD')
    assert g.git(ROOT, 'rev-list', '--parents', '-n', '1', after).split() == [after, before, incoming]
    assert not g.git(ROOT, 'status', '--porcelain')
    completed.append({'step':name, 'head':after, 'parents':[before, incoming], 'incoming_ledger_append_complete':True, 'phase_acceptance':False})
    (area / 'source-proof.json').write_text(json.dumps(completed[-1], indent=2) + '\n', encoding='utf-8')
(OUT / 'complete.json').write_text(json.dumps({'steps':completed, 'head':completed[-1]['head'], 'code_union':'e9 except fill_protection exact02', 'phase_acceptance':False}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'head':completed[-1]['head'], 'steps':2, 'code_union':'e9 except fill_protection exact02', 'next':'Root claimed one functional submit-action deadline capture', 'phase_acceptance':False}))
