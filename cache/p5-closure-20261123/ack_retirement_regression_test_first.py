"""Authorize only the concrete causal regression; original product remains pinned."""
from pathlib import Path
import ast
import hashlib
import importlib.util
import json

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON=Path('C:/Users/NSDAA/CRYPTO')
PACKET=ROOT/'.cache/p5-workers/protection-prelude-20261125/.cache/runtime-retirement-20261125'
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
g=module('cycle_test_ack_git',ROOT/'.cache/p5-closure-20261123/checked_git_evidence.py')
c=module('cycle_test_ack_commit',CANON/'_wf/codex-01a20b61/checked_commit.py')
head=g.git(ROOT,'rev-parse','HEAD')
assert not g.git(ROOT,'status','--porcelain')
g.runner(['git','-C',str(ROOT),'merge-base','--is-ancestor','793ae6b1c602ee03d0b977dd0d3617aa64ae597e',head])
assert not g.git(ROOT,'diff','--name-only','984f1fa54a4bea4e3cca2d83b976cfbcf1527e27',head,'--','.',':(exclude)docs/**')
test='tests/unit/service/test_native_paper_protection.py'
candidate=(PACKET/Path(test).name).read_bytes()
assert hashlib.sha256(candidate).hexdigest()=='d9db86dd3de176f5da125b999b9bd9e45b8b14eb8cd686ad835de4db8d54aec9'
assert hashlib.sha256((PACKET/'regression.patch').read_bytes()).hexdigest()=='0dae1c62c5db49adc2394f658c129603b42d08a582ce2e2a70824a04faf42f86'
assert hashlib.sha256((PACKET/'contracts.json').read_bytes()).hexdigest()=='d14126782514679b64a355d6be5ad02262c34108f30c0a012c6024a1d21adaa1'
proof=json.loads((PACKET/'packet-proof.json').read_text())
assert proof['test_static']['mypy']==proof['test_static']['ruff']==proof['test_static']['format-check']==0
def defs(raw):
    return {n.name:ast.dump(n,include_attributes=False) for n in ast.parse(raw).body if isinstance(n,ast.FunctionDef|ast.AsyncFunctionDef|ast.ClassDef)}
old,new=defs((ROOT/test).read_bytes()),defs(candidate)
assert len(old)==8 and all(new.get(name)==body for name,body in old.items())
text=candidate.decode('utf-8')
assert 'for child, borrower in tuple(owner.pending.items()):' in text
assert 'if borrower is caller and not child.done():' in text
g.git(ROOT,'apply','--check',str(PACKET/'regression.patch'))
note=('ROOT TEST-FIRST SOURCE ACK P5-RUNTIME-PROTECTION-CYCLE-20261125: exact new '
    'testcandidate d9db86dd/regressionpatch0dae1c62/contracts d1412678 reviewed; all8 old '
    'protection definitions held. Core sole tracked lease ONLY test_native_paper_protection.py '
    '+own HF/lesson docs on NEW isolated branch/worktree from this ACK. TEST ONLY on '
    'unchanged984f product, author claim+normal sync before bytes; actual current static/'
    'full PG then Root-owned ONE bounded old-product causal diagnostic RED, no author runtime. '
    'Use actual retained Protection child/Runtime/Writer, original callback error and physical '
    'pool reap/full close events. Functional audited gates/HTTP/DB/report30s only for this '
    'non-deadline concurrency control; genuine funding3s/product5s6s unchanged. Root explicitly '
    'approves failure-only cleanup AFTER RED is recorded: release test gate first, cancel '
    'ONLY owner.pending child with exact caller borrower, bounded join original caller/'
    'full close and original barriers; unknown siblings remain debt, no fake flags/loan '
    'clears/pass-route cancellation. Runtime product69eceb85 remains CACHE ONLY pending '
    'actual old RED and separate ACK. Root owns runtime.py; Store lane disjoint. '
    'All18/full phase/native/mutations/final review/release/deploy OPEN.')
path=ROOT/'docs/HANDOFF.md'
raw=path.read_bytes()
rows=raw.decode('utf-8').splitlines(keepends=True)
for prefix,value in (
    ('- **Current P5 source:**','- **Current P5 source:** Product remains984f; measured native6.715s prelude and x86 dependency cycle evidence retained; all existing bounded passes and sourceC084f unchanged. '+note+'\n'),
    ('| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |','| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Core under Root01a20925 / win-naji | '+note+' |\n'),
):
    index,=[i for i,row in enumerate(rows) if row.startswith(prefix)]
    rows[index]=value
assert path.read_bytes()==raw
path.write_text(''.join(rows),encoding='utf-8',newline='\n')
c.pipeline(ROOT,'docs: authorize causal retirement regression before changing original product',[ 'docs/HANDOFF.md'],'HEAD:claude/p5-path-merge',g.runner,expected_head=head)
new_head=g.git(ROOT,'rev-parse','HEAD')
area=CANON/'.cache/integration/p5-continuity-20261124/runtime-retirement-test-first-20261125'
area.mkdir(exist_ok=False)
for name in ('test_native_paper_protection.py','regression.patch','packet-proof.json','contracts.json','product.patch','product-proof.json'):
    (area/name).write_bytes((PACKET/name).read_bytes())
ack={'root_claim':new_head,'base_before_claim':head,'authorized_test':test,'test_sha256':proof['test_candidate_sha256'],'test_patch_sha256':proof['test_patch_sha256'],'product_source_allowed':False,'failure_cleanup':'EXACT_BORROWER_CHILD_ONLY_AFTER_RECORDED_RED_AND_GATE_RELEASE','sequence':'TEST_ONLY_SOURCE_THEN_ROOT_OLD_RED_THEN_SEPARATE_PRODUCT_ACK','all8_old_definitions_held':True,'phase_acceptance':False}
(area/'root-test-source-ack.json').write_text(json.dumps(ack,indent=2)+'\n',encoding='utf-8')
path=CANON/'.cache/integration/p5-continuity-20261124/current-v7.json'
value=json.loads(path.read_text())
value.update(p5_root_head=new_head,p5_runtime_retirement_test_first=ack,root_latest_sync={'session':56412,'terminal':True,'exit':1,'result':'LOCK_HELD_NO_OVERRIDE'},next='Core test-only source/current static/fullPG, then Root ONE old-product causal RED; Runtime product patch held until measured cause. Store CACHE proposal independent, all18 unchanged.')
path.write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')
(CANON/'.cache/p5-closure-20261123/ack_retirement_regression_test_first.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps(ack))
