import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO');WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime';Q=Path(__file__).parent
BASE='3297c3f2d449afe369ddf872c253765c6571a103';path='tests/unit/execution/test_position_absence_cut.py'
def dump(n):return ast.dump(n,include_attributes=False)
old=subprocess.check_output(['git','-C',str(WT),'show',BASE+':'+path]);b=ast.parse(old);c=ast.parse((WT/path).read_text(encoding='utf-8'))
def fn(tree,name):return next(n for n in tree.body if getattr(n,'name',None)==name)
helper=fn(c,'_publish_original_absence')
removed=0
for n in ast.walk(helper):
    if isinstance(n,ast.Dict):
        for i in reversed(range(len(n.keys))):
            if isinstance(n.keys[i],ast.Constant)and n.keys[i].value=='book':
                assert dump(n.values[i])==dump(ast.parse('RiskBook.LIVE',mode='eval').body)
                n.keys.pop(i);n.values.pop(i);removed+=1
assert removed==2
count=fn(c,'test_original_absence_consumer_refuses_bypassed_count_before_any_effect')
outer=next(n for n in count.body if isinstance(n,ast.With)).body
before=next(n for n in outer if isinstance(n,ast.Assign)and isinstance(n.targets[0],ast.Name)and n.targets[0].id=='before')
assert dump(before.value)==dump(ast.parse("PositionRow.model_validate({**vars(data.before), 'book': RiskBook.LIVE}, strict=True)",mode='eval').body)
outer.remove(before)
projection=next(n for n in outer if isinstance(n,ast.Assign)and isinstance(n.targets[0],ast.Name)and n.targets[0].id=='projection')
assert dump(projection.value)==dump(ast.parse("PositionRow.model_validate({**vars(data.projection), 'book': RiskBook.LIVE}, strict=True)",mode='eval').body)
projection.value=ast.parse('data.projection.model_copy(deep=True)',mode='eval').body
replace=next(n for n in ast.walk(count)if isinstance(n,ast.Call)and isinstance(n.func,ast.Name)and n.func.id=='replace')
assert sum(k.arg=='before'for k in replace.keywords)==1
replace.keywords=[k for k in replace.keywords if k.arg!='before']
class Undo(ast.NodeTransformer):
    refs=0
    def visit_Name(self,n):
        if n.id=='before'and isinstance(n.ctx,ast.Load):self.refs+=1;return ast.parse('data.before',mode='eval').body
        return n
u=Undo();u.visit(count);assert u.refs==6,u.refs
assert dump(c)==dump(b),'Wholemodule inverse differs'
assert not subprocess.check_output(['git','-C',str(WT),'diff','--name-only',BASE,'--','src']).strip()
shared='tests/unit/execution/test_ownership_supplier.py';assert (WT/shared).read_bytes()==subprocess.check_output(['git','-C',str(WT),'show',BASE+':'+shared])
actual=json.loads((Q/'ABSENCE6_ACTUAL.json').read_text(encoding='utf-8'));assert actual['exit_code']==1 and actual['clean_unchanged']
raw=WT/'.cache/linux-gate/SOURCE-ABSENCE6-91558/run-0001/pytest-A.log';assert 'ROW_AUDIT_BOOK_REFUSED'in raw.read_text(encoding='utf-8')
r={'grade':'ACTUAL_NATIVE_SETUP_BOOK_SCOPE_CORRECTION_ONLY_NO_PRODUCT_CAUSE','before_claim':BASE,'actual':'SOURCE-ABSENCE6-91558 CLEANRED1FAIL0PASS2.97s positiveoffset beforeconsumer;5UNRUN','raw_sha256':hashlib.sha256(raw.read_bytes()).hexdigest(),'whole_module_inverse_exact':True,'delta':'Bothstrictbefore/projection LIVE tied actualRuntime/AuditContext; malformedbranch pairedproof.before andfinalphysicalrowlookup samebook. Sixbefore aliases restoredinproof.','all_product536_unchanged':True,'shared_codec_helper_api_bytes_exact':True,'all_original_time_cut_Count_values_oracles_and_other_functions_exact':True,'rawhost_fence_cause':'UNMEASURED; no productpatch','native_after':'UNRUN failed1+unrun5 aftercurrentPG/RootUID10release only/no priorpassedreplay','test_sha256':hashlib.sha256((WT/path).read_bytes()).hexdigest()}
(Q/'ABSENCE_BOOK_PROOF.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8');print(hashlib.sha256((Q/'ABSENCE_BOOK_PROOF.json').read_bytes()).hexdigest())
