from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import hashlib,json,subprocess
R=Path(r'C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-current-status-startup'
B=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E=B/'root-safebox-fixture1-qualification-v1/unconfirmed2/observation-source-v1'
name='tests/safebox/attestd/test_current_status_native_execution.py';p=W/name
sha=lambda value:hashlib.sha256(value).hexdigest()
initial=p.read_bytes();assert sha(initial)=='1ec76fa014308d637ef881fa93338b68d10a943514ba1dc4916d2ba717cd8e33'
fmt=subprocess.run([str(R/'.venv/Scripts/ruff.exe'),'format',name],cwd=W,capture_output=True)
(E/'format_002.stdout').write_bytes(fmt.stdout);(E/'format_002.stderr').write_bytes(fmt.stderr)
assert fmt.returncode==0,fmt.stdout.decode('utf-8',errors='replace')+fmt.stderr.decode('utf-8',errors='replace')
raw=p.read_bytes();(E/'AFTER_FORMAT_002.py').write_bytes(raw)
oldpacket=json.loads((B/'safebox-author-v1/rpc2-denied-implementation-v1/final-source-v1/FROZEN.json').read_text(encoding='utf-8'))
names=[n for n in oldpacket['sources'] if n!=name]+['tests/unit/service/test_brain_current_status.py']
pins={n:sha((W/n).read_bytes()) for n in names}
out=E/'static-002';assert not out.exists();out.mkdir()
commands={
'ruff':[str(R/'.venv/Scripts/ruff.exe'),'check','--no-cache',name],
'format':[str(R/'.venv/Scripts/ruff.exe'),'format','--check',name],
'mypy':[str(R/'.venv/Scripts/mypy.exe'),'--strict','--cache-dir',str(E/'mypy'),name]}
def run(item):
 key,args=item;res=subprocess.run(args,cwd=W,capture_output=True)
 (out/(key+'.stdout')).write_bytes(res.stdout);(out/(key+'.stderr')).write_bytes(res.stderr)
 return key,{'command':args,'exit':res.returncode,'stdout_sha256':sha(res.stdout),'stderr_sha256':sha(res.stderr),'output':res.stdout.decode('utf-8',errors='replace')+res.stderr.decode('utf-8',errors='replace')}
with ThreadPoolExecutor(max_workers=3) as pool:results=dict(pool.map(run,commands.items()))
assert p.read_bytes()==raw
assert {n:sha((W/n).read_bytes()) for n in names}==pins
record={'source_sha256':sha(raw),'source_before_after_held':True,'dependency_pins_before_after_held':pins,'checks':results}
(out/'RESULT.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps(record,indent=2))
raise SystemExit(1 if any(row['exit'] for row in results.values()) else 0)