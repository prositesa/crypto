from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
A=R/'.cache/continuation-20261024/linux-archives/P6-ARCH-REPAIR-CURRENT-20261106'
nodes=[
 'tests/architecture/test_import_contracts.py::test_the_real_tree_keeps_every_contract',
 'tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src',
 'tests/architecture/test_tripwires.py::test_the_early_brain_grants_name_a_file_that_exists_and_the_plan',
 'tests/architecture/test_tripwires.py::test_the_early_brain_adds_exactly_its_pinned_restricted_grants',
 'tests/unit/store/test_execution_runtime.py',
 'tests/unit/service/test_admin_composition.py',
 'tests/unit/service/test_safety_provision_entry.py',
 'tests/unit/service/test_safety_boot_causal.py']
m=json.loads((A/'manifest.json').read_text(encoding='utf-8'))
assert m['head']=='60abde459d105332a07ff2518aa62757930e41db' and len(m['files'])==2309
assert hashlib.sha256((A/'source.zip').read_bytes()).hexdigest()==m['archive_sha256']=='20cabdce2f25e0b2042a61cc3e29ada8b25af8d399b8d3bd2c1b945803a6b8ab'
for selector in nodes:
 name,_,suffix=selector.partition('::');syntax=ast.parse((A/'source'/name).read_text(encoding='utf-8'))
 if suffix:assert any(isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef)) and x.name==suffix for x in syntax.body)
 for x in ast.walk(syntax):
  if isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr=='parametrize' and x.args:
   arg=x.args[0]
   if isinstance(arg,ast.Constant) and isinstance(arg.value,str):assert 'request' not in [s.strip() for s in arg.value.split(',')]
   elif isinstance(arg,(ast.List,ast.Tuple)):assert 'request' not in [v.value for v in arg.elts if isinstance(v,ast.Constant)]
pref={'head':m['head'],'archive_sha256':m['archive_sha256'],'scope':'Only originalfailed2 +2actuallychangednativecallergrant checks +whole3changedStore/boot modules includingnew12 +actualoriginalfactoryboot consumer; no87replay.',
 'selectors':nodes,'literalAST_and_reserved_request_preflight':True,'count':'No collection/case count inferred','phase_closed':False}
dest=A/'ARCH_REPAIR_SCOPE_PREFLIGHT.json';assert not dest.exists();dest.write_text(json.dumps(pref,indent=2)+'\n',encoding='utf-8')
# Read-only lock check: existing descriptor O_RDONLY, shared nonblocking flock,
# immediately closed. No RouterOS/config/data writes and no ad-hoc test execution.
code='''import fcntl,json,os,sys
try:
    fd=os.open('/data/test-runs/.runner.lock',os.O_RDONLY|os.O_NOFOLLOW)
except OSError:
    print(json.dumps({'state':'UNKNOWN','read_only':True}));raise SystemExit(4)
try:
    try:fcntl.flock(fd,fcntl.LOCK_SH|fcntl.LOCK_NB)
    except BlockingIOError:
        print(json.dumps({'state':'BUSY','read_only':True}));raise SystemExit(3)
    print(json.dumps({'state':'FREE','read_only':True}))
finally:os.close(fd)
'''
check=subprocess.run(['C:/Windows/System32/OpenSSH/ssh.exe','-o','BatchMode=yes','-o','ConnectTimeout=20',
 'root@172.31.0.3','python3 -I -'],input=code.encode('utf-8'),capture_output=True,cwd=R)
status={'exit':check.returncode,'stdout':check.stdout.decode('utf-8'),'stderr':check.stderr.decode('utf-8'),'purpose':'READONLY_READY_CHECK_NOT_TEST_OR_GATE'}
(A/'ROUTER_READONLY_LOCK_STATUS.json').write_text(json.dumps(status,indent=2)+'\n',encoding='utf-8')
print(json.dumps(status),flush=True)
if check.returncode!=0:raise SystemExit(check.returncode)
assert json.loads(check.stdout)['state']=='FREE'
subprocess.run([sys.executable,'-I','-X','utf8',str(R/'.cache/continuation-20261024/run_existing_tree_router.py'),
 str(W),str(A),'P6-ARCH-FAILED2-AND-AFFECTED-ARM',*nodes],cwd=R,check=True)
