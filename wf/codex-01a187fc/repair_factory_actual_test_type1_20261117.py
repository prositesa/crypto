from pathlib import Path
import hashlib,json,ast,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113';sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha((TA/'P5_F17_ACTUAL_R15_FAILED_TEST1_ROOT_LEASE_20261117.json').read_bytes())=='50e5a810074f8182616b0e9bd7069c2bae848aa4ca064d927c81d27f68bbd887'
j=json.loads((R/'.cache/p5-factory-r15-failed8/JOB.json').read_text(encoding='utf-8'));n='tests/unit/service/test_native_paper_inputs.py';row=j['shadows'][n];b=Path(row['short_shadow_path']).read_bytes();assert sha(b)==row['after_sha256']=='67f5fb805f02e36ef023eb96e33f72cc59e2060e35e59317e1850f26b22ed27b'
s=b.decode('utf-8');a='            selector = original.__func__\n            calls: list[str] = []';assert s.count(a)==1;s=s.replace(a,'            selector = original.__func__\n            assert isinstance(selector, FunctionType)\n            calls: list[str] = []')
D=R/'.cache/p5-factory-r16-test1-type-repair';assert not D.exists();D.mkdir();p=D/'test_native_paper_inputs.py';p.write_bytes(s.encode('utf-8'));py=R/'.venv/Scripts/python.exe';checks={}
for args in [['ruff','check','--no-cache'],['ruff','format','--check']]:
 q=subprocess.run([str(py),'-I','-B','-m',*args,'--config','pyproject.toml','--stdin-filename',n,'-'],input=p.read_bytes(),cwd=W,capture_output=True);checks[' '.join(args)]={'exit':q.returncode,'stdout':q.stdout.decode('utf-8'),'stderr':q.stderr.decode('utf-8')};assert q.returncode==0,checks
funcs=lambda raw:{x.name:ast.dump(x,include_attributes=False) for x in ast.parse(raw.decode('utf-8')).body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef))}
old=funcs(b);new=funcs(p.read_bytes());changed={k for k in old if old[k]!=new[k]};assert changed=={'test_constructor_transport_replacement_refuses_before_its_self_getter'}
physical=funcs((W/n).read_bytes());assert all(new[k]==old[k] for k in physical)
inverse=p.read_bytes().replace(b'            assert isinstance(selector, FunctionType)\n',b'');assert inverse==b
v={'source':str(p),'sha256':sha(p.read_bytes()),'base_sha256':sha(b),'path':n,'changed_new_test_only':sorted(changed),'oldphysicalfunctionsheld':len(physical),'whole_RAW_inverse_exact':True,'lease':'50e5a810074f8182616b0e9bd7069c2bae848aa4ca064d927c81d27f68bbd887','checks':checks,'status':'STATIC_ONLY_TYPE_PENDING_NO_RUNTIME'}
q=D/'SOURCE_FREEZE_TEST1_R16.json';q.write_bytes(json.dumps(v,sort_keys=True,indent=2).encode('utf-8'));print('FREEZE',sha(q.read_bytes()),'TEST',v['sha256'],flush=True)
