from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import hashlib,json,subprocess
R=Path(r'C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-portal-core-ipc';B=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1';E=B/'portal-runtime-next-v1/remaining74-v1/failed-cap1-repair-v1';sha=lambda v:hashlib.sha256(v).hexdigest()
name='tests/unit/brain/test_adminwire.py';p=W/name;raw=p.read_bytes();assert sha(raw)=='a6b228be5c3c1b9789143423fa4d20a579340c48e18b58d2bcd497958cf4ae07'
names=['tests/unit/domain/test_brain_portal_view.py','src/trader_domain/brain_adminwire.py','src/trader_domain/brain_catalog.py','src/trader_domain/brain_portal_view.py','src/trader_domain/brain_records.py','src/trader_domain/canonical_json.py','src/trader_domain/health_wire.py'];pins={n:sha((W/n).read_bytes()) for n in names}
assert pins['src/trader_domain/brain_adminwire.py']=='d236290a968775bd6cd125b92185d90047fe55f020da3a09b13a6a6daca5d15d';assert pins['src/trader_domain/brain_portal_view.py']=='7bb3742e8c32c7443bc44f388ce56158002d5d061b12943967e4ead8f8bb9ea0'
out=E/'static-001';assert not out.exists();out.mkdir();commands={'ruff':[str(R/'.venv/Scripts/ruff.exe'),'check','--no-cache',name],'format':[str(R/'.venv/Scripts/ruff.exe'),'format','--check',name],'mypy':[str(R/'.venv/Scripts/mypy.exe'),'--strict','--cache-dir',str(E/'mypy'),name]}
def run(item):
 key,args=item;res=subprocess.run(args,cwd=W,capture_output=True);(out/(key+'.stdout')).write_bytes(res.stdout);(out/(key+'.stderr')).write_bytes(res.stderr)
 return key,{'command':args,'exit':res.returncode,'stdout_sha256':sha(res.stdout),'stderr_sha256':sha(res.stderr),'output':res.stdout.decode('utf-8',errors='replace')+res.stderr.decode('utf-8',errors='replace')}
with ThreadPoolExecutor(max_workers=3) as pool:results=dict(pool.map(run,commands.items()))
assert p.read_bytes()==raw;assert {n:sha((W/n).read_bytes()) for n in names}==pins
record={'source_sha256':sha(raw),'source_before_after_held':True,'dependency_pins_before_after_held':pins,'checks':results};(out/'RESULT.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'source_sha256':sha(raw),'static_sha256':sha((out/'RESULT.json').read_bytes()),'checks':{k:{'exit':v['exit'],'output':v['output']} for k,v in results.items()},'dependencies_held':len(pins)},indent=2));raise SystemExit(1 if any(v['exit'] for v in results.values()) else 0)