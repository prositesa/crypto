"""Independent source-only process-guard review; no native/product imports."""
from pathlib import Path
import ast
import hashlib
import json

BASE=Path(__file__).resolve().parents[1]
ROOT=Path('C:/Users/NSDAA/CRYPTO')
READY=BASE/'proof/source-ready.json'
sha=lambda raw:hashlib.sha256(raw).hexdigest()
assert sha(READY.read_bytes())=='11a79ddf4054d0ece02d5f0a7c3c96e2ee89649b5ff6e3ab094cd25fdb56ed1a'
j=json.loads(READY.read_text(encoding='utf-8'))
pins={}
for rel,pin in j['files'].items():
    p=BASE/'source'/rel
    assert sha(p.read_bytes())==pin
    pins[rel]={'sha256':pin,'bytes':p.stat().st_size}
prod=(BASE/'source/src/trader/admin/vault/process_guard.py').read_text(encoding='utf-8')
test=(BASE/'source/tests/unit/vault/test_process_guard.py').read_text(encoding='utf-8')
pt=ast.parse(prod)
tt=ast.parse(test)
imports=[ast.unparse(n) for n in pt.body if isinstance(n,(ast.Import,ast.ImportFrom))]
assert imports==['import ctypes','import os','import resource']
guard=next(n for n in pt.body if isinstance(n,ast.FunctionDef) and n.name=='guard_process')
assert not any(isinstance(n,ast.ImportFrom) for n in ast.walk(pt))
cases={n.name:[ast.unparse(d) for d in n.decorator_list] for n in tt.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')}
init=ROOT/'src/trader/admin/vault/__init__.py'
init_raw=init.read_bytes()
init_modules=[n.module for n in ast.parse(init_raw).body if isinstance(n,ast.ImportFrom)]
assert 'trader.admin.vault.keypairs' in init_modules
receipt={
 'status':'BOUNDED_INDEPENDENT_PROCESS_GUARD_SOURCE_REVIEW_CLOSED_NO_TWO_FILE_FINDINGS_NATIVE_PENDING',
 'reviewer':'/root/kr4_review','author':'ROOT','source_ready':{'path':str(READY),'sha256':sha(READY.read_bytes())},'files_before_after':pins,'issues':[],
 'scope':'Exact guard producer +ordinary subprocess tests only. No assertion of CLI import-order integration, fullLinux migration, processattestation, phaseacceptance or executednative checks.',
 'reviewed_boundaries':[
  {'area':'native_security_intent','result':'SOURCE_CLOSED','evidence':'umask077 set then independently observed via second native umask call; both soft/hard RLIMIT_CORE set and readback0; PR_SET_DUMPABLE0 success and PR_GET_DUMPABLE0 required. Failure never weakens/restores settings or proceeds with secret custody.'},
  {'area':'minimal_FFI','result':'SOURCE_CLOSED','evidence':'CDLL(None,use_errno=True) resolves processnative prctl, explicit c_int option +four c_ulong arguments, c_int result. All trailing arguments are zero; no arbitrarylibrarypath/command/memorypointer/callback/rawsecret. Signature matches intended Linux prctl argument widths on x64/ARM Linux.'},
  {'area':'resource_and_failure_lifetime','result':'SOURCE_CLOSED','evidence':'No explicit owned FD/file/socket/thread is created. The libc processhandle/function refs are deleted in finally. Exception handler retains no named foreign exception; fixed ProcessGuardError is raised after except with fromNone. BaseException stops composition and is not relabelled success.'},
  {'area':'positive_tests','result':'MEANINGFUL_NATIVE_CONTROLS_AUTHORED_NOT_EXECUTED','evidence':'Two fresh isolated child modes run actual guard once/twice; success is judged by a fresh native CDLL PR_GET_DUMPABLE plus native RLIMIT_CORE and umask readings, not by the function return alone.'},
  {'area':'causal_fault_tests','result':'NINE_DECLARED_FAULTS_DISTINCT_FROM_NATIVE_PROOF','evidence':'umask error/noeffect, limit error/noeffect, library error, prctlSET exception/refusal, prctlGET exception/stilldumpable. All faults are confined to child string executed through sys.executable -I -B; no host pytest mutation or claim fake prctl is native evidence.'},
  {'area':'closed_error_test_oracle','result':'SOURCE_CLOSED','evidence':'Fault tests require fixed exact message/type, cause/contextNone, actual owned errorframes seen and absence of foreign canary in those frame locals. Silent no-op or unconditional refusal cannot satisfy both actualpositive and failurecontrol families.'},
 ],
 'actual_test_decorators':cases,'source_expected_cases':11,'executed_cases_by_reviewer':0,
 'integration_debt':{
   'status':'OPEN_OUTSIDE_TWO_FILES_NOT_A_GUARD_PRODUCER_BUG',
   'source':str(init),'sha256':sha(init_raw),'module_imports':init_modules,
   'fact':'Existing package __init__ eagerly imports commands/console/keypairs before importing its process_guard submodule can execute guard_process. Therefore strict beforeprotectedbackendimports requires coordinated package/CLI lazy composition, not merely placing from vault.process_guard import first in a function.',
   'required':'Secret-capable root calls guard before protected backend/keyintake and before credential custody; public market/risk must not enter vault package at all. MV/ROOT CLI claim owns this seam. No future root implementation is preapproved.'},
 'checks_reused_only':{'author_Ruff_format':'2production checks retained at exact sourcepin +2 finaltest checks, source-read bound only','mypy':'PENDING actual coherentWT','native':'PENDING; reviewer ran0tests/imports'},
 'actions':{'tracked_source_edits':0,'Git_docs':0,'project_imports_native_tests_process_setting_mutation_network_credentials':0},
 'exact_NEXT':'ROOT coherentcheckpoint and scoped actualWT mypy/native11 once; CLI/package composition separately proves protected import order and publiccoldroutes. No gate or phaseclosure inferred.'}
for rel,pin in pins.items():assert sha((BASE/'source'/rel).read_bytes())==pin['sha256']
out=BASE/'proof/kr4-independent-review.json'
assert not out.exists()
out.write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print(json.dumps({'path':str(out),'sha256':sha(out.read_bytes()),'issues':0,'expected_cases':11,'native_executed':0}))
