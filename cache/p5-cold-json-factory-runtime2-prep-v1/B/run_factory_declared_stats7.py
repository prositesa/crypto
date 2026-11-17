"""Actual version-qualified public stdlib source DATA under original governed Linux run."""
from pathlib import Path
import ast
import hashlib
import json
import os
import stat
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO')
assert len(sys.argv)==4 and sys.argv[1]=='--root-execute-integrated', 'Root integration receipt and exact SHA are required'
INTEGRATION_PATH=Path(sys.argv[2])
assert str(INTEGRATION_PATH).replace('\\','/').startswith(str(R/'.cache').replace('\\','/')+'/')
INTEGRATION_RAW=INTEGRATION_PATH.read_bytes()
assert hashlib.sha256(INTEGRATION_RAW).hexdigest()==sys.argv[3]
INTEGRATION=json.loads(INTEGRATION_RAW)
HEAD=INTEGRATION['source_head']
TREE=INTEGRATION['source_tree']
assert all(type(value) is str and len(value)==40 and all(c in '0123456789abcdef' for c in value) for value in (HEAD,TREE))
EXPECTED_FILES={'tests/unit/ctl/test_stage_a_wiring.py': {'after_sha256': 'fd2c2f9e9d2e72e7224a8021f2f274b46160b50d3d56ce5bc17ea7e77497f8d9', 'before_sha256': '97493cba4df6f3046a159c0b51c40a4ffade58bbb4ab12cbadfcea6d1e16b200'}, 'tests/unit/service/test_native_paper_inputs.py': {'after_sha256': '20b620208cdab41a195340ec5494514fe5821848ca57142cb9a5acca18588823', 'before_sha256': 'f1bc7e7f88b2766a2a1fb499d16f14d8ffc6595b47ace8c1edeb0c280cc21194'}}
assert INTEGRATION["files"]==EXPECTED_FILES
assert INTEGRATION['fixture_pair_freeze']=='2786f529073f796d268fe4a014ae1781021501d6e56754b862cdb0ccda370da5'
assert INTEGRATION['actual_type2']=='115d353193febc2b4f063953828a8f9ea9b10b511500b377db273e86af2548b5'
assert INTEGRATION['retirement_freeze']=='42924ff0d6b80c1609edbbb09f51f547eb71923596eace3af967934c572d2d1b'
assert INTEGRATION['factory_freeze']=='4f3de9f545948d6a5127b0c38f2eb6f4b711f084a0dfdcd3aa92238a8ab76a6c'
assert INTEGRATION['factory_independent_review']=='e2f4f60b2591f0780153fa1393eb8a10c8428f423a0f6db5da7e5a22bdf16e05'
assert INTEGRATION['physical_integration_source_only'] is True
F=R/'.claude/worktrees/p5-factory-declared-stats7-a'
N=R/'.cache/p5-factory-declared-stats7/DIAG-P5-FACTORY-DECLARED-STATS7-A'
LABEL='DIAG-P5-FACTORY-DECLARED-STATS7-A'
WRAPPER=R/'_wf/claude-85437152/run_with_receipt.py'
WSHA='845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
GATE_SHA='f1084718a26a97e6b8dd25d10110e58a47904b47a158337b33c40cb8e904dcee'
PROTECTED='deploy/router/bootstrap.toml'
OID='007735c8c2f6a76bc7e5788597dbf8b32228b47f'
MODULE='tests/unit/boundary/test_hygiene_rule.py'
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
sha=lambda raw:hashlib.sha256(raw).hexdigest()
def git(root,*args):
    return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=root,env=env)
def dump(name,obj):
    p=N/name
    with p.open('xb') as f:f.write(json.dumps(obj,sort_keys=True,ensure_ascii=False,indent=2).encode('utf-8'))
    return sha(p.read_bytes())
assert sys.executable.lower().replace('\\','/')=='c:/python314/python.exe'
# Complete fixed snapshot NAME/OID aliases BEFORE any source/helper content IO.
preflight_entries={}
for value in git(R,'ls-tree','-r','-z',HEAD).split(b'\0'):
    if not value:continue
    raw,name=value.split(b'\t',1);mode,kind,oid=raw.decode('ascii').split()
    name=name.decode('utf-8')
    assert name not in preflight_entries and kind=='blob' and mode in ('100644','100755')
    assert '\\' not in name and not name.startswith('/') and all(x not in ('','.','..') for x in name.split('/'))
    assert all(ord(c)>=32 and ord(c)!=127 for c in name)
    preflight_entries[name]={'mode':mode,'git_blob':oid}
assert len(preflight_entries)==2593
assert preflight_entries[PROTECTED]['git_blob']==OID
assert [n for n,row in preflight_entries.items() if row['git_blob']==OID]==[PROTECTED]
assert git(R,'rev-parse',HEAD+'^{tree}').decode().strip()==TREE
assert sha(WRAPPER.read_bytes())==WSHA
assert not N.exists() and not F.exists()
N.mkdir(parents=True)
# A normal worktree add would materialize the protected blob. Never checkout it.
subprocess.run(['git','-c','core.fsmonitor=false','worktree','add','--detach','--no-checkout',str(F),HEAD],cwd=R,env=env,check=True,stdout=subprocess.DEVNULL)
# Index population is metadata only; checkout explicitly authenticated PUBLIC names.
subprocess.run(['git','-c','core.fsmonitor=false','read-tree',HEAD],cwd=F,env=env,check=True,stdout=subprocess.DEVNULL)
# Metadata omission is explicit: protected file is absent, never a public source byte.
subprocess.run(['git','-c','core.fsmonitor=false','update-index','--skip-worktree','--',PROTECTED],cwd=F,env=env,check=True)
flags=git(F,'ls-files','-t','-z')
assert [v for v in flags.split(b'\0') if v.startswith(b'S ')]==[b'S '+PROTECTED.encode('utf-8')]
public_names=tuple(name for name,row in preflight_entries.items() if name!=PROTECTED and row['git_blob']!=OID)
assert len(public_names)==2592 and PROTECTED not in public_names
assert all(preflight_entries[name]['git_blob']!=OID for name in public_names)
public_checkout=b''.join(name.encode('utf-8')+b'\0' for name in public_names)
subprocess.run(['git','-c','core.fsmonitor=false','checkout-index','--stdin','-z'],cwd=F,env=env,input=public_checkout,check=True,stdout=subprocess.DEVNULL)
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
before=capture()
assert all(before["files"][name]["sha256"]==row["after_sha256"] for name,row in EXPECTED_FILES.items())
assert before['files']['src/trader/marketdata/candle_store.py']['sha256']=='83af6611757e0952d4c1c8a92ec6c4b4155f10c9b007bd0647cd9027a67a22dd'
assert before['files']['src/trader/admin/ctl/market_source.py']['sha256']=='a07cf40e0deb6d82af7a1d2aee6c8d1b6a233a3796169796e8329e9d49ba026b'
assert before['files']['tests/unit/ctl/test_stage_a_wiring.py']['sha256']=='fd2c2f9e9d2e72e7224a8021f2f274b46160b50d3d56ce5bc17ea7e77497f8d9'
assert before['files']['tests/unit/service/test_native_paper_inputs.py']['sha256']=='20b620208cdab41a195340ec5494514fe5821848ca57142cb9a5acca18588823'
assert before['files']['src/trader/sys/service/paper_service.py']['sha256']=='b1971cd06b835ebc6e2ae3e011d4ce220aaf58e904f5b89004f45b02b3a0e6c9'
bsha=dump('BEFORE.json',before)
SELECTORS=('tests/unit/service/test_native_paper_inputs.py::test_funding_code_donation_at_original_quote_return_refuses_before_funding_call', 'tests/unit/service/test_native_paper_inputs.py::test_constructor_transport_replacement_refuses_before_its_self_getter', 'tests/unit/service/test_native_paper_inputs.py::test_real_factory_bad_entry_callback_refuses_entry_but_cannot_block_close', 'tests/unit/service/test_native_paper_inputs.py::test_real_factory_censuses_every_book_key_before_any_public_refresh', 'tests/unit/service/test_native_paper_inputs.py::test_real_factory_health_uses_earlier_source_core_owner_and_rejects_same_clock_swap')
literal_inputs={};total_cases=0
for selector in SELECTORS:
    name,function=selector.split('::');raw=(F/name).read_bytes();module=ast.parse(raw.decode('utf-8'))
    nodes=[n for n in module.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==function];assert len(nodes)==1
    count=1
    for d in nodes[0].decorator_list:
        assert isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize' and len(d.args)>=2
        names=ast.literal_eval(d.args[0]);assert 'request' not in ({x.strip() for x in names.split(',')} if isinstance(names,str) else set(names))
        count*=len(ast.literal_eval(d.args[1]))
    for n in ast.walk(module):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' and n.args:
            names=ast.literal_eval(n.args[0]);assert 'request' not in ({x.strip() for x in names.split(',')} if isinstance(names,str) else set(names))
    literal_inputs[selector]={'line':nodes[0].lineno,'sha256':sha(raw),'cases':count};total_cases+=count
assert len(literal_inputs)==5 and total_cases==7
dump('START.json',{'head':HEAD,'tree':TREE,'worktree':str(F),'label':LABEL,'selectors':literal_inputs,'literal_request_absent':True,'expected_cases':7,'maxfail':1,'wrapper_sha256':WSHA,'gate_sha256':GATE_SHA,'scope':'ONLY_FACTORY_ORIGINAL_FAILED1_UNRUN6_DECLARED_STATS_FIXTURE_NO_OLD9_REPLAY','integration_receipt_path':str(INTEGRATION_PATH),'integration_receipt_sha256':sha(INTEGRATION_RAW),'source_freeze':INTEGRATION['fixture_pair_freeze'],'actual_type2':INTEGRATION['actual_type2'],'independent_review':INTEGRATION['factory_independent_review'],'prior_actual_candle68':'779a539a6d5a1baa14277f15b06900e99aad8d4996d90dfd4704b3c90c2e4cd6','prior_scope':'14PASS54FAIL retained; no full68 or54 replay; first same-Code ValueError has no branch by design'})
with (N/'OUTER.stdout.log').open('xb') as out,(N/'OUTER.stderr.log').open('xb') as err:
    child=subprocess.Popen([sys.executable,'-I','-B','-X','utf8',str(WRAPPER),str(F),LABEL,'--diagnostic','pytest','--leg','A','--label',LABEL,'--','--maxfail=1',*SELECTORS],cwd=R,env=env,stdout=out,stderr=err)
    dump('PROCESS.json',{'workflow_pid':os.getpid(),'receipt_pid':child.pid})
    print('RUNNING',LABEL,child.pid,flush=True)
    code=child.wait()
after=capture();asha=dump('AFTER.json',after)
exact=before==after and sha(WRAPPER.read_bytes())==WSHA and sha(INTEGRATION_PATH.read_bytes())==sha(INTEGRATION_RAW)
dump('OUTER_RESULT.json',{'head':HEAD,'tree':TREE,'label':LABEL,'process_exit':code,'all2593metadata2592public_RAW_before_after_exact':exact,'before_sha256':bsha,'after_sha256':asha,'wrapper_sha256':WSHA,'stdout_sha256':sha((N/'OUTER.stdout.log').read_bytes()),'stderr_sha256':sha((N/'OUTER.stderr.log').read_bytes()),'scope':'DIAGNOSTIC_NOT_QUALIFYING','phase5':'OPEN','expected_cases':7,'maxfail':1,'protected_aliases_before_content_io':[PROTECTED],'protected_index_metadata_omission':'skip-worktree; absent; no physical or source byte credit; original wrapper clean guard unchanged','original_governed_runner_unchanged':True})
print('TERMINAL',code,'ALL_PUBLIC_IDENTITY',exact,flush=True)
print('FULL_ARTIFACTS',str(F/'.cache/linux-gate'/LABEL/'run-0001/summary.json'),str(F/'.cache/linux-gate'/LABEL/'run-0001/pytest-A.log'),flush=True)
assert exact
raise SystemExit(code)
