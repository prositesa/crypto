from pathlib import Path
import ast
import copy
import hashlib
import json
import re
import subprocess
import tomllib

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
T=P/'implementation/root/lookup-failed8-v4';assert not T.exists();T.mkdir()
C=P/'implementation/e11/retained-lookup-v4/v4';U=P/'implementation/uid/retained-lookup-v4/v4'
def sha(b):return hashlib.sha256(b).hexdigest()
def git(*args):return subprocess.check_output(['git',*args],cwd=W,text=True,encoding='utf-8').strip()
assert not git('status','--porcelain');parent=git('rev-parse','HEAD')
assert sha((C/'SOURCE_READY.json').read_bytes())=='7916d222b9054562a474020516d223f4071a0822bfaf0b91f0b85d7f5e20a5f4'
assert sha((C/'INDEPENDENT_FIXTURE_REVIEW_PARENT.json').read_bytes())=='ab87d85fbc18a48919bbd184fc28f4ee9237f34f6342763505042bcc8ad11f1b'
assert sha((U/'SOURCE_READY.json').read_bytes())=='411c5a8ead4c0e57cbfc76908f7887c23d2c4a1dd181e7bc153ef456423b9827'
cf=json.loads((C/'FREEZE.json').read_text(encoding='utf-8'))
candidates={};originals={}
for name,pins in cf['pins'].items():
 raw=(C/'files'/name).read_bytes();old=(W/name).read_bytes()
 assert sha(raw)==pins['candidate'] and sha(old)==pins['actual7b556_original']
 candidates[name]=raw;originals[name]=old
name='tests/safebox/attestd/test_account_execution.py'
raw=(U/'files'/name).read_bytes();old=(W/name).read_bytes()
assert sha(old)=='50d167d5144cde74f637cbb0c0d047b196b737e7fcd13ab000fb10ee387ed2e9'
assert sha(raw)=='d24c6ce9f668f33f0e4ef1f224f658fb559faaeaa4b02492ea8b424d57be286b'
assert len(raw)==len(old)
indices=[i for i,(a,b) in enumerate(zip(old,raw)) if a!=b]
assert len(indices)==1 and old[indices[0]]==ord('4') and raw[indices[0]]==ord('8')
assert raw[:indices[0]]+b'4'+raw[indices[0]+1:]==old
review={'reviewer':'Root01a187fc NONAUTHOR UID fixturev4','status':'CLOSED_ZERO_SOURCE_FINDINGS_NATIVE_PENDING',
 'ready_sha256':sha((U/'SOURCE_READY.json').read_bytes()),'old_sha256':sha(old),'new_sha256':sha(raw),
 'delta':'ExactlyONEbyte negativeCoreclaimDATA4→8 inliteralstr*64; unchangedcodec rightlyacceptedoldno-opvalue. All other bytes/testfunctions/payload/assertions/budgets/productionheld.',
 'source_reason':'Existing original4*64 claim differs from new8*64. ExpectedAccountProtocolError remains; no fakeexception or productionwaiver.',
 'new_param_id':'core_dispatch_claim_sha256-'+'8'*64,'native_run':False,'phase_accepted':False}
(U/'INDEPENDENT_FIXTURE_REVIEW_ROOT.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
candidates[name]=raw;originals[name]=old
manifest='src/trader_safebox/data/MANIFEST.toml';mold=(W/manifest).read_bytes();text=mold.decode('utf-8')
before=tomllib.loads(text);rows={row['path']:row for row in before['file']};row=rows[name]
assert row['kind']=='FILE' and row['sha256']==sha(old)
pattern=r'(\[\[file\]\]\npath = "'+re.escape(name)+r'"\nkind = "FILE"\nsha256 = ")'+sha(old)+r'(")'
text,n=re.subn(pattern,lambda m:m.group(1)+sha(raw)+m.group(2),text);assert n==1
expected=copy.deepcopy(before)
for item in expected['file']:
 if item['path']==name:item['sha256']=sha(raw)
assert tomllib.loads(text)==expected
candidates[manifest]=text.encode('utf-8');originals[manifest]=mold
for name,blob in candidates.items():
 for bucket,value in [('files',blob),('originals',originals[name])]:
  dest=T/bucket/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(value)
 assert (W/name).read_bytes()==originals[name]
assert git('rev-parse','HEAD')==parent and not git('status','--porcelain')
for name,blob in candidates.items():(W/name).write_bytes(blob)
py=[n for n in candidates if n.endswith('.py')];assert len(py)==4
results=[];python=R/'.venv/Scripts/python.exe'
commands=[['git','diff','--check'],[str(python),'-I','-B','-m','ruff','check',*py],
 [str(python),'-I','-B','-m','ruff','format','--check',*py],
 [str(python),'-I','-B','-m','mypy','--strict','--cache-dir',str(T/'mypy-cache'),*py]]
for cmd in commands:
 d=subprocess.run(cmd,cwd=W,capture_output=True)
 results.append({'command':cmd,'exit':d.returncode,'output':(d.stdout+d.stderr).decode('utf-8')})
 (T/'ACTUAL_STATICS.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8')
 print(json.dumps({'tool':cmd[:6],'exit':d.returncode,'output':results[-1]['output'][:5000]}),flush=True)
 if d.returncode:raise SystemExit(d.returncode)
assert set(git('diff','--name-only').splitlines())==set(candidates)
(T/'ACTUAL5_PINS.json').write_text(json.dumps({n:sha(b) for n,b in candidates.items()},indent=2)+'\n',encoding='utf-8')
selectors=(C/'FAILED7_SELECTORS.txt').read_text(encoding='utf-8').splitlines()+[(U/'FAILED1_SELECTOR.txt').read_text(encoding='utf-8').strip()]
assert len(selectors)==6
(T/'FAILED8_SELECTORS.txt').write_text('\n'.join(selectors)+'\n',encoding='utf-8')
print(json.dumps({'state':'ACTUAL4WHOLE_FIXTURES_PLUS_ONE_FILE_HASH_ADOPTED_UNCOMMITTED_STATICS_GREEN','parent':parent,'production_logic_changed':False}),flush=True)
