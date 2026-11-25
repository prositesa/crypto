"""One released Runtime hunk in CACHE only; no product import or runtime."""
from pathlib import Path
import ast
import copy
import difflib
import hashlib
import json
import subprocess
import zipfile

C=Path('C:/Users/NSDAA/CRYPTO')
O=Path(__file__).resolve().parent
ROOT='12d6da1f6a40f5e0253dfb8dfb8ce9b19b30ea77'
BEFORE='984f1fa54a4bea4e3cca2d83b976cfbcf1527e27'
AFTER='42f4ef4a2380ee73d932efedc0b7679f1ddf64e0'
AUTHOR='bd1e8cab190af7b5433e66c1c6612303df1bfde6'
PATH='src/trader/sys/service/paper_runtime.py'
JOB='src/trader/sys/service/retained_job.py'
TEST='tests/unit/service/test_native_paper_protection.py'
INITIAL='tests/unit/service/test_native_paper_initial_state.py'
CASE='test_runtime_error_reaps_publisher_before_joining_protection_child'
sha=lambda raw:hashlib.sha256(raw).hexdigest()
def git(*args):return subprocess.check_output(['git',*args],cwd=C)
def raw(head,path):return git('show',f'{head}:{path}')
def dump(name,value):
    p=O/name;p.write_bytes((json.dumps(value,indent=2,sort_keys=True)+'\n').encode());return sha(p.read_bytes())
def observe(module):
    owner=next(node for node in module.body if isinstance(node,ast.ClassDef) and node.name=='NativePaperRuntime')
    return next(node for node in owner.body if isinstance(node,ast.AsyncFunctionDef) and node.name=='_observe')
def segment(source,node):
    first=min([node.lineno,*[x.lineno for x in getattr(node,'decorator_list',[])]])
    return b''.join(source.splitlines(keepends=True)[first-1:node.end_lineno])
def functions(source):
    tree=ast.parse(source);result={}
    def visit(nodes,prefix=''):
        for node in nodes:
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                key=prefix+node.name
                assert key not in result,key
                result[key]=(node,segment(source,node))
                visit(node.body,key+'.')
    visit(tree.body)
    return result

base=raw(ROOT,PATH);p5before=raw(BEFORE,PATH);p5after=raw(AFTER,PATH)
assert p5after==raw(AUTHOR,PATH)
assert sha(p5after).startswith('2d2c37d4')
old=b'''                # The callback is already terminal. Reap before propagating an
                # original process interrupt on its original observing Task.
                await asyncio.shield(self._begin_retirement())
'''
new=b'''                # This callback is terminal: join its exact publisher pool before
                # delivering the original error on its original observing Task.
                # Full retirement also joins Protection children. A failed child
                # must first receive this error and return through its own finally.
                await self._job.reap()
'''
assert p5before.count(old)==1 and p5before.replace(old,new,1)==p5after
assert base.count(old)==1
candidate=base.replace(old,new,1)
assert candidate.count(new)==1 and candidate.replace(new,old,1)==base
base_tree=ast.parse(base);after_tree=ast.parse(candidate)
before_observe=observe(base_tree);after_observe=observe(after_tree)
p5_before_observe=observe(ast.parse(p5before));p5_after_observe=observe(ast.parse(p5after))
assert ast.dump(before_observe,include_attributes=False)==ast.dump(p5_before_observe,include_attributes=False)
assert ast.dump(after_observe,include_attributes=False)==ast.dump(p5_after_observe,include_attributes=False)
inverse=copy.deepcopy(after_tree)
owner=next(node for node in inverse.body if isinstance(node,ast.ClassDef) and node.name=='NativePaperRuntime')
owner.body=[copy.deepcopy(before_observe) if isinstance(node,ast.AsyncFunctionDef) and node.name=='_observe' else node for node in owner.body]
assert ast.dump(inverse,include_attributes=False)==ast.dump(base_tree,include_attributes=False)
before_defs=functions(base);after_defs=functions(candidate)
assert set(before_defs)==set(after_defs)
changed=[];held={}
for key,(node,body) in before_defs.items():
    if body!=after_defs[key][1]:changed.append(key)
    else:held[key]=sha(body)
assert changed==['NativePaperRuntime','NativePaperRuntime._observe'],changed
# The semantic delta is exactly one awaited expression, no guard or error replacement.
old_await=ast.parse('await asyncio.shield(self._begin_retirement())').body[0]
new_await=ast.parse('await self._job.reap()').body[0]
reverted=copy.deepcopy(after_observe)
class RevertAwait(ast.NodeTransformer):
    count=0
    def visit_Expr(self,node):
        if ast.dump(node,include_attributes=False)==ast.dump(new_await,include_attributes=False):
            self.count+=1;return copy.deepcopy(old_await)
        return self.generic_visit(node)
transform=RevertAwait();reverted=transform.visit(reverted)
assert transform.count==1
assert ast.dump(reverted,include_attributes=False)==ast.dump(before_observe,include_attributes=False)
target=O/'candidate'/PATH;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(candidate)
original=O/'before'/PATH;original.parent.mkdir(parents=True,exist_ok=True);original.write_bytes(base)
patch=''.join(difflib.unified_diff(base.decode().splitlines(True),candidate.decode().splitlines(True),fromfile='a/'+PATH,tofile='b/'+PATH)).encode()
(O/'RUNTIME_OBSERVE_PHYSICAL_REAP.patch').write_bytes(patch)
assert sum(line.startswith(b'@@') for line in patch.splitlines())==1
jobroot=raw(ROOT,JOB);jobp5=raw(AFTER,JOB)
assert jobroot==jobp5==raw(BEFORE,JOB)
job_defs=functions(jobroot)
job_contract={key:{'sha256':sha(body),'line':node.lineno} for key,(node,body) in job_defs.items() if key in {'RetainedJob._collect','RetainedJob.collect','RetainedJob._reap','RetainedJob.reap','RetainedJob.physical_reaped','RetainedJob.quiesce'}}
external={key:sha(after_defs[key][1]) for key in ('NativePaperRuntime._retire','NativePaperRuntime._begin_retirement','NativePaperRuntime.close','NativePaperRuntime._observed_retirement','NativePaperRuntime._revoke_exposure')}
assert all(before_defs[key][1]==after_defs[key][1] for key in external)
testroot=raw(ROOT,TEST);testp5=raw(AFTER,TEST)
root_test_defs=functions(testroot);p5_test_defs=functions(testp5)
assert CASE in p5_test_defs
test_case=p5_test_defs[CASE][1]
(O/'P5-CAUSAL-REFERENCE.py.txt').write_bytes(test_case)
refs={}
ref_paths={
    'source_delivery':C/'.cache/integration/p5-continuity-20261124/observed-retirement-current-union-20261125/complete.json',
    'retirement_source_equation':C/'.cache/integration/p5-continuity-20261124/observed-retirement-current-union-20261125/retirement/source-proof.json',
    'SAME_P5_source_review':C/'.cache/p5-closure-20261123/review/p5-financial-8314.closed-42f4ef4a-dddf3e08.json',
    'P5_static_archive':C/'.cache/integration/run-logs/PG-P5-OBSERVED-RETIRE-42f4ef.zip',
    'P5_causal_archive':C/'.cache/integration/run-logs/DIAG-P5-COMBINED-42f4ef-CAUSAL.zip',
    'P5_causal_receipt':C/'.cache/integration/receipts/DIAG-P5-COMBINED-42f4ef-CAUSAL.json',
}
for label,path in ref_paths.items():refs[label]={'path':str(path),'sha256':sha(path.read_bytes())}
assert refs['SAME_P5_source_review']['sha256']=='dddf3e08061b3533981b7cc97a5d392420e5a5129ba719f7cc05491d2cb2320b'
assert refs['P5_static_archive']['sha256']=='4c50ca3baa4e65d359208a03c96663ddd98d566c1dfbc93897cbb819b2da8e81'
assert refs['P5_causal_archive']['sha256']=='a1b69a97576f03f57a3b27adea0c0f97b6e45f38b66673deb89c91d7a11b8f62'
with zipfile.ZipFile(ref_paths['P5_causal_archive']) as z:
    assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))==21
    summary=json.loads(z.read('linux-gate/run-0001/summary.json'))
    receipt=json.loads(z.read('receipts/DIAG-P5-COMBINED-42f4ef-CAUSAL.json'))
    assert summary['verdict']=='GREEN' and summary['head']==AFTER
    assert summary['steps']['pytest-B']['report']['outcomes']=={'passed':1}
    assert receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit']==0
    assert receipt['command'][-1]==TEST+'::'+CASE
    log=z.read('linux-gate/run-0001/pytest-B.log').decode()
    timing=[line.strip() for line in log.splitlines() if '1 passed in' in line]
    assert timing
proof={
    'status':'CACHE_ONLY_ONE_RELEASED_RUNTIME_HUNK_AST_AND_INVERSE_GREEN_STATIC_PENDING',
    'root_head':ROOT,'P5_before':BEFORE,'P5_after':AFTER,'P5_author':AUTHOR,
    'path':PATH,'before_sha256':sha(base),'after_sha256':sha(candidate),'P5_before_sha256':sha(p5before),'P5_after_sha256':sha(p5after),
    'Root_before_entire_Runtime_equals_P5_before':base==p5before,
    'Root_candidate_entire_Runtime_equals_P5_after':candidate==p5after,
    'Root_observe_before_and_after_ASTs_exact_P5':True,
    'whole_byte_inverse':True,'whole_module_AST_inverse':True,'semantic_delta_exactly_one_awaited_expression':True,
    'single_unified_hunk':True,'patch_sha256':sha(patch),'all_outside_hunk_Root_bytes_held':True,
    'all_unrelated_class_function_bytes_held':held,'external_full_retirement_functions_held':external,
    'RetainedJob_entire_Root_P5_before_after_byte_equal':True,'RetainedJob_sha256':sha(jobroot),'RetainedJob_contract_methods':job_contract,
    'source_changes_outside_Runtime_hunk':False,'Store7bca_or_financial_copy':False,'tracked_source_or_docs_write':False,'source_lease':'NONE; conditional owner hunk release only, Root claim/adoption remains required',
    'P5_references':refs,
    'actual_P5_causal_result':{'selector':TEST+'::'+CASE,'source_head':AFTER,'passed':1,'pytest_summary_lines':timing,'archive_members21_CRC_checked':True,'diagnostic_not_whole_qualifying':True},
    'causal_control_applicability':{
        'genuine_P5_control':'Actual Source/Protection producer + real Store Writer callback raises one real error, held actual Protection child finally, physical publisher pool reaped before original error is delivered, full close cannot release until real child cleanup; no seeded receipt/loan/state',
        'Root_literal_case_present':CASE in root_test_defs,
        'Root_case_exact_if_present':CASE in root_test_defs and root_test_defs[CASE][1]==test_case,
        'Root_test_module_equals_P5':testroot==testp5,
        'Root_initial_fixture_equals_P5':raw(ROOT,INITIAL)==raw(AFTER,INITIAL),
        'same_direct_Runtime_observe_and_RetainedJob_boundary_after_candidate':True,
        'reuse_limit':'P5 GREEN1 applies to its exact42f4 fixture/context only. Root candidate shares exact Runtime/RetainedJob boundary, but absent/different test fixture/imported P5 Store/Source context prevents claiming the same full Root current test run. No successful test was replayed; no test/source outside this hunk adopted.',
        'remaining_current_context_validation':'SAME joined-source review and official affected Linux under Root actual adoption; no Root runtime/wholephase credit from this CACHE proof'
    },
    'runtime':'UNRUN_HERE',
}
dump('SOURCE-GUARD.json',proof)
dump('API-CONTRACT.json',{
    'first_cause':'Full Runtime retirement joins Protection.close pending children; the failing child awaits _observe original error before it can finish its own finally. Awaiting full retirement inside that child error observation creates a cycle.',
    'new_boundary':'Only after a terminal collected _Outcome error, store same _failure and revoke exposure, await the existing exact RetainedJob.reap publisher pool, then raise the same outcome.error on the original observer. The enclosing unchanged except starts full retirement without awaiting it inside the failing child.',
    'RetainedJob_reap':'Same loop; closes admission; creates/reuses one owned _reaping Task. Its _reap awaits actual quiesce and finally joins the exact executor using shutdown(wait=True,cancel_futures=False), then sets physical_reaped. reap awaits shield(_reaping), so observer cancellation retains physical join ownership.',
    'error_identity':'Normal successful physical reap reaches the unchanged raise outcome.error. Reap failure/cancellation is not swallowed or replaced with fake completion; unchanged outer handler retains full retirement. No new cleanup error waiver is added.',
    'external_lifetime':'Unchanged _retire still awaits job quiesce/reap, revokes exposure, joins Protection.close and actual child finally, preserves failures/groups, accounts repository work/configuration loans, marks full retired only from actual physical_reaped, and closes native Source at that boundary.',
    'deadlines':'Existing captured operation/entry/journal/system/read/state horizons and all arm/current checks held; no renewed deadline or timeout extension. The original retained cleanup has no inner deadline; this reuses its existing API.',
    'public_API_or_owner_composition_change':False,'new_marker_proxy_origin_fence':False,'source_lease_or_actual_qualified_head':'NONE',
})
print(json.dumps({'Root_before_sha256':sha(base),'Root_after_sha256':sha(candidate),'Root_candidate_equals_P5_Runtime':candidate==p5after,'patch_sha256':sha(patch),'RetainedJob_equal':True,'Root_causal_case_present':CASE in root_test_defs,'Root_fixture_equal':raw(ROOT,INITIAL)==raw(AFTER,INITIAL),'P5_timing':timing,'runtime':'UNRUN_HERE'}))
