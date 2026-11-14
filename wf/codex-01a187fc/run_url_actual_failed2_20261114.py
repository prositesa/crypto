"""Only the two actual earlier URL failures, unchanged governed Linux diagnostic and public source proof."""
from pathlib import Path
import ast
import hashlib
import json
import os
import stat
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO')
HEAD='02624771ecc8ea53f93f2a7173fe491ea9a8ec25'
TREE='6a0ca0d671e5a58f24783acc0275f6a4c572217b'
F=R/'.claude/worktrees/p5-url-failed2-a'
N=R/'.cache/p5-url-failed2/DIAG-P5-URL-FAILED2-A'
LABEL='DIAG-P5-URL-FAILED2-A'
WRAPPER=R/'_wf/claude-85437152/run_with_receipt.py'
WSHA='845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
GATE_SHA='f1084718a26a97e6b8dd25d10110e58a47904b47a158337b33c40cb8e904dcee'
PROTECTED='deploy/router/bootstrap.toml'
OID='007735c8c2f6a76bc7e5788597dbf8b32228b47f'
MODULE='tests/unit/boundary/test_hygiene_rule.py'
SELECTORS=('tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src','tests/hardening/h3/test_tripwire_mutations.py::test_m04_code_plus_its_grant_silences_the_scope_test_but_not_the_pin')
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
sha=lambda raw:hashlib.sha256(raw).hexdigest()
def git(root,*args):
    return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=root,env=env)
def dump(name,obj):
    p=N/name
    with p.open('xb') as f:f.write(json.dumps(obj,sort_keys=True,ensure_ascii=False,indent=2).encode('utf-8'))
    return sha(p.read_bytes())
assert sys.executable.lower().replace('\\','/')=='c:/python314/python.exe'
assert sha(WRAPPER.read_bytes())==WSHA
assert not N.exists() and not F.exists()
N.mkdir(parents=True)
subprocess.run(['git','-c','core.fsmonitor=false','worktree','add','--detach',str(F),HEAD],cwd=R,env=env,check=True,stdout=subprocess.DEVNULL)
def capture():
    assert git(F,'rev-parse','HEAD').decode().strip()==HEAD
    assert git(F,'rev-parse','HEAD^{tree}').decode().strip()==TREE
    assert not git(F,'branch','--show-current').strip()
    assert not git(F,'status','--porcelain','--','.',':(exclude)'+PROTECTED).strip()
    entries={}
    for value in git(F,'ls-tree','-r','-z',HEAD).split(b'\0'):
        if not value:continue
        raw,name=value.split(b'\t',1);mode,kind,oid=raw.decode('ascii').split()
        name=name.decode('utf-8')
        assert name not in entries and kind=='blob' and mode in ('100644','100755')
        assert '\\' not in name and not name.startswith('/') and all(x not in ('','.','..') for x in name.split('/'))
        assert all(ord(c)>=32 and ord(c)!=127 for c in name)
        entries[name]={'mode':mode,'git_blob':oid}
    index={}
    for value in git(F,'ls-files','--stage','-z').split(b'\0'):
        if not value:continue
        raw,name=value.split(b'\t',1);mode,oid,stage=raw.decode('ascii').split();name=name.decode('utf-8')
        assert stage=='0' and name not in index
        index[name]={'mode':mode,'git_blob':oid}
    assert entries==index and len(entries)==2593
    assert entries[PROTECTED]['git_blob']==OID
    # Complete name/OID pass BEFORE any source Path/stat/read. No alias gets byte credit.
    assert [n for n,r in entries.items() if r['git_blob']==OID]==[PROTECTED]
    rows={}
    for name,row in entries.items():
        if name==PROTECTED:
            rows[name]={**row,'physical':'UNREAD_UNQUALIFIED_NO_HASH_CREDIT'}
            continue
        path=F/name
        assert path.resolve().is_relative_to(F.resolve()) and stat.S_ISREG(path.lstat().st_mode) and not path.is_symlink()
        raw=path.read_bytes()
        assert hashlib.sha1(b'blob '+str(len(raw)).encode('ascii')+b'\0'+raw).hexdigest()==row['git_blob'],name
        rows[name]={**row,'bytes':len(raw),'sha256':sha(raw)}
    assert rows['scripts/linux_gate.py']['sha256']==GATE_SHA
    assert rows[MODULE]['sha256']=='36f0a57cf7c702e8b1c002b418eff5924ccb678c97c6c643d0b23fb1a9b0d952'
    assert rows['tests/architecture/rules/hygiene.py']['sha256']=='1307a17cb381f45fa4ab5886de9ffc5baf9da9cbf42286d6dea23afd5ea9bad6'
    assert sha(WRAPPER.read_bytes())==WSHA
    return {'head':HEAD,'tree':TREE,'metadata_count':len(rows),'public_RAW_count':len(rows)-1,'files':rows,'protected':'NAME_OID_ONLY_UNREAD_NO_CREDIT','detached_public_clean':True}
before=capture();bsha=dump('BEFORE.json',before)
literal_inputs={}
for selector in SELECTORS:
    name,function=selector.split('::')
    tree=ast.parse((F/name).read_text(encoding='utf-8'))
    matches=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==function]
    assert len(matches)==1 and not matches[0].decorator_list
    for n in ast.walk(tree):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' and n.args:
            arg=n.args[0]
            if isinstance(arg,ast.Constant) and isinstance(arg.value,str):assert 'request' not in {x.strip() for x in arg.value.split(',')}
            elif isinstance(arg,(ast.List,ast.Tuple)):assert all(not(isinstance(e,ast.Constant) and e.value=='request') for e in arg.elts)
    literal_inputs[selector]={'line':matches[0].lineno,'module_sha256':sha((F/name).read_bytes())}
assert before['files']['src/trader/adapters/binance/market_endpoints.py']['sha256']=='8b9accd9e4dcb796df9ff035babd739cdc3b6da4ad772d32b145848e2419b5c1'
dump('START.json',{'head':HEAD,'tree':TREE,'label':LABEL,'selectors':literal_inputs,'literal_request_absent':True,'wrapper_sha256':WSHA,'gate_sha256':GATE_SHA,'scope':'DIAGNOSTIC_PREVIOUS_ACTUAL_URL_FAILED2_ONLY_NO_OTHER_PASSED_REPLAY','prior_failure':'126c97d2631d916b0fb5b7b8c6276732a494288adb9c4195f35d13245ae3799e','root_source3_type_result':'9c08b850351888fcf8507be0ac0cc83d6cc454b1f017822a22ee84fead7f42d4','root_source3_review':'e9bcf060de321cd1fda53b21cc2bcb7132b3a6c1adbdfd942c5f6999c3fba6fe'})
with (N/'OUTER.stdout.log').open('xb') as out,(N/'OUTER.stderr.log').open('xb') as err:
    child=subprocess.Popen([sys.executable,'-I','-B','-X','utf8',str(WRAPPER),str(F),LABEL,'--diagnostic','pytest','--leg','A','--label',LABEL,'--',*SELECTORS],cwd=R,env=env,stdout=out,stderr=err)
    dump('PROCESS.json',{'workflow_pid':os.getpid(),'receipt_pid':child.pid})
    print('RUNNING',LABEL,child.pid,flush=True)
    code=child.wait()
after=capture();asha=dump('AFTER.json',after)
exact=before==after and sha(WRAPPER.read_bytes())==WSHA
dump('OUTER_RESULT.json',{'head':HEAD,'tree':TREE,'label':LABEL,'process_exit':code,'all2593metadata2592public_RAW_before_after_exact':exact,'before_sha256':bsha,'after_sha256':asha,'wrapper_sha256':WSHA,'stdout_sha256':sha((N/'OUTER.stdout.log').read_bytes()),'stderr_sha256':sha((N/'OUTER.stderr.log').read_bytes()),'scope':'DIAGNOSTIC_NOT_QUALIFYING','phase5':'OPEN'})
print('TERMINAL',code,'ALL_PUBLIC_IDENTITY',exact,flush=True)
print((N/'OUTER.stdout.log').read_text(encoding='utf-8')[-3500:])
print((N/'OUTER.stderr.log').read_text(encoding='utf-8')[-1000:])
assert exact
raise SystemExit(code)
