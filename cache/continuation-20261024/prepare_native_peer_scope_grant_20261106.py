from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
T=P/'current-architecture-repair-20261106/native-peer-import-grant-v1';assert not T.exists();T.mkdir()
name='tests/architecture/rules/scope_brain.py';original=(W/name).read_bytes()
assert hashlib.sha256(original).hexdigest()=='1563e4c2c28c414b909f7744248fca4d5b23a1e96831764bb245c3e808b59a4b'
target_path='src/trader/sys/service/brain_account_operation.py'
row='''    Grant(
        "src/trader/sys/service/brain_account_operation.py",
        "SCOPE-NET",
        "imports socket",
        BRAIN_PLAN + " AMENDMENT 6 B6/B7 native ACCOUNTOP caller custody",
        (
            "Read only kernel SO_PEERCRED on the supplied owned local AF_UNIX socket as "
            "native uid1120 before current/claim/cancel/complete or read-only metadata "
            "handling; no connection, destination, sender or effect permission."
        ),
    ),
'''
text=original.decode('utf-8');needle='EARLY_BRAIN_GRANTS: tuple[Grant, ...] = (\n';assert text.count(needle)==1
text=text.replace(needle,needle+row)
before=ast.parse(original.decode('utf-8'));after=ast.parse(text)
assignment=next(x for x in after.body if isinstance(x,ast.AnnAssign) and isinstance(x.target,ast.Name) and x.target.id=='EARLY_BRAIN_GRANTS')
assert isinstance(assignment.value,ast.Tuple)
new=assignment.value.elts.pop(0)
assert isinstance(new,ast.Call) and [ast.literal_eval(x) for x in new.args[:3]]==[target_path,'SCOPE-NET','imports socket']
assert ast.dump(before,include_attributes=False)==ast.dump(after,include_attributes=False)
out=T/'files'/name;out.parent.mkdir(parents=True,exist_ok=True);out.write_text(text,encoding='utf-8',newline='\n')
py=R/'.venv/Scripts/python.exe';results=[]
for action in [('check',),('format','--check')]:
 run=subprocess.run([str(py),'-I','-m','ruff',*action,'--stdin-filename',name,'-'],input=out.read_bytes(),cwd=W,capture_output=True)
 results.append({'action':action,'exit':run.returncode,'output':(run.stdout+run.stderr).decode('utf-8')})
(T/'STATIC.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8');assert all(x['exit']==0 for x in results)
# Actual architecture SDK, used only as a pure AST development check. No test imports
# for selector spelling, no pytest collection, no socket or production execution.
sys.dont_write_bytecode=True;sys.path.insert(0,str(W))
from tests.architecture.rules.scope import Grant, apply_grants, scan_scope_law
old_env={};new_env={}
exec(compile(original,name,'exec'),old_env);exec(compile(out.read_bytes(),name,'exec'),new_env)
old_grants=old_env['EARLY_BRAIN_GRANTS'];new_grants=new_env['EARLY_BRAIN_GRANTS']
assert len(new_grants)==len(old_grants)+1 and new_grants[1:]==old_grants
source=(W/target_path).read_text(encoding='utf-8');findings=scan_scope_law(ast.parse(source),target_path)
old_remaining=apply_grants(findings,old_grants);new_remaining=apply_grants(findings,new_grants)
assert len(old_remaining)==1 and old_remaining[0].rule=='SCOPE-NET' and old_remaining[0].detail=='imports socket'
assert not new_remaining
probes=[]
for path,code in [('src/foreign/not_this_owner.py','import socket'),(target_path,'import subprocess'),
 (target_path,'import keyring'),(target_path,'import socket\nsocket.socket()')]:
 observed=scan_scope_law(ast.parse(code),path);remaining=apply_grants(observed,new_grants)
 assert remaining,(path,code)
 probes.append({'path':path,'code':code,'refused':True,'remaining':[(x.rule,x.detail) for x in remaining]})
ready={'status':'EXACT_NATIVE_CALLER_IMPORT_ROW_SOURCE_ONLY; NOT_NATIVE_ACCEPTANCE',
 'file':name,'original_sha256':hashlib.sha256(original).hexdigest(),'candidate_sha256':hashlib.sha256(out.read_bytes()).hexdigest(),
 'actual_source_pin':hashlib.sha256((W/target_path).read_bytes()).hexdigest(),
 'one_exact_row':[target_path,'SCOPE-NET','imports socket'],'all_other_AST_grants_order_packages_PINNED_functions_exact':True,
 'old_actual_AST_finding':1,'new_actual_AST_ungranted':0,'negative_AST_probes':probes,
 'classification':'PERMISSION_WIDENING >=CORE/TW7/SafeBox/IMAGE as applicable; no rule/UID/socketauth relaxation.',
 'source_claim':'99d5670de49cbb69b5f529c3e4280d16d494845f5cfb20ef93b33aeacffa396f',
 'original_native_RED':'f32487P2F520952/removedtrue preserved; failed2+meaningfulchangedStore scope NEXT'}
(T/'SOURCE_READY.json').write_text(json.dumps(ready,indent=2)+'\n',encoding='utf-8')
print(json.dumps(ready),flush=True)
