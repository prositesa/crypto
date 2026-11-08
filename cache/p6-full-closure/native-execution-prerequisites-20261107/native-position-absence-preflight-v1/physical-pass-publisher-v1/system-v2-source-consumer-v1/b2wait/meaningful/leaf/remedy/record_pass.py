from __future__ import annotations
import ast,hashlib,json,subprocess
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path(__file__).parent
product='7f08ec0b009b7b2c4f02d80a7cce7e3b94af3beb'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()==product
assert subprocess.check_output(['git','status','--porcelain=v1'],cwd=W,text=True).strip()==''
result=json.loads((Q/'ROOT_B2_FIRST_GENUINE_PASS.json').read_text(encoding='utf-8'))
assert result['head']==product and result['outcomes']=={'passed':1}
service='tests/unit/service/test_native_system_query_receiver.py'
schema='tests/unit/domain/test_native_recon_schema_adapter.py'
assert hashlib.sha256((W/service).read_bytes()).hexdigest()=='ee03ab51a190351d5866e22d8f21a8aa6c076e696b6ffc758d98ecc277e6a5b8'
assert hashlib.sha256((W/schema).read_bytes()).hexdigest()=='4dc3ecb40e1290e38ece9e2f3eb8b73734e78d5b42d108e243af3b06d09e86d2'
tree=ast.parse((W/service).read_text(encoding='utf-8'))
function=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='test_actual_source_system_trade_fill_close_physical_custody')
parameters=[d for d in function.decorator_list if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize']
assert len(parameters)==1
assert ast.literal_eval(parameters[0].args[0])=='b2_fault'
assert ast.literal_eval(parameters[0].args[1])==['none','write-rollback','postcommit-cancel']
domain=ast.parse((W/schema).read_text(encoding='utf-8'))
names=[n.name for n in domain.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')]
assert len(names)==11 and len(set(names))==11
assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' for n in ast.walk(domain))
selectors=[service+'::'+function.name+'[write-rollback]',service+'::'+function.name+'[postcommit-cancel]',schema]
scope={'grade':'STATIC_LITERAL_NATIVE_SCOPE_UNRUN_AFTER_GENUINE_POSITIVE','product':product,'selectors':selectors,'expected_cases':{'physical':2,'schema':11,'total':13},'none_replay':False,'service_sha256':hashlib.sha256((W/service).read_bytes()).hexdigest(),'schema_sha256':hashlib.sha256((W/schema).read_bytes()).hexdigest(),'schema_literal_functions':names,'reserved_request_parameter':False,'resource':'Root dispatch only; E11S9 next priority, no authornative','limits':'Native13UNRUN. Current genuineNONE1PASS bounded only; fullSource/default/gates/phase OPEN.'}
(Q/'NEXT13.json').write_text(json.dumps(scope,indent=2)+'\n',encoding='utf-8')
hf=W/'docs/HANDOFF.md'
text=hf.read_text(encoding='utf-8')
state=('SOURCE_WIP product7f08ec0b0/codeadbe3c94/test4dc3ecb4 frozen. ACTUAL ROOT-SOURCE-COST7F-ARM genuineNONE1PASS/CLEAN/complete119.12s/0skip-deselect; alloriginal PRIMARY->Source->SYSTEM->B2physicalcustody/assertions/original30s passed. '
       'ROOT_B2_FIRST_GENUINE_PASS934107af/receipt8d2630d5/raw3f3e4506; bounded actualtiming/publisher positive, no nativecompiler-count claim because passingstdoutnotpublished. '
       'Root samebatch costdelta review8682 CLOSED0_SOURCE; currentPG2 f188726f GREEN159/CLEAN/allinputsidentical. HOST11 +1411->22layoutcalls/23026definitions/110classes retained; FractioncofactorREFUTED/no priming; original9f earlierPRIMARYRED and614/344/e310/1affREDs preservedexact/correction3286. '
       'Released doc-onlyresultcarrier now; Source/test unchanged. NEXT13 literalASTvalidated physical write-rollback+postcommit-cancel FIRST then11schemafunctions; all13nativeUNRUN/noNONEreplay. '
       'Root dispatch only after resourcequeue/E11S9priority, no authornative. Physical2 no longer blockedbypositive but NOT yetaccepted. Native13/currentaffectedunion/H1H5/metadata16/historicalpriorFULL/STREAMbootUnknown/fullSource/default/gates/release/phase5+6 OPEN. NormalSync98821LOCK_HELD/nooverride; nextsyncaftercarrier.')
prefixes=['SOURCE SYSTEM V2 CONSUMER CURRENT / recon_takeover / Root01a187fc / win-naji SAME156:','- **P5 E13/E17 native reconciliation runtime CURRENT:**','| P5 E13/E17 native reconciliation runtime | recon_takeover / Root01a187fc / win-naji SAME156 |']
lines=text.splitlines()
for prefix in prefixes:
    at=[i for i,line in enumerate(lines) if line.startswith(prefix)]
    assert len(at)==1
    lines[at[0]]=prefix+' '+state+(' |' if prefix.startswith('|') else '')
hf.write_text('\n'.join(lines)+'\n',encoding='utf-8')
subprocess.run(['git','diff','--check'],cwd=W,check=True)
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','Record genuine Source B2 native pass and remaining physical controls'],cwd=W,check=True)
subprocess.run(['git','push','origin','HEAD'],cwd=W,check=True)
carrier=subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()
assert subprocess.check_output(['git','diff','--name-only',product,carrier],cwd=W,text=True).splitlines()==['docs/HANDOFF.md']
old=subprocess.check_output(['git','ls-tree','-r',product],cwd=W).splitlines()
new=subprocess.check_output(['git','ls-tree','-r',carrier],cwd=W).splitlines()
assert [line for line in old if not line.endswith(b'\tdocs/HANDOFF.md')]==[line for line in new if not line.endswith(b'\tdocs/HANDOFF.md')]
packet={'grade':'HF_ONLY_RESULT_CARRIER_SOURCE_TEST_TOOL_PLAN_INPUT_EQUIVALENCE_PENDING_ROOT','product':product,'carrier':carrier,'changed_paths':['docs/HANDOFF.md'],'all_other_tree_blobs_exact':True,'Source_test_sha_exact':True,'pg2_original_receipt_unchanged_sha256':hashlib.sha256((Q/'pg2/PG_RECEIPT.json').read_bytes()).hexdigest(),'NEXT13_sha256':hashlib.sha256((Q/'NEXT13.json').read_bytes()).hexdigest(),'no_newcode_or_scope':'Result/currentNext only; no B2API/lease/product amendments. Root independently reuses exact effectivePG inputs; no159replay orpassedNONEreplay.'}
(Q/'PASS_CARRIER.json').write_text(json.dumps(packet,indent=2)+'\n',encoding='utf-8')
print(json.dumps(packet,indent=2))
