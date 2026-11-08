from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-private-vault-migration-source';Q=R/'.cache/p6-full-closure/train7-pr142-inherited-repair-v1/account-record-fixtures-e11/native78-attribution-v1'
def git(*args):return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
base='770e660ba25854d874dc14fa327d490c4fa19147';head='3b4bf09ff9fbe01a345848ddfd4907bfe3489a72'
assert git('rev-parse','HEAD')==head and not git('status','--porcelain')
assert not git('diff',base,head,'--','src','scripts','deploy','deps','config')
path='tests/integration/brain/test_core_runner_loopback.py';old=ast.parse(git('show',base+':'+path));new=ast.parse((W/path).read_text(encoding='utf-8'));found=[]
for n in ast.walk(new):
    for _,items in ast.iter_fields(n):
        if isinstance(items,list):
            for i,item in enumerate(items):
                if isinstance(item,ast.If) and ast.unparse(item.test)=='status_root is None':found.append((items,i,item))
assert len(found)==1;items,i,branch=found[0];assert ast.unparse(branch.body[0])=='enabled(journal, clock)';items.insert(i,branch.body.pop(0));assert ast.dump(new)==ast.dump(old)
path='tests/unit/brain/test_invocation_runtime.py';old=ast.parse(git('show',base+':'+path));new=ast.parse((W/path).read_text(encoding='utf-8'))
for node in new.body:
    if isinstance(node,ast.ImportFrom) and node.module=='tests.unit.brain.test_budget':node.names.insert(1,ast.alias(name='enabled'))
names=['test_production_context_is_fsynced_before_send_and_keeps_budget_rules','test_bound_runtime_refuses_missing_explicit_intent_before_any_debit']
for name in names:
    top=next(n for n in new.body if isinstance(n,ast.FunctionDef) and n.name==name);run=next(n for n in top.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='run');assert ast.unparse(run.body[1])=="directory = tmp_path / 'journal'" and ast.unparse(run.body[2])=='directory.mkdir(mode=448)';del run.body[1:3]
    withnode=run.body[1];assert isinstance(withnode,ast.With);call=withnode.items[0].context_expr;assert isinstance(call,ast.Call) and ast.unparse(call.args[0])=='directory';call.args[0]=ast.Name(id='tmp_path',ctx=ast.Load());withnode.body.insert(0,ast.Expr(value=ast.Call(func=ast.Name(id='enabled',ctx=ast.Load()),args=[ast.Name(id='journal',ctx=ast.Load()),ast.Name(id='clock',ctx=ast.Load())],keywords=[])))
assert ast.dump(new)==ast.dump(old)
for path,changed in [('tests/unit/brain/test_admin.py',{'test_disable_after_real_synthetic_loopback_probe_prevents_next_dispatch_without_refund'}),('tests/unit/service/test_brain_account_status.py',set())]:
    old=ast.parse(git('show',base+':'+path));new=ast.parse((W/path).read_text(encoding='utf-8'));a={n.name:ast.dump(n) for n in old.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))};b={n.name:ast.dump(n) for n in new.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))};assert all(b[k]==v for k,v in a.items() if k not in changed)
    if not changed:
        assert set(b)-set(a)=={'test_diagnostic_actual_signout_pending_refusal_origin'}
        diag=next(n for n in new.body if isinstance(n,ast.FunctionDef) and n.name=='test_diagnostic_actual_signout_pending_refusal_origin');text=ast.unparse(diag)
        assert 'f_locals' not in text and 'f_globals' not in text and 'interpreter_event[1]' not in text
        assert 'sys.settrace(previous)' in text and 'len(events) >= 512' in text and 'frame.f_trace_lines = False' in text
        assert text.count("test_actual_lifecycle_retires_only_its_pending_status_intent(status_files, tmp_path, 'signout')")==1
review={'status':'CLOSED0_FIXTURE_AND_OBSERVER_SOURCE_PREPARATION','reviewer':'Root01a187fc nonauthor E11fixture','source':head,'findings':[],'independent_checks':['Wholeloopback module inverse exact after moving legacyfakeHUMAN enable inside existing noSTATUS branch','Wholeinvocation module inverse exact after2private0700journaldirs andremoving2fakeHUMAN calls; actualStatusOwner genuineHUMAN path retained','AllotherAdmin tests exact; changeddisablecase explicitly verifiesdisabledsettings/statusretirement/originalHUMANlineage/no newjournal/debit/refund/wire with exactactual earlier SIGNED_IN_CONTEXT_REQUIRED; olddownstream DISABLEDmessage targetnotreached','ALLoldStatus testnodes exact; observercalls originalsignoutcase once with13fixedCodeObjects/classes/lineonly,512cap/overflowUNKNOWN/finallytraceRestore, no locals/args/messages orproductreplacement','Allproduct/scripts/deploy/config/dependencybytes exact770'], 'native_after':'UNRUN; currentPGGREEN188 thenexact4failed+1observeronly. Original73+385 reused; fifthmaskedcause remainsunmeasured andno productfix authorized. No phase/merge acceptance.'}
(Q/'ROOT_REVIEW_3B4B.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8');print(json.dumps(review))
