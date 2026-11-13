from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import hashlib,json,subprocess
R=Path(r'C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-current-status-startup'
B=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E=B/'root-rpc-observation-qualification-v1/subject-fixture-repair-v1'
name='tests/safebox/attestd/test_current_status_native_execution.py';p=W/name;raw=p.read_bytes();sha=lambda v:hashlib.sha256(v).hexdigest()
assert sha(raw)=='77c1f3653eb3ac68b98fa4dbad85bb77af035bb044000478dada17a4fefe09cc'
f=json.loads((B/'safebox-author-v1/rpc2-denied-implementation-v1/final-source-v1/FROZEN.json').read_text(encoding='utf-8'))
names=[n for n in f['sources'] if n!=name]+['tests/unit/service/test_brain_current_status.py'];pins={n:sha((W/n).read_bytes()) for n in names}
out=E/'static-001';assert not out.exists();out.mkdir()
commands={'ruff':[str(R/'.venv/Scripts/ruff.exe'),'check','--no-cache',name],'format':[str(R/'.venv/Scripts/ruff.exe'),'format','--check',name],'mypy':[str(R/'.venv/Scripts/mypy.exe'),'--strict','--cache-dir',str(E/'mypy'),name]}
def run(item):
 key,args=item;r=subprocess.run(args,cwd=W,capture_output=True);(out/(key+'.stdout')).write_bytes(r.stdout);(out/(key+'.stderr')).write_bytes(r.stderr)
 return key,{'command':args,'exit':r.returncode,'stdout_sha256':sha(r.stdout),'stderr_sha256':sha(r.stderr),'output':r.stdout.decode('utf-8',errors='replace')+r.stderr.decode('utf-8',errors='replace')}
with ThreadPoolExecutor(max_workers=3) as pool:results=dict(pool.map(run,commands.items()))
assert p.read_bytes()==raw;assert {n:sha((W/n).read_bytes()) for n in names}==pins
record={'source_sha256':sha(raw),'source_before_after_held':True,'dependency_pins_before_after_held':pins,'checks':results};(out/'RESULT.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'source':sha(raw),'result_sha256':sha((out/'RESULT.json').read_bytes()),'checks':{k:{'exit':v['exit'],'output':v['output']} for k,v in results.items()},'dependency_count':len(pins),'source_and_dependencies_before_after_held':True},indent=2))
raise SystemExit(1 if any(v['exit'] for v in results.values()) else 0)