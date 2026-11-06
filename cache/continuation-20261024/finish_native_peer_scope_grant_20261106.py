from pathlib import Path
import ast
import hashlib
import json
import sys

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
T=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/current-architecture-repair-20261106/native-peer-import-grant-v1'
name='tests/architecture/rules/scope_brain.py';target_path='src/trader/sys/service/brain_account_operation.py'
original=(W/name).read_bytes();candidate=(T/'files'/name).read_bytes()
assert hashlib.sha256(original).hexdigest()=='1563e4c2c28c414b909f7744248fca4d5b23a1e96831764bb245c3e808b59a4b'
assert all(x['exit']==0 for x in json.loads((T/'STATIC.json').read_text(encoding='utf-8')))
failure=T/'SDK_CONTEXT_FAILURE.json'
if not failure.exists():
 failure.write_text(json.dumps({'state':'HOST_STDLIB_SDK_IMPORT_FAILED_BEFORE_AST_CHECKS','reason':'ModuleNotFoundError pytest via architecture SDK conftest dependency; use existing locked project venv for pure AST checks, no pytest execution','native':False},indent=2)+'\n',encoding='utf-8')
else:
 assert json.loads(failure.read_text(encoding='utf-8'))['native'] is False
probe_failure=T/'SDK_NEGATIVE_PROBE_CONTEXT_FAILURE.json'
if not probe_failure.exists():
 probe_failure.write_text(json.dumps({'state':'HOST_NEGATIVE_PROBE_MISIDENTIFIED_CONSTRUCTOR_AS_NETWORK_IO','old_probe':'socket.socket()','correction':'The actual scope SDK classifies create_connection, not the inert socket constructor; use actual forbidden network API, no grant/rule change.','native':False},indent=2)+'\n',encoding='utf-8')
sys.dont_write_bytecode=True;sys.path.insert(0,str(W))
from tests.architecture.rules.scope import apply_grants, scan_scope_law
old_env={};new_env={}
exec(compile(original,name,'exec'),old_env);exec(compile(candidate,name,'exec'),new_env)
old_grants=old_env['EARLY_BRAIN_GRANTS'];new_grants=new_env['EARLY_BRAIN_GRANTS']
assert len(new_grants)==len(old_grants)+1 and new_grants[1:]==old_grants
source=(W/target_path).read_bytes();findings=scan_scope_law(ast.parse(source.decode('utf-8')),target_path)
old_remaining=apply_grants(findings,old_grants);assert len(old_remaining)==1
assert old_remaining[0].rule=='SCOPE-NET' and old_remaining[0].detail=='imports socket'
assert not apply_grants(findings,new_grants)
probes=[]
for path,code in [('src/foreign/not_this_owner.py','import socket'),(target_path,'import subprocess'),(target_path,'import keyring'),(target_path,'import socket\nsocket.create_connection(("example.invalid", 443))')]:
 remaining=apply_grants(scan_scope_law(ast.parse(code),path),new_grants);assert remaining,(path,code)
 probes.append({'path':path,'code':code,'refused':True,'remaining':[(x.rule,x.detail) for x in remaining]})
ready={'status':'EXACT_NATIVE_CALLER_IMPORT_ROW_SOURCE_ONLY; NOT_NATIVE_ACCEPTANCE',
 'file':name,'original_sha256':hashlib.sha256(original).hexdigest(),'candidate_sha256':hashlib.sha256(candidate).hexdigest(),
 'actual_source_pin':hashlib.sha256(source).hexdigest(),'one_exact_row':[target_path,'SCOPE-NET','imports socket'],
 'all_other_AST_grants_order_packages_PINNED_functions_exact':True,'old_actual_AST_finding':1,'new_actual_AST_ungranted':0,
 'negative_AST_probes':probes,'classification':'PERMISSION_WIDENING >=CORE/TW7/SafeBox/IMAGE as applicable; no rule/UID/socketauth relaxation.',
 'source_claim':'99d5670de49cbb69b5f529c3e4280d16d494845f5cfb20ef93b33aeacffa396f',
 'original_native_RED':'f32487P2F520952/removedtrue retained; actualfailed2+meaningfulchangedStore scope NEXT'}
(T/'SOURCE_READY.json').write_text(json.dumps(ready,indent=2)+'\n',encoding='utf-8')
print(json.dumps(ready),flush=True)
