import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime'
Q=Path(__file__).parent
BASE='f1b3ed8141a5bbadcf73e04fb27450127dad56da'
def old(path):return subprocess.check_output(['git','-C',str(WT),'show',BASE+':'+path])
def dump(n):return ast.dump(n,include_attributes=False)
supplier='tests/unit/execution/test_ownership_supplier.py'
b=ast.parse(old(supplier));c=ast.parse((WT/supplier).read_text(encoding='utf-8'))
negative='test_actual_query_order_history_refuses_audited_donated_successors'
before=next(n for n in b.body if getattr(n,'name',None)==negative)
after=next(n for n in c.body if getattr(n,'name',None)==negative)
c.body[c.body.index(after)]=before
assert dump(c)==dump(b)
adoption='tests/unit/service/test_native_recon_adoption.py'
b=ast.parse(old(adoption));c=ast.parse((WT/adoption).read_text(encoding='utf-8'))
imports=next(n for n in c.body if isinstance(n,ast.ImportFrom)and n.module=='threading')
assert [a.name for a in imports.names]==['Event','get_ident']
imports.names=[a for a in imports.names if a.name!='get_ident']
name='test_native_query_fill_reception_is_separate_from_order_time_and_association_is_once'
bf=next(n for n in b.body if getattr(n,'name',None)==name)
cf=next(n for n in c.body if getattr(n,'name',None)==name)
body=next(n for n in cf.body if isinstance(n,ast.With)).body
original=next(n for n in bf.body if isinstance(n,ast.With)).body
pending=next(n for n in body if getattr(n,'name',None)=='associations_pending')
assoc=next(n for n in body if getattr(n,'name',None)=='associations')
oa=next(n for n in original if getattr(n,'name',None)=='associations')
old_lambda=oa.body[0].value.args[0].args[0]
assert isinstance(old_lambda,ast.Lambda)
assert dump(pending.body[0].value.args[0])==dump(old_lambda.body)
newcall=assoc.body[0].value.args[0]
assert isinstance(newcall.args[0],ast.Name)and newcall.args[0].id=='associations_pending'
newcall.args[0]=copy.deepcopy(old_lambda)
assert dump(assoc)==dump(oa)
body.remove(pending)
abort=next(n for n in body if getattr(n,'name',None)=='abort_after_actual_append')
expected=ast.parse('assert get_ident() == actual_writer._owner\nwriter = actual_writer._writer\nassert writer is not None').body
assert [dump(n)for n in abort.body[:3]]==[dump(n)for n in expected]
assert len(abort.body)==4 and isinstance(abort.body[-1],ast.If)
assert dump(abort.body[-1].test)==dump(ast.parse('associations_pending(writer)',mode='eval').body)
abort.body=abort.body[3:]
abort.body[0].test=ast.parse('associations()',mode='eval').body
fi=next(i for i,n in enumerate(body)if isinstance(n,ast.Assign)and isinstance(n.targets[0],ast.Name)and n.targets[0].id=='failure')
assert dump(body[fi+1])==dump(ast.parse('assert associations() == ()').body[0])
body.pop(fi+1)
assert dump(c)==dump(b),'Adoption original wholemodule inverse differs'
assert not subprocess.check_output(['git','-C',str(WT),'diff','--name-only',BASE,'--','src']).strip()
raw=WT/'.cache/linux-gate/SOURCE-QUERY-PAIR-f1b3/run-0001/pytest-A.log'
text=raw.read_text(encoding='utf-8')
assert 'BOUNDED_WRITER_CANNOT_WAIT_ON_ITSELF' in text and '1 failed in 14.74s' in text
source=(WT/'src/trader/store/repos/execution.py').read_text(encoding='utf-8')
tree=ast.parse(source)
projection=next(n for n in tree.body if getattr(n,'name',None)=='_ownership_order_projection')
query=next(n for n in tree.body if getattr(n,'name',None)=='_ownership_query_projection')
guards=[]
for fn in [projection,query]:
    for n in ast.walk(fn):
        if isinstance(n,ast.Raise)and isinstance(n.exc,ast.Call)and isinstance(n.exc.func,ast.Name)and n.exc.func.id=='RepositoryConflictError':
            guards.append({'function':fn.name,'line':n.lineno,'message':ast.literal_eval(n.exc.args[0])})
result={'grade':'ROOT_OPEN1_EXACT_NEGATIVE_ORACLE_AND_MEASURED_WRITER_FIXTURE_CORRECTION_SOURCE_ONLY',
 'before':BASE,'product_src_all_exact':True,
 'supplier_whole_module_inverse_except_one_new_negative_node':True,
 'adoption_whole_original_module_inverse_exact':True,
 'original_prefix_read_expression_exact':True,'outside_writer_original_bounded_call_preserved':True,
 'abort_change':'Actual owner thread/get_ident and actual same _writer; original prefix read direct, SAME declared failure only when actual association exists. Initial empty association assertion added; all old rollback/idempotent/restart/dbstate/financial assertions retained.',
 'native_cause':{'label':'SOURCE-QUERY-PAIR-f1b3','result':'CLEANRED1FAIL0PASS14.74s positiveFalse; earliestUNRUN','raw_sha256':hashlib.sha256(raw.read_bytes()).hexdigest()},
 'Root_review_sha256':hashlib.sha256((Q/'ROOT_SUP_REVIEW.json').read_bytes()).hexdigest(),
 'guard_specific_plan':json.loads((Q/'ORACLE_SCOPE.json').read_text(encoding='utf-8')),
 'guards_in_original_order':sorted(guards,key=lambda x:x['line']),
 'foreign_two_site_collision':'Same original nested context code object from actual function co_consts; actual exception frame fixed integer at must equal new orderseq, not later note cursor. No arbitrary locals output/callback/frame substitute.',
 'counterfactual':'Removing each earlier targeted guard yields different later missing-note error or no error. Foreign actor/component also assert original context orderseq to distinguish repeated same-error sites; intentional missing-note remains exempt.',
 'source_after':'UNRUN changed18 +positiveFalse/True; priorgeneric28PASS retainedbounded, notintegratedreviewclosure. Earliest onlyaftergenuinepositivesPASS.'}
(Q/'ORACLE_ABORT_PROOF.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(hashlib.sha256((Q/'ORACLE_ABORT_PROOF.json').read_bytes()).hexdigest())
