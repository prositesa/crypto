"""Ordinary exact-source WIP merge, preserving both complete documentation histories."""
from pathlib import Path
import hashlib
import importlib.util
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
BASE = '04759646e33bc9a295fd161429615ec1bff716a3'
INCOMING = '965e81cd1d8d9f0efe6f8487d461d3468b263c64'
SOURCE = '984f1fa54a4bea4e3cca2d83b976cfbcf1527e27'
def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
g = module('prelude_union_git', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('prelude_union_commit', CANON / '_wf/codex-01a20b61/checked_commit.py')
def blob(ref, path):
    return g.runner(['git', '-C', str(ROOT), 'show', ref + ':' + path]).stdout
before = g.git(ROOT, 'rev-parse', 'HEAD')
assert before == '64c942ec03f8651c2b907ed79e9f1bb011fa2a20' and not g.git(ROOT, 'status', '--porcelain')
g.git(ROOT, 'fetch', 'origin', 'codex/p5-protection-prelude-20261125')
assert g.git(ROOT, 'rev-parse', 'origin/codex/p5-protection-prelude-20261125') == INCOMING
assert not g.git(ROOT, 'diff', '--name-only', SOURCE, INCOMING, '--', '.', ':(exclude)docs/**')
assert g.git(ROOT, 'diff', '--name-only', BASE, SOURCE, '--', '.', ':(exclude)docs/**').splitlines() == ['tests/unit/service/test_native_paper_fill_protection.py']
assert not g.git(ROOT, 'diff', '--name-only', BASE, before, '--', '.', ':(exclude)docs/**')
area = CANON / '.cache/integration/p5-continuity-20261124/protection-prelude-current-union-20261125'
area.mkdir(exist_ok=False)
ours_hf = (ROOT / 'docs/HANDOFF.md').read_bytes()
ours_ledger = (ROOT / 'docs/spec/mistakes-ledger.md').read_bytes()
for side, ref in (('ours',before),('incoming',INCOMING),('base',BASE)):
    for path in ('docs/HANDOFF.md','docs/spec/mistakes-ledger.md'):
        (area / (side + '-' + Path(path).name)).write_bytes(blob(ref, path))
base_ledger = blob(BASE, 'docs/spec/mistakes-ledger.md')
incoming_ledger = blob(INCOMING, 'docs/spec/mistakes-ledger.md')
assert incoming_ledger.startswith(base_ledger)
addition = incoming_ledger[len(base_ledger):]
assert addition and addition not in ours_ledger
result = g.runner(['git','-C',str(ROOT),'merge','--no-commit','--no-ff',INCOMING], check=False)
(area / 'merge.stdout.txt').write_bytes(result.stdout)
(area / 'merge.stderr.txt').write_bytes(result.stderr)
assert result.returncode in (0,1) and g.git(ROOT,'rev-parse','MERGE_HEAD') == INCOMING
conflicts = g.git(ROOT,'diff','--name-only','--diff-filter=U').splitlines()
assert set(conflicts) <= {'docs/HANDOFF.md','docs/spec/mistakes-ledger.md'}
rows = ours_hf.decode('utf-8').splitlines(keepends=True)
note = ('New finite protection-prelude observer source984f/release965e is now ordinarily '
    'integrated; Root code equals984f except docs. Exactca2aaa0e retains all17 original '
    'nonobserver definitions/all permanent assertions, src/scripts/other tests unchanged. '
    'Actual current direct static and official full delta PG GREEN0/B1/Aempty/e0dba240 '
    'retained; SAME actual source review found0, report packaging pending. Core source '
    'lease returned Root, no author runtime; its live normal cache sync is not test work '
    'and will not be killed or mistaken for terminal. Root owns next changed frozen '
    'original consumer x86/test3 with actual load; diagnostics earn no qualification. '
    'A66 attempt is terminalINFRA/archive76c49c6f with verified known-hang workflow refusal. '
    'Product5s6s/all18/full gates/mutations/final review/merge/release/deploy OPEN.')
for prefix, value in (
    ('- **Current P5 source:**','- **Current P5 source:** Product0959/final e9 fixture/one correct separate-submit functional budget remain. ' + note + '\n'),
    ('| P5-FILL-PROTECTION-20261124 |','| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / win-naji | ' + note + ' |\n'),
    ('| Phase5 full closure |','| Phase5 full closure | Root Codex01a20925 / win-naji | DraftPR216 remains WIP. ' + note + ' |\n'),
):
    index, = [i for i, row in enumerate(rows) if row.startswith(prefix)]
    rows[index] = value
(ROOT / 'docs/HANDOFF.md').write_text(''.join(rows), encoding='utf-8', newline='\n')
(ROOT / 'docs/spec/mistakes-ledger.md').write_bytes(ours_ledger + addition)
g.git(ROOT,'add','--','docs/HANDOFF.md','docs/spec/mistakes-ledger.md')
assert not g.git(ROOT,'diff','--name-only','--diff-filter=U')
assert not g.git(ROOT,'diff','--name-only',SOURCE,'--','.',' :(exclude)docs/**'.strip())
test = ROOT / 'tests/unit/service/test_native_paper_fill_protection.py'
assert hashlib.sha256(test.read_bytes()).hexdigest() == 'ca2aaa0ea64240644c64dd40ac854f3e92e2700b39f419e56cf779035a7368a7'
files = g.git(ROOT,'diff','--cached','--name-only',before).splitlines()
assert set(files) == {'tests/unit/service/test_native_paper_fill_protection.py','docs/HANDOFF.md','docs/spec/mistakes-ledger.md'}
c.pipeline(ROOT,'merge: integrate verified finite protection-prelude observer into current P5 carrier',files,'HEAD:claude/p5-path-merge',g.runner,expected_head=before)
head = g.git(ROOT,'rev-parse','HEAD')
assert g.git(ROOT,'rev-list','--parents','-n','1',head).split() == [head,before,INCOMING]
assert not g.git(ROOT,'status','--porcelain')
proof = {'head':head,'parents':[before,INCOMING],'runtime_source':SOURCE,'all_non_documentation_bytes_equal_source':True,'complete_incoming_ledger_append_preserved':True,'owned_source_lease_returned':True,'phase_acceptance':False}
(area / 'source-proof.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
path = CANON / '.cache/integration/p5-continuity-20261124/current-v7.json'
value = json.loads(path.read_text())
value.update(p5_root_head=head,p5_current_prelude_union=proof,next='Actual984f SAME source-review report then ONE changed directed x86/test3+load. No broad gate until original consumer terminal; full scope/all18 unchanged.')
path.write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')
(CANON / '.cache/p5-closure-20261123/integrate_protection_prelude_20261125.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps(proof))
