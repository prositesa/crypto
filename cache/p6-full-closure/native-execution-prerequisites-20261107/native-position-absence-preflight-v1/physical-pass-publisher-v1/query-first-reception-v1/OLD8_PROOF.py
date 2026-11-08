import ast
import hashlib
import json
import subprocess
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO');WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime';Q=Path(__file__).parent
BASE='6daf2eb003843d01a297d5a0cffc8578a9d089e2'
def old(path):return subprocess.check_output(['git','-C',str(WT),'show',BASE+':'+path])
def dump(n):return ast.dump(n,include_attributes=False)
path='tests/unit/service/test_native_recon_adoption.py'
b=ast.parse(old(path));c=ast.parse((WT/path).read_text(encoding='utf-8'))
name='test_native_query_fill_causal_join_refuses_individually_audited_inconsistent_data'
bn=next(n for n in b.body if getattr(n,'name',None)==name)
cn=next(n for n in c.body if getattr(n,'name',None)==name)
assert dump(bn.decorator_list[0])==dump(cn.decorator_list[0])
assert len(ast.literal_eval(cn.decorator_list[0].args[1]))==8
assert ast.literal_eval(cn.decorator_list[0].args[0])=='damage'
target=next(n for n in ast.walk(cn)if isinstance(n,ast.FunctionDef)and n.name=='original_primitive')
assert any(isinstance(n,ast.Call)and ast.unparse(n.func)=='repository._query_fill_reception_pending'for n in ast.walk(target))
assert any(isinstance(n,ast.Call)and ast.unparse(n.func)=='load_row'for n in ast.walk(target))
c.body[c.body.index(cn)]=bn
assert dump(c)==dump(b),'Only original eight node may change'
assert not subprocess.check_output(['git','-C',str(WT),'diff','--name-only',BASE,'--','src']).strip()
execution=ast.parse((WT/'src/trader/store/repos/execution.py').read_text(encoding='utf-8'))
guard=next(n for n in execution.body if getattr(n,'name',None)=='_ownership_query_projection')
raises=[n for n in ast.walk(guard)if isinstance(n,ast.Raise)and isinstance(n.exc,ast.Call)and n.exc.args and isinstance(n.exc.args[0],ast.Constant)and n.exc.args[0].value=='OWNERSHIP_QUERY_FILL_CAUSE_CHANGED']
assert len(raises)==1
sql=(WT/'src/trader/store/migrations/0001_core.sql').read_text(encoding='utf-8')
assert 'CREATE TRIGGER "fill_no_update" BEFORE UPDATE ON "fill"'in sql
result={'grade':'ORIGINAL_EIGHT_FIXTURE_PREPARATION_SOURCE_ONLY_NATIVE8_UNRUN','claim_before_code':BASE,
 'Root_proposal_sha256':hashlib.sha256((Q/'OLD8_FIXTURE_PROPOSAL.json').read_bytes()).hexdigest(),
 'whole_test_module_inverse_except_only_existing8node':True,'all_product_src_bytes_exact536':True,
 'literal_cases':8,'schema_product_unchanged':True,
 'trigger_custody':'Prove original fill_no_update refusal; capture original definition; drop ONLYthat test trigger; exactselectedrow UPDATE rowcount1; finally restore+exactschema before consumer',
 'composed_finite_oracle':'Exact perdamage RECON error OR OWNERSHIP_QUERY_FILL_CAUSE_CHANGED onlyfor7pointerfaults; missing-original RECONonly. UnexpectederrorsRED.',
 'upstream_original_guard':{'file':'src/trader/store/repos/execution.py','node':'_ownership_query_projection','line':raises[0].lineno,'message':'OWNERSHIP_QUERY_FILL_CAUSE_CHANGED','reason':'Physical actual FillRow audit_seq differs from original contiguous Query-fill audit sequence; no guard/cache weakening.'},
 'direct_original_primitive':'SAMEactualWriter/FULL/ownerthread+connection identity/repository._check; actualphysicalDispatchRecord viaoriginaljournal.record and FillRow viaoriginal load_row; exact8RECONcausalerrors. Negative DATA notreadiness.',
 'preserved':'Alloriginal8damagevalues/payload/kinds plus dbstate/financial assertions; allotherwholemoduleAST includingactualearliest/positives/hostile2 exact; noSource/SYSTEM/config/defaultClock/Domain/OMS/readiness change.',
 'previous_actuals':'Supplier28PASS177.60s/corrected20PASS147.58s/earliest5PASS34.44s bounded and RootCLOSED0 supplier3b52+earliestcd9d retained; no replay.',
 'native_after':'UNRUN8 originalscope only; all159owner/ARM/full/default/phaseOPEN',
 'test_sha256':hashlib.sha256((WT/path).read_bytes()).hexdigest()}
(Q/'OLD8_PROOF.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(hashlib.sha256((Q/'OLD8_PROOF.json').read_bytes()).hexdigest())
