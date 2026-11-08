from pathlib import Path
import ast
import copy
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-paper-issuer';Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-active-configuration-v1/remaining-issuer-config-scope-v1/functional-A8-remedy'
def git(*args):return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
base='30c1236c81711d989a026f8ba4f28b253a4ba8ff';source='fdb370b73c3873adcd9d139cf6513fa11f65cd79';head='fe0d509759c776f75014eec0b186a8d7b8e54ad6';path='tests/unit/service/test_paper_runtime.py'
assert git('rev-parse','HEAD')==head and not git('status','--porcelain')
assert git('diff','--name-only',source,head).splitlines()==['docs/HANDOFF.md']
assert not git('diff',base,source,'--','src','scripts','deploy','deps','config')
old=ast.parse(git('show',base+':'+path));new=ast.parse((W/path).read_text(encoding='utf-8'))
new.body=[n for n in new.body if not (isinstance(n,ast.FunctionDef) and n.name=='_functional_paper_runtime_settings') and not (isinstance(n,ast.ImportFrom) and n.module=='trader.config.registry')]
for n in new.body:
    if isinstance(n,ast.ImportFrom) and n.module=='trader.config.keys':n.names=[a for a in n.names if a.name!='EXEC_REPORT_WAIT_MS']
oldf={n.name:n for n in old.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
names=['test_paper_runtime_owns_real_genesis_source_and_reaps_without_live_or_restored_claim','test_actual_risk_engine_refusal_waits_one_native_full_step_without_a_live_alias','test_cancelled_real_risk_publication_retains_writer_then_refuses_late_commit','test_real_full_is_accounted_after_observer_loss_and_preserves_restrictive_clock','test_actual_issued_work_altered_unit_is_refused_before_effect','test_native_paper_start_restores_actual_20k_audit_history_with_live_loop']
for fn in [n for n in new.body if isinstance(n,ast.FunctionDef) and n.name in names]:
    assignment=fn.body[0];assert isinstance(assignment,ast.Assign)
    value=assignment.value
    if isinstance(value,ast.IfExp):assignment.value=value.orelse
    else:
        assert isinstance(value,ast.Call) and value.func.id=='_functional_paper_runtime_settings'
        assignment.value=ast.Call(func=ast.Name(id='settings_at',ctx=ast.Load()),args=[value.args[0]],keywords=[])
    if fn.name in [names[2],names[4]]:
        loops=[n for n in ast.walk(oldf[fn.name]) if isinstance(n,ast.For) and isinstance(n.iter,ast.Call) and ast.unparse(n.iter)=='range(100)'];assert len(loops)==1
        found=[]
        for n in ast.walk(fn):
            for _,items in ast.iter_fields(n):
                if isinstance(items,list):
                    for i,item in enumerate(items):
                        if isinstance(item,ast.AsyncWith) and len(item.body)==1 and isinstance(item.body[0],ast.While) and ast.unparse(item.body[0].test)=='not runtime._job.pending':found.append((items,i))
        assert len(found)==1;items,i=found[0];items[i]=copy.deepcopy(loops[0])
fixed=[0]
def restore(oldnode,newnode):
    if isinstance(oldnode,ast.Constant) and oldnode.value==10 and isinstance(newnode,ast.BinOp) and ast.unparse(newnode)=='FUNCTIONAL_JOURNAL_WAIT_MS / 1000':fixed[0]+=1;return copy.deepcopy(oldnode)
    assert type(oldnode) is type(newnode),(type(oldnode).__name__,type(newnode).__name__)
    if isinstance(oldnode,ast.AST):
        for field in oldnode._fields:setattr(newnode,field,restore(getattr(oldnode,field),getattr(newnode,field)))
    elif isinstance(oldnode,list):
        assert len(oldnode)==len(newnode);return [restore(a,b) for a,b in zip(oldnode,newnode,strict=True)]
    else:assert oldnode==newnode,(oldnode,newnode)
    return newnode
new=restore(old,new);assert fixed[0]==14 and ast.dump(old)==ast.dump(new)
review={'status':'CLOSED0_REMAINING_FUNCTIONAL_PREPARATION_DELTA','reviewer':'Root01a187fc nonauthor UIDfixture','source':source,'carrier':head,'independent_whole_module_inverse_exact':True,'explicit_functional_setting_nodes':6,'setting_cases':8,'functional_wait_sites':14,'bounded_async_setup_nodes':2,'findings':[],'scope':'Only declareddirectPaper Settings30s andfunctionalEvent/setupwaits. DirectPaper hasnoCore link; Store-backed5unchanged. OriginalB3 deadline8s/8s/500 andalloriginaleffect/assertion payloads exact. Productbytesexact.','native_after':'UNRUN exact98selectors; prior5PASS andold500diagnosticexcluded/reused. Actualnativeexpire500last mustretainwrong-phasepreFULL vsintendedpostFULL distinction. No whole/ARM/phaseclaim.'}
(Q/'ROOT_REVIEW.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8');print(json.dumps(review))
