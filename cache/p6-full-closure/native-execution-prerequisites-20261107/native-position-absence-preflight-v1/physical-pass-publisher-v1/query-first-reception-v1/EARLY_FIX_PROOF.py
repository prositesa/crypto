import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO');WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime';Q=Path(__file__).parent
BASE='e27ba05cad8fea1c98786ffa77975c738df60bd4'
def old(path):return subprocess.check_output(['git','-C',str(WT),'show',BASE+':'+path])
def dump(n):return ast.dump(n,include_attributes=False)
def node(tree,name):return next(n for n in tree.body if getattr(n,'name',None)==name)
path='src/trader/store/repos/recon_runtime.py'
b=ast.parse(old(path));c=ast.parse((WT/path).read_text(encoding='utf-8'))
before=node(node(b,'NativeReconRepository'),'_query_fill_reception_pending')
after=node(node(c,'NativeReconRepository'),'_query_fill_reception_pending')
condition=ast.parse('not matches or original_reception not in matches',mode='eval').body
check=next(n for n in after.body if isinstance(n,ast.If)and dump(n.test)==dump(condition))
oldcheck=next(n for n in before.body if isinstance(n,ast.If)and 'not matches' in ast.unparse(n.test))
check.test=copy.deepcopy(oldcheck.test)
assignments={n.targets[0].id:n for n in after.body if isinstance(n,ast.Assign)and isinstance(n.targets[0],ast.Name)}
expected=ast.parse('receptions = tuple(_original_query_fill_reception(note, evidence, record, fill) for note in matches)\nearliest = min(receptions, key=lambda item: item.received_mono_ns)').body
assert dump(assignments['receptions'])==dump(expected[0])
assert dump(assignments['earliest'])==dump(expected[1])
after.body.remove(assignments['receptions']);after.body.remove(assignments['earliest'])
ret=next(n for n in reversed(after.body)if isinstance(n,ast.Return))
assert dump(ret.value)==dump(ast.parse('_NativeFillReception(evidence, earliest.received_mono_ns, earliest.boot_id, event_id)',mode='eval').body)
ret.value=copy.deepcopy(next(n for n in reversed(before.body)if isinstance(n,ast.Return)).value)
assert dump(c)==dump(b),'Whole product module inverse differs'
test='tests/unit/service/test_native_recon_adoption.py'
bt=ast.parse(old(test));ct=ast.parse((WT/test).read_text(encoding='utf-8'))
name='test_native_query_earlier_hostile_note_cannot_replace_current_effect_provenance'
assert getattr(ct.body[-1],'name',None)==name
assert dump(ast.Module(body=ct.body[:-1],type_ignores=[]))==dump(bt),'Original complete test prefix changed'
new=ct.body[-1]
dec=next(d for d in new.decorator_list if isinstance(d,ast.Call))
assert ast.literal_eval(dec.args[0])=='damage'and len(ast.literal_eval(dec.args[1]))==2
assert subprocess.check_output(['git','-C',str(WT),'diff','--name-only',BASE,'--','src']).decode().splitlines()==[path]
supplier='tests/unit/execution/test_ownership_supplier.py'
assert (WT/supplier).read_bytes()==old(supplier)
raw=WT/'.cache/linux-gate/SOURCE-QUERY-EARLY-b31a/run-0001/pytest-A.log'
actual=json.loads((Q/'EARLY_ACTUAL.json').read_text(encoding='utf-8'))
assert actual['exit_code']==1 and actual['clean_unchanged']and actual['receipt']['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
result={'grade':'ACTUAL_MEASURED_EARLIEST_CAUSE_BOUNDED_SOURCE_FIX_NATIVE_AFTER_UNRUN','claim_before_code':BASE,
 'proposal_sha256':hashlib.sha256((Q/'EARLY_REMEDY_PROPOSAL.json').read_bytes()).hexdigest(),
 'native_cause':'OriginalSource earliest CLEANRED1FAIL0PASS15.21s after originalpartial/full positives20PASS',
 'raw_sha256':hashlib.sha256(raw.read_bytes()).hexdigest(),
 'whole_product_module_inverse_exact':True,'changed_only':'Onehelper currentreceiptmembership preserved/eagerallmatchingoriginalcodec/minoriginaltime-bootonly; currentOMS evidence/eventID/effect/SQL/STREAM alloriginal',
 'original_complete_test_module_prefix_exact':True,'new_test_at_true_module_EOF':name,'new_cases':2,'supplier_tests_bytes_exact':True,
 'prep_failure_preserved':'HOSTILE_APPEND_PREP.json/HOSTILE_APPEND_PREP_BROKEN.txt; displaced original SELECT1 assert restored by exact original prefix BEFORE finalstatics',
 'source_sha256':hashlib.sha256((WT/path).read_bytes()).hexdigest(),'test_sha256':hashlib.sha256((WT/test).read_bytes()).hexdigest(),
 'Root_previous_supplier_review_closed_sha256':hashlib.sha256((Q/'ROOT_SUP_REVIEW_CLOSED.json').read_bytes()).hexdigest(),
 'current_native_after':'UNRUN affected5 earliestFIRST+partial/full2+hostile2. No159/ARM/default/phaseclaim; old8prepdebtOPEN.'}
(Q/'EARLY_FIX_PROOF.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result))
