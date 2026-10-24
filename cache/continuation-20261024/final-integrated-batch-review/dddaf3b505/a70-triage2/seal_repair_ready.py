"""Seal the approved minimal three-path repair and scoped static results."""
import ast
import copy
import hashlib
import json
from pathlib import Path
import tomllib

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/codex-phase4-integration'
HERE=Path(__file__).parent
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def norm(node): return ast.dump(node,include_attributes=False)
candidate=json.loads((HERE/'candidate.json').read_text(encoding='utf-8'))
for rel,h in candidate['candidate_pins'].items(): assert sha(WT/rel)==h,(rel,sha(WT/rel))
test,marker,manifest=candidate['scope']
before=ast.parse((HERE/'preimages'/test).read_text(encoding='utf-8'))
after=ast.parse((WT/test).read_text(encoding='utf-8'))
rev=copy.deepcopy(after)
fn=next(n for n in rev.body if isinstance(n,ast.FunctionDef) and n.name=='test_verifier_uses_no_risk_calculation_imports')
found=0
for n in ast.walk(fn):
    if isinstance(n,ast.Set):
        values=[x for x in n.elts if isinstance(x,ast.Constant) and x.value=='SettlementPool']
        if values:
            found+=len(values)
            n.elts=[x for x in n.elts if x not in values]
assert found==1 and norm(rev)==norm(before)
marker_ast=ast.parse((WT/marker).read_text(encoding='utf-8'))
assert len(marker_ast.body)==1 and isinstance(marker_ast.body[0],ast.Expr) and isinstance(marker_ast.body[0].value,ast.Constant) and isinstance(marker_ast.body[0].value.value,str)
old_bytes=(HERE/'preimages'/manifest).read_bytes()
new_bytes=(WT/manifest).read_bytes()
assert new_bytes.startswith(old_bytes)
old=tomllib.loads(old_bytes.decode())
new=tomllib.loads(new_bytes.decode())
assert new['file'][:-1]==old['file']
assert new['file'][-1]=={'path':marker,'kind':'FILE','sha256':sha(WT/marker)}
assert old['lock']==new['lock'] and len(old['lock'])==4
assert len(new['file'])==len(old['file'])+1
frozen='tests/safebox/frozen/test_guard_properties.py'
assert sha(WT/frozen)=='75f67054557647ea64bc02f8f0538d6db7838066b0072f8fdb958bf74ba50dd9'
verify='src/trader_domain/risk_verify.py'
inputs='src/trader_domain/risk_inputs.py'
assert sha(WT/verify)=='7aa4e623384d8f6f94acaca9688c84fd37a7dba6a451956ba87020a379686741'
assert sha(WT/inputs)=='18fef05a79c89d6336079af7cdce2fd05cb6d8e85a34fe99d990175a3fa73462'
selection=[
 'tests/unit/risk/test_verify_independence.py::test_verifier_uses_no_risk_calculation_imports',
 'tests/unit/scaffold/test_layout.py::test_every_source_directory_is_a_regular_package',
 'tests/safebox/frozen/test_boundary.py::test_the_manifest_lists_exactly_the_safe_box_files',
 'tests/safebox/frozen/test_boundary.py::test_every_safe_box_file_matches_its_manifest_sha256',
]
selection_path=HERE/'native-selection.json'
selection_path.write_text(json.dumps(selection,indent=2)+'\n',encoding='utf-8',newline='\n')
receipt={
 'status':'RELEASED_THREE_PATH_MINIMAL_REPAIR_STATIC_GREEN_NATIVE_ROOT_FREEZE_PENDING',
 'claims':{'PR9':candidate['claim_PR9'],'canonical':candidate['claim_canonical'],'successful_sync':candidate['sync_release']},
 'worktree':str(WT),'owned_pins':candidate['candidate_pins'],
 'minimal_patch':{'path':str(HERE/'minimal.patch'),'sha256':sha(HERE/'minimal.patch')},
 'source_contracts':{
  'test_entire_module_AST_reversal_exact':True,
  'only_whitelist_addition':'SettlementPool, raw typed input model; no executable risk helper imported/allowed',
  'verifier_production_unchanged':{verify:sha(WT/verify),inputs:sha(WT/inputs)},
  'marker_has_only_docstring':True,'manifest_old_bytes_full_prefix':True,
  'old_manifest_rows_all_exact':len(old['file']),'new_manifest_rows':len(new['file']),
  'all_four_lock_rows_exact':True,'frozen_original_property_sha256':sha(WT/frozen)},
 'scoped_static_actual':[
  {'tool':'ruff check','files':[test,marker],'exit':0,'output':'All checks passed!'},
  {'tool':'ruff format --check','files':[test,marker],'exit':0,'output':'2 files already formatted'},
  {'tool':'mypy (repository strict config)','files':[test,marker],'exit':0,'output':'Success: no issues found in 2 source files'},
  {'tool':'stdlib tomllib/ast consistency and scope proof','exit':0,'project_imports':0}],
 'native_selection':{'path':str(selection_path),'sha256':sha(selection_path),'selectors':selection,'count':4},
 'original_causal_RED':'A70 nativeB import contract4b16c35dbe918bed88fddfe45cd2cbd4b73b6bd7c1abb20790b517a54be2b7ff and layout e68dea1fd8697cec1c69b4a6a6271b35b0effb08c91ebd38803521b6f4fabe82; source preimages exact finalddd.',
 'remaining':'Root checkpoints/freezes/archive source before any4focused native execution; no whole gate/1005campaign replay by this owner.',
 'activity':{'native_tests':0,'mutants':0,'Git_or_index_actions':0,'docs_actions':0,'financial_production_edits':0},
 'phase_acceptance':False}
out=HERE/'repair-ready.json'
out.write_text(json.dumps(receipt,indent=2,ensure_ascii=False)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'path':str(out),'sha256':sha(out),'owned_pins':candidate['candidate_pins'],'old_rows':len(old['file']),'new_rows':len(new['file']),'native_count':4}))
