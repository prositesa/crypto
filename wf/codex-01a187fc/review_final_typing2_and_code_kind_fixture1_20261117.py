from pathlib import Path
from datetime import datetime, timezone
import ast, hashlib, json, os, subprocess
R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'; H=lambda b:hashlib.sha256(b).hexdigest(); xp=lambda p:Path(str(p) if str(p).startswith('\\\\?\\') else '\\\\?\\'+str(p))
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0'); meta=subprocess.check_output(['git','-c','core.fsmonitor=false','ls-files','-s','-z'],cwd=W,env=env); entries=[e.split(b'\t',1) for e in meta.split(b'\0') if e]
assert len(entries)==2593 and [n.decode('utf-8') for f,n in entries if f.split()[1]==b'007735c8c2f6a76bc7e5788597dbf8b32228b47f']==['deploy/router/bootstrap.toml']
j=json.loads((R/'.cache/p5-cold-json-factory-fixtures2-type/JOB.json').read_bytes()); p=Path(j['shadows']['tests/unit/ctl/test_stage_a_wiring.py']['original_delivery_path']); C=next(v for v in p.parents if v.name=='clock-publication-remedy-v1'); F=C/'genuine-native-paper-default-factory-r17-v1'; N=F/'default-bootstrap-b3-v1/constructive-birth4-v1'; D=N/'freeze-r8'; X=F/'factory-code-kind-match-test1-r20-v1'
def checked(p,h):
    b=xp(p).read_bytes(); assert H(b)==h, str(p); return b
freeze=json.loads(checked(D/'SOURCE_FREEZE.json','600f4ab6bc705099d33c413d4beb2ad829249764b5c12cb86bcb8181c9d64e37')); out=[]
for row in freeze['files']:
    name=row['path']; raw=checked(row['delivery'],row['sha256']); prev=checked(N/'freeze-r7/delivery'/name,row['r7_sha256']); rev=raw
    if name=='src/trader/sys/service/execution_bootstrap.py':
        a=b'            type(fn) is not FunctionType\n'; assert raw.count(a)==1
        rev=raw.replace(a,a+b'            or not isinstance(fn, FunctionType)\n',1)
    elif name=='tests/unit/service/test_native_paper_service.py':
        a=b'            owned_service: NativePaperService = service\n'; assert raw.count(a)==1
        rev=raw.replace(a,b'',1); a=b'                await operations.close(owned_service)\n'; assert rev.count(a)==1
        rev=rev.replace(a,b'                await operations.close(service)\n',1)
    assert rev==prev
    assert [ast.dump(n,include_attributes=False) for n in ast.walk(ast.parse(raw.decode('utf-8'))) if isinstance(n,ast.Assert)]==[ast.dump(n,include_attributes=False) for n in ast.walk(ast.parse(prev.decode('utf-8'))) if isinstance(n,ast.Assert)]
    out.append({'path':name,'sha256':H(raw),'whole_exact_inverse':True,'old_asserts_exact':True})
ff=json.loads(checked(X/'SOURCE_FREEZE.json','f4de8469411b1a82209f15ad3b2ee8a89d2837913a2c7977de4f4992b57d5182')); row=ff['files'][0]; raw=checked(row['path'],row['sha256']); old=(W/row['logical_path']).read_bytes(); assert H(old)==row['before_sha256']
a=b'            def synchronous_donor(*_args: object, **_kwargs: object) -> None:\n                raise AssertionError("post-quote donated Funding callback ran")\n\n'; assert raw.count(a)==1; reverse=raw.replace(a,b'',1)
a=b'            assert synchronous_donor.__closure__ is None\n            selected_code = synchronous_donor.__code__ if target == "core_guard" else donor.__code__\n'; assert reverse.count(a)==1; reverse=reverse.replace(a,b'',1)
assert reverse.count(b'                selected_code\n')==1 and reverse.count(b'                else selected_code.replace(co_freevars=original_code.co_freevars)\n')==1
reverse=reverse.replace(b'                selected_code\n',b'                donor.__code__\n',1).replace(b'                else selected_code.replace(co_freevars=original_code.co_freevars)\n',b'                else donor.__code__.replace(co_freevars=original_code.co_freevars)\n',1)
assert reverse==old
t=ast.parse(raw.decode('utf-8')); donors=[n for n in ast.walk(t) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in ('donor','synchronous_donor') and any(isinstance(k,ast.Constant) and k.value=='post-quote donated Funding callback ran' for k in ast.walk(n))]; assert len(donors)==2
assert [type(n).__name__ for n in donors]==['AsyncFunctionDef','FunctionDef']; assert ast.dump(donors[0].body[0],include_attributes=False)==ast.dump(donors[1].body[0],include_attributes=False)
old_asserts=[ast.dump(n,include_attributes=False) for n in ast.walk(ast.parse(old.decode('utf-8'))) if isinstance(n,ast.Assert)]; new_asserts=[ast.dump(n,include_attributes=False) for n in ast.walk(t) if isinstance(n,ast.Assert)]; extra=ast.dump(ast.parse('assert synchronous_donor.__closure__ is None').body[0],include_attributes=False); assert new_asserts.count(extra)==1; new_asserts.remove(extra); assert new_asserts==old_asserts
service=next(row for row in freeze['files'] if row['path']=='src/trader/sys/service/paper_service.py'); tree=ast.parse(checked(service['delivery'],service['sha256']).decode('utf-8')); kinds=[type(n).__name__ for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name=='core_current']; assert kinds==['FunctionDef']
review={'at':datetime.now(timezone.utc).isoformat(),'status':'CLOSED0_SOURCE_DELTA_REVIEW_ONLY','reviewer':'RootCodex01a1d35d','typing2_freeze':'600f4ab6bc705099d33c413d4beb2ad829249764b5c12cb86bcb8181c9d64e37','typing2_rows':out,'guard':'Only newlyredundant isinstance removed; exact native type check remains FIRST before original Code/home/cells/default checks. Prior fullC0f52/0264/0756 retained, no broader review re-label.','fixture1_freeze':'f4de8469411b1a82209f15ad3b2ee8a89d2837913a2c7977de4f4992b57d5182','fixture1_sha256':H(raw),'fixture1_exact_whole_RAW_inverse':True,'all_original_asserts_exact':True,'same_raise_payload_and_original_freevars':True,'core_current_kind_in_actualSource7':'FunctionDef','warnings_filters_unchanged':True,'runtime':'UNRUN','mypy3':'UNRUN','phase5':'OPEN'}
dest=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/typing2-factory-codekind1-root-review-20261117-v1'; dest.mkdir(exist_ok=False)
with (dest/'SOURCE_REVIEW.json').open('xb') as file:file.write(json.dumps(review,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'))
print(json.dumps({'path':str(dest/'SOURCE_REVIEW.json'),'sha256':H((dest/'SOURCE_REVIEW.json').read_bytes()),'status':review['status']}),flush=True)
