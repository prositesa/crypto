"""Freeze only failed targets, with explicit unchanged dependency shadows."""
from pathlib import Path
import ast, hashlib, json, subprocess, os, difflib
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
C=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1'
F=C/'genuine-native-paper-default-factory-r17-v1/factory-f17-core-caller-r9-v1'
E=C/'candle-completeness-observation-producer-preflight-v1/clock-callback-issuer-remedy-r4-v1'
xp=lambda p:Path(str(p) if str(p).startswith('\\\\?\\') else '\\\\?\\'+str(p));sha=lambda b:hashlib.sha256(b).hexdigest()
def packet(p,h):
 b=xp(p).read_bytes();assert sha(b)==h;return json.loads(b)
def save(p,j):
 with xp(p).open('xb') as f:f.write(json.dumps(j,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'))
 return sha(xp(p).read_bytes())
runner=R/'_wf/codex-01a187fc/run_hyg_base_shadow_type_job_v2_20261114.py';raw=runner.read_bytes();assert sha(raw)=='b1da527de0ac3219658457688a5a27e152b472f6cae14924de4fd8f76f16b2ef'
s=raw.decode('utf-8');a='assert set(job["targets"]) == set(job["shadows"])';z='assert set(job["targets"]) <= set(job["shadows"])\nassert set(job["context_only_shadows"]) == set(job["shadows"]) - set(job["targets"])';assert s.count(a)==1;s=s.replace(a,z)
a='    protected_rows = []\n';assert s.count(a)==1;s=s.replace(a,a+'    protected_oid_aliases = []\n')
a='        if name == PROTECTED:\n';assert s.count(a)==1;s=s.replace(a,'        if fields.split()[1] == b"007735c8c2f6a76bc7e5788597dbf8b32228b47f":\n            protected_oid_aliases.append(name)\n'+a)
a='    assert len(names) == 2112';assert s.count(a)==1;s=s.replace(a,'    assert protected_oid_aliases == [PROTECTED], "protected OID alias: no content IO"\n'+a)
v3=runner.with_name('run_hyg_base_shadow_type_job_v3_context_20261114.py');assert not v3.exists();v3.write_bytes(s.encode('utf-8'));ast.parse(s)
base=packet(F/'source-freeze-r9-14-v1/SOURCE_FREEZE.json','a544423c8241be9c640280e01463619833d5cc9bc1b8ee82606900d7046300b7')
five=packet(F/'type-r15-five-v1/freeze-r1/SOURCE_FREEZE_FIVE_R15.json','3fb6e721b20ba80c8eddf97d270a96a2d271785848da3145dec34a648d8bbc48')
three=packet(F/'typing-balance3-r15-v1/SOURCE_FREEZE_TYPE3_R15.json','ac0d861552bb48695d7c35710a2f61017aacf4827a05586b590c83b86d45be5a')
def job(D,paths,targets,freezes,label):
 assert not D.exists();D.mkdir();(D/'shadows').mkdir();rows={}
 for i,(n,(p,h)) in enumerate(sorted(paths.items())):
  b=xp(p).read_bytes();assert sha(b)==h;ast.parse(b.decode('utf-8'));q=D/'shadows'/('input'+str(i)+'.py');q.write_bytes(b)
  rows[n]={'before_sha256':sha((W/n).read_bytes()),'after_sha256':h,'original_delivery_path':str(p),'short_shadow_path':str(q)}
 j={'label':label,'output_directory':str(D),'targets':sorted(targets),'shadows':rows,'context_only_shadows':sorted(set(rows)-set(targets)),'source_freeze_sha256':freezes,'runtime':False,'phase5':'OPEN'}
 h=save(D/'JOB.json',j);print('READY',label,h,len(targets),'context',len(rows)-len(targets),flush=True)
paths={}
for n,r in base['rows'].items():
 assert sha((W/n).read_bytes())==r['before'];p=F/'source-freeze-r9-14-v1/source'/n;h=r['after']
 if n in five['rows']:p=F/'type-r15-five-v1/freeze-r1/source'/n;h=five['rows'][n]['after']
 elif n in three['files']:p=Path(three['files'][n]['path']);h=three['files'][n]['sha256']
 paths[n]=(p,h)
targets=set(five['rows'])|set(three['files']);assert len(targets)==8
job(R/'.cache/p5-factory-r15-failed8',paths,targets,['3fb6e721b20ba80c8eddf97d270a96a2d271785848da3145dec34a648d8bbc48','ac0d861552bb48695d7c35710a2f61017aacf4827a05586b590c83b86d45be5a'],'F17_R15_JOINT_ACTUAL_FAILED8')
# Preserve the prior failed Ruff result; only reorder the new imports.
D=E/'root-actual-failed-type2-r5-qualified-v2';n='tests/unit/ctl/test_stage_a_wiring.py';p=xp(D/'delivery-type-r5'/n);b=p.read_bytes();assert sha(b)=='aaf4dd1aa9cd32854739b9a4bf2de6ac25c52dbeba9aaf3046ef78fc93b2b6d4'
s=b.decode('utf-8');a='    MarketSourcePublishStatus,\n    MarketSeriesSource,\n';assert s.count(a)==1;s=s.replace(a,'    MarketSeriesSource,\n    MarketSourcePublishStatus,\n');p.write_bytes(s.encode('utf-8'))
py=str(R/'.venv/Scripts/python.exe');checks={}
for name in ['src/trader/admin/ctl/market_source.py',n]:
 p=xp(D/'delivery-type-r5'/name);b=p.read_bytes();q=subprocess.run([py,'-I','-B','-m','ruff','format','--config','pyproject.toml','--stdin-filename',name,'-'],cwd=W,input=b,capture_output=True);assert q.returncode==0,q.stderr.decode('utf-8');assert ast.dump(ast.parse(b.decode('utf-8')))==ast.dump(ast.parse(q.stdout.decode('utf-8')));p.write_bytes(q.stdout)
 if name==n:
  q=subprocess.run([py,'-I','-B','-m','ruff','check','--no-cache','--config','pyproject.toml','--stdin-filename',name,'-'],cwd=W,input=p.read_bytes(),capture_output=True);checks[name]={'exit':q.returncode,'stdout':q.stdout.decode('utf-8'),'stderr':q.stderr.decode('utf-8')};assert q.returncode==0,checks
checks['configured_format_AST2']=True;save(D/'STATIC_FINAL.json',checks)
cf=packet(E/'SOURCE_FREEZE_JOINED_CND_R4.json','248d068e7ca0d9a8e028ff8560d59c4fae63e23d00d82d70159f5932ed3eb953');paths={};proof={};files={}
for name,row in cf['files'].items():
 assert sha((W/name).read_bytes())==row['physical_before']['sha256'];p=Path(row['path']);h=row['sha256']
 if name in ['src/trader/admin/ctl/market_source.py',n]:
  p=D/'delivery-type-r5'/name;b=xp(p).read_bytes();h=sha(b);old=xp(Path(row['path'])).read_bytes()
  if name==n:
   f=lambda b:{t.name:ast.dump(t,include_attributes=False) for t in ast.parse(b.decode('utf-8')).body if isinstance(t,(ast.FunctionDef,ast.AsyncFunctionDef))}
   original=f((W/name).read_bytes());before=f(old);after=f(b);assert all(after[k]==before[k] for k in original);proof['all_original_test_functions_held_from_R4']=len(original)
  files[name]={'path':str(p),'sha256':h,'R4_sha256':row['sha256'],'physical_before':row['physical_before']}
 paths[name]=(p,h)
fh=save(D/'SOURCE_FREEZE_ROOT_TYPE2_R5.json',{'status':'STATIC_ONLY_RUNTIME_TYPES_PENDING','base':'248d068e7ca0d9a8e028ff8560d59c4fae63e23d00d82d70159f5932ed3eb953','files':files,'proof':proof,'other3_R4_byteheld':{k:v[1] for k,v in paths.items() if k not in files},'static':sha(xp(D/'STATIC_FINAL.json').read_bytes())})
job(R/'.cache/p5-candle-r5-failed2',paths,set(files),fh,'CANDLE_R5_ACTUAL_FAILED2_WITH_HELD_R4_CONTEXT')
print('RUNNER',sha(v3.read_bytes()),'CANDLE_FREEZE',fh,flush=True)
