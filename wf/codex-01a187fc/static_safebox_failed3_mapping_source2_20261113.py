from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import hashlib,json,subprocess
R=Path(r'C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-current-status-startup'
B=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1';E=B/'root-remaining235-v1/failed3-mapping-repair-v1';sha=lambda v:hashlib.sha256(v).hexdigest()
sources={'tests/unit/service/test_brain_current_status.py':'3a59b5b05b641a26f09a07c5a064bfbe7dfaa3da373fd6a49d3b703f9916c3ac','tests/safebox/attestd/test_current_status_native_execution.py':'46118de4b01d4872ff8b44530da370bf9571c15bcc8bd7776723ebcb981330ee'}
raw={n:(W/n).read_bytes() for n in sources};assert {n:sha(v) for n,v in raw.items()}==sources
f=json.loads((B/'safebox-author-v1/rpc2-denied-implementation-v1/final-source-v1/FROZEN.json').read_text(encoding='utf-8'))
extra=['src/trader_domain/brain_wire.py','src/trader_harness/supervisor/account_control.py','src/trader_harness/supervisor/control_worker.py','src/trader/agent/brain/runtime.py','tests/unit/brain/test_current_status_control_worker.py','tests/unit/deploy/test_brain_current_status_root.py','src/trader_safebox/data/MANIFEST.toml']
names=list(dict.fromkeys([n for n in f['sources'] if n not in sources]+extra));pins={n:sha((W/n).read_bytes()) for n in names}
assert pins['src/trader_safebox/data/MANIFEST.toml']=='872f4133097f7d413527ee3a628afc69179bf869e131fd132361252a3ce30fb0'
out=E/'static-001';assert not out.exists();out.mkdir();paths=list(sources)
commands={'ruff':[str(R/'.venv/Scripts/ruff.exe'),'check','--no-cache',*paths],'format':[str(R/'.venv/Scripts/ruff.exe'),'format','--check',*paths],'mypy':[str(R/'.venv/Scripts/mypy.exe'),'--strict','--cache-dir',str(E/'mypy'),*paths]}
def run(item):
 key,args=item;r=subprocess.run(args,cwd=W,capture_output=True);(out/(key+'.stdout')).write_bytes(r.stdout);(out/(key+'.stderr')).write_bytes(r.stderr)
 return key,{'command':args,'exit':r.returncode,'stdout_sha256':sha(r.stdout),'stderr_sha256':sha(r.stderr),'output':r.stdout.decode('utf-8',errors='replace')+r.stderr.decode('utf-8',errors='replace')}
with ThreadPoolExecutor(max_workers=3) as pool:results=dict(pool.map(run,commands.items()))
assert {n:(W/n).read_bytes() for n in sources}==raw;assert {n:sha((W/n).read_bytes()) for n in names}==pins
record={'sources':sources,'source_before_after_held':True,'dependency_pins_before_after_held':pins,'checks':results};(out/'RESULT.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'sources':sources,'result_sha256':sha((out/'RESULT.json').read_bytes()),'checks':{k:{'exit':v['exit'],'output':v['output']} for k,v in results.items()},'dependency_count':len(pins),'source_and_dependencies_before_after_held':True},indent=2));raise SystemExit(1 if any(v['exit'] for v in results.values()) else 0)